# 07 — Implementation Notes: What Was Built and Why

> **Purpose of this document:** Explain how the plan in docs 01–06 became working code, which open-source projects it stands on, and every place where the implementation deliberately differs from the plan.

---

## 1. The Pipeline in One Picture

```mermaid
flowchart LR
    CFG["configs/default.yaml"] --> S1["Scenario 1 - micro.py - time every operation"]
    S1 --> S2["Scenario 2 - handshake.py - real authenticated session"]
    S2 --> S3["Scenario 3 - network_sim - 802.15.4 + 6LoWPAN + CoAP"]
    PQM4["pqm4 Cortex-M4 data - data/reference"] --> G["guide.py - device-tier guide"]
    S1 --> G
    S2 --> G
    S3 --> G
    G --> OUT["data CSVs + results/REPORT.md + 6 figures"]
```

One command runs all of it: `python -m pqc_iot run`.

---

## 2. Open-Source Projects This Builds On

| Project | Used for | Why this one |
| :--- | :--- | :--- |
| [open-quantum-safe/liboqs](https://github.com/open-quantum-safe/liboqs) + [liboqs-python](https://github.com/open-quantum-safe/liboqs-python) | ML-KEM / ML-DSA (**published results**) | The plan's choice; optimized, widely used reference for NIST PQC |
| [PQClean/PQClean](https://github.com/PQClean/PQClean) via [pqcrypto](https://pypi.org/project/pqcrypto/) | ML-KEM / ML-DSA on Windows (no compiler needed) | Prebuilt wheels, so the project runs anywhere with `pip install` |
| [pyca/cryptography](https://github.com/pyca/cryptography) (OpenSSL) | RSA, ECDH, ECDSA, X25519, Ed25519, AES-GCM, HKDF | Industry-standard, optimized baseline — the fair opponent |
| [mupq/pqm4](https://github.com/mupq/pqm4) | Real Cortex-M4 cycles, stack RAM, code size for ML-KEM / ML-DSA | The only way to answer "does it fit on a sensor?" with measured data instead of guesses |
| [contiki-ng/contiki-ng](https://github.com/contiki-ng/contiki-ng) | Source of the network stack constants (802.15.4 frame, 6LoWPAN, 1280 B buffer, CoAP) | See §5 for why the simulation itself is in Python |

**Cross-check:** liboqs and PQClean are independent implementations. The test suite generates keys with one and uses them with the other (both directions, all six parameter sets). They interoperate perfectly, which is strong evidence that both wrappers are correct.

---

## 3. Decisions That Change the Numbers (Read This Before Citing Results)

### 3.1 Published timings use liboqs, not the Windows wheel
On the same CPU, the `pqcrypto` wheel's **ML-DSA-44 signing took ~10 ms vs ~0.14 ms in liboqs (~74× slower)**, and its ML-KEM was 2–3× slower. Using it would make PQC look artificially slow next to OpenSSL's hand-optimized RSA/ECC. The published run therefore uses **liboqs on Linux (WSL)**. Windows users still get a working project through `pqcrypto`; the report prints a warning when that backend is used.

### 3.2 The handshake protocol
A minimal, mutually-authenticated 3-flight handshake (similar in spirit to TLS 1.3 / EDHOC):

| Flight | Direction | Contents |
| :--- | :--- | :--- |
| F1 | device → gateway | 32-byte nonce + suite id |
| F2 | gateway → device | nonce, KEM public key, gateway certificate, signature over the transcript |
| F3 | device → gateway | KEM ciphertext, device certificate, signature over the transcript, AES-GCM-encrypted sensor reading |

- The **gateway** generates the KEM key pair; the **device** only encapsulates. That puts the expensive side of ML-KEM on the powered box, which is how a real IoT design would do it.
- **RSA key transport** uses a static gateway key (making a fresh RSA-3072 key per session takes ~100 ms+ and nobody does it), so RSA keygen is provisioning, not handshake time.
- **Certificates are compact** (16-byte id + public key + one CA signature, like C509/CWT). X.509 would add a few hundred bytes of ASN.1 to *every* suite equally; compact certs keep the comparison about the algorithms.
- Every trial checks the shared secret matches **and** the sensor reading decrypts correctly. Tests confirm forged certificates, wrong CAs and impostor keys are rejected.

### 3.3 RAM: what is (and isn't) measurable
Process-memory probes (RSS / tracemalloc) were tried and rejected: on a PC they measure library loading, not algorithm working memory, and C code's stack is invisible to them. The guide instead uses two exact sources:
1. **Handshake state** — the exact bytes the device must hold (own signing key, CA and peer public keys, KEM public key, ciphertext, one signature, session secret).
2. **Peak stack** of the heaviest device operation, **measured by pqm4 on a real Cortex-M4**.

Treat the total as a **lower bound**: it leaves out the OS, the radio stack's buffers and the 6LoWPAN reassembly buffer (up to 1,280 B per datagram). The state counts both certificates in full, because a device must parse and check the gateway's certificate in every suite, classical or post-quantum.

### 3.4 CPU time
Per-operation wall time uses `perf_counter_ns()` (nanosecond resolution). CPU time uses a separate loop of ≥ 0.25 s, because Windows' process CPU clock ticks every 15.6 ms and would round single operations to zero.

---

## 4. Device-Tier Guide Logic

For every tier × quantum-safe suite, the guide checks five things and recommends the **fastest suite that passes all of them**:

| Check | Passes when |
| :--- | :--- |
| RAM | peak stack + handshake state ≤ 50 % of device RAM |
| Flash | KEM + signature code size ≤ 50 % of device flash |
| Time | median handshake (device compute + gateway compute + network) ≤ 10 s |
| Delivery | ≥ 95 % of simulated handshakes complete |
| Security | NIST level ≥ the tier's minimum |

If no full suite fits but ML-KEM alone does, it recommends **ML-KEM key sharing only** (authenticate with pre-shared keys or let the gateway sign). All thresholds live in `configs/default.yaml`.

**Energy** is radio energy (CC2420 currents for transmit, receive and listen time) plus CPU energy (device compute time × the tier's `cpu_mw`, e.g. 7.2 mW for an STM32L4-class core at 24 MHz).

Microcontroller tiers use pqm4 cycle counts divided by the tier's clock (pqm4 measures at 24 MHz to avoid flash wait states, so scaling up to 64 MHz is slightly optimistic). The gateway tier uses this machine's measured timings.

---

## 5. Why the Network Layer Is a Python Simulator Instead of Cooja

The plan named Contiki-NG / Cooja for Layer B. The implementation reproduces the parts of that stack that decide the result, byte for byte, in `src/pqc_iot/network_sim/`:

- **IEEE 802.15.4** (2.4 GHz, 250 kbit/s): 127-byte frames, 6-byte PHY header, 25-byte MAC header + FCS → 102 bytes per frame; CSMA backoff, CCA, turnaround, link-layer ACK, 3 MAC retries.
- **6LoWPAN** (RFC 6282 / RFC 4944): compressed IPv6+UDP header, FRAG1/FRAGN headers, 8-byte fragment offsets; route-over forwarding (reassembly at every hop); one lost fragment drops the whole datagram.
- **CoAP** (RFC 7252 / 7959): confirmable messages, ACK timeout 2–3 s with doubling, 4 retransmits; **block-wise transfer** because a 6LoWPAN datagram cannot exceed the 1280-byte IPv6 MTU (Contiki-NG's default buffer).

Reasons: Cooja needs a Linux GUI/Java toolchain and many minutes per run, which would make the study hard to reproduce on a laptop. The Python model runs 24,000+ simulated handshakes in seconds, is seeded (identical results every run), and is covered by unit tests against the RFC arithmetic (e.g. a 1,037-byte CoAP block → exactly 11 radio frames).

**Not modelled:** frame loss does not depend on frame length (a 127-byte frame and a 10-byte ACK are lost equally often), lost MAC ACKs are not modelled separately, duty-cycled MACs (TSCH, ContikiMAC), hidden-terminal collisions beyond the configured loss rate, idle-listening energy. These change absolute times, not the classical-vs-PQC ordering. A Cooja cross-check remains a good optional extension (docs/05, Phase 4 stretch goal).

---

## 6. Live View

`start_demo.bat` (or `python -m pqc_iot live`) opens a local page (127.0.0.1:8765): an eight-step presentation, plus `results.html` with every figure from the study's CSV/JSON output. The race step performs two real handshakes with real keys and signatures, then replays the simulator's frame-by-frame trace on a canvas: every 802.15.4 frame, lost frame and CoAP resend is drawn at its recorded time. The keys step shows freshly made public keys and signatures (never secret keys). See [08_PRESENTATION_GUIDE.md](08_PRESENTATION_GUIDE.md). Tracing only records events and never draws from the RNG, so traced runs give the same numbers as the benchmark. `--export DIR` writes a static copy with pre-recorded runs for sharing.

---

## 7. Where Things Live

| Path | What it is |
| :--- | :--- |
| `src/pqc_iot/classical/` | RSA, ECDH, X25519, RSA-PSS, ECDSA, Ed25519 wrappers |
| `src/pqc_iot/pqc/` | ML-KEM, ML-DSA (two backends) and the X25519+ML-KEM-768 hybrid |
| `src/pqc_iot/registry.py` | Every algorithm and suite by name |
| `src/pqc_iot/handshake.py` | The end-to-end protocol |
| `src/pqc_iot/network_sim/` | 802.15.4 / 6LoWPAN / CoAP simulator |
| `src/pqc_iot/benchmark/` | Runner, timing, guide, figures, report |
| `scripts/fetch_pqm4.py` | Refreshes the pinned pqm4 reference data |
| `src/pqc_iot/live/` | Live view: `python -m pqc_iot live` races two handshakes frame by frame in the browser |
| `tests/` | 144 tests, 96 % line coverage (crypto, network, handshake, pipeline, CLI, live view) |
