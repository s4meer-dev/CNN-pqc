"""Write results/REPORT.md: headline findings, figures, compact tables, device guide - all from the data."""

from __future__ import annotations

import os
from pathlib import Path

import pandas as pd

from .plots import label_of, representative_profile

L1_CLASSICAL, L1_PQC = "ECDH-P256 / ECDSA-P256", "ML-KEM-512 / ML-DSA-44"


def md_table(df: pd.DataFrame) -> str:
    cols = [str(c) for c in df.columns]
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join(" --- " for _ in cols) + "|"]
    lines += ["| " + " | ".join(str(v) for v in row) + " |" for row in df.itertuples(index=False)]
    return "\n".join(lines)


def _fmt(v: float, digits: int = 1) -> str:
    return "-" if pd.isna(v) else f"{v:,.{digits}f}"


def _op_us(micro: pd.DataFrame, alg: str, job: str, ops: list[str]) -> float | None:
    d = micro[(micro.algorithm == alg) & (micro.job == job) & micro.operation.isin(ops)]
    return float(d.us_median.sum()) if len(d) == len(ops) else None


def _ratio_phrase(a: float, b: float) -> str:
    """'3.2x faster' or '1.4x slower' for time a vs time b."""
    if a <= 0 or b <= 0:
        return "n/a"
    return f"{b / a:.1f}x faster" if a < b else f"{a / b:.1f}x slower"


def _size_headline(h: pd.DataFrame) -> str:
    pqc, ecc = h.loc[L1_PQC, "total_bytes"], h.loc[L1_CLASSICAL, "total_bytes"]
    return (f"**Size is the real cost.** A ~128-bit post-quantum handshake ({L1_PQC}) sends {pqc:,} B vs "
            f"{ecc:,} B for ECC (**{pqc / ecc:.1f}x more**).")


def _network_headline(conn: pd.DataFrame, payload: int) -> str | None:
    sub = conn[conn.payload_bytes == payload]
    if sub.empty:
        return None
    prof = representative_profile(sub)
    c = sub[sub.profile == prof].set_index("suite")
    if not {L1_CLASSICAL, L1_PQC} <= set(c.index):
        return None
    pqc, ecc = c.loc[L1_PQC], c.loc[L1_CLASSICAL]
    if pd.isna(pqc.connection_median_ms) or pd.isna(ecc.connection_median_ms):
        return None
    label = label_of(sub, prof)
    article = "an" if label[0] in "8AEIOU" else "a"
    text = (f"**On {article} {label}** a secure session takes {pqc.connection_median_ms / 1e3:.2f} s with PQC "
            f"vs {ecc.connection_median_ms / 1e3:.2f} s with ECC, and costs the device "
            f"{pqc.energy_median_mj:.1f} mJ vs {ecc.energy_median_mj:.1f} mJ of radio energy")
    if pqc.network_median_ms > pqc.compute_median_ms:
        share = pqc.network_median_ms / pqc.connection_median_ms
        pct = ">99%" if share > 0.99 else f"{share:.0%}"
        text += f" - the network is {pct} of the PQC session time, not the CPU"
    return text + "."


def headlines(micro: pd.DataFrame, hs: pd.DataFrame, conn: pd.DataFrame) -> list[str]:
    """Key findings, each stated only when the data supports it."""
    out: list[str] = []
    p = int(hs.payload_bytes.min())
    h = hs[hs.payload_bytes == p].set_index("suite")
    has_l1 = {L1_CLASSICAL, L1_PQC} <= set(h.index)
    if has_l1:
        out.append(_size_headline(h))
        net = _network_headline(conn, p)
        if net:
            out.append(net)
    mlkem = _op_us(micro, "ML-KEM-512", "kem", ["encaps", "decaps"])
    ecdh = _op_us(micro, "ECDH-P256", "kem", ["encaps", "decaps"])
    rsa_name = "RSA-3072" if _op_us(micro, "RSA-3072", "kem", ["encaps", "decaps"]) else "RSA-2048"
    rsa = _op_us(micro, rsa_name, "kem", ["encaps", "decaps"])
    if mlkem and ecdh:
        verb = "ML-KEM is fast." if mlkem < ecdh else "ML-KEM timing."
        tail = f" and {_ratio_phrase(mlkem, rsa)} than {rsa_name}" if rsa else ""
        out.append(f"**{verb}** ML-KEM-512 encaps + decaps take {mlkem:.0f} us - "
                   f"{_ratio_phrase(mlkem, ecdh)} than ECDH P-256{tail} on the same machine.")
    if has_l1:
        pqc_ms, ecc_ms = h.loc[L1_PQC, "compute_ms"], h.loc[L1_CLASSICAL, "compute_ms"]
        out.append(f"**Whole-handshake crypto on this host:** {pqc_ms:.1f} ms (PQC) vs {ecc_ms:.1f} ms (ECC) - "
                   f"PQC is {_ratio_phrase(pqc_ms, ecc_ms)}.")
    return out


