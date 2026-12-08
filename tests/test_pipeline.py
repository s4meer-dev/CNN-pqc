"""Config validation, device-guide arithmetic, the whole pipeline end to end, and the CLI."""

from pathlib import Path

import pandas as pd
import pytest
import yaml

from pqc_iot.benchmark.config import ConfigError, load_config
from pqc_iot.benchmark.guide import load_pqm4, mcu_cost
from pqc_iot.benchmark.plots import representative_profile
from pqc_iot.benchmark.report import headlines, md_table
from pqc_iot.benchmark.runner import run_experiment
from pqc_iot.benchmark.stats import summarize
from pqc_iot.cli import main

ROOT = Path(__file__).resolve().parents[1]
QUICK = ROOT / "configs" / "quick.yaml"


def test_stats_summary():
    s = summarize([1, 2, 3, 4, 100], prefix="x_")
    assert s["x_n"] == 5 and s["x_median"] == 3 and s["x_max"] == 100 and s["x_min"] == 1
    assert summarize([7])["std"] == 0.0
    with pytest.raises(ValueError):
        summarize([])


def test_both_shipped_configs_are_valid():
    for name in ("default.yaml", "quick.yaml"):
        cfg = load_config(ROOT / "configs" / name)
        assert cfg.handshake.suites and cfg.devices.tiers


def _write(tmp_path: Path, mutate) -> Path:
    raw = yaml.safe_load(QUICK.read_text())
    mutate(raw)
    path = tmp_path / "c.yaml"
    path.write_text(yaml.safe_dump(raw))
    return path


@pytest.mark.parametrize("mutate,match", [
    (lambda r: r.update(backend="magic"), "backend"),
    (lambda r: r["micro"]["kems"].append("ROT13"), "unknown algorithms"),
    (lambda r: r["handshake"]["suites"].append("ML-KEM-512"), "bad suite"),
    (lambda r: r["network"]["profiles"].append({"name": "ideal", "ideal": True}), "unique"),
    (lambda r: r["network"]["profiles"].append({"name": "x", "hops": 0}), "network profile"),
    (lambda r: r["devices"]["tiers"][0].update(link="nowhere"), "unknown link"),
    (lambda r: r["devices"]["tiers"][0].update(clock_mhz=None), "together"),
    (lambda r: r.pop("handshake"), "missing"),
    (lambda r: r["micro"]["kems"].remove("ML-KEM-512"), "missing from the micro lists"),
    (lambda r: r["handshake"].update(suites=[]), "at least one suite"),
    (lambda r: r["handshake"].update(payload_sizes=[]), "at least one size"),
    (lambda r: r["network"].update(coap_block_size=1000), "coap_block_size"),
    (lambda r: r["devices"].update(tiers=[]), "at least one tier"),
])
def test_bad_configs_fail_fast_with_clear_errors(tmp_path, mutate, match):
    with pytest.raises(ConfigError, match=match):
        load_config(_write(tmp_path, mutate))


def test_missing_config_file():
    with pytest.raises(ConfigError, match="not found"):
        load_config("nope.yaml")


def test_mcu_cost_uses_pqm4_numbers_exactly():
    cost = mcu_cost("ML-KEM-512", "ML-DSA-44", "stack", load_pqm4())
    assert cost.device_cycles == 392_864 + 2 * 2_873_608 + 8_927_957  # encaps + 2 verify + sign
    assert cost.stack_bytes == 5_020
    assert cost.code_bytes == 13_328 + 23_724
    assert cost.kem_only_stack == 2_348
    assert mcu_cost("X25519+ML-KEM-768", "ML-DSA-65", "stack", load_pqm4()) is None


def test_md_table():
    assert md_table(pd.DataFrame({"a": [1], "b": ["x"]})) == "| a | b |\n| --- | --- |\n| 1 | x |"


