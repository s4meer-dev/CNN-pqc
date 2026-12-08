# Results: classical vs post-quantum cryptography for IoT

_Generated 2026-12-08T16:00:18+00:00 on Linux 6.18.33.2-microsoft-standard-WSL2 (x86_64), Python 3.14.4, OpenSSL 4.1.1 1 Dec 2026, PQC backend **liboqs**. Config: `configs/default.yaml`. Regenerate with `python -m pqc_iot run`._

## Key findings

1. **Size is the real cost.** A ~128-bit post-quantum handshake (ML-KEM-512 / ML-DSA-44) sends 14,062 B vs 706 B for ECC (**19.9x more**).
2. **On an 802.15.4 mesh, 3 hops, 2% loss** a secure session takes 3.37 s with PQC vs 0.22 s with ECC, and costs the device 41.0 mJ vs 2.5 mJ of radio energy - the network is >99% of the PQC session time, not the CPU.
3. **ML-KEM is fast.** ML-KEM-512 encaps + decaps take 55 us - 4.3x faster than ECDH P-256 and 51.2x faster than RSA-3072 on the same machine.
4. **Whole-handshake crypto on this host:** 0.9 ms (PQC) vs 1.0 ms (ECC) - PQC is 1.1x faster.

## IoT device-tier selection guide

| tier | example | recommendation | why |
| --- | --- | --- | --- |
| Tier 1 - constrained sensor | soil / temperature mote (RFC 7228 Class 1) | ML-KEM-512 key sharing only | no full post-quantum handshake fits (fails: RAM); use ML-KEM for key sharing and authenticate with pre-shared symmetric keys or let the gateway sign |
| Tier 2 - mid-range device | smart lock, wearable (Cortex-M4 - nRF52840 / STM32L4 class) | ML-KEM-512 / ML-DSA-44 | fastest suite that fits: 3.48 s handshake, 61.2 KiB RAM, 43.1 mJ device energy |
| Tier 3 - edge gateway | smart camera, Raspberry Pi hub (Linux class) | ML-KEM-768 / ML-DSA-65 | fastest suite that fits: 1.2 ms handshake, 24.9 KiB RAM |

Full per-suite checks: [`data/processed/device_guide.csv`](../data/processed/device_guide.csv).

## Figures

![1_sizes](figures/1_sizes.png)

![2_compute](figures/2_compute.png)

![3_handshake_cost](figures/3_handshake_cost.png)

![4_connection_time](figures/4_connection_time.png)

![5_loss_sensitivity](figures/5_loss_sensitivity.png)

![6_device_ram](figures/6_device_ram.png)

## Tables

### Sizes on the wire (bytes)

| algorithm | job | security_tier | quantum_safe | public_key_bytes | secret_key_bytes | ciphertext_bytes | signature_bytes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| RSA-2048 | kem | legacy-112 | False | 256 | 1,191 | 256 | - |
| RSA-3072 | kem | L1-128 | False | 384 | 1,766 | 384 | - |
| ECDH-P256 | kem | L1-128 | False | 65 | 32 | 65 | - |
| ECDH-P384 | kem | L3-192 | False | 97 | 48 | 97 | - |
| ECDH-P521 | kem | L5-256 | False | 133 | 66 | 133 | - |
| X25519 | kem | L1-128 | False | 32 | 32 | 32 | - |
| ML-KEM-512 | kem | L1-128 | True | 800 | 1,632 | 768 | - |
| ML-KEM-768 | kem | L3-192 | True | 1,184 | 2,400 | 1,088 | - |
| ML-KEM-1024 | kem | L5-256 | True | 1,568 | 3,168 | 1,568 | - |
| X25519+ML-KEM-768 | kem | L3-192 | True | 1,216 | 2,432 | 1,120 | - |
| RSA-2048 | sig | legacy-112 | False | 256 | 1,192 | - | 256 |
| RSA-3072 | sig | L1-128 | False | 384 | 1,767 | - | 384 |
| ECDSA-P256 | sig | L1-128 | False | 65 | 32 | - | 64 |
| ECDSA-P384 | sig | L3-192 | False | 97 | 48 | - | 96 |
| ECDSA-P521 | sig | L5-256 | False | 133 | 66 | - | 132 |
| Ed25519 | sig | L1-128 | False | 32 | 32 | - | 64 |
| ML-DSA-44 | sig | L1-128 | True | 1,312 | 2,560 | - | 2,420 |
| ML-DSA-65 | sig | L3-192 | True | 1,952 | 4,032 | - | 3,309 |
| ML-DSA-87 | sig | L5-256 | True | 2,592 | 4,896 | - | 4,627 |

### Compute time, median microseconds per operation

