# Post-Quantum Cryptography for Secure IoT Communication

> **Status:** Phases 1–5 done. Every algorithm, the handshake, the IoT network simulator, benchmarks, figures and the device-tier guide are implemented and tested (115 tests, 97 % coverage). Next: the research paper.
>
> **Research paper:** *Performance Evaluation of Post-Quantum Cryptographic Mechanisms for Secure IoT Communication*

---

## The Big Idea in Simple Words

Every day, smart devices (**IoT devices** such as smart cameras, environmental sensors, wearables, and smart appliances) send sensitive data over wireless networks. To keep that data private and authentic, they use **cryptography** — putting a digital lock on messages so only the intended receiver can open and trust them.

1. **Today's Locks (`RSA` and `ECC`):** Protect normal traffic effectively because classical computers cannot solve their underlying math quickly.
2. **Tomorrow's Threat (Quantum Computers):** Future large-scale quantum computers can run **Shor's algorithm** to break `RSA` and `ECC`. Even today, attackers can **record encrypted data now and decrypt it later** once quantum computers mature.
3. **New Quantum-Safe Locks (`PQC`):** **Post-Quantum Cryptography** uses new mathematical problems (such as structured lattices) that run on **ordinary computers and IoT devices**, yet resist both classical and quantum attacks. In 2024, NIST finalized **ML-KEM** (FIPS 203, for key sharing) and **ML-DSA** (FIPS 204, for digital signatures).
4. **The IoT Challenge:** Constrained IoT devices have **limited RAM, slow processors, tight battery budgets, and low-bandwidth radio links**. Because PQC keys and signatures are significantly larger than `ECC` equivalents, deploying them naively can overload memory, networks, and battery life.
5. **Project Objective:** Evaluate classical algorithms (`RSA`, `ECC`) fairly against post-quantum algorithms (`ML-KEM`, `ML-DSA`) inside a virtual IoT evaluation environment across **6 core metrics**, and produce a **practical IoT device-tier selection guide**.

---

## What We Found

Full report: **[results/REPORT.md](results/REPORT.md)**. Numbers below are for the ~128-bit level (ECC P-256 vs ML-KEM-512 + ML-DSA-44), 64-byte sensor reading, liboqs backend.

| | Classical (ECC) | Post-quantum | |
| :--- | ---: | ---: | :--- |
| Bytes per handshake | 706 B | 14,062 B | **~20x more data** |
| Session time, 3-hop 802.15.4 mesh, 2 % loss | 0.22 s | 3.37 s | the radio, not the CPU, is the cost |
| Crypto compute on a PC | 1.0 ms | 0.9 ms | ML-KEM is faster than ECDH; compute is not the problem |

**Which algorithm for which device** (from pqm4 Cortex-M4 measurements and the network simulator):

| Device tier | Recommendation |
| :--- | :--- |
| Tier 1: tiny sensor (10 KiB RAM) | ML-KEM-512 key sharing only; a full PQC handshake does not fit in RAM |
| Tier 2: Cortex-M4 device (256 KiB RAM) | ML-KEM-512 / ML-DSA-44 |
| Tier 3: edge gateway (Linux) | ML-KEM-768 / ML-DSA-65 |

![Time to a secure session](results/figures/4_connection_time.png)

---

## Quick Start

```powershell
python -m venv .venv
```
```powershell
.\.venv\Scripts\Activate.ps1
```
```powershell
pip install -e ".[dev]"
```
```powershell
python -m pqc_iot demo --suite "ML-KEM-512 / ML-DSA-44" --hops 3 --loss 0.02
```
```powershell
python -m pqc_iot run
```
```powershell
python -m pqc_iot live
```

- `demo` runs one real handshake and sends it over a simulated mesh. `run` runs the full study and writes `data/`, `results/figures/` and `results/REPORT.md` (about 2 minutes). `list` shows every algorithm and suite.
- `live` opens the **live presentation**: eight plain-language steps with real keys made on the spot and a frame-by-frame race between today's and the post-quantum handshake, plus an all-results page. On Windows, just double-click `start_demo.bat`. See [the presentation guide](docs/08_PRESENTATION_GUIDE.md).
- `pytest` runs the tests.
- On Windows the PQC code comes from the `pqcrypto` wheel. For publishable timings, install `liboqs-python` on Linux/WSL and add `--backend liboqs` (see [docs/07](docs/07_IMPLEMENTATION_NOTES.md) §3.1).

