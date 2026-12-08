"""Command line:  python -m pqc_iot {run, demo, live, list}"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import webbrowser
from pathlib import Path

import numpy as np

from pqc_iot.benchmark.config import ConfigError
from pqc_iot.handshake import HandshakeError, provision, run_handshake
from pqc_iot.network_sim import LinkProfile, simulate_handshake
from pqc_iot.pqc import liboqs_available, resolve_backend
from pqc_iot.pqc.backends import BackendUnavailable
from pqc_iot.registry import KEM_NAMES, SIG_NAMES, get_suite


def _cmd_run(args: argparse.Namespace) -> int:
    from pqc_iot.benchmark.runner import run_experiment  # noqa: PLC0415 - keeps `demo` startup fast

    out = run_experiment(args.config, args.root, args.backend, figures=not args.no_figures)
    print(f"\nReport: {out.report}")
    for rec in out.recommendations:
        print(f"  {rec['tier']:<30} -> {rec['recommendation']}")
    return 0


def _cmd_demo(args: argparse.Namespace) -> int:
    suite = get_suite(args.suite, args.backend)
    creds = provision(suite)
    res = run_handshake(suite, creds, os.urandom(args.payload))
    flights = [(size, label.startswith(("F1", "F3"))) for label, size in res.flights.items()]
    link = LinkProfile("mesh", hops=args.hops, frame_loss=args.loss)
    net = simulate_handshake(flights, link, np.random.default_rng(args.seed))
    print(f"Suite      {suite.name}   ({suite.security_tier}, quantum-safe: {suite.quantum_safe})")
    for label, size in res.flights.items():
        arrow = "device  -> gateway" if label.startswith(("F1", "F3")) else "gateway -> device "
        print(f"  {label:<24} {arrow}  {size:>7,} B")
    print(f"Crypto     device {res.device_compute_ns / 1e6:.2f} ms + gateway {res.gateway_compute_ns / 1e6:.2f} ms"
          f"  (session key agreed, {args.payload}-byte reading decrypted: {res.payload_ok})")
    status = "delivered" if net.success else "FAILED after CoAP retries"
    print(f"Network    802.15.4, {args.hops} hop(s), {args.loss:.0%} frame loss: {net.time_s:.2f} s, "
          f"{net.frames_on_air} radio frames, {net.device_energy_mj:.1f} mJ device radio energy - {status}")
    return 0 if net.success else 1


def _cmd_live(args: argparse.Namespace) -> int:
    from pqc_iot.live.server import export_site, serve  # noqa: PLC0415 - only this command needs it

    backend = resolve_backend(args.backend)
    if args.export:
        page = export_site(Path(args.root), Path(args.export), backend)
        print(f"Static live view written to {page.parent} (open {page.name} through any web server)")
        return 0
    server = serve(Path(args.root), backend, args.host, args.port)
    url = f"http://{args.host}:{server.server_address[1]}/"
    print(f"Live view at {url}  (PQC backend: {backend}; press Ctrl+C to stop)")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")
    finally:
        server.server_close()
    return 0


def _cmd_list(args: argparse.Namespace) -> int:
    print(f"PQC backends: pqcrypto (PQClean) yes | liboqs {'yes' if liboqs_available() else 'no'}"
          f" | auto -> {resolve_backend('auto')}")
    print("Key sharing :", ", ".join(KEM_NAMES))
    print("Signatures  :", ", ".join(SIG_NAMES))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="pqc_iot", description="Classical vs post-quantum crypto for IoT")
    sub = p.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="run the full study and write data/ and results/")
    run.add_argument("--config", default="configs/default.yaml")
    run.add_argument("--backend", choices=["auto", "pqcrypto", "liboqs"], default=None,
                     help="override the PQC backend from the config")
    run.add_argument("--root", default=".", help="folder that receives data/ and results/")
    run.add_argument("--no-figures", action="store_true")
    run.set_defaults(func=_cmd_run)

    demo = sub.add_parser("demo", help="one real handshake over a simulated IoT mesh")
    demo.add_argument("--suite", default="ML-KEM-512 / ML-DSA-44", help='"KEM / SIG"')
    demo.add_argument("--payload", type=int, default=64)
    demo.add_argument("--hops", type=int, default=3)
    demo.add_argument("--loss", type=float, default=0.02)
    demo.add_argument("--seed", type=int, default=1)
    demo.add_argument("--backend", choices=["auto", "pqcrypto", "liboqs"], default="auto")
    demo.set_defaults(func=_cmd_demo)

    live = sub.add_parser("live", help="open the live simulation view in your browser")
    live.add_argument("--port", type=int, default=8765)
    live.add_argument("--host", default="127.0.0.1", help="interface to listen on (default: this computer only)")
    live.add_argument("--backend", choices=["auto", "pqcrypto", "liboqs"], default="auto")
    live.add_argument("--root", default=".", help="folder holding data/processed from `run`")
    live.add_argument("--no-browser", action="store_true", help="do not open a browser tab")
    live.add_argument("--export", metavar="DIR", help="write a static copy of the page to DIR instead of serving")
    live.set_defaults(func=_cmd_live)

    sub.add_parser("list", help="show algorithms and available backends").set_defaults(func=_cmd_list)
    return p


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (ConfigError, KeyError, ValueError, BackendUnavailable, HandshakeError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
