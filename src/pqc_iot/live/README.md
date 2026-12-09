# `live/` — The Live Presentation

Double-click `start_demo.bat` in the project folder, or run:

```powershell
python -m pqc_iot live
```

This opens `http://127.0.0.1:8765/`. Run `python -m pqc_iot run` once first: the page reads its results from `data/processed/`. For what to say while showing it, see [the presentation guide](../../../docs/08_PRESENTATION_GUIDE.md).

## The eight steps

| Step | What it shows | Where the numbers come from |
| :--- | :--- | :--- |
| Start, The problem | The question, and why today's algorithms must be replaced | Text |
| **Real keys** | The actual public key and signature bytes, today's vs post-quantum, at one type size | **Live:** made on request |
| **Live race** | Two handshakes crossing the same mesh: packets in flight, lost packets, a wall of every packet sent, timers | **Live:** real handshakes replayed through the seeded network simulator |
| Why, Bad signal, Devices, Our answer | Compute vs radio time, the loss sweep, the device-tier guide, conclusions | `data/processed/*.csv` |
| All results (`results.html`) | Every size, timing, network profile and device verdict | `data/processed/*.csv` |

The right arrow (or a presenter's clicker) drives everything; on interactive steps the first press runs the demo.

## Files

| File | Role |
| :--- | :--- |
| `session.py` | One live session: real handshake + traced simulation, as one timeline (JSON) |
| `keys.py` | Fresh public keys and signatures per security level (secret keys never leave it) |
| `bundle.py` | Reads the study's results; pre-runs the choices for the static copy |
| `server.py` | Local web server (127.0.0.1 only, standard library) and the static export |
| `static/index.html`, `story.css`, `story.js` | The presentation and its navigation |
| `static/race.js`, `scenes.js` | The race animation and the other steps |
| `static/results.html`, `app.js`, `app.css`, `charts.js` | The "all results" page |

## Options

```powershell
python -m pqc_iot live --backend liboqs --port 9000 --no-browser
```
```powershell
python -m pqc_iot live --export site
```

`--export` writes a self-contained static copy (pages, `results.json`, `presets.json` with a recorded race for every choice on the race step, and `keys.json`), which any static host can serve.