---

## How It Works

```mermaid
flowchart LR
    A["Algorithms<br/>RSA, ECC, X25519<br/>ML-KEM, ML-DSA, hybrid"] --> B["Micro-benchmarks<br/>time per operation"]
    A --> C["Real handshake<br/>certificates, key exchange,<br/>encrypted sensor reading"]
    C --> D["IoT network simulator<br/>802.15.4 / 6LoWPAN / CoAP<br/>loss, retries, energy"]
    P["pqm4<br/>Cortex-M4 measurements"] --> E
    B --> E["Device-tier guide"]
    D --> E
    E --> F["Figures and REPORT.md"]
```

Built on: [OpenSSL](https://github.com/openssl/openssl) via `cryptography` (classical), [liboqs](https://github.com/open-quantum-safe/liboqs) / [PQClean](https://github.com/PQClean/PQClean) (post-quantum), [pqm4](https://github.com/mupq/pqm4) (microcontroller data). Why each was chosen: [docs/07](docs/07_IMPLEMENTATION_NOTES.md).

---

## Fair Comparison at a Glance (Same Job vs Same Job)

Comparing a **key-sharing algorithm** directly against a **digital-signature algorithm** would be misleading because they solve completely different problems. This study strictly evaluates algorithms performing the **same cryptographic role** at **equivalent security strengths**:

| Security Job | What It Does in Simple Words | Classical Baseline (Not Quantum-Safe) | Post-Quantum Standard (NIST 2024) |
| :--- | :--- | :--- | :--- |
| **Job 1: Key Sharing** *(Key Exchange / KEM)* | Lets two devices safely establish the same secret session key over an open network | **RSA** (Key Transport) & **ECC** (`ECDH`) | **ML-KEM** *(formerly Kyber — FIPS 203)* |
| **Job 2: Digital Signatures** *(Authentication)* | Proves sender identity and guarantees message integrity | **RSA** (Signing) & **ECC** (`ECDSA`) | **ML-DSA** *(formerly Dilithium — FIPS 204)* |

---

## Repository Structure

```text
├── src/pqc_iot/          # the Python package (see src/README.md)
│   ├── classical/        # RSA, ECDH, X25519, ECDSA, Ed25519
│   ├── pqc/              # ML-KEM, ML-DSA, X25519+ML-KEM-768 hybrid
│   ├── network_sim/      # 802.15.4 / 6LoWPAN / CoAP simulator
│   ├── benchmark/        # runner, device guide, figures, report
│   ├── live/             # live presentation and its local server
│   ├── handshake.py      # the authenticated IoT handshake
│   └── cli.py            # python -m pqc_iot run | demo | live | list
├── configs/              # experiment settings (default.yaml, quick.yaml)
├── data/                 # raw and summarized measurements, pqm4 reference data
├── results/              # REPORT.md and figures
├── scripts/              # fetch_pqm4.py
├── tests/                # pytest suite
├── docs/                 # plan and implementation notes (below)
└── paper/                # research paper (next)
```

### Documentation

1. **[01 — Project Understanding](docs/01_PROJECT_UNDERSTANDING.md):** the quantum threat, IoT limits, scope.
2. **[02 — Crypto Algorithms Guide](docs/02_CRYPTO_ALGORITHMS_GUIDE.md):** RSA, ECC, ML-KEM, ML-DSA in plain language, with NIST sizes.
3. **[03 — Architecture & Workflow](docs/03_ARCHITECTURE_AND_WORKFLOW.md):** the planned testbed.
4. **[04 — Benchmark & Metrics Plan](docs/04_BENCHMARK_AND_METRICS_PLAN.md):** the 6 metrics and fairness rules.
5. **[05 — Implementation Roadmap](docs/05_IMPLEMENTATION_ROADMAP.md):** phases and Git conventions.
6. **[06 — Technical FAQ](docs/06_TECHNICAL_FAQ.md):** common questions.
7. **[07 — Implementation Notes](docs/07_IMPLEMENTATION_NOTES.md):** what was built, which GitHub projects it uses, and every choice that affects the numbers. **Read before citing results.**
