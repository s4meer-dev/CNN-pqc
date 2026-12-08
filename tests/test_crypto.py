"""Every algorithm: correct results, exact standard sizes, tamper rejection, cross-library interop."""

import pytest

from pqc_iot.pqc import liboqs_available, resolve_backend
from pqc_iot.pqc.backends import BackendUnavailable
from pqc_iot.registry import KEM_NAMES, SIG_NAMES, get_kem, get_sig, get_suite

# (public key, ciphertext) bytes - FIPS 203 Table 3, SEC1 uncompressed points, RFC 7748, raw RSA modulus
KEM_SIZES = {
    "RSA-2048": (256, 256), "RSA-3072": (384, 384), "ECDH-P256": (65, 65), "ECDH-P384": (97, 97),
    "ECDH-P521": (133, 133), "X25519": (32, 32), "ML-KEM-512": (800, 768), "ML-KEM-768": (1184, 1088),
    "ML-KEM-1024": (1568, 1568), "X25519+ML-KEM-768": (1216, 1120),
}
# (public key, signature) bytes - FIPS 204 Table 2, raw r||s ECDSA, RFC 8032
SIG_SIZES = {
    "RSA-2048": (256, 256), "RSA-3072": (384, 384), "ECDSA-P256": (65, 64), "ECDSA-P384": (97, 96),
    "ECDSA-P521": (133, 132), "Ed25519": (32, 64), "ML-DSA-44": (1312, 2420), "ML-DSA-65": (1952, 3309),
    "ML-DSA-87": (2592, 4627),
}
ML_DSA_SECRET = {"ML-DSA-44": 2560, "ML-DSA-65": 4032, "ML-DSA-87": 4896}

needs_liboqs = pytest.mark.skipif(not liboqs_available(), reason="liboqs not installed")


def test_size_tables_cover_every_registered_algorithm():
    assert set(KEM_SIZES) == set(KEM_NAMES)
    assert set(SIG_SIZES) == set(SIG_NAMES)


@pytest.mark.parametrize("name", KEM_NAMES)
def test_kem_round_trip_and_wire_sizes(name):
    kem = get_kem(name)
    pk, sk = kem.keygen()
    ct, ss = kem.encaps(pk)
    assert kem.decaps(sk, ct) == ss
    assert len(ss) == 32
    assert (len(pk), len(ct)) == KEM_SIZES[name]
    assert kem.secret_key_size(sk) > 0


@pytest.mark.parametrize("name", KEM_NAMES)
def test_kem_fresh_secret_every_encapsulation(name):
    kem = get_kem(name)
    pk, _ = kem.keygen()
    assert kem.encaps(pk)[1] != kem.encaps(pk)[1]


@pytest.mark.parametrize("name", ["ML-KEM-512", "ECDH-P256", "X25519+ML-KEM-768"])
def test_kem_wrong_key_gives_different_secret(name):
    kem = get_kem(name)
    pk, _ = kem.keygen()
    _, other_sk = kem.keygen()
    ct, ss = kem.encaps(pk)
    assert kem.decaps(other_sk, ct) != ss  # ML-KEM: implicit rejection; ECDH: different DH result


def test_rsa_decaps_with_wrong_key_fails():
    kem = get_kem("RSA-2048")
    pk, _ = kem.keygen()
    _, other_sk = kem.keygen()
    ct, _ = kem.encaps(pk)
    with pytest.raises(ValueError):
        kem.decaps(other_sk, ct)


@pytest.mark.parametrize("name", SIG_NAMES)
def test_signature_verifies_and_sizes_match(name):
    sig = get_sig(name)
    pk, sk = sig.keygen()
    s = sig.sign(sk, b"temperature=21.5C")
    assert sig.verify(pk, b"temperature=21.5C", s)
    assert (len(pk), len(s)) == SIG_SIZES[name]
    if name in ML_DSA_SECRET:
        assert sig.secret_key_size(sk) == ML_DSA_SECRET[name]


@pytest.mark.parametrize("name", SIG_NAMES)
def test_signature_rejects_tampering(name):
    sig = get_sig(name)
    pk, sk = sig.keygen()
    other_pk, _ = sig.keygen()
    s = sig.sign(sk, b"door=LOCKED")
    flipped = bytes([s[0] ^ 1]) + s[1:]
    assert not sig.verify(pk, b"door=UNLOCKED", s)
    assert not sig.verify(pk, b"door=LOCKED", flipped)
    assert not sig.verify(other_pk, b"door=LOCKED", s)
    assert not sig.verify(pk, b"door=LOCKED", s[:-1])


def test_suite_properties():
    pq = get_suite("ML-KEM-512 / ML-DSA-44")
    assert pq.quantum_safe and pq.family == "pqc" and pq.security_tier == "L1-128"
    assert get_suite("X25519+ML-KEM-768 / ML-DSA-65").family == "hybrid"
    classical = get_suite("ECDH-P384 / ECDSA-P384")
    assert not classical.quantum_safe and classical.security_tier == "L3-192"
    assert get_suite("ML-KEM-1024 / ECDSA-P256").security_tier == "L1-128"  # weakest link wins


@pytest.mark.parametrize("spec", ["ML-KEM-512", "ML-KEM-512 / NOPE", "A / B / C"])
def test_bad_suite_specs_are_rejected(spec):
    with pytest.raises((KeyError, ValueError)):
        get_suite(spec)


def test_backend_resolution():
    assert resolve_backend("pqcrypto") == "pqcrypto"
    assert resolve_backend("auto") in ("pqcrypto", "liboqs")
    with pytest.raises(ValueError):
        resolve_backend("openssl")
    if not liboqs_available():
        with pytest.raises(BackendUnavailable):
            resolve_backend("liboqs")


@needs_liboqs
@pytest.mark.parametrize("name", ["ML-KEM-512", "ML-KEM-768", "ML-KEM-1024"])
def test_ml_kem_interop_between_pqclean_and_liboqs(name):
    a, b = get_kem(name, "pqcrypto"), get_kem(name, "liboqs")
    pk, sk = a.keygen()
    ct, ss = b.encaps(pk)
    assert a.decaps(sk, ct) == ss
    pk2, sk2 = b.keygen()
    ct2, ss2 = a.encaps(pk2)
    assert b.decaps(sk2, ct2) == ss2


@needs_liboqs
@pytest.mark.parametrize("name", ["ML-DSA-44", "ML-DSA-65", "ML-DSA-87"])
def test_ml_dsa_interop_between_pqclean_and_liboqs(name):
    a, b = get_sig(name, "pqcrypto"), get_sig(name, "liboqs")
    pk, sk = a.keygen()
    assert b.verify(pk, b"m", a.sign(sk, b"m"))
    pk2, sk2 = b.keygen()
    assert a.verify(pk2, b"m", b.sign(sk2, b"m"))
