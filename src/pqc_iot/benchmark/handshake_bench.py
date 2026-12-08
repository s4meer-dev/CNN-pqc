"""Scenario 2: repeat the real end-to-end handshake for every suite and sensor payload size."""

from __future__ import annotations

import logging
import os

from pqc_iot.benchmark.config import HandshakeConfig
from pqc_iot.handshake import provision, run_handshake
from pqc_iot.registry import Suite, get_suite

log = logging.getLogger(__name__)


def suite_columns(suite: Suite) -> dict:
    return {"suite": suite.name, "kem": suite.kem.info.name, "sig": suite.sig.info.name,
            "family": suite.family, "security_tier": suite.security_tier, "quantum_safe": suite.quantum_safe,
            "nist_level": min(suite.kem.info.nist_level, suite.sig.info.nist_level)}


def run_handshakes(cfg: HandshakeConfig, backend: str) -> tuple[list[dict], list[dict]]:
    """Return (one row per handshake trial, one row per timed step per trial)."""
    trials, steps = [], []
    for spec in cfg.suites:
        suite = get_suite(spec, backend)
        cols = suite_columns(suite)
        creds = provision(suite)
        for _ in range(cfg.warmup):
            run_handshake(suite, creds, os.urandom(64))
        for payload_size in cfg.payload_sizes:
            for trial in range(cfg.iterations):
                res = run_handshake(suite, creds, os.urandom(payload_size))
                f1, f2, f3 = res.flights.values()
                trials.append({**cols, "payload_bytes": payload_size, "trial": trial,
                               "device_ms": res.device_compute_ns / 1e6, "gateway_ms": res.gateway_compute_ns / 1e6,
                               "compute_ms": (res.device_compute_ns + res.gateway_compute_ns) / 1e6,
                               "f1_bytes": f1, "f2_bytes": f2, "f3_bytes": f3, "total_bytes": res.total_bytes})
                for side, bucket in (("device", res.device_ns), ("gateway", res.gateway_ns)):
                    steps += [{"suite": suite.name, "payload_bytes": payload_size, "trial": trial,
                               "side": side, "step": step, "us": ns / 1e3} for step, ns in bucket.items()]
        last = trials[-1]
        log.info("  %-32s %6d B on the wire, compute %.2f ms", spec, last["total_bytes"], last["compute_ms"])
    return trials, steps
