# Results: classical vs post-quantum cryptography for IoT

_Generated 2026-12-08T15:27:39+00:00 on Linux 6.18.33.2-microsoft-standard-WSL2 (x86_64), Python 3.14.4, OpenSSL 4.1.1 1 Dec 2026, PQC backend **liboqs**. Config: `configs/default.yaml`. Regenerate with `python -m pqc_iot run`._

## Key findings

1. **Size is the real cost.** A ~128-bit post-quantum handshake (ML-KEM-512 / ML-DSA-44) sends 14,062 B vs 706 B for ECC (**19.9x more**).
2. **On an 802.15.4 mesh, 3 hops, 2% loss** a secure session takes 3.37 s with PQC vs 0.22 s with ECC, and costs the device 41.0 mJ vs 2.5 mJ of radio energy - the network is >99% of the PQC session time, not the CPU.
3. **ML-KEM is fast.** ML-KEM-512 encaps + decaps take 54 us - 4.4x faster than ECDH P-256 and 52.9x faster than RSA-3072 on the same machine.
4. **Whole-handshake crypto on this host:** 0.9 ms (PQC) vs 1.6 ms (ECC) - PQC is 1.7x faster.

## IoT device-tier selection guide

| tier | example | recommendation | why |
| --- | --- | --- | --- |
| Tier 1 - constrained sensor | soil / temperature mote (RFC 7228 Class 1) | ML-KEM-512 key sharing only | no full post-quantum handshake fits (fails: RAM); use ML-KEM for key sharing and authenticate with pre-shared symmetric keys or let the gateway sign |
| Tier 2 - mid-range device | smart lock, wearable (Cortex-M4 - nRF52840 / STM32L4 class) | ML-KEM-512 / ML-DSA-44 | fastest suite that fits: 3.48 s handshake, 61.2 KiB RAM, 43.1 mJ device energy |
| Tier 3 - edge gateway | smart camera, Raspberry Pi hub (Linux class) | ML-KEM-768 / ML-DSA-65 | fastest suite that fits: 1.3 ms handshake, 24.9 KiB RAM |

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
| RSA-2048 | kem | legacy-112 | False | 256 | 1,192 | 256 | - |
| RSA-3072 | kem | L1-128 | False | 384 | 1,767 | 384 | - |
| ECDH-P256 | kem | L1-128 | False | 65 | 32 | 65 | - |
| ECDH-P384 | kem | L3-192 | False | 97 | 48 | 97 | - |
| ECDH-P521 | kem | L5-256 | False | 133 | 66 | 133 | - |
| X25519 | kem | L1-128 | False | 32 | 32 | 32 | - |
| ML-KEM-512 | kem | L1-128 | True | 800 | 1,632 | 768 | - |
| ML-KEM-768 | kem | L3-192 | True | 1,184 | 2,400 | 1,088 | - |
| ML-KEM-1024 | kem | L5-256 | True | 1,568 | 3,168 | 1,568 | - |
| X25519+ML-KEM-768 | kem | L3-192 | True | 1,216 | 2,432 | 1,120 | - |
| RSA-2048 | sig | legacy-112 | False | 256 | 1,191 | - | 256 |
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
| RSA-2048 | kem | 64,235.6 | 64.7 | 903.7 | - | - |
| RSA-2048 | sig | 55,859.9 | - | - | 961.5 | 48.2 |
| RSA-3072 | kem | 291,997.5 | 133.5 | 2,745.4 | - | - |
| RSA-3072 | sig | 225,968.2 | - | - | 2,766.8 | 80.3 |
| ECDH-P256 | kem | 29.3 | 133.5 | 104.5 | - | - |
| ECDH-P384 | kem | 303.0 | 901.6 | 921.6 | - | - |
| ECDH-P521 | kem | 246.1 | 756.4 | 756.3 | - | - |
| X25519 | kem | 57.5 | 157.6 | 56.6 | - | - |
| ML-KEM-512 | kem | 26.8 | 25.3 | 29.1 | - | - |
| ML-KEM-768 | kem | 31.4 | 31.9 | 38.0 | - | - |
| ML-KEM-1024 | kem | 44.0 | 50.6 | 49.1 | - | - |
| X25519+ML-KEM-768 | kem | 90.7 | 176.4 | 122.3 | - | - |
| ECDSA-P256 | sig | 29.1 | - | - | 42.4 | 117.1 |
| ECDSA-P384 | sig | 295.6 | - | - | 348.9 | 773.6 |
| ECDSA-P521 | sig | 262.3 | - | - | 411.4 | 784.5 |
| Ed25519 | sig | 54.4 | - | - | 50.8 | 158.1 |
| ML-DSA-44 | sig | 54.1 | - | - | 119.5 | 52.4 |
| ML-DSA-65 | sig | 83.3 | - | - | 194.6 | 79.4 |
| ML-DSA-87 | sig | 137.0 | - | - | 218.4 | 124.4 |

