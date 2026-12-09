"""Live view: session timelines, request validation, the results bundle and the local server."""

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from pqc_iot.live import LiveRequest, run_session
from pqc_iot.live.bundle import PRESET_NETWORKS, ResultsMissing, load_results
from pqc_iot.live.keys import LEVELS, make_keys
from pqc_iot.live.server import STATIC_FILES, export_site, make_handler, parse_run_query
from pqc_iot.live.session import _timeline
from pqc_iot.network_sim import Trace

ROOT = Path(__file__).resolve().parents[1]
PQC = "ML-KEM-512 / ML-DSA-44"


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    """A real quick study run, so the bundle and server read genuine output files."""
    from pqc_iot.benchmark.runner import run_experiment

    root = tmp_path_factory.mktemp("study")
    run_experiment(ROOT / "configs" / "quick.yaml", root, figures=False)
    return root


@pytest.mark.parametrize("kwargs", [{"payload": 65}, {"hops": 0}, {"hops": 7}, {"loss": -0.1}, {"loss": 0.31},
                                    {"seed": -1}])
def test_bad_live_requests_are_rejected_before_any_crypto(kwargs):
    with pytest.raises(ValueError):
        LiveRequest(PQC, **kwargs)


def test_session_is_one_consistent_timeline():
    run = run_session(LiveRequest(PQC, hops=3, loss=0.05, seed=7))
    phases = run["phases"]
    assert [p["kind"] for p in phases] == ["net", "cpu"] * 3
    assert all(a["end"] == pytest.approx(b["start"]) for a, b in zip(phases, phases[1:]))
    assert run["result"]["total_ms"] == pytest.approx(phases[-1]["end"])
    assert run["result"]["total_ms"] == pytest.approx(run["result"]["network_ms"] + run["result"]["compute_ms"], abs=1e-2)
    frames = run["frames"]
    assert len(frames) == run["result"]["frames"] and run["result"]["lost"] == sum(1 for f in frames if not f[5])
    for f in frames:  # every frame sits inside its own flight's network phase
        net = next(p for p in phases if p["kind"] == "net" and p["flight"] == f[6])
        assert net["start"] - 1e-3 <= f[0] < f[1] <= net["end"] + 1e-3
    assert run["backend"] in ("pqcrypto", "liboqs") and run["result"]["success"]


def test_flight_parts_add_up_to_the_bytes_on_the_wire():
    run = run_session(LiveRequest("ECDH-P256 / ECDSA-P256", hops=1, loss=0.0))
    for flight in run["flights"]:
        assert sum(flight["parts"].values()) == flight["bytes"]
    assert run["flights"][1]["parts"]["signature"] == 64  # raw r||s ECDSA P-256


def test_timeline_stops_at_the_flight_that_failed():
    trace = Trace([], [], [(0.0, 10_000.0, True), (10_000.0, 50_000.0, False)])
    phases, _ = _timeline(trace, [("gateway", "g", 1.0), ("device", "d", 2.0), ("gateway", "g", 3.0)])
    assert [(p["kind"], p["ok"]) for p in phases] == [("net", True), ("cpu", True), ("net", False)]
    assert phases[-1]["end"] == pytest.approx(10 + 1 + 40)


def test_run_query_parsing():
    req = parse_run_query("suite=ML-KEM-512+%2F+ML-DSA-44&hops=2&loss=0.1&payload=256&seed=4")
    assert req == LiveRequest(PQC, 256, 2, 0.1, 4)
    for bad in ("hops=2", "suite=x&hops=two", "suite=" + "a" * 400):
        with pytest.raises(ValueError):
            parse_run_query(bad)


def test_missing_results_say_how_to_fix_it(tmp_path):
    with pytest.raises(ResultsMissing, match="pqc_iot run"):
        load_results(tmp_path)


def test_results_bundle_matches_the_study_files(study):
    data = load_results(study)
    assert data["pair"] == ["ECDH-P256 / ECDSA-P256", PQC]
    assert data["suites"] and data["recommendations"] and data["focus_profile"] != "ideal"
    json.dumps(data, allow_nan=False)  # strict JSON: no NaN leaks into the page


@pytest.fixture()
def server(study):
    from http.server import ThreadingHTTPServer

    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(load_results(study), "auto"))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


