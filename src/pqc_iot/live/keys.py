"""Fresh keys for the presentation page: the real public bytes a sensor would have to send.

For one security level it makes a key-share key pair and a signature with today's algorithms and with the
post-quantum ones, on this machine, and returns only what travels over the radio. Secret keys never leave
this module.
"""

from __future__ import annotations

import os
import statistics
import time
from collections.abc import Callable
from typing import TypeVar

from pqc_iot.pqc import resolve_backend
from pqc_iot.registry import get_suite

# security level -> (today's suite, quantum-safe suite) of matching strength
LEVELS: dict[int, tuple[str, str]] = {
    1: ("ECDH-P256 / ECDSA-P256", "ML-KEM-512 / ML-DSA-44"),
    3: ("ECDH-P384 / ECDSA-P384", "ML-KEM-768 / ML-DSA-65"),
    5: ("ECDH-P521 / ECDSA-P521", "ML-KEM-1024 / ML-DSA-87"),
}
TIMING_REPEATS = 5  # median of a few runs, so a first-call library load does not distort the figure
MESSAGE_BYTES = 32

T = TypeVar("T")


def _timed(fn: Callable[[], T]) -> tuple[T, float]:
    samples = []
    for _ in range(TIMING_REPEATS):
        start = time.perf_counter_ns()
        out = fn()
        samples.append(time.perf_counter_ns() - start)
    return out, round(statistics.median(samples) / 1e6, 4)


def _side(name: str, backend: str) -> dict:
    suite = get_suite(name, backend)
    (public_key, _), keygen_ms = _timed(suite.kem.keygen)
    _, signing_key = suite.sig.keygen()
    message = os.urandom(MESSAGE_BYTES)
    signature, sign_ms = _timed(lambda: suite.sig.sign(signing_key, message))
    return {"suite": name, "public_key_hex": public_key.hex(), "signature_hex": signature.hex(),
            "public_key_bytes": len(public_key), "signature_bytes": len(signature),
            "keygen_ms": keygen_ms, "sign_ms": sign_ms}


def make_keys(level: int, backend: str = "auto") -> dict:
    """Make real keys for ``level`` (1, 3 or 5); raises ValueError for any other level."""
    if level not in LEVELS:
        raise ValueError(f"level must be one of {tuple(LEVELS)}")
    backend = resolve_backend(backend)
    today, safe = LEVELS[level]
    return {"level": level, "backend": backend, "today": _side(today, backend), "safe": _side(safe, backend)}
