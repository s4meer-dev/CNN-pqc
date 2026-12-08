"""One live session: a real handshake (real keys, real signatures) replayed over the traced network simulator.

The result is a single timeline, in milliseconds from the device's first frame:

    F1 on the air -> gateway compute -> F2 on the air -> device compute -> F3 on the air -> gateway compute

Crypto times are measured on this machine during the call; network times come from the seeded
802.15.4 / 6LoWPAN / CoAP simulator, so the same request always gives the same radio events.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

import numpy as np

from pqc_iot.handshake import provision, run_handshake
from pqc_iot.network_sim import LinkProfile, Trace, simulate_handshake
from pqc_iot.pqc import resolve_backend
from pqc_iot.registry import get_suite

PAYLOAD_SIZES = (64, 256, 1024)
MAX_HOPS = 6
MAX_LOSS = 0.3
MAX_SEED = 2**31 - 1
GATEWAY_BEFORE_F2 = ("kem_keygen", "sign")  # gateway work that F2 waits for; the rest follows F3
NS_PER_MS = 1e6
US_PER_MS = 1e3


@dataclass(frozen=True)
class LiveRequest:
    """What to simulate. Validated on construction, so a bad request never reaches the crypto."""

    suite: str
    payload: int = 64
    hops: int = 3
    loss: float = 0.02
    seed: int = 1

    def __post_init__(self) -> None:
        if self.payload not in PAYLOAD_SIZES:
            raise ValueError(f"payload must be one of {PAYLOAD_SIZES}")
        if not 1 <= self.hops <= MAX_HOPS:
            raise ValueError(f"hops must be 1 to {MAX_HOPS}")
        if not 0.0 <= self.loss <= MAX_LOSS:
            raise ValueError(f"loss must be 0 to {MAX_LOSS}")
        if not 0 <= self.seed <= MAX_SEED:
            raise ValueError(f"seed must be 0 to {MAX_SEED}")


def _ms(us: float) -> float:
    return round(float(us) / US_PER_MS, 4)


def _steps_ms(bucket: dict[str, int]) -> dict[str, float]:
    return {name: round(ns / NS_PER_MS, 4) for name, ns in bucket.items()}


def _cpu_phases(gateway: dict[str, float], device: dict[str, float]) -> list[tuple[str, str, float]]:
    """(who, label, ms) for the three compute gaps between flights."""
    before = sum(gateway.get(k, 0.0) for k in GATEWAY_BEFORE_F2)
    after = sum(v for k, v in gateway.items() if k not in GATEWAY_BEFORE_F2)
    return [("gateway", "Gateway makes a key share and signs", before),
            ("device", "Device checks the gateway, encapsulates, signs, encrypts", sum(device.values())),
            ("gateway", "Gateway checks the device, decapsulates, decrypts", after)]


def _timeline(trace: Trace, cpu: list[tuple[str, str, float]]) -> tuple[list[dict], list[float]]:
    """Interleave flights and compute gaps; returns phases and the time shift (ms) applied to each flight."""
    phases, shifts, clock = [], [], 0.0
    for index, (start, end, ok) in enumerate(trace.flight_spans):
        shifts.append(clock - _ms(start))
        net_ms = _ms(end - start)
        phases.append({"kind": "net", "flight": index, "start": round(float(clock), 4),
                       "end": round(clock + net_ms, 4), "ok": ok})
        clock += net_ms
        if not ok:
            break
        who, label, ms = cpu[index]
        phases.append({"kind": "cpu", "who": who, "label": label, "start": round(clock, 4),
                       "end": round(clock + ms, 4), "ok": True})
        clock += ms
    return phases, shifts


def run_session(req: LiveRequest, backend: str = "auto") -> dict:
    """Run one real handshake and its traced network replay; returns plain JSON-ready data."""
    backend = resolve_backend(backend)
    suite = get_suite(req.suite, backend)
    hs = run_handshake(suite, provision(suite), os.urandom(req.payload))
    labels = list(hs.flights)
    from_device = [label.startswith(("F1", "F3")) for label in labels]
    trace = Trace([], [], [])
    link = LinkProfile("live", hops=req.hops, frame_loss=req.loss)
    net = simulate_handshake([(hs.flights[label], dev) for label, dev in zip(labels, from_device)], link,
                             np.random.default_rng(req.seed), trace=trace)
    device_ms, gateway_ms = _steps_ms(hs.device_ns), _steps_ms(hs.gateway_ns)
    phases, shifts = _timeline(trace, _cpu_phases(gateway_ms, device_ms))
    frames = [[round(_ms(f.tx_start_us) + shifts[f.flight], 4), round(_ms(f.tx_end_us) + shifts[f.flight], 4),
               f.from_node, f.to_node, f.psdu, int(f.delivered), f.flight, int(f.coap_ack)]
              for f in trace.frames]
    retries = [[round(_ms(r.failed_at_us) + shifts[r.flight], 4), round(_ms(r.resend_at_us) + shifts[r.flight], 4),
                r.flight] for r in trace.retries]
    compute_ms = sum(p["end"] - p["start"] for p in phases if p["kind"] == "cpu")
    return {
        "suite": {"name": suite.name, "family": suite.family, "tier": suite.security_tier,
                  "quantum_safe": suite.quantum_safe, "kem": suite.kem.info.name, "sig": suite.sig.info.name},
        "request": {"payload": req.payload, "hops": req.hops, "loss": req.loss, "seed": req.seed},
        "backend": backend,
        "flights": [{"label": label, "from": "device" if dev else "gateway", "bytes": hs.flights[label],
                     "parts": hs.parts[label]} for label, dev in zip(labels, from_device)],
        "compute": {"device": device_ms, "gateway": gateway_ms},
        "phases": phases,
        "frames": frames,
        "retries": retries,
        "result": {"success": net.success and hs.payload_ok, "total_ms": phases[-1]["end"] if phases else 0.0,
                   "network_ms": round(float(net.time_s) * 1e3, 4), "compute_ms": round(compute_ms, 4),
                   "frames": net.frames_on_air, "lost": sum(1 for f in trace.frames if not f.delivered),
                   "retries": len(trace.retries), "device_tx_frames": net.device_tx_frames,
                   "energy_mj": round(float(net.device_energy_mj), 4), "app_bytes": net.app_bytes},
    }
