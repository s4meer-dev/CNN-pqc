"""Shared vocabulary: every algorithm in the study implements one of two small interfaces.

Job 1 (key sharing)  -> ``KEM``        keygen / encaps / decaps
Job 2 (signatures)   -> ``Signature``  keygen / sign / verify

Public keys, ciphertexts and signatures always cross the interface as raw ``bytes``
(exactly what would travel over the radio), so sizes are measured on the wire format.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Protocol, runtime_checkable


class Job(str, Enum):
    KEM = "kem"
    SIG = "sig"


class Family(str, Enum):
    CLASSICAL = "classical"
    PQC = "pqc"
    HYBRID = "hybrid"


@dataclass(frozen=True)
class AlgInfo:
    """Static facts about an algorithm, used for fair matching and labelling."""

    name: str
    job: Job
    family: Family
    nist_level: int  # 0 = legacy (~112-bit), 1/2 = ~128-bit, 3 = ~192-bit, 5 = ~256-bit
    quantum_safe: bool
    standard: str

    @property
    def security_tier(self) -> str:
        if self.nist_level == 0:
            return "legacy-112"
        if self.nist_level <= 2:
            return "L1-128"
        if self.nist_level == 3:
            return "L3-192"
        return "L5-256"


@runtime_checkable
class KEM(Protocol):
    info: AlgInfo

    def keygen(self) -> tuple[bytes, Any]:
        """Return (public key wire bytes, opaque secret key handle)."""

    def encaps(self, public_key: bytes) -> tuple[bytes, bytes]:
        """Return (ciphertext wire bytes, 32-byte shared secret)."""

    def decaps(self, secret_key: Any, ciphertext: bytes) -> bytes:
        """Return the 32-byte shared secret."""

    def secret_key_size(self, secret_key: Any) -> int:
        """Bytes needed to store the secret key."""


@runtime_checkable
class Signature(Protocol):
    info: AlgInfo

    def keygen(self) -> tuple[bytes, Any]:
        """Return (public key wire bytes, opaque secret key handle)."""

    def sign(self, secret_key: Any, message: bytes) -> bytes:
        """Return the signature wire bytes."""

    def verify(self, public_key: bytes, message: bytes, signature: bytes) -> bool:
        """Return True only for a valid signature (never raises on a bad one)."""

    def secret_key_size(self, secret_key: Any) -> int:
        """Bytes needed to store the secret key."""


SHARED_SECRET_BYTES = 32
