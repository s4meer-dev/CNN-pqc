"""Classical digital signatures (Job 2): RSA-PSS, ECDSA and Ed25519.

ECDSA signatures are sent as fixed-width raw ``r || s`` (as COSE/IoT protocols do), not DER.
"""

from __future__ import annotations

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, padding, rsa
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature, encode_dss_signature

from pqc_iot.classical.kem import RSA_E, rsa_modulus_bytes, rsa_public_from_modulus, rsa_secret_key_size
from pqc_iot.types import AlgInfo, Family, Job

_PSS = padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=32)


class RsaPssSig:
    def __init__(self, bits: int, nist_level: int):
        self.bits = bits
        self.info = AlgInfo(f"RSA-{bits}", Job.SIG, Family.CLASSICAL, nist_level, False, "RSA-PSS (PKCS#1 v2.2)")

    def keygen(self):
        key = rsa.generate_private_key(public_exponent=RSA_E, key_size=self.bits)
        return rsa_modulus_bytes(key), key

    def sign(self, secret_key, message: bytes) -> bytes:
        return secret_key.sign(message, _PSS, hashes.SHA256())

    def verify(self, public_key: bytes, message: bytes, signature: bytes) -> bool:
        try:
            rsa_public_from_modulus(public_key).verify(signature, message, _PSS, hashes.SHA256())
            return True
        except (InvalidSignature, ValueError):
            return False

    def secret_key_size(self, secret_key) -> int:
        return rsa_secret_key_size(secret_key)


class EcdsaSig:
    def __init__(self, curve: ec.EllipticCurve, label: str, hash_alg: hashes.HashAlgorithm, nist_level: int):
        self.curve = curve
        self.hash_alg = hash_alg
        self.width = (curve.key_size + 7) // 8
        self.info = AlgInfo(f"ECDSA-{label}", Job.SIG, Family.CLASSICAL, nist_level, False, "ECDSA (FIPS 186-5)")

    def keygen(self):
        key = ec.generate_private_key(self.curve)
        point = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        return point, key

    def sign(self, secret_key, message: bytes) -> bytes:
        r, s = decode_dss_signature(secret_key.sign(message, ec.ECDSA(self.hash_alg)))
        return r.to_bytes(self.width, "big") + s.to_bytes(self.width, "big")

    def verify(self, public_key: bytes, message: bytes, signature: bytes) -> bool:
        if len(signature) != 2 * self.width:
            return False
        r = int.from_bytes(signature[: self.width], "big")
        s = int.from_bytes(signature[self.width:], "big")
        try:
            peer = ec.EllipticCurvePublicKey.from_encoded_point(self.curve, public_key)
            peer.verify(encode_dss_signature(r, s), message, ec.ECDSA(self.hash_alg))
            return True
        except (InvalidSignature, ValueError):
            return False

    def secret_key_size(self, secret_key) -> int:
        return self.width


class Ed25519Sig:
    def __init__(self):
        self.info = AlgInfo("Ed25519", Job.SIG, Family.CLASSICAL, 1, False, "EdDSA (RFC 8032)")

    def keygen(self):
        key = ed25519.Ed25519PrivateKey.generate()
        return key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw), key

    def sign(self, secret_key, message: bytes) -> bytes:
        return secret_key.sign(message)

    def verify(self, public_key: bytes, message: bytes, signature: bytes) -> bool:
        try:
            ed25519.Ed25519PublicKey.from_public_bytes(public_key).verify(signature, message)
            return True
        except (InvalidSignature, ValueError):
            return False

    def secret_key_size(self, secret_key) -> int:
        return 32
