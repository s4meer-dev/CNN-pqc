"""One command, whole study: Scenario 1 -> 2 -> 3 -> device guide -> figures -> report."""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from pqc_iot.benchmark.config import DeviceTier, load_config
from pqc_iot.benchmark.env import collect
from pqc_iot.benchmark.guide import build_guide
from pqc_iot.benchmark.handshake_bench import run_handshakes
from pqc_iot.benchmark.micro import run_micro
from pqc_iot.benchmark.network_bench import run_loss_sweep, run_network
from pqc_iot.benchmark.plots import make_figures
from pqc_iot.benchmark.report import write_report
from pqc_iot.pqc import resolve_backend

log = logging.getLogger(__name__)
SUITE_KEYS = ["suite", "family", "security_tier", "quantum_safe"]


@dataclass(frozen=True)
class RunOutputs:
    data_dir: Path
    results_dir: Path
    report: Path
    figures: tuple[Path, ...]
    recommendations: tuple[dict, ...]


def summarize_handshakes(trials: pd.DataFrame) -> pd.DataFrame:
    keys = SUITE_KEYS + ["kem", "sig", "nist_level", "payload_bytes"]
    g = trials.groupby(keys, sort=False)
    return g.agg(device_ms=("device_ms", "median"), gateway_ms=("gateway_ms", "median"),
                 compute_ms=("compute_ms", "median"), compute_p95_ms=("compute_ms", lambda s: s.quantile(0.95)),
                 f1_bytes=("f1_bytes", "first"), f2_bytes=("f2_bytes", "first"), f3_bytes=("f3_bytes", "first"),
                 total_bytes=("total_bytes", "first"), n=("trial", "count")).reset_index()


def summarize_network(trials: pd.DataFrame) -> pd.DataFrame:
    if trials.empty:
        return trials
    """Times are over completed handshakes; frames and energy over ALL attempts (failures cost energy too)."""
    keys = SUITE_KEYS + ["payload_bytes", "profile", "ideal", "hops", "frame_loss"]
    every = trials.groupby(keys, sort=False).agg(
        success_rate=("success", "mean"), frames_median=("frames_on_air", "median"),
        device_tx_frames_median=("device_tx_frames", "median"), energy_median_mj=("device_energy_mj", "median"),
        app_bytes=("app_bytes", "first"))
    done = trials[trials.success]
    times = done.groupby(keys, sort=False).agg(
        connection_median_ms=("connection_ms", "median"),
        connection_p95_ms=("connection_ms", lambda s: s.quantile(0.95)),
        network_median_ms=("network_ms", "median"), compute_median_ms=("compute_ms", "median"))
    return every.join(times, how="left").reset_index()  # cells with no completed handshake get NaN times


def recommendation_table(recs: list[dict], tiers: tuple[DeviceTier, ...]) -> pd.DataFrame:
    """One row per device tier: its hardware budget next to the recommended suite."""
    specs = {t.name: {"ram_kib": t.ram_kib, "flash_kib": t.flash_kib, "clock_mhz": t.clock_mhz,
                      "link": t.link, "min_level": t.min_level} for t in tiers}
    return pd.DataFrame([{**rec, **specs[rec["tier"]]} for rec in recs])


def _save(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, float_format="%.6g")


def _stage(name: str) -> float:
    log.info("== %s", name)
    return time.perf_counter()


def run_experiment(config_path: str | Path, root: str | Path = ".", backend: str | None = None,
                   figures: bool = True) -> RunOutputs:
    cfg = load_config(config_path)
    pqc_backend = resolve_backend(backend or cfg.backend)
    root = Path(root)
    raw, processed, results = root / "data" / "raw", root / "data" / "processed", root / "results"
    started = time.perf_counter()
    log.info("PQC backend: %s | config: %s", pqc_backend, cfg.source)

    _stage("Scenario 1 - isolated crypto operations")
    micro_raw, micro_sum, sizes = run_micro(cfg.micro, pqc_backend)
    micro_df, sizes_df = pd.DataFrame(micro_sum), pd.DataFrame(sizes)
    _save(pd.DataFrame(micro_raw), raw / "micro_samples.csv")
    _save(micro_df, processed / "micro_summary.csv")
    _save(sizes_df, processed / "sizes.csv")

    _stage("Scenario 2 - end-to-end authenticated handshakes")
    hs_trials, hs_steps = run_handshakes(cfg.handshake, pqc_backend)
    hs_df = pd.DataFrame(hs_trials)
    hs_summary = summarize_handshakes(hs_df)
    _save(hs_df, raw / "handshake_trials.csv")
    _save(pd.DataFrame(hs_steps), raw / "handshake_steps.csv")
    _save(hs_summary, processed / "handshake_summary.csv")

    _stage("Scenario 3 - IEEE 802.15.4 / 6LoWPAN / CoAP network simulation")
    net_df = pd.DataFrame(run_network(hs_df, cfg.network, cfg.seed))
    conn = summarize_network(net_df)
    sweep = summarize_network(pd.DataFrame(run_loss_sweep(hs_df, cfg.network.loss_sweep,
                                                          cfg.network.coap_block_size, cfg.seed)))
    _save(net_df, raw / "network_trials.csv")
    _save(conn, processed / "connection_summary.csv")
    _save(sweep, processed / "loss_sweep.csv")

    _stage("Device-tier selection guide")
    guide, recs = build_guide(sizes_df, hs_summary, conn, cfg.devices)
    _save(guide, processed / "device_guide.csv")
    _save(recommendation_table(recs, cfg.devices.tiers), processed / "recommendations.csv")
    for rec in recs:
        log.info("  %-28s -> %s", rec["tier"], rec["recommendation"])

    env = collect(pqc_backend, cfg.source)
    env["runtime_seconds"] = round(time.perf_counter() - started, 1)
    (processed / "environment.json").write_text(json.dumps(env, indent=2) + "\n", encoding="utf-8")

    figs: list[Path] = []
    if figures:
        _stage("Figures and report")
        figs = make_figures(sizes_df, micro_df, hs_summary, conn, sweep, guide, results / "figures")
    report = write_report(results / "REPORT.md", env, sizes_df, micro_df, hs_summary, conn, sweep, guide, recs, figs)
    log.info("Done in %.0f s -> %s", time.perf_counter() - started, report)
    return RunOutputs(root / "data", results, report, tuple(figs), tuple(recs))
