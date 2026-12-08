"""IoT device-tier selection guide, computed from measurements (not opinions).

Microcontroller tiers use real Cortex-M4 cycle counts, stack usage and code size from pqm4
(data/reference/pqm4_cortex_m4.csv); gateway-class tiers use this machine's measured timings.

Device RAM need = peak stack of the heaviest device operation + every buffer the device holds at the
same time during the handshake: its own signing key and certificate, the CA public key, the gateway's
certificate and signature, the KEM public key and ciphertext, its own signature and the session secret.
The transcript is assumed to be hashed incrementally (not buffered) - so this is a lower bound.
Energy = radio energy (simulated) + MCU energy (device compute time x the tier's active CPU power).
Not counted on the MCU: SHA-256 / HKDF / AES-GCM over the transcript (small next to ML-DSA).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from pqc_iot.benchmark.config import DevicesConfig, DeviceTier
from pqc_iot.handshake import CERT_ID_BYTES

PQM4_CSV = Path(__file__).resolve().parents[3] / "data" / "reference" / "pqm4_cortex_m4.csv"
_IMPL = {"stack": ("m4fstack", "m4fstack"), "speed": ("m4fspeed", "m4f"), "clean": ("clean", "clean")}
MIN_SUCCESS_RATE = 0.95
SESSION_SECRET = 32


@dataclass(frozen=True)
class McuCost:
    device_cycles: int
    stack_bytes: int
    code_bytes: int
    kem_only_stack: int
    kem_code_bytes: int


def load_pqm4(path: Path = PQM4_CSV) -> pd.DataFrame:
    if not path.is_file():
        raise FileNotFoundError(f"{path} missing - run: python scripts/fetch_pqm4.py")
    return pd.read_csv(path).set_index(["scheme", "implementation"])


def mcu_cost(kem: str, sig: str, impl: str, pqm4: pd.DataFrame) -> McuCost | None:
    """Device-side cost on a Cortex-M4 (encaps + 2x verify + sign), or None if pqm4 lacks the pair."""
    kem_impl, sig_impl = _IMPL[impl]
    try:
        k = pqm4.loc[(kem.lower(), kem_impl)]
        s = pqm4.loc[(sig.lower(), sig_impl)]
    except KeyError:
        return None
    cycles = int(k.op2_cycles + 2 * s.op3_cycles + s.op2_cycles)
    stack = int(max(k.op2_stack_bytes, s.op3_stack_bytes, s.op2_stack_bytes))
    return McuCost(cycles, stack, int(k.code_bytes + s.code_bytes), int(k.op2_stack_bytes), int(k.code_bytes))


def _size(sizes: pd.DataFrame, alg: str, job: str, col: str) -> int:
    match = sizes[(sizes.algorithm == alg) & (sizes.job == job)]
    if match.empty:
        raise KeyError(f"no size data for {alg} ({job}); add it to the micro benchmark lists")
    return int(match[col].iloc[0])


def handshake_state_bytes(kem: str, sig: str, sizes: pd.DataFrame) -> tuple[int, int]:
    """(full handshake state, key-sharing-only state) the device must hold at once, in bytes."""
    kem_pk, kem_ct = _size(sizes, kem, "kem", "public_key_bytes"), _size(sizes, kem, "kem", "ciphertext_bytes")
    sig_pk, sig_len = _size(sizes, sig, "sig", "public_key_bytes"), _size(sizes, sig, "sig", "signature_bytes")
    cert = CERT_ID_BYTES + sig_pk + sig_len
    full = (_size(sizes, sig, "sig", "secret_key_bytes") + cert  # own key + own certificate
            + sig_pk  # CA public key
            + cert + sig_len  # gateway certificate + gateway signature
            + kem_pk + kem_ct + sig_len + SESSION_SECRET)  # key share + own signature + session secret
    return full, kem_pk + kem_ct + SESSION_SECRET


def _device_cost(tier: DeviceTier, suite: pd.Series, pqm4: pd.DataFrame, state: int, kem_state: int
                 ) -> dict | None:
    if tier.pqm4_impl is None:
        return {"basis": "measured on this machine", "device_s": suite.device_ms / 1e3, "ram": state,
                "code": 0, "kem_ram": kem_state, "kem_code": 0}
    cost = mcu_cost(suite.kem, suite.sig, tier.pqm4_impl, pqm4)
    if cost is None:
        return None
    return {"basis": f"pqm4 Cortex-M4 @ {tier.clock_mhz:g} MHz", "device_s": cost.device_cycles / (tier.clock_mhz * 1e6),
            "ram": cost.stack_bytes + state, "code": cost.code_bytes,
            "kem_ram": cost.kem_only_stack + kem_state, "kem_code": cost.kem_code_bytes}


def _evaluate(tier: DeviceTier, suite: pd.Series, sizes: pd.DataFrame, conn: pd.DataFrame,
              pqm4: pd.DataFrame, cfg: DevicesConfig) -> dict:
    row = {"tier": tier.name, "suite": suite.suite, "family": suite.family, "security_tier": suite.security_tier,
           "nist_level": int(suite.nist_level)}
    net = conn[(conn.suite == suite.suite) & (conn.profile == tier.link)]
    if net.empty:
        return {**row, "verdict": "n/a", "reason": f"no network results for link {tier.link}"}
    net = net.iloc[0]
    state, kem_state = handshake_state_bytes(suite.kem, suite.sig, sizes)
    dev = _device_cost(tier, suite, pqm4, state, kem_state)
    if dev is None:
        return {**row, "verdict": "n/a", "reason": "no Cortex-M4 data (pqm4 covers ML-KEM/ML-DSA only)"}
    ram_budget = tier.ram_kib * 1024 * cfg.crypto_ram_fraction
    flash_budget = tier.flash_kib * 1024 * cfg.crypto_ram_fraction
    handshake_s = dev["device_s"] + suite.gateway_ms / 1e3 + net.network_median_ms / 1e3
    cpu_mj = dev["device_s"] * (tier.cpu_mw or 0.0)
    checks = {
        "RAM": dev["ram"] <= ram_budget, "flash": dev["code"] <= flash_budget,
        "time": handshake_s <= cfg.max_handshake_seconds, "delivery": net.success_rate >= MIN_SUCCESS_RATE,
        "security level": suite.nist_level >= tier.min_level,
    }
    failed = [k for k, ok in checks.items() if not ok]
    kem_fits = (dev["kem_ram"] <= ram_budget and dev["kem_code"] <= flash_budget
                and suite.nist_level >= tier.min_level)
    row.update(basis=dev["basis"], device_compute_s=dev["device_s"], handshake_s=handshake_s,
               device_ram_bytes=dev["ram"], ram_budget_bytes=ram_budget, code_bytes=dev["code"],
               radio_mj=net.energy_median_mj, cpu_mj=cpu_mj, energy_mj=net.energy_median_mj + cpu_mj,
               success_rate=net.success_rate, kem_only_fits=kem_fits,
               verdict="fits" if not failed else "no",
               reason="all checks pass" if not failed else "fails: " + ", ".join(failed))
    return row


def build_guide(sizes: pd.DataFrame, handshake_summary: pd.DataFrame, connection_summary: pd.DataFrame,
                cfg: DevicesConfig, pqm4: pd.DataFrame | None = None) -> tuple[pd.DataFrame, list[dict]]:
    """Return (one row per tier x quantum-safe suite, one recommendation per tier)."""
    pqm4 = load_pqm4() if pqm4 is None else pqm4
    payload = handshake_summary.payload_bytes.min()
    suites = handshake_summary[(handshake_summary.payload_bytes == payload) & handshake_summary.quantum_safe]
    conn = connection_summary[connection_summary.payload_bytes == payload]
    rows = [_evaluate(t, s, sizes, conn, pqm4, cfg) for t in cfg.tiers for _, s in suites.iterrows()]
    guide = pd.DataFrame(rows, columns=None if rows else ["tier", "suite", "verdict", "reason"])
    for col in ("kem_only_fits", "verdict", "reason"):
        if col not in guide:
            guide[col] = pd.NA
    return guide, [_recommend(t, guide[guide.tier == t.name]) for t in cfg.tiers]


def _fmt_time(seconds: float) -> str:
    return f"{seconds:.2f} s" if seconds >= 1 else f"{seconds * 1e3:.1f} ms"


def _recommend(tier: DeviceTier, rows: pd.DataFrame) -> dict:
    base = {"tier": tier.name, "example": tier.example}
    fits = rows[rows.verdict == "fits"].sort_values("handshake_s")
    if not fits.empty:
        best = fits.iloc[0]
        energy = f", {best.energy_mj:.1f} mJ device energy" if best.energy_mj > 0 else ""
        return {**base, "recommendation": best.suite,
                "why": f"fastest suite that fits: {_fmt_time(best.handshake_s)} handshake, "
                       f"{best.device_ram_bytes / 1024:.1f} KiB RAM{energy}",
                "alternatives": ", ".join(fits.suite.iloc[1:3]) or "none"}
    evaluable = rows[rows.verdict.isin(["fits", "no"])]
    reasons = "; ".join(sorted(set(evaluable.reason.str.replace("fails: ", "", regex=False)))) or "no data"
    kem_ok = evaluable[evaluable.kem_only_fits.fillna(False).astype(bool)]
    if not kem_ok.empty:
        kem = kem_ok.sort_values("nist_level").iloc[0].suite.split("/")[0].strip()
        return {**base, "recommendation": f"{kem} key sharing only",
                "why": f"no full post-quantum handshake fits (fails: {reasons}); use ML-KEM for key sharing and "
                       "authenticate with pre-shared symmetric keys or let the gateway sign",
                "alternatives": "gateway offloading"}
    return {**base, "recommendation": "gateway offloading / pre-shared keys",
            "why": f"no evaluated quantum-safe option fits (fails: {reasons})", "alternatives": "none"}