### Handshake (64-byte sensor reading)

| suite | security_tier | quantum_safe | f2_bytes | f3_bytes | total_bytes | device_ms | gateway_ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| RSA-2048 / RSA-2048 | legacy-112 | False | 1072 | 1132 | 2238 | 1.21 | 2.12 |
| RSA-3072 / RSA-3072 | L1-128 | False | 1584 | 1644 | 3262 | 3.49 | 6.26 |
| ECDH-P256 / ECDSA-P256 | L1-128 | False | 306 | 366 | 706 | 0.78 | 0.84 |
| X25519 / Ed25519 | L1-128 | False | 240 | 300 | 574 | 0.56 | 0.56 |
| ML-KEM-512 / ML-DSA-44 | L1-128 | True | 7000 | 7028 | 14062 | 0.41 | 0.47 |
| ECDH-P384 / ECDSA-P384 | L3-192 | False | 434 | 494 | 962 | 2.93 | 3.01 |
| ML-KEM-768 / ML-DSA-65 | L3-192 | True | 9802 | 9766 | 19602 | 0.59 | 0.71 |
| X25519+ML-KEM-768 / ML-DSA-65 | L3-192 | True | 9834 | 9798 | 19666 | 0.74 | 0.82 |
| ECDH-P521 / ECDSA-P521 | L5-256 | False | 578 | 638 | 1250 | 2.84 | 2.92 |
| ML-KEM-1024 / ML-DSA-87 | L5-256 | True | 13462 | 13522 | 27018 | 0.74 | 0.84 |

### Median connection time (ms) by network profile

| suite | ideal | 802154-1hop | 802154-3hop-2pct | 802154-3hop-5pct |
| --- | --- | --- | --- | --- |
| RSA-2048 / RSA-2048 | 3.2 | 198.1 | 595.3 | 611.5 |
| RSA-3072 / RSA-3072 | 9.6 | 278.7 | 830.6 | 855.2 |
| ECDH-P256 / ECDSA-P256 | 1.6 | 72.0 | 217.0 | 221.5 |
| X25519 / Ed25519 | 1.1 | 63.6 | 192.9 | 197.9 |
| ML-KEM-512 / ML-DSA-44 | 0.9 | 1,102.8 | 3,366.2 | 3,474.5 |
| ECDH-P384 / ECDSA-P384 | 5.9 | 96.2 | 282.1 | 289.0 |
| ML-KEM-768 / ML-DSA-65 | 1.3 | 1,531.9 | 4,685.5 | 4,824.5 |
| X25519+ML-KEM-768 / ML-DSA-65 | 1.6 | 1,537.7 | 4,704.6 | 4,837.0 |
| ECDH-P521 / ECDSA-P521 | 5.9 | 116.9 | 344.1 | 354.0 |
| ML-KEM-1024 / ML-DSA-87 | 1.6 | 2,110.5 | 6,451.9 | 6,643.1 |

## How to read these numbers

- **Host timings** are this machine, single thread, native C (OpenSSL for classical; PQClean or liboqs for PQC). Absolute values differ on other CPUs; ratios are what transfer.

- **Microcontroller costs** (guide, figure 6) come from pqm4's measurements on a real ARM Cortex-M4 (github.com/mupq/pqm4, commit pinned in `data/reference/pqm4_source.json`), scaled by clock speed.

- **Network times** come from the IEEE 802.15.4 / 6LoWPAN / CoAP simulator in `src/pqc_iot/network_sim` (byte-exact framing, CSMA timing, MAC retries, CoAP retransmissions; see `docs/07_IMPLEMENTATION_NOTES.md`).

- Raw per-trial data for everything is in `data/raw/`, summaries in `data/processed/`.
