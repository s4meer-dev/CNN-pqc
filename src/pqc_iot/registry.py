"""Single catalog of every algorithm and handshake suite in the study, keyed by display name.

Security levels follow NIST SP 800-57 (classical) and FIPS 203/204 (PQC):
~112-bit legacy: RSA-2048 | ~128-bit: RSA-3072, P-256, X25519/Ed25519, ML-KEM-512, ML-DSA-44
~192-bit: P-384, ML-KEM-768, ML-DSA-65 | ~256-bit: P-521, ML-KEM-1024, ML-DSA-87
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

from pqc_iot.classical import EcdhKem, EcdsaSig, Ed25519Sig, RsaKem, RsaPssSig, X25519Kem
from pqc_iot.pqc import HybridKem, MlDsa, MlKem
from pqc_iot.types import KEM, Signature

_KEMS: dict[str, Callable[[str], KEM]] = {
    "RSA-2048": lambda b: RsaKem(2048, 0),
    "RSA-3072": lambda b: RsaKem(3072, 1),
    "ECDH-P256": lambda b: EcdhKem(ec.SECP256R1(), "P256", 1),
    "ECDH-P384": lambda b: EcdhKem(ec.SECP384R1(), "P384", 3),
    "ECDH-P521": lambda b: EcdhKem(ec.SECP521R1(), "P521", 5),
    "X25519": lambda b: X25519Kem(),
    "ML-KEM-512": lambda b: MlKem("ML-KEM-512", b),
    "ML-KEM-768": lambda b: MlKem("ML-KEM-768", b),
    "ML-KEM-1024": lambda b: MlKem("ML-KEM-1024", b),
    "X25519+ML-KEM-768": lambda b: HybridKem("ML-KEM-768", b),
}

_SIGS: dict[str, Callable[[str], Signature]] = {
    "RSA-2048": lambda b: RsaPssSig(2048, 0),
    "RSA-3072": lambda b: RsaPssSig(3072, 1),
    "ECDSA-P256": lambda b: EcdsaSig(ec.SECP256R1(), "P256", hashes.SHA256(), 1),
    "ECDSA-P384": lambda b: EcdsaSig(ec.SECP384R1(), "P384", hashes.SHA384(), 3),
    "ECDSA-P521": lambda b: EcdsaSig(ec.SECP521R1(), "P521", hashes.SHA512(), 5),
    "Ed25519": lambda b: Ed25519Sig(),
    "ML-DSA-44": lambda b: MlDsa("ML-DSA-44", b),
    "ML-DSA-65": lambda b: MlDsa("ML-DSA-65", b),
    "ML-DSA-87": lambda b: MlDsa("ML-DSA-87", b),
}

KEM_NAMES = tuple(_KEMS)
SIG_NAMES = tuple(_SIGS)


def get_kem(name: str, backend: str = "auto") -> KEM:
    if name not in _KEMS:
        raise KeyError(f"unknown KEM {name!r}; choose from {', '.join(KEM_NAMES)}")
    return _KEMS[name](backend)


def get_sig(name: str, backend: str = "auto") -> Signature:
    if name not in _SIGS:
        raise KeyError(f"unknown signature {name!r}; choose from {', '.join(SIG_NAMES)}")
    return _SIGS[name](backend)


@dataclass(frozen=True)
class Suite:
    """A complete handshake recipe: one key-sharing algorithm + one signature algorithm."""

    name: str
    kem: KEM
    sig: Signature

    @property
    def quantum_safe(self) -> bool:
        return self.kem.info.quantum_safe and self.sig.info.quantum_safe

    @property
    def family(self) -> str:
        families = {self.kem.info.family.value, self.sig.info.family.value}
        return families.pop() if len(families) == 1 else "hybrid"

    @property
    def security_tier(self) -> str:
        return min(self.kem.info.security_tier, self.sig.info.security_tier,
                   key=lambda t: ["legacy-112", "L1-128", "L3-192", "L5-256"].index(t))


def get_suite(spec: str, backend: str = "auto") -> Suite:
    """Build a suite from ``"<KEM> / <SIG>"``, e.g. ``"ML-KEM-512 / ML-DSA-44"``."""
    try:
        kem_name, sig_name = (part.strip() for part in spec.split("/"))
    except ValueError:
        raise ValueError(f"suite must look like 'KEM / SIG', got {spec!r}") from None
    return Suite(spec, get_kem(kem_name, backend), get_sig(sig_name, backend))