def _get(url):
    try:
        with urllib.request.urlopen(url, timeout=60) as res:
            return res.status, res.headers.get("Content-Type"), res.read()
    except urllib.error.HTTPError as err:
        return err.code, err.headers.get("Content-Type"), err.read()


def test_server_serves_page_results_and_live_runs(server):
    status, ctype, body = _get(server + "/")
    assert status == 200 and ctype.startswith("text/html") and b"quantum" in body
    for path in STATIC_FILES:
        assert _get(server + path)[0] == 200
    status, _, body = _get(server + "/api/results")
    assert status == 200 and json.loads(body)["live"] is True
    status, _, body = _get(server + "/api/run?suite=X25519+%2F+Ed25519&hops=2&loss=0")
    assert status == 200 and json.loads(body)["result"]["success"]


@pytest.mark.parametrize("path,code", [("/api/run?suite=ROT13+%2F+ROT13", 400), ("/api/run?suite=X25519+%2F+Ed25519&hops=99", 400),
                                       ("/../pyproject.toml", 404), ("/static/app.js", 404), ("/nope", 404),
                                       ("/api/keys?level=2", 400), ("/api/keys?level=x", 400)])
def test_server_rejects_bad_input_and_unknown_paths(server, path, code):
    status, ctype, body = _get(server + path)
    assert status == code and ctype == "application/json" and "error" in json.loads(body)


def test_static_export_is_self_contained(study, tmp_path):
    page = export_site(study, tmp_path / "site", "auto")
    site = page.parent
    assert {p.name for p in site.iterdir()} == {*STATIC_FILES.values(), "results.json", "presets.json", "keys.json"}
    presets = json.loads((site / "presets.json").read_text(encoding="utf-8"))
    raced = [name for pair in LEVELS.values() for name in pair]
    assert len(presets) == len(raced) * len(PRESET_NETWORKS)
    keys = json.loads((site / "keys.json").read_text(encoding="utf-8"))
    assert [k["level"] for k in keys] == list(LEVELS)
    assert json.loads((site / "results.json").read_text(encoding="utf-8"))["live"] is False


def test_cli_live_export_and_missing_results(study, tmp_path, capsys):
    from pqc_iot.cli import main

    assert main(["live", "--export", str(tmp_path / "out"), "--root", str(study)]) == 0
    assert (tmp_path / "out" / "index.html").exists()
    assert main(["live", "--no-browser", "--root", str(tmp_path / "empty")]) == 2
    assert "pqc_iot run" in capsys.readouterr().err


def test_served_instance_blocks_foreign_host_headers(study):
    from pqc_iot.live.server import serve

    srv = serve(study, "auto", "127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    try:
        ok = urllib.request.Request(f"http://127.0.0.1:{port}/api/results")
        with urllib.request.urlopen(ok, timeout=30) as res:
            assert res.status == 200
        evil = urllib.request.Request(f"http://127.0.0.1:{port}/api/results", headers={"Host": f"evil.example:{port}"})
        with pytest.raises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(evil, timeout=30)
        assert err.value.code == 403
    finally:
        srv.shutdown()
        srv.server_close()


def test_keys_are_freshly_made_public_material_only():
    first, second = make_keys(1), make_keys(1)
    safe = first["safe"]
    assert (safe["public_key_bytes"], safe["signature_bytes"]) == (800, 2420)  # FIPS 203 / 204 sizes
    assert first["today"]["public_key_bytes"] < safe["public_key_bytes"]
    for side in (first["today"], safe):
        # the exact field list is the guarantee that no secret key ever leaves the server
        assert set(side) == {"suite", "public_key_hex", "signature_hex", "public_key_bytes", "signature_bytes",
                             "keygen_ms", "sign_ms"}
        assert len(side["public_key_hex"]) == 2 * side["public_key_bytes"]
        assert len(side["signature_hex"]) == 2 * side["signature_bytes"]
        assert side["keygen_ms"] > 0 and side["sign_ms"] > 0
    assert first["safe"]["public_key_hex"] != second["safe"]["public_key_hex"]


def test_keys_reject_unknown_levels():
    with pytest.raises(ValueError):
        make_keys(2)


def test_server_makes_keys_on_request(server):
    status, _, body = _get(server + "/api/keys?level=3")
    data = json.loads(body)
    assert status == 200 and data["level"] == 3 and data["safe"]["suite"] == "ML-KEM-768 / ML-DSA-65"
