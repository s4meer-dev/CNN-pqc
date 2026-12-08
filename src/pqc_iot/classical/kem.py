"""Classical key sharing (Job 1): RSA-OAEP key transport, ECDH and X25519.

All three are exposed as a KEM so they line up 1:1 with ML-KEM:
* RSA:   encaps = encrypt a fresh random 32-byte secret to the receiver's RSA key (OAEP-SHA256).
* ECDH:  encaps = ephemeral key pair + Diffie-Hellman; ciphertext = ephemeral public point
         (the "DHKEM" construction used by HPKE, RFC 9180).
Wire formats are the compact raw encodings an IoT protocol would send:
RSA public key = modulus n (e fixed to 65537), EC point = uncompressed SEC1, X25519 = 32 bytes.
"""

from __future__ import annotations

import os
from typing import Any

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa, x25519
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from pqc_iot.types import SHARED_SECRET_BYTES, AlgInfo, Family, Job

RSA_E = 65537
_OAEP = padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None)


def _derive(shared: bytes, context: bytes) -> bytes:
    return HKDF(hashes.SHA256(), SHARED_SECRET_BYTES, salt=None, info=b"pqc-iot dhkem" + context).derive(shared)


def rsa_public_from_modulus(modulus: bytes) -> rsa.RSAPublicKey:
    return rsa.RSAPublicNumbers(RSA_E, int.from_bytes(modulus, "big")).public_key()


def rsa_modulus_bytes(key: rsa.RSAPrivateKey) -> bytes:
    n = key.public_key().public_numbers().n
    return n.to_bytes(key.key_size // 8, "big")


def rsa_secret_key_size(key: rsa.RSAPrivateKey) -> int:
    der = key.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.TraditionalOpenSSL,
                            serialization.NoEncryption())
    return len(der)


class RsaKem:
    def __init__(self, bits: int, nist_level: int) -> None:
        self.bits = bits
        self.info = AlgInfo(f"RSA-{bits}", Job.KEM, Family.CLASSICAL, nist_level, False, "RSA-OAEP (PKCS#1 v2.2)")

    def keygen(self) -> tuple[bytes, Any]:
        key = rsa.generate_private_key(public_exponent=RSA_E, key_size=self.bits)
        return rsa_modulus_bytes(key), key

    def encaps(self, public_key: bytes) -> tuple[bytes, bytes]:
        secret = os.urandom(SHARED_SECRET_BYTES)
        return rsa_public_from_modulus(public_key).encrypt(secret, _OAEP), secret

    def decaps(self, secret_key: Any, ciphertext: bytes) -> bytes:
        return secret_key.decrypt(ciphertext, _OAEP)

    def secret_key_size(self, secret_key: Any) -> int:
        return rsa_secret_key_size(secret_key)


class EcdhKem:
    def __init__(self, curve: ec.EllipticCurve, label: str, nist_level: int) -> None:
        self.curve = curve
        self.info = AlgInfo(f"ECDH-{label}", Job.KEM, Family.CLASSICAL, nist_level, False, "ECDH (SP 800-56A)")

    @staticmethod
    def _point(key: Any) -> bytes:
        return key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)

    def keygen(self) -> tuple[bytes, Any]:
        key = ec.generate_private_key(self.curve)
        return self._point(key), key

    def encaps(self, public_key: bytes) -> tuple[bytes, bytes]:
        peer = ec.EllipticCurvePublicKey.from_encoded_point(self.curve, public_key)
        eph = ec.generate_private_key(self.curve)
        ct = self._point(eph)
        return ct, _derive(eph.exchange(ec.ECDH(), peer), ct + public_key)

    def decaps(self, secret_key: Any, ciphertext: bytes) -> bytes:
        peer = ec.EllipticCurvePublicKey.from_encoded_point(self.curve, ciphertext)
        return _derive(secret_key.exchange(ec.ECDH(), peer), ciphertext + self._point(secret_key))

    def secret_key_size(self, secret_key: Any) -> int:
        return (secret_key.curve.key_size + 7) // 8


class X25519Kem:
    def __init__(self) -> None:
        self.info = AlgInfo("X25519", Job.KEM, Family.CLASSICAL, 1, False, "X25519 (RFC 7748)")

    @staticmethod
    def _raw(key: Any) -> bytes:
        return key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)

    def keygen(self) -> tuple[bytes, Any]:
        key = x25519.X25519PrivateKey.generate()
        return self._raw(key), key

    def encaps(self, public_key: bytes) -> tuple[bytes, bytes]:
        eph = x25519.X25519PrivateKey.generate()
        ct = self._raw(eph)
        return ct, _derive(eph.exchange(x25519.X25519PublicKey.from_public_bytes(public_key)), ct + public_key)

    def decaps(self, secret_key: Any, ciphertext: bytes) -> bytes:
        shared = secret_key.exchange(x25519.X25519PublicKey.from_public_bytes(ciphertext))
        return _derive(shared, ciphertext + self._raw(secret_key))

    def secret_key_size(self, secret_key: Any) -> int:
        return 32