| algorithm | job | keygen | encaps | decaps | sign | verify |
| --- | --- | --- | --- | --- | --- | --- |
| RSA-2048 | kem | 67,567.7 | 46.5 | 897.8 | - | - |
| RSA-2048 | sig | 59,967.6 | - | - | 998.8 | 72.8 |
| RSA-3072 | kem | 260,716.8 | 79.2 | 2,735.7 | - | - |
| RSA-3072 | sig | 234,353.3 | - | - | 2,730.3 | 81.3 |
| ECDH-P256 | kem | 29.3 | 129.5 | 107.1 | - | - |
| ECDH-P384 | kem | 436.3 | 874.7 | 633.0 | - | - |
| ECDH-P521 | kem | 237.4 | 731.8 | 515.8 | - | - |
| X25519 | kem | 49.8 | 105.2 | 57.2 | - | - |
| ML-KEM-512 | kem | 25.9 | 25.2 | 29.8 | - | - |
| ML-KEM-768 | kem | 32.8 | 32.3 | 39.6 | - | - |
| ML-KEM-1024 | kem | 51.9 | 47.1 | 50.7 | - | - |
| X25519+ML-KEM-768 | kem | 89.1 | 185.8 | 134.9 | - | - |
| ECDSA-P256 | sig | 29.1 | - | - | 43.9 | 115.6 |
| ECDSA-P384 | sig | 307.3 | - | - | 351.3 | 817.4 |
| ECDSA-P521 | sig | 260.2 | - | - | 417.7 | 775.8 |
| Ed25519 | sig | 50.4 | - | - | 47.1 | 153.3 |
| ML-DSA-44 | sig | 53.9 | - | - | 124.6 | 55.7 |
| ML-DSA-65 | sig | 84.6 | - | - | 182.3 | 80.4 |
| ML-DSA-87 | sig | 130.7 | - | - | 251.7 | 124.1 |

### Handshake (64-byte sensor reading)

| suite | security_tier | quantum_safe | f2_bytes | f3_bytes | total_bytes | device_ms | gateway_ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| RSA-2048 / RSA-2048 | legacy-112 | False | 1072 | 1132 | 2238 | 1.23 | 2.17 |
| RSA-3072 / RSA-3072 | L1-128 | False | 1584 | 1644 | 3262 | 3.10 | 5.87 |
| ECDH-P256 / ECDSA-P256 | L1-128 | False | 306 | 366 | 706 | 0.47 | 0.51 |
| X25519 / Ed25519 | L1-128 | False | 240 | 300 | 574 | 0.55 | 0.57 |
| ML-KEM-512 / ML-DSA-44 | L1-128 | True | 7000 | 7028 | 14062 | 0.43 | 0.49 |
| ECDH-P384 / ECDSA-P384 | L3-192 | False | 434 | 494 | 962 | 2.88 | 2.97 |
| ML-KEM-768 / ML-DSA-65 | L3-192 | True | 9802 | 9766 | 19602 | 0.55 | 0.61 |
| X25519+ML-KEM-768 / ML-DSA-65 | L3-192 | True | 9834 | 9798 | 19666 | 0.83 | 0.82 |
| ECDH-P521 / ECDSA-P521 | L5-256 | False | 578 | 638 | 1250 | 3.10 | 3.17 |
| ML-KEM-1024 / ML-DSA-87 | L5-256 | True | 13462 | 13522 | 27018 | 0.78 | 0.83 |

### Median connection time (ms) by network profile

| suite | ideal | 802154-1hop | 802154-3hop-2pct | 802154-3hop-5pct |
| --- | --- | --- | --- | --- |
| RSA-2048 / RSA-2048 | 3.6 | 198.1 | 596.1 | 611.3 |
| RSA-3072 / RSA-3072 | 8.9 | 278.1 | 830.2 | 853.9 |
| ECDH-P256 / ECDSA-P256 | 1.0 | 71.5 | 216.4 | 221.0 |
| X25519 / Ed25519 | 1.1 | 63.6 | 192.6 | 197.9 |
| ML-KEM-512 / ML-DSA-44 | 0.9 | 1,102.7 | 3,366.3 | 3,474.9 |
| ECDH-P384 / ECDSA-P384 | 5.9 | 96.2 | 282.2 | 288.7 |
| ML-KEM-768 / ML-DSA-65 | 1.2 | 1,531.6 | 4,685.3 | 4,824.4 |
| X25519+ML-KEM-768 / ML-DSA-65 | 1.7 | 1,537.8 | 4,704.8 | 4,837.1 |
| ECDH-P521 / ECDSA-P521 | 6.4 | 117.6 | 344.6 | 354.6 |
| ML-KEM-1024 / ML-DSA-87 | 1.6 | 2,110.6 | 6,452.3 | 6,643.1 |

## How to read these numbers

- **Host timings** are this machine, single thread, native C (OpenSSL for classical; PQClean or liboqs for PQC). Absolute values differ on other CPUs; ratios are what transfer.

- **Microcontroller costs** (guide, figure 6) come from pqm4's measurements on a real ARM Cortex-M4 (github.com/mupq/pqm4, commit pinned in `data/reference/pqm4_source.json`), scaled by clock speed.

- **Network times** come from the IEEE 802.15.4 / 6LoWPAN / CoAP simulator in `src/pqc_iot/network_sim` (byte-exact framing, CSMA timing, MAC retries, CoAP retransmissions; see `docs/07_IMPLEMENTATION_NOTES.md`).

- Raw per-trial data for everything is in `data/raw/`, summaries in `data/processed/`.
