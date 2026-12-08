"""Hybrid key sharing: X25519 + ML-KEM, the construction deployed in TLS 1.3 (X25519MLKEM768).

The session stays secure as long as EITHER component is unbroken. Wire format is a plain
concatenation (classical part first), and the two shared secrets are combined with HKDF.
"""

from __future__ import annotations

from typing import Any

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from pqc_iot.classical.kem import X25519Kem
from pqc_iot.pqc.backends import MlKem
from pqc_iot.types import SHARED_SECRET_BYTES, AlgInfo, Family, Job

_X25519_BYTES = 32


def _combine(classical_ss: bytes, pq_ss: bytes, ciphertext: bytes) -> bytes:
    return HKDF(hashes.SHA256(), SHARED_SECRET_BYTES, salt=None,
                info=b"pqc-iot hybrid" + ciphertext).derive(classical_ss + pq_ss)


class HybridKem:
    def __init__(self, ml_kem_name: str = "ML-KEM-768", backend: str = "auto") -> None:
        self._classical = X25519Kem()
        self._pq = MlKem(ml_kem_name, backend)
        self.backend = self._pq.backend
        level = self._pq.info.nist_level
        self.info = AlgInfo(f"X25519+{ml_kem_name}", Job.KEM, Family.HYBRID, level, True,
                            "X25519 + FIPS 203 (hybrid)")

    def keygen(self) -> tuple[bytes, Any]:
        c_pk, c_sk = self._classical.keygen()
        q_pk, q_sk = self._pq.keygen()
        return c_pk + q_pk, (c_sk, q_sk)

    def encaps(self, public_key: bytes) -> tuple[bytes, bytes]:
        c_ct, c_ss = self._classical.encaps(public_key[:_X25519_BYTES])
        q_ct, q_ss = self._pq.encaps(public_key[_X25519_BYTES:])
        ct = c_ct + q_ct
        return ct, _combine(c_ss, q_ss, ct)

    def decaps(self, secret_key: Any, ciphertext: bytes) -> bytes:
        c_sk, q_sk = secret_key
        c_ss = self._classical.decaps(c_sk, ciphertext[:_X25519_BYTES])
        q_ss = self._pq.decaps(q_sk, ciphertext[_X25519_BYTES:])
        return _combine(c_ss, q_ss, ciphertext)

    def secret_key_size(self, secret_key: Any) -> int:
        c_sk, q_sk = secret_key
        return self._classical.secret_key_size(c_sk) + self._pq.secret_key_size(q_sk)
