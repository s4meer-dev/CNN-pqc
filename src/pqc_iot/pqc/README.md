# `pqc/` — Post-Quantum Algorithms (ML-KEM, ML-DSA)

| Job | Algorithms | Standard |
| :--- | :--- | :--- |
| Key sharing | ML-KEM-512 / 768 / 1024 | FIPS 203 |
| Signatures | ML-DSA-44 / 65 / 87 | FIPS 204 |
| Hybrid key sharing | X25519 + ML-KEM-768 (as deployed in TLS 1.3) | `hybrid.py` |

**Two interchangeable backends** (`backends.py`), picked with `--backend` or `backend:` in the config:

| Backend | Library | Use it for |
| :--- | :--- | :--- |
| `liboqs` | [open-quantum-safe/liboqs](https://github.com/open-quantum-safe/liboqs) | Published timings (Linux / WSL) |
| `pqcrypto` | [PQClean](https://github.com/PQClean/PQClean) wheels | Runs on Windows with no compiler; slow ML-DSA signing, so not for speed claims |

`auto` uses liboqs when installed, otherwise pqcrypto. The tests prove the two backends interoperate (keys from one work with the other).
