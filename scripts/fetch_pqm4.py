"""Refresh data/reference/pqm4_cortex_m4.csv from the pqm4 project (github.com/mupq/pqm4).

pqm4 measures every NIST PQC scheme on a real ARM Cortex-M4 microcontroller (NUCLEO-L4R5ZI,
cycle counts at 24 MHz). We keep only ML-KEM / ML-DSA: cycles, stack (RAM) and code size.
pqm4 benchmark data is dual-licensed Apache-2.0 / CC0.

Usage:  python scripts/fetch_pqm4.py [commit-sha]
"""

from __future__ import annotations

import csv
import io
import json
import sys
import urllib.request
from datetime import date
from pathlib import Path

DEFAULT_COMMIT = "1e8dc49a41a51682a944db28d47ff71e6cc48696"
OUT_DIR = Path(__file__).resolve().parents[1] / "data" / "reference"
FIELDS = ["scheme", "implementation",
          "keygen_cycles", "op2_cycles", "op3_cycles",
          "keygen_stack_bytes", "op2_stack_bytes", "op3_stack_bytes", "code_bytes"]


def _is_target(scheme: str) -> bool:
    return scheme.startswith(("ml-kem-", "ml-dsa-"))


def parse(text: str) -> list[dict]:
    section, rows = None, {}
    for line in csv.reader(io.StringIO(text)):
        if not line or not line[0]:
            continue
        head = line[0]
        if head.endswith("Evaluation"):
            section = head.split()[0].lower()  # speed | memory | hashing | size
            continue
        scheme = head.split(" (")[0]
        if not _is_target(scheme) or len(line) < 5:
            continue
        rec = rows.setdefault((scheme, line[1]), {"scheme": scheme, "implementation": line[1]})
        if section == "speed":  # mean values sit in columns 2, 5, 8
            rec.update(keygen_cycles=int(line[2]), op2_cycles=int(line[5]), op3_cycles=int(line[8]))
        elif section == "memory":
            rec.update(keygen_stack_bytes=int(line[2]), op2_stack_bytes=int(line[3]), op3_stack_bytes=int(line[4]))
        elif section == "size":  # .text, .data, .bss, total
            rec.update(code_bytes=int(line[5]))
    complete = [r for r in rows.values() if all(k in r for k in FIELDS)]
    return sorted(complete, key=lambda r: (r["scheme"], r["implementation"]))


def main(commit: str = DEFAULT_COMMIT) -> None:
    url = f"https://raw.githubusercontent.com/mupq/pqm4/{commit}/benchmarks.csv"
    with urllib.request.urlopen(url, timeout=30) as resp:  # noqa: S310 - fixed https URL
        rows = parse(resp.read().decode("utf-8"))
    if not rows:
        raise SystemExit("no ML-KEM / ML-DSA rows found - has the pqm4 CSV format changed?")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with open(OUT_DIR / "pqm4_cortex_m4.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    meta = {
        "source": "https://github.com/mupq/pqm4", "commit": commit, "file": "benchmarks.csv",
        "fetched": date.today().isoformat(), "board": "NUCLEO-L4R5ZI (ARM Cortex-M4)",
        "cycle_clock_mhz": 24, "license": "Apache-2.0 OR CC0-1.0",
        "columns": {"op2": "encapsulation (KEM) / sign (DSA)", "op3": "decapsulation (KEM) / verify (DSA)",
                    "stack_bytes": "peak stack usage measured by pqm4", "code_bytes": "total .text+.data+.bss"},
    }
    (OUT_DIR / "pqm4_source.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {len(rows)} rows to {OUT_DIR / 'pqm4_cortex_m4.csv'}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_COMMIT)
