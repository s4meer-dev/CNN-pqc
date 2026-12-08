"""Scenario 1: every operation of every algorithm timed in isolation, plus exact wire sizes.

Fairness controls (docs/04): same machine and process, warm-up runs discarded, N timed trials,
inputs prepared outside the timed region, and every trial's result checked for correctness.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pqc_iot.benchmark.config import MicroConfig
from pqc_iot.benchmark.stats import summarize
from pqc_iot.registry import get_kem, get_sig
from pqc_iot.types import KEM, AlgInfo, Signature

log = logging.getLogger(__name__)
MESSAGE = b"\x42" * 64  # a 64-byte sensor reading is what gets signed


class CorrectnessError(RuntimeError):
    pass


@dataclass(frozen=True)
class OpTiming:
    samples_ns: tuple[int, ...]
    cpu_us_per_op: float
    cpu_util_pct: float


def time_op(op: Callable[[], Any], check: Callable[[Any], bool], cfg: MicroConfig) -> OpTiming:
    """Warm up, then time ``op`` up to cfg.iterations times (or until the time cap), verifying each result."""
    cap_ns = int(cfg.max_seconds_per_op * 1e9)
    warm_until = time.perf_counter_ns() + cap_ns // 4  # slow ops (e.g. RSA keygen) must not warm up forever
    for _ in range(cfg.warmup):
        op()
        if time.perf_counter_ns() > warm_until:
            break
    samples: list[int] = []
    deadline = time.perf_counter_ns() + cap_ns
    while len(samples) < cfg.iterations:
        start = time.perf_counter_ns()
        out = op()
        samples.append(time.perf_counter_ns() - start)
        if not check(out):
            raise CorrectnessError("operation returned an invalid result")
        if time.perf_counter_ns() > deadline and len(samples) >= 3:
            break
    # CPU time in its own loop (no checks), long enough for coarse OS CPU clocks (15.6 ms on Windows).
    count = 0
    cpu0, wall0 = time.process_time_ns(), time.perf_counter_ns()
    window_end = wall0 + int(cfg.cpu_window_seconds * 1e9)
    while count == 0 or time.perf_counter_ns() < window_end:
        op()
        count += 1
    cpu_ns, wall_ns = time.process_time_ns() - cpu0, time.perf_counter_ns() - wall0
    return OpTiming(tuple(samples), cpu_ns / count / 1e3, 100.0 * cpu_ns / max(wall_ns, 1))


def _info_cols(info: AlgInfo, backend: str) -> dict[str, Any]:
    return {"algorithm": info.name, "job": info.job.value, "family": info.family.value,
            "nist_level": info.nist_level, "security_tier": info.security_tier,
            "quantum_safe": info.quantum_safe, "standard": info.standard, "backend": backend}


def _kem_ops(kem: KEM) -> tuple[dict[str, tuple[Callable, Callable]], dict[str, int]]:
    pk, sk = kem.keygen()
    ct, ss = kem.encaps(pk)
    if kem.decaps(sk, ct) != ss:
        raise CorrectnessError(f"{kem.info.name}: shared secrets differ")
    ops = {
        "keygen": (kem.keygen, lambda out: len(out[0]) == len(pk)),
        "encaps": (lambda: kem.encaps(pk), lambda out: len(out[1]) == len(ss)),
        "decaps": (lambda: kem.decaps(sk, ct), lambda out: out == ss),
    }
    sizes = {"public_key_bytes": len(pk), "secret_key_bytes": kem.secret_key_size(sk),
             "ciphertext_bytes": len(ct), "shared_secret_bytes": len(ss), "signature_bytes": None}
    return ops, sizes


def _sig_ops(sig: Signature) -> tuple[dict[str, tuple[Callable, Callable]], dict[str, int]]:
    pk, sk = sig.keygen()
    s = sig.sign(sk, MESSAGE)
    if not sig.verify(pk, MESSAGE, s) or sig.verify(pk, MESSAGE[::-1] + b"!", s):
        raise CorrectnessError(f"{sig.info.name}: verification check failed")
    ops = {
        "keygen": (sig.keygen, lambda out: len(out[0]) == len(pk)),
        "sign": (lambda: sig.sign(sk, MESSAGE), lambda out: sig.verify(pk, MESSAGE, out)),
        "verify": (lambda: sig.verify(pk, MESSAGE, s), lambda out: out is True),
    }
    sizes = {"public_key_bytes": len(pk), "secret_key_bytes": sig.secret_key_size(sk),
             "ciphertext_bytes": None, "shared_secret_bytes": None, "signature_bytes": len(s)}
    return ops, sizes


def _bench_one(alg: KEM | Signature, ops_and_sizes: tuple, backend: str, cfg: MicroConfig
               ) -> tuple[list[dict], list[dict], dict]:
    ops, sizes = ops_and_sizes
    cols = _info_cols(alg.info, backend)
    raw, summary = [], []
    for op_name, (op, check) in ops.items():
        timing = time_op(op, check, cfg)
        raw += [{**cols, "operation": op_name, "trial": i, "ns": ns} for i, ns in enumerate(timing.samples_ns)]
        stats = summarize([ns / 1e3 for ns in timing.samples_ns], prefix="us_")
        summary.append({**cols, "operation": op_name, **stats,
                        "cpu_us_per_op": timing.cpu_us_per_op, "cpu_util_pct": timing.cpu_util_pct})
        log.info("  %-20s %-7s median %10.1f us  (n=%d)", alg.info.name, op_name, stats["us_median"], stats["us_n"])
    return raw, summary, {**cols, **sizes}


def run_micro(cfg: MicroConfig, backend: str) -> tuple[list[dict], list[dict], list[dict]]:
    """Return (raw per-trial rows, per-operation summary rows, size rows)."""
    raw, summary, sizes = [], [], []
    for name in cfg.kems:
        kem = get_kem(name, backend)
        r, s, z = _bench_one(kem, _kem_ops(kem), getattr(kem, "backend", "openssl"), cfg)
        raw += r
        summary += s
        sizes.append(z)
    for name in cfg.sigs:
        sig = get_sig(name, backend)
        r, s, z = _bench_one(sig, _sig_ops(sig), getattr(sig, "backend", "openssl"), cfg)
        raw += r
        summary += s
        sizes.append(z)
    return raw, summary, sizes
