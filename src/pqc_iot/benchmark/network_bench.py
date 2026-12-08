"""Scenario 3: push each suite's exact handshake bytes through the simulated IoT network.

Connection time = measured crypto compute (resampled from Scenario 2 trials) + simulated network time.
Every (suite, payload, profile) cell gets its own deterministic random stream derived from the seed.
"""

from __future__ import annotations

import logging
import zlib

import numpy as np
import pandas as pd

from pqc_iot.benchmark.config import LossSweep, NetworkConfig
from pqc_iot.network_sim import LinkProfile, simulate_handshake

log = logging.getLogger(__name__)


def _flights(row: pd.Series) -> list[tuple[int, bool]]:
    return [(int(row.f1_bytes), True), (int(row.f2_bytes), False), (int(row.f3_bytes), True)]


def _cell(group: pd.DataFrame, link: LinkProfile, trials: int, block: int, rng: np.random.Generator) -> list[dict]:
    first = group.iloc[0]
    compute = group["compute_ms"].to_numpy()
    rows = []
    for trial in range(trials):
        net = simulate_handshake(_flights(first), link, rng, block)
        compute_ms = float(rng.choice(compute))
        rows.append({"suite": first.suite, "family": first.family, "security_tier": first.security_tier,
                     "quantum_safe": first.quantum_safe, "payload_bytes": int(first.payload_bytes),
                     "profile": link.name, "ideal": link.ideal, "hops": link.hops, "frame_loss": link.frame_loss,
                     "trial": trial,
                     "success": net.success, "compute_ms": compute_ms, "network_ms": net.time_s * 1e3,
                     "connection_ms": compute_ms + net.time_s * 1e3, "frames_on_air": net.frames_on_air,
                     "device_tx_frames": net.device_tx_frames, "device_energy_mj": net.device_energy_mj,
                     "app_bytes": net.app_bytes})
    return rows


def _rng(seed: int, *parts: object) -> np.random.Generator:
    """Random stream keyed by the cell's *names*, so adding a suite never changes other suites' results."""
    return np.random.default_rng([seed, zlib.crc32("|".join(map(str, parts)).encode())])


def run_network(handshakes: pd.DataFrame, cfg: NetworkConfig, seed: int) -> list[dict]:
    rows = []
    for (suite, payload), group in handshakes.groupby(["suite", "payload_bytes"], sort=False):
        for link in cfg.profiles:
            rows += _cell(group, link, cfg.trials, cfg.coap_block_size, _rng(seed, suite, payload, link.name))
        log.info("  %-32s payload %4d B simulated on %d profiles", suite, payload, len(cfg.profiles))
    return rows


def run_loss_sweep(handshakes: pd.DataFrame, sweep: LossSweep, block: int, seed: int) -> list[dict]:
    rows = []
    subset = handshakes[(handshakes.payload_bytes == sweep.payload) & handshakes.suite.isin(sweep.suites)]
    if subset.empty:
        log.warning("loss sweep skipped: payload %d B was not part of the handshake runs", sweep.payload)
        return rows
    for suite, group in subset.groupby("suite", sort=False):
        for loss in sweep.losses:
            link = LinkProfile(f"{sweep.hops}hop-{loss:.0%}", hops=sweep.hops, frame_loss=loss)
            rows += _cell(group, link, sweep.trials, block, _rng(seed, "sweep", suite, link.name))
    return rows