def test_full_pipeline_runs_and_writes_every_artifact(tmp_path):
    out = run_experiment(QUICK, tmp_path, backend="pqcrypto")
    for f in ["raw/micro_samples.csv", "raw/handshake_trials.csv", "raw/network_trials.csv",
              "processed/sizes.csv", "processed/micro_summary.csv", "processed/handshake_summary.csv",
              "processed/connection_summary.csv", "processed/loss_sweep.csv", "processed/device_guide.csv",
              "processed/environment.json"]:
        assert (tmp_path / "data" / f).is_file(), f
    assert out.report.is_file() and len(out.figures) == 6
    assert all(f.stat().st_size > 10_000 for f in out.figures)
    report = out.report.read_text(encoding="utf-8")
    assert "Key findings" in report and "selection guide" in report
    recs = {r["tier"]: r["recommendation"] for r in out.recommendations}
    assert recs["Tier 1 - constrained sensor"] == "ML-KEM-512 key sharing only"
    assert "ML-DSA" in recs["Tier 3 - edge gateway"]
    conn = pd.read_csv(tmp_path / "data" / "processed" / "connection_summary.csv")
    assert (conn.success_rate == 1.0).all()


def test_cli_list_and_demo(capsys):
    assert main(["list"]) == 0
    assert "ML-KEM-512" in capsys.readouterr().out
    assert main(["demo", "--suite", "X25519 / Ed25519", "--hops", "1", "--loss", "0"]) == 0
    assert "delivered" in capsys.readouterr().out


def test_cli_reports_errors_without_traceback(capsys):
    assert main(["demo", "--suite", "ML-KEM-512 / NOPE"]) == 2
    assert "error:" in capsys.readouterr().err
    assert main(["run", "--config", "missing.yaml"]) == 2


def _conn(rows):
    cols = ["suite", "payload_bytes", "profile", "ideal", "hops", "frame_loss", "connection_median_ms",
            "network_median_ms", "compute_median_ms", "energy_median_mj"]
    return pd.DataFrame(rows, columns=cols)


def test_representative_profile_prefers_most_hops_then_lowest_loss():
    conn = _conn([
        ("s", 64, "ideal", True, 1, 0.0, 1, 0, 1, 0),
        ("s", 64, "1hop", False, 1, 0.0, 1, 1, 0, 0),
        ("s", 64, "3hop-5", False, 3, 0.05, 1, 1, 0, 0),
        ("s", 64, "3hop-2", False, 3, 0.02, 1, 1, 0, 0),
    ])
    assert representative_profile(conn) == "3hop-2"
    assert representative_profile(conn[conn.profile.isin(["ideal", "1hop"])]) == "1hop"
    assert representative_profile(conn[conn.profile == "ideal"]) == "ideal"


def test_headlines_follow_the_data_and_skip_missing_cells():
    ecc, pqc = "ECDH-P256 / ECDSA-P256", "ML-KEM-512 / ML-DSA-44"
    hs = pd.DataFrame({"suite": [ecc, pqc], "payload_bytes": [64, 64], "total_bytes": [400, 6000],
                       "compute_ms": [2.0, 1.0]})
    micro = pd.DataFrame({"algorithm": ["ML-KEM-512"] * 2 + ["ECDH-P256"] * 2, "job": ["kem"] * 4,
                          "operation": ["encaps", "decaps"] * 2, "us_median": [100.0, 100.0, 50.0, 50.0]})
    conn = _conn([(ecc, 64, "m", False, 3, 0.02, 500.0, 480.0, 20.0, 1.0),
                  (pqc, 64, "m", False, 3, 0.02, float("nan"), float("nan"), float("nan"), 9.0)])
    text = " ".join(headlines(micro, hs, conn))
    assert "15.0x more" in text
    assert "2.0x slower than ECDH" in text and "ML-KEM is fast" not in text  # no false claim
    assert "PQC is 2.0x faster" in text
    assert "mesh" not in text  # PQC never completed: no network headline
