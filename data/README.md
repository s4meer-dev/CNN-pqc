# `data/` — Measurements

Every file here is written by `python -m pqc_iot run`; nothing is edited by hand.

| Folder | Contents |
| :--- | :--- |
| `raw/` | One row per measurement: `micro_samples.csv` (each timed operation), `handshake_trials.csv` and `handshake_steps.csv` (each handshake and its step timings), `network_trials.csv` (each simulated connection) |
| `processed/` | Summaries used by the report: `sizes.csv`, `micro_summary.csv`, `handshake_summary.csv`, `connection_summary.csv`, `loss_sweep.csv`, `device_guide.csv` (every tier × suite check), and `environment.json` (machine, versions, backend) |
| `reference/` | `pqm4_cortex_m4.csv`: Cortex-M4 cycle, stack and code-size measurements from [pqm4](https://github.com/mupq/pqm4), pinned to a commit recorded in `pqm4_source.json`. Refresh with `python scripts/fetch_pqm4.py` |

Summaries give n, mean, median, standard deviation, min, max and p95.