def _tables(sizes: pd.DataFrame, micro: pd.DataFrame, hs: pd.DataFrame, conn: pd.DataFrame) -> list[str]:
    s = sizes.assign(**{c: sizes[c].map(lambda v: "-" if pd.isna(v) else f"{int(v):,}")
                        for c in ["public_key_bytes", "secret_key_bytes", "ciphertext_bytes", "signature_bytes"]})
    size_tbl = s[["algorithm", "job", "security_tier", "quantum_safe", "public_key_bytes", "secret_key_bytes",
                  "ciphertext_bytes", "signature_bytes"]]
    piv = micro.pivot_table(index=["algorithm", "job"], columns="operation", values="us_median", sort=False)
    piv = piv.reset_index().fillna(float("nan"))
    for c in piv.columns[2:]:
        piv[c] = piv[c].map(_fmt)
    p = hs.payload_bytes.min()
    h = hs[hs.payload_bytes == p][["suite", "security_tier", "quantum_safe", "f2_bytes", "f3_bytes", "total_bytes",
                                   "device_ms", "gateway_ms"]].copy()
    for c in ["device_ms", "gateway_ms"]:
        h[c] = h[c].map(lambda v: _fmt(v, 2))
    cp = conn[conn.payload_bytes == p].pivot_table(index="suite", columns="profile",
                                                   values="connection_median_ms", sort=False)
    cp = cp.reindex(h.suite).reset_index()
    for c in cp.columns[1:]:
        cp[c] = cp[c].map(lambda v: _fmt(v, 1))
    return [
        "### Sizes on the wire (bytes)", md_table(size_tbl),
        "### Compute time, median microseconds per operation", md_table(piv),
        f"### Handshake ({p}-byte sensor reading)", md_table(h),
        "### Median connection time (ms) by network profile", md_table(cp),
    ]


def write_report(path: Path, env: dict, sizes: pd.DataFrame, micro: pd.DataFrame, hs: pd.DataFrame,
                 conn: pd.DataFrame, sweep: pd.DataFrame, guide: pd.DataFrame, recs: list[dict],
                 figures: list[Path]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    rec_tbl = pd.DataFrame(recs)[["tier", "example", "recommendation", "why"]]
    parts = [
        "# Results: classical vs post-quantum cryptography for IoT",
        f"_Generated {env['timestamp_utc']} on {env['os']}, Python {env['python']}, {env['openssl']}, "
        f"PQC backend **{env['pqc_backend']}**. Config: `{env['config']}`. Regenerate with "
        "`python -m pqc_iot run`._",
    ]
    if env["pqc_backend"] == "pqcrypto":
        parts.append("> **Note:** these PQC timings come from the `pqcrypto` wheel, whose ML-DSA signing is ~70x "
                     "slower than liboqs on the same CPU. Sizes, network and device-guide results are unaffected, "
                     "but for compute-speed claims rerun with `--backend liboqs` (Linux/WSL).")
    parts += [
        "## Key findings", "\n".join(f"{i}. {t}" for i, t in enumerate(headlines(micro, hs, conn), 1)),
        "## IoT device-tier selection guide", md_table(rec_tbl),
        "Full per-suite checks: [`data/processed/device_guide.csv`](../data/processed/device_guide.csv).",
        "## Figures",
    ]
    parts += [f"![{f.stem}]({os.path.relpath(f, path.parent).replace(os.sep, '/')})" for f in figures]
    parts += ["## Tables"] + _tables(sizes, micro, hs, conn)
    parts += [
        "## How to read these numbers",
        "- **Host timings** are this machine, single thread, native C (OpenSSL for classical; PQClean or liboqs "
        "for PQC). Absolute values differ on other CPUs; ratios are what transfer.",
        "- **Microcontroller costs** (guide, figure 6) come from pqm4's measurements on a real ARM Cortex-M4 "
        "(github.com/mupq/pqm4, commit pinned in `data/reference/pqm4_source.json`), scaled by clock speed.",
        "- **Network times** come from the IEEE 802.15.4 / 6LoWPAN / CoAP simulator in `src/pqc_iot/network_sim` "
        "(byte-exact framing, CSMA timing, MAC retries, CoAP retransmissions; see `docs/07_IMPLEMENTATION_NOTES.md`).",
        "- Raw per-trial data for everything is in `data/raw/`, summaries in `data/processed/`.",
    ]
    path.write_text("\n\n".join(parts) + "\n", encoding="utf-8")
    return path
