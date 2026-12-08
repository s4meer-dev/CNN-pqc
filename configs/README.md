# `configs/` — Experiment Settings

Every experiment parameter lives here, not in code. A config is checked in full before anything runs: unknown algorithms, bad suites or a missing setting stop the run with a clear message.

| File | Use it for |
| :--- | :--- |
| `default.yaml` | The full study: 19 algorithms, 10 handshake suites, 3 payload sizes, 4 network profiles, 200 simulated trials each, 3 device tiers (about 2 minutes) |
| `quick.yaml` | A smoke test of the whole pipeline (about 15 seconds) |

```powershell
python -m pqc_iot run --config configs/quick.yaml
```

Sections in each file: `micro` (which algorithms to time), `handshake` (suites as `"KEM / SIGNATURE"`, payload sizes, trials), `network` (link profiles, loss sweep, CoAP block size) and `devices` (tier RAM, flash, clock, power and minimum security level for the selection guide). Each key has a comment in `default.yaml`.
