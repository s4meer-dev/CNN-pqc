# `benchmark/` — Experiment Pipeline

`python -m pqc_iot run` executes these in order (`runner.py`):

| Step | File | Produces |
| :--- | :--- | :--- |
| Scenario 1: isolated operations | `micro.py` | timing per keygen / encaps / decaps / sign / verify, exact sizes |
| Scenario 2: authenticated handshakes | `handshake_bench.py` | bytes per flight, device + gateway compute time |
| Scenario 3: IoT network | `network_bench.py` | connection time, radio frames, energy, success rate; loss sweep |
| Device-tier guide | `guide.py` | RAM / flash / time / delivery checks per tier, recommendation |
| Figures + report | `plots.py`, `report.py` | `results/figures/*.png`, `results/REPORT.md` |

Supporting files: `config.py` (validated YAML loading), `stats.py` (mean / median / std / min / max / p95), `env.py` (software and hardware versions saved next to the data).
