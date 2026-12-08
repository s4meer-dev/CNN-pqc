"""The real end-to-end handshake: success, exact byte accounting, and refusal of forged identities."""

import dataclasses

import pytest

from pqc_iot.handshake import (CERT_ID_BYTES, GCM_NONCE_BYTES, GCM_TAG_BYTES, NONCE_BYTES, HandshakeError,
                               provision, run_handshake)
from pqc_iot.registry import get_suite

SUITES = ["RSA-2048 / RSA-2048", "ECDH-P256 / ECDSA-P256", "X25519 / Ed25519", "ML-KEM-512 / ML-DSA-44",
          "X25519+ML-KEM-768 / ML-DSA-65"]


@pytest.mark.parametrize("spec", SUITES)
def test_handshake_establishes_session_and_delivers_payload(spec):
    suite = get_suite(spec)
    res = run_handshake(suite, provision(suite), b"\x01" * 256)
    assert res.payload_ok
    assert res.device_compute_ns > 0 and res.gateway_compute_ns > 0
    assert {"verify_cert", "verify", "kem_encaps", "sign"} <= set(res.device_ns)
    assert {"sign", "verify_cert", "verify", "kem_decaps"} <= set(res.gateway_ns)


def test_flight_sizes_follow_the_protocol_formula():
    suite = get_suite("ML-KEM-512 / ML-DSA-44")
    payload = 64
    res = run_handshake(suite, provision(suite), b"x" * payload)
    pk, ct, spk, sig = 800, 768, 1312, 2420
    cert = CERT_ID_BYTES + spk + sig
    assert res.flights["F1 hello"] == NONCE_BYTES + 2
    assert res.flights["F2 gateway auth"] == NONCE_BYTES + pk + cert + sig
    assert res.flights["F3 device auth + data"] == ct + cert + sig + GCM_NONCE_BYTES + payload + GCM_TAG_BYTES
    assert res.total_bytes == 14062


def test_rsa_key_transport_uses_static_gateway_key():
    suite = get_suite("RSA-2048 / RSA-2048")
    creds = provision(suite)
    assert creds.static_kem is not None
    assert "kem_keygen" not in run_handshake(suite, creds, b"x").gateway_ns


def _forge(creds, party, field, value_fn):
    p = getattr(creds, party)
    cert = dataclasses.replace(p.cert, **{field: value_fn(getattr(p.cert, field))})
    return dataclasses.replace(creds, **{party: dataclasses.replace(p, cert=cert)})


def _flip(b: bytes) -> bytes:
    return bytes([b[0] ^ 0xFF]) + b[1:]


@pytest.mark.parametrize("spec", ["ECDH-P256 / ECDSA-P256", "ML-KEM-512 / ML-DSA-44"])
@pytest.mark.parametrize("party,message", [("gateway", "gateway certificate"), ("device", "device certificate")])
def test_forged_certificate_is_rejected(spec, party, message):
    suite = get_suite(spec)
    creds = _forge(provision(suite), party, "ca_signature", _flip)
    with pytest.raises(HandshakeError, match=message):
        run_handshake(suite, creds, b"x")


def test_impostor_with_valid_looking_cert_but_wrong_key_is_rejected():
    suite = get_suite("ML-KEM-512 / ML-DSA-44")
    creds = provision(suite)
    _, impostor_sk = suite.sig.keygen()
    bad_gateway = dataclasses.replace(creds.gateway, secret_key=impostor_sk)
    with pytest.raises(HandshakeError, match="gateway signature"):
        run_handshake(suite, dataclasses.replace(creds, gateway=bad_gateway), b"x")


def test_certificates_from_another_ca_are_rejected():
    suite = get_suite("ECDH-P256 / ECDSA-P256")
    creds = provision(suite)
    other_ca = provision(suite).ca_public_key
    with pytest.raises(HandshakeError):
        run_handshake(suite, dataclasses.replace(creds, ca_public_key=other_ca), b"x")
