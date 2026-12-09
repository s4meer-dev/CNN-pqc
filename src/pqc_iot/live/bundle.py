"""Everything the live page shows besides the simulation itself, read from the study's own output files.

The page never computes a result of its own: every figure on it comes from ``data/processed/`` (written
by ``python -m pqc_iot run``) or from a live session, so the page and REPORT.md always agree.
"""

from __future__ import annotations

import json
import logging
import math
from pathlib import Path

import pandas as pd

from pqc_iot.benchmark.plots import representative_profile
from pqc_iot.benchmark.report import L1_CLASSICAL, L1_PQC
from pqc_iot.live.keys import LEVELS, make_keys
from pqc_iot.live.session import MAX_HOPS, MAX_LOSS, PAYLOAD_SIZES, LiveRequest, run_session

log = logging.getLogger(__name__)

# The plain-language choices offered on the presentation page (and pre-recorded for the static copy).
DISTANCES = ({"name": "Next room", "hops": 1}, {"name": "Across the building", "hops": 3},
             {"name": "Far away", "hops": 6})
SIGNALS = ({"name": "Clear", "loss": 0.0}, {"name": "Normal", "loss": 0.02}, {"name": "Noisy", "loss": 0.10})
PRESET_NETWORKS = tuple({"hops": d["hops"], "loss": s["loss"]} for d in DISTANCES for s in SIGNALS)
PRESET_PAYLOAD = 64
PRESET_SEED = 1

_COLUMNS = {
    "sizes": ["algorithm", "job", "family", "security_tier", "quantum_safe", "public_key_bytes",
              "ciphertext_bytes", "signature_bytes"],
    "micro": ["algorithm", "job", "family", "security_tier", "operation", "us_median", "us_p95"],
    "handshake": ["suite", "family", "security_tier", "quantum_safe", "payload_bytes", "device_ms", "gateway_ms",
                  "compute_ms", "f1_bytes", "f2_bytes", "f3_bytes", "total_bytes"],
    "connection": ["suite", "family", "security_tier", "payload_bytes", "profile", "ideal", "hops", "frame_loss",
                   "success_rate", "frames_median", "energy_median_mj", "connection_median_ms",
                   "connection_p95_ms", "network_median_ms", "compute_median_ms"],
    "loss_sweep": ["suite", "family", "hops", "frame_loss", "success_rate", "connection_median_ms",
                   "frames_median", "energy_median_mj"],
    "guide": ["tier", "suite", "family", "security_tier", "basis", "device_compute_s", "handshake_s",
              "device_ram_bytes", "ram_budget_bytes", "code_bytes", "energy_mj", "success_rate", "verdict",
              "reason"],
    "recommendations": ["tier", "example", "recommendation", "why", "ram_kib", "flash_kib", "clock_mhz", "link",
                        "min_level"],
}
_FILES = {"sizes": "sizes.csv", "micro": "micro_summary.csv", "handshake": "handshake_summary.csv",
          "connection": "connection_summary.csv", "loss_sweep": "loss_sweep.csv", "guide": "device_guide.csv",
          "recommendations": "recommendations.csv"}


class ResultsMissing(FileNotFoundError):
    pass


def _clean(value: object) -> object:
    """JSON-safe scalar: NaN/NA -> None, numpy types -> Python."""
    if value is None or (isinstance(value, float) and math.isnan(value)) or value is pd.NA:
        return None
    return value.item() if hasattr(value, "item") else value


def _records(df: pd.DataFrame, columns: list[str]) -> list[dict]:
    keep = [c for c in columns if c in df.columns]
    return [{k: _clean(v) for k, v in row.items()} for row in df[keep].to_dict("records")]


def load_results(root: Path) -> dict:
    """Read the study's processed outputs into one JSON-ready dict."""
    processed = Path(root) / "data" / "processed"
    missing = [name for name in [*_FILES.values(), "environment.json"] if not (processed / name).exists()]
    if missing:
        raise ResultsMissing(f"no study results in {processed} (missing {', '.join(missing)}); "
                             "run `python -m pqc_iot run` first")
    frames = {key: pd.read_csv(processed / name) for key, name in _FILES.items()}
    hs = frames["handshake"]
    return {
        "env": json.loads((processed / "environment.json").read_text(encoding="utf-8")),
        "suites": list(dict.fromkeys(hs.suite)),
        "pair": [L1_CLASSICAL, L1_PQC],  # the like-for-like ~128-bit comparison REPORT.md headlines use
        "focus_profile": representative_profile(frames["connection"]),
        **{key: _records(df, _COLUMNS[key]) for key, df in frames.items()},
        "limits": {"payloads": list(PAYLOAD_SIZES), "max_hops": MAX_HOPS, "max_loss": MAX_LOSS},
        "distances": list(DISTANCES),
        "signals": list(SIGNALS),
        "levels": [{"level": level, "today": today, "safe": safe} for level, (today, safe) in LEVELS.items()],
    }


def build_presets(backend: str = "auto") -> list[dict]:
    """Pre-run every raced suite on every preset network, for the static (no-server) version of the page."""
    runs = []
    for net in PRESET_NETWORKS:
        for suite in (name for pair in LEVELS.values() for name in pair):
            req = LiveRequest(suite, PRESET_PAYLOAD, net["hops"], net["loss"], PRESET_SEED)
            runs.append(run_session(req, backend))
            log.info("  preset %-34s %d hop(s), %.0f%% loss", suite, net["hops"], net["loss"] * 100)
    return runs


def build_keys(backend: str = "auto") -> list[dict]:
    """One recorded set of real keys per security level, for the static version of the page."""
    return [make_keys(level, backend) for level in LEVELS]
