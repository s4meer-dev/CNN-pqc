# `live/` — The Live Simulation View

```powershell
python -m pqc_iot live
```

This opens a page in your browser at `http://127.0.0.1:8765/`. Run `python -m pqc_iot run` once first: the page reads its results from `data/processed/`.

## What you see

| Section | What it shows | Where the numbers come from |
| :--- | :--- | :--- |
| Key figures | Bytes, session time, radio energy, ML-KEM speed | `data/processed/*.csv` |
| **Race two handshakes** | Two handshakes crossing the same mesh, frame by frame: data frames, CoAP acks, lost frames, MAC retries, CoAP resends, and crypto running on each node | **Live:** each Run does a real handshake on this computer and replays it through the seeded network simulator |
| What the messages carry | Each flight split into nonce, public key, certificate, signature, ciphertext; per-step crypto times | The same live run |
| Results bands | Sizes, compute per operation, time to a secure session, loss sweep, device-tier guide | `data/processed/*.csv` |

Same settings and seed give the same radio events every time. Crypto times are measured fresh on every run.

## Files

| File | Role |
| :--- | :--- |
| `session.py` | One live session: real handshake + traced simulation, as one timeline (JSON) |
| `bundle.py` | Reads the study's results; pre-runs the preset races for the static copy |
| `server.py` | Local web server (127.0.0.1 only, standard library) and the static export |
| `static/` | The page: `index.html`, `app.css`, `race.js` (animation), `charts.js`, `app.js` |

## Options

```powershell
python -m pqc_iot live --backend liboqs --port 9000 --no-browser
```
```powershell
python -m pqc_iot live --export site
```

`--export` writes a self-contained static copy (page, `results.json`, and `presets.json` with recorded races for three preset networks), which any static host can serve. In that copy the race offers the presets only; the server version accepts any suite, hop count (1–6), loss (0–30%), sensor reading size and seed.
