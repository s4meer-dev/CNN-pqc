# `classical/` — Classical Baseline (RSA, ECC)

Uniform wrappers around OpenSSL (via `pyca/cryptography`) so classical algorithms are an honest, fast baseline.

| Job | Algorithms | File |
| :--- | :--- | :--- |
| Key sharing (KEM interface) | RSA-2048 / RSA-3072 (OAEP key transport), ECDH P-256 / P-384 / P-521, X25519 | `kem.py` |
| Signatures | RSA-2048 / RSA-3072 (PSS), ECDSA P-256 / P-384 / P-521, Ed25519 | `sig.py` |

- ECDH is exposed as a KEM using the HPKE "DHKEM" construction (ephemeral key, ciphertext = ephemeral public point), so it lines up 1:1 with ML-KEM.
- Wire formats are the compact ones an IoT protocol sends: raw RSA modulus, uncompressed EC point, raw `r || s` ECDSA signatures.
- `verify()` returns `False` on any bad input instead of raising.
