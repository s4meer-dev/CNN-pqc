"""A real, minimal, mutually-authenticated IoT handshake (Scenario 2 of the plan).

    Device (sensor)                                   Gateway
    F1  Hello: nonce_d                      ------>
                                                      KEM keygen (ephemeral*), sign transcript
    F2                                      <------   nonce_g | KEM public key | cert_g | sig_g
    verify cert_g + sig_g, KEM encaps,
    sign transcript, AES-GCM(sensor data)
    F3  ciphertext | cert_d | sig_d | enc   ------>
                                                      verify cert_d + sig_d, KEM decaps,
                                                      decrypt -> session established

The device only runs encaps/verify/sign (the cheap side of ML-KEM); the gateway carries keygen.
* RSA key transport uses a static gateway key (generating a fresh RSA key per session is
  unrealistic), so its keygen is provisioning, not handshake time.
Certificates are deliberately compact (id + public key + CA signature, like C509/CWT),
so byte counts reflect the algorithms rather than X.509 ASN.1 overhead.
"""

from __future__ import annotations

import hashlib
import os
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, TypeVar

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from pqc_iot.classical.kem import RsaKem
from pqc_iot.registry import Suite

NONCE_BYTES = 32
SUITE_ID_BYTES = 2
CERT_ID_BYTES = 16
GCM_NONCE_BYTES = 12
GCM_TAG_BYTES = 16

T = TypeVar("T")


class HandshakeError(RuntimeError):
    pass


@dataclass(frozen=True)
class Certificate:
    subject: bytes
    public_key: bytes
    ca_signature: bytes

    def encode(self) -> bytes:
        return self.subject + self.public_key + self.ca_signature

    @property
    def tbs(self) -> bytes:  # "to be signed" part
        return self.subject + self.public_key


@dataclass(frozen=True)
class Party:
    cert: Certificate
    secret_key: Any


@dataclass(frozen=True)
class Credentials:
    """Long-term keys provisioned at manufacture time (not part of handshake timing)."""

    ca_public_key: bytes
    device: Party
    gateway: Party
    static_kem: tuple[bytes, Any] | None  # only for RSA key transport


def provision(suite: Suite) -> Credentials:
    ca_pk, ca_sk = suite.sig.keygen()

    def issue(name: bytes) -> Party:
        pk, sk = suite.sig.keygen()
        subject = hashlib.sha256(name).digest()[:CERT_ID_BYTES]
        return Party(Certificate(subject, pk, suite.sig.sign(ca_sk, subject + pk)), sk)

    static = suite.kem.keygen() if isinstance(suite.kem, RsaKem) else None
    return Credentials(ca_pk, issue(b"device-001"), issue(b"gateway-01"), static)


@dataclass
class HandshakeResult:
    suite: str
    flights: dict[str, int]  # flight label -> bytes on the wire (application layer)
    parts: dict[str, dict[str, int]] = field(default_factory=dict)  # flight label -> named field sizes
    device_ns: dict[str, int] = field(default_factory=dict)
    gateway_ns: dict[str, int] = field(default_factory=dict)
    payload_ok: bool = False

    @property
    def device_compute_ns(self) -> int:
        return sum(self.device_ns.values())

    @property
    def gateway_compute_ns(self) -> int:
        return sum(self.gateway_ns.values())

    @property
    def total_bytes(self) -> int:
        return sum(self.flights.values())


def _timed(bucket: dict[str, int], label: str, fn: Callable[[], T]) -> T:
    start = time.perf_counter_ns()
    out = fn()
    bucket[label] = bucket.get(label, 0) + time.perf_counter_ns() - start
    return out


def _session_key(shared: bytes, transcript: bytes) -> bytes:
    info = b"pqc-iot session" + hashlib.sha256(transcript).digest()
    return HKDF(hashes.SHA256(), 16, salt=None, info=info).derive(shared)


def run_handshake(suite: Suite, creds: Credentials, sensor_payload: bytes) -> HandshakeResult:
    """Execute one full handshake + one encrypted sensor message; raises HandshakeError on any failure."""
    kem, sig = suite.kem, suite.sig
    res = HandshakeResult(suite.name, {})
    dev, gw = res.device_ns, res.gateway_ns

    # F1 device -> gateway
    f1 = os.urandom(NONCE_BYTES) + b"\x00\x01"
    res.flights["F1 hello"] = len(f1)
    res.parts["F1 hello"] = {"nonce": NONCE_BYTES, "suite id": SUITE_ID_BYTES}

    # Gateway: key share + authenticate
    if creds.static_kem is not None:
        kem_pk, kem_sk = creds.static_kem
    else:
        kem_pk, kem_sk = _timed(gw, "kem_keygen", kem.keygen)
    gw_cert = creds.gateway.cert.encode()
    transcript = f1 + os.urandom(NONCE_BYTES) + kem_pk + gw_cert
    sig_g = _timed(gw, "sign", lambda: sig.sign(creds.gateway.secret_key, transcript))
    res.flights["F2 gateway auth"] = len(transcript) - len(f1) + len(sig_g)
    res.parts["F2 gateway auth"] = {"nonce": NONCE_BYTES, "key-share public key": len(kem_pk),
                                    "certificate": len(gw_cert), "signature": len(sig_g)}

    # Device: authenticate gateway, encapsulate, authenticate itself, encrypt data
    gcert = creds.gateway.cert
    if not _timed(dev, "verify_cert", lambda: sig.verify(creds.ca_public_key, gcert.tbs, gcert.ca_signature)):
        raise HandshakeError("gateway certificate rejected")
    if not _timed(dev, "verify", lambda: sig.verify(gcert.public_key, transcript, sig_g)):
        raise HandshakeError("gateway signature rejected")
    ct, ss_device = _timed(dev, "kem_encaps", lambda: kem.encaps(kem_pk))
    dev_cert = creds.device.cert.encode()
    transcript2 = transcript + sig_g + ct + dev_cert
    sig_d = _timed(dev, "sign", lambda: sig.sign(creds.device.secret_key, transcript2))
    key_d = _timed(dev, "kdf_aead", lambda: _session_key(ss_device, transcript2))
    nonce = os.urandom(GCM_NONCE_BYTES)
    enc = _timed(dev, "kdf_aead", lambda: AESGCM(key_d).encrypt(nonce, sensor_payload, transcript2))
    res.flights["F3 device auth + data"] = len(ct) + len(dev_cert) + len(sig_d) + len(nonce) + len(enc)
    res.parts["F3 device auth + data"] = {"key-share ciphertext": len(ct), "certificate": len(dev_cert),
                                          "signature": len(sig_d), "encrypted reading": len(nonce) + len(enc)}

    # Gateway: authenticate device, decapsulate, decrypt
    dcert = creds.device.cert
    if not _timed(gw, "verify_cert", lambda: sig.verify(creds.ca_public_key, dcert.tbs, dcert.ca_signature)):
        raise HandshakeError("device certificate rejected")
    if not _timed(gw, "verify", lambda: sig.verify(dcert.public_key, transcript2, sig_d)):
        raise HandshakeError("device signature rejected")
    ss_gateway = _timed(gw, "kem_decaps", lambda: kem.decaps(kem_sk, ct))
    if ss_gateway != ss_device:
        raise HandshakeError("shared secrets differ")
    key_g = _timed(gw, "kdf_aead", lambda: _session_key(ss_gateway, transcript2))
    plain = _timed(gw, "kdf_aead", lambda: AESGCM(key_g).decrypt(nonce, enc, transcript2))
    res.payload_ok = plain == sensor_payload
    if not res.payload_ok:
        raise HandshakeError("decrypted payload mismatch")
    return res
