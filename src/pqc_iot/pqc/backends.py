"""Post-quantum algorithms (ML-KEM = FIPS 203, ML-DSA = FIPS 204) behind one interface.

Two interchangeable native backends, both wrapping audited C code:
* ``pqcrypto`` - PyPI wheels of the Rust ``pqcrypto`` crate, compiled from PQClean
                 (github.com/PQClean/PQClean). Ships prebuilt for Windows/macOS/Linux.
* ``liboqs``   - Open Quantum Safe (github.com/open-quantum-safe/liboqs) via liboqs-python.
                 Needs liboqs built locally; easiest on Linux/WSL.
``auto`` picks liboqs when it is importable, otherwise pqcrypto.
"""

from __future__ import annotations

import importlib
from typing import Any

from pqc_iot.types import AlgInfo, Family, Job

# name -> (nist_level, pqcrypto module name); the liboqs mechanism name equals the key.
KEM_PARAMS = {
    "ML-KEM-512": (1, "ml_kem_512"),
    "ML-KEM-768": (3, "ml_kem_768"),
    "ML-KEM-1024": (5, "ml_kem_1024"),
}
SIG_PARAMS = {
    "ML-DSA-44": (2, "ml_dsa_44"),
    "ML-DSA-65": (3, "ml_dsa_65"),
    "ML-DSA-87": (5, "ml_dsa_87"),
}


class BackendUnavailable(RuntimeError):
    pass


def liboqs_available() -> bool:
    try:
        oqs = importlib.import_module("oqs")
        return "ML-KEM-512" in oqs.get_enabled_kem_mechanisms()
    except (Exception, SystemExit):  # liboqs-python may raise SystemExit/RuntimeError when the C library is missing
        return False


def resolve_backend(name: str = "auto") -> str:
    if name == "auto":
        return "liboqs" if liboqs_available() else "pqcrypto"
    if name not in ("pqcrypto", "liboqs"):
        raise ValueError(f"unknown PQC backend {name!r} (use auto, pqcrypto or liboqs)")
    if name == "liboqs" and not liboqs_available():
        raise BackendUnavailable("liboqs backend requested but liboqs-python / liboqs is not installed")
    return name


class _PqcryptoKem:
    def __init__(self, module: str) -> None:
        self._m = importlib.import_module(f"pqcrypto.kem.{module}")

    def keygen(self) -> tuple[bytes, Any]:
        return self._m.keygen()

    def encaps(self, pk: bytes) -> tuple[bytes, bytes]:
        return self._m.encaps(pk)

    def decaps(self, sk: Any, ct: bytes) -> bytes:
        return self._m.decaps(sk, ct)


class _PqcryptoSig:
    def __init__(self, module: str) -> None:
        self._m = importlib.import_module(f"pqcrypto.sign.{module}")

    def keygen(self) -> tuple[bytes, Any]:
        return self._m.keygen()

    def sign(self, sk: Any, msg: bytes) -> bytes:
        return self._m.sign(sk, msg)

    def verify(self, pk: bytes, msg: bytes, sig: bytes) -> bool:
        try:
            self._m.verify(pk, msg, sig)
            return True
        except Exception:  # pqcrypto raises InvalidSignatureError or ValueError on any bad input
            return False


class _OqsKem:
    def __init__(self, mechanism: str) -> None:
        self._oqs = importlib.import_module("oqs")
        self._mech = mechanism

    def keygen(self) -> tuple[bytes, Any]:
        with self._oqs.KeyEncapsulation(self._mech) as kem:
            pk = kem.generate_keypair()
            return bytes(pk), bytes(kem.export_secret_key())

    def encaps(self, pk: bytes) -> tuple[bytes, bytes]:
        with self._oqs.KeyEncapsulation(self._mech) as kem:
            ct, ss = kem.encap_secret(pk)
            return bytes(ct), bytes(ss)

    def decaps(self, sk: Any, ct: bytes) -> bytes:
        with self._oqs.KeyEncapsulation(self._mech, secret_key=sk) as kem:
            return bytes(kem.decap_secret(ct))


class _OqsSig:
    def __init__(self, mechanism: str) -> None:
        self._oqs = importlib.import_module("oqs")
        self._mech = mechanism

    def keygen(self) -> tuple[bytes, Any]:
        with self._oqs.Signature(self._mech) as sig:
            pk = sig.generate_keypair()
            return bytes(pk), bytes(sig.export_secret_key())

    def sign(self, sk: Any, msg: bytes) -> bytes:
        with self._oqs.Signature(self._mech, secret_key=sk) as sig:
            return bytes(sig.sign(msg))

    def verify(self, pk: bytes, msg: bytes, sig: bytes) -> bool:
        try:
            with self._oqs.Signature(self._mech) as verifier:
                return bool(verifier.verify(msg, sig, pk))
        except Exception:
            return False


class MlKem:
    """ML-KEM (FIPS 203). Secret keys are raw bytes, so their storage size is exact."""

    def __init__(self, name: str, backend: str = "auto") -> None:
        level, module = KEM_PARAMS[name]
        self.backend = resolve_backend(backend)
        self._impl = _OqsKem(name) if self.backend == "liboqs" else _PqcryptoKem(module)
        self.info = AlgInfo(name, Job.KEM, Family.PQC, level, True, "FIPS 203")

    def keygen(self) -> tuple[bytes, Any]:
        return self._impl.keygen()

    def encaps(self, public_key: bytes) -> tuple[bytes, bytes]:
        return self._impl.encaps(public_key)

    def decaps(self, secret_key: Any, ciphertext: bytes) -> bytes:
        return self._impl.decaps(secret_key, ciphertext)

    def secret_key_size(self, secret_key: Any) -> int:
        return len(secret_key)


class MlDsa:
    """ML-DSA (FIPS 204), pure (non-prehash) mode with an empty context string."""

    def __init__(self, name: str, backend: str = "auto") -> None:
        level, module = SIG_PARAMS[name]
        self.backend = resolve_backend(backend)
        self._impl = _OqsSig(name) if self.backend == "liboqs" else _PqcryptoSig(module)
        self.info = AlgInfo(name, Job.SIG, Family.PQC, level, True, "FIPS 204")

    def keygen(self) -> tuple[bytes, Any]:
        return self._impl.keygen()

    def sign(self, secret_key: Any, message: bytes) -> bytes:
        return self._impl.sign(secret_key, message)

    def verify(self, public_key: bytes, message: bytes, signature: bytes) -> bool:
        return self._impl.verify(public_key, message, signature)

    def secret_key_size(self, secret_key: Any) -> int:
        return len(secret_key)
