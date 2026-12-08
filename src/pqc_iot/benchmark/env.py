"""Record the software/hardware environment next to the results, so every number is traceable."""

from __future__ import annotations

import importlib.metadata as md
import os
import platform
from datetime import datetime, timezone
from pathlib import Path


def _version(pkg: str) -> str | None:
    try:
        return md.version(pkg)
    except md.PackageNotFoundError:
        return None


def _liboqs_version() -> str | None:
    try:
        import oqs  # noqa: PLC0415 - optional dependency

        return oqs.oqs_version()
    except (Exception, SystemExit):  # missing native library raises SystemExit/RuntimeError
        return None


def _cpu_name() -> str:
    """CPU model name; on Linux platform.processor() only says 'x86_64', so read /proc/cpuinfo."""
    try:
        for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or platform.machine()


def collect(backend: str, config_path: str) -> dict:
    from cryptography.hazmat.backends.openssl.backend import backend as ossl  # noqa: PLC0415

    return {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "config": config_path.replace("\\", "/"),
        "pqc_backend": backend,
        "os": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "cpu": _cpu_name(),
        "logical_cpus": os.cpu_count(),
        "python": platform.python_version(),
        "openssl": ossl.openssl_version_text(),
        "packages": {p: _version(p) for p in ("cryptography", "pqcrypto", "liboqs-python", "numpy", "pandas",
                                               "matplotlib")},
        "liboqs": _liboqs_version() if backend == "liboqs" else None,
    }
