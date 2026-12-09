"""A tiny local web server for the live view:  python -m pqc_iot live

    GET /              the presentation (index.html) and results.html, from ./static by fixed whitelist
    GET /api/results   the study's results (data/processed) as JSON
    GET /api/run?suite=..&payload=..&hops=..&loss=..&seed=..   one live session (real crypto + traced radio)
    GET /api/keys?level=1|3|5   freshly made public keys and signatures, today's vs post-quantum

It listens on 127.0.0.1 only and needs no dependencies beyond the standard library.
"""

from __future__ import annotations

import ipaddress
import json
import logging
import shutil
import threading
from collections.abc import Callable
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from pqc_iot.live.bundle import build_keys, build_presets, load_results
from pqc_iot.live.keys import make_keys
from pqc_iot.live.session import LiveRequest, run_session

log = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).parent / "static"
STATIC_FILES = {"/": "index.html", "/index.html": "index.html", "/results.html": "results.html"} | {
    f"/{name}": name for name in ("story.css", "story.js", "race.js", "scenes.js", "app.css", "app.js", "charts.js")}
CONTENT_TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
                 ".js": "text/javascript; charset=utf-8", ".json": "application/json"}
MAX_QUERY_CHARS = 300
RUN_WAIT_SECONDS = 5  # a request waits this long for its turn, then gets 503 (no unbounded queue)
_RUN_LOCK = threading.Lock()  # one live session at a time: timings stay honest and native libs stay single-use


def parse_run_query(query: str) -> LiveRequest:
    """Turn ``suite=..&hops=..`` into a validated request; raises ValueError with a readable message."""
    if len(query) > MAX_QUERY_CHARS:
        raise ValueError("query too long")
    params = {k: v[-1] for k, v in parse_qs(query, strict_parsing=False).items()}
    if "suite" not in params:
        raise ValueError("missing suite")
    try:
        return LiveRequest(suite=params["suite"], payload=int(params.get("payload", 64)),
                           hops=int(params.get("hops", 3)), loss=float(params.get("loss", 0.02)),
                           seed=int(params.get("seed", 1)))
    except (TypeError, OverflowError) as exc:
        raise ValueError(str(exc)) from None


def parse_keys_query(query: str) -> int:
    if len(query) > MAX_QUERY_CHARS:
        raise ValueError("query too long")
    return int(parse_qs(query).get("level", ["1"])[-1])


def is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def make_handler(results: dict, backend: str, allowed_hosts: frozenset[str] | None = None
                 ) -> type[BaseHTTPRequestHandler]:
    """``allowed_hosts``: accepted Host headers (blocks DNS rebinding); None accepts any (tests)."""
    payload = json.dumps({**results, "live": True}).encode()

    class Handler(BaseHTTPRequestHandler):
        server_version = "pqc-iot-live"

        def log_message(self, fmt: str, *args: object) -> None:  # route access logs through logging
            log.debug("%s - %s", self.address_string(), fmt % args)

        def _send(self, status: HTTPStatus, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: HTTPStatus, data: object) -> None:
            self._send(status, json.dumps(data).encode(), CONTENT_TYPES[".json"])

        def do_GET(self) -> None:  # noqa: N802 - http.server naming
            if allowed_hosts is not None and self.headers.get("Host", "") not in allowed_hosts:
                self._json(HTTPStatus.FORBIDDEN, {"error": "unexpected Host header"})
                return
            url = urlsplit(self.path)
            if url.path == "/api/results":
                self._send(HTTPStatus.OK, payload, CONTENT_TYPES[".json"])
            elif url.path == "/api/run":
                self._live(lambda: run_session(parse_run_query(url.query), backend))
            elif url.path == "/api/keys":
                self._live(lambda: make_keys(parse_keys_query(url.query), backend))
            elif url.path in STATIC_FILES:
                path = STATIC_DIR / STATIC_FILES[url.path]
                self._send(HTTPStatus.OK, path.read_bytes(), CONTENT_TYPES[path.suffix])
            else:
                self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})

        def _live(self, work: Callable[[], dict]) -> None:
            """Run one piece of real crypto, one at a time, and answer with its result or a readable error."""
            try:
                if not _RUN_LOCK.acquire(timeout=RUN_WAIT_SECONDS):
                    self._json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": "busy with another run, try again"})
                    return
                try:
                    data = work()
                finally:
                    _RUN_LOCK.release()
            except (ValueError, KeyError) as exc:
                self._json(HTTPStatus.BAD_REQUEST, {"error": str(exc).strip("'\"")})
                return
            except Exception:  # noqa: BLE001 - HandshakeError, BackendUnavailable or a native failure
                log.exception("live session failed")
                self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "session failed; see the terminal for details"})
                return
            self._json(HTTPStatus.OK, data)

    return Handler


def serve(root: Path, backend: str, host: str, port: int) -> ThreadingHTTPServer:
    """Create (but do not start) the server; raises ResultsMissing if the study has not been run."""
    results = load_results(root)
    if not is_loopback(host):
        log.warning("listening on %s: anyone on that network can use this server (it has no login)", host)
    server = ThreadingHTTPServer((host, port), make_handler(results, backend, None))
    server.daemon_threads = True
    real_port = server.server_address[1]
    names = {host, "127.0.0.1", "localhost"} if is_loopback(host) else {host}
    server.RequestHandlerClass = make_handler(results, backend, frozenset(f"{n}:{real_port}" for n in names))
    return server


def export_site(root: Path, out: Path, backend: str) -> Path:
    """Write a self-contained static copy (no server needed): page, results and pre-run sessions."""
    results = load_results(root)
    out.mkdir(parents=True, exist_ok=True)
    for name in sorted(set(STATIC_FILES.values())):
        shutil.copyfile(STATIC_DIR / name, out / name)
    (out / "results.json").write_text(json.dumps({**results, "live": False}), encoding="utf-8")
    (out / "presets.json").write_text(json.dumps(build_presets(backend), separators=(",", ":")), encoding="utf-8")
    (out / "keys.json").write_text(json.dumps(build_keys(backend)), encoding="utf-8")
    return out / "index.html"
