# `src/` — Source Code

Everything is one installable Python package, `pqc_iot`:

```mermaid
flowchart LR
    C["classical/ - RSA, ECDH, ECDSA, X25519, Ed25519"] --> R["registry.py"]
    P["pqc/ - ML-KEM, ML-DSA, hybrid"] --> R
    R --> H["handshake.py - real authenticated session"]
    H --> B["benchmark/ - runner, guide, figures, report"]
    N["network_sim/ - 802.15.4 / 6LoWPAN / CoAP"] --> B
    B --> Out["../data/ and ../results/"]
```

| Folder / file | Purpose |
| :--- | :--- |
| [`pqc_iot/classical/`](pqc_iot/classical/README.md) | Classical baseline via OpenSSL |
| [`pqc_iot/pqc/`](pqc_iot/pqc/README.md) | ML-KEM / ML-DSA (liboqs or PQClean) + hybrid |
| [`pqc_iot/network_sim/`](pqc_iot/network_sim/README.md) | Constrained IoT network simulator |
| [`pqc_iot/benchmark/`](pqc_iot/benchmark/README.md) | Experiment pipeline |
| [`pqc_iot/live/`](pqc_iot/live/README.md) | Live simulation page (`python -m pqc_iot live`) |
| `pqc_iot/registry.py` | Every algorithm and handshake suite by name |
| `pqc_iot/handshake.py` | The end-to-end handshake protocol |
| `pqc_iot/cli.py` | `python -m pqc_iot run`, `demo`, `live`, `list` |
