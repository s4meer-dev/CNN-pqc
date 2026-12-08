"""Publication figures. One visual system: family = colour (fixed slots, validated for colour-blind
readers), thin bars with value labels, recessive axes, one measure per axis (never dual-axis)."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

FAMILY_COLORS = {"classical": "#257de0", "pqc": "#f47230", "hybrid": "#00b894"}
FAMILY_LABELS = {"classical": "Classical (RSA / ECC)", "pqc": "Post-quantum (ML-KEM / ML-DSA)",
                 "hybrid": "Hybrid (X25519 + ML-KEM)"}
TEXT, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
TIER_ORDER = ["legacy-112", "L1-128", "L3-192", "L5-256"]
OP_MARKERS = {"keygen": "o", "encaps": "s", "decaps": "^", "sign": "s", "verify": "^"}

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9, "axes.titlesize": 10.5, "axes.titleweight": "bold",
    "axes.titlelocation": "left", "axes.edgecolor": MUTED, "axes.labelcolor": MUTED, "xtick.color": MUTED,
    "ytick.color": TEXT, "axes.spines.top": False, "axes.spines.right": False, "figure.dpi": 150,
    "savefig.bbox": "tight", "savefig.facecolor": "white", "text.color": TEXT,
})


def _style(ax: plt.Axes, axis: str = "x") -> None:
    ax.grid(axis=axis, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.spines["left" if axis == "x" else "bottom"].set_visible(False)
    ax.tick_params(length=0)


def _family_legend(fig: plt.Figure, families: list[str]) -> None:
    handles = [Patch(color=FAMILY_COLORS[f], label=FAMILY_LABELS[f]) for f in FAMILY_COLORS if f in families]
    fig.legend(handles=handles, loc="lower center", ncol=len(handles), frameon=False,
               bbox_to_anchor=(0.5, -0.04))


def _hbars(ax: plt.Axes, labels: list[str], values: list[float], families: list[str], fmt: str) -> None:
    """Thin horizontal bars with a value label at each tip; NaN (no data) is labelled, not drawn."""
    y = list(range(len(labels)))
    clean = [0.0 if pd.isna(v) else float(v) for v in values]
    ax.barh(y, clean, height=0.62, color=[FAMILY_COLORS[f] for f in families], edgecolor="white", linewidth=1.5)
    ax.set_yticks(y, labels)
    if not ax.yaxis_inverted():  # shared y-axes: inverting twice would flip back
        ax.invert_yaxis()
    top = max(clean, default=0.0) or 1.0
    for i, (v, raw) in enumerate(zip(clean, values)):
        text = "no completion" if pd.isna(raw) else fmt.format(v)
        ax.text(v + top * 0.012, i, text, va="center", fontsize=8, color=TEXT)
    ax.set_xlim(0, top * 1.18)
    _style(ax)


def representative_profile(conn: pd.DataFrame) -> str:
    """The network profile used for headline numbers: most hops, then the lowest non-zero loss."""
    real = conn[~conn.ideal.astype(bool)].drop_duplicates("profile")
    if real.empty:
        return str(conn.profile.iloc[0])
    lossy = real[real.frame_loss > 0]
    pick = (lossy if not lossy.empty else real).sort_values(["hops", "frame_loss"], ascending=[False, True])
    return str(pick.profile.iloc[0])


def profile_label(name: str, hops: int, loss: float, ideal: bool) -> str:
    """Human-readable network profile name, e.g. '802.15.4 mesh, 3 hops, 2% loss'."""
    if ideal:
        return "Ideal link (compute only)"
    return f"802.15.4 mesh, {hops} hop{'s' if hops > 1 else ''}, {loss:.0%} loss"


def label_of(conn: pd.DataFrame, profile: str) -> str:
    r = conn[conn.profile == profile].iloc[0]
    return profile_label(profile, int(r.hops), float(r.frame_loss), bool(r.ideal))


def _ordered(df: pd.DataFrame) -> pd.DataFrame:
    key = df.security_tier.map(TIER_ORDER.index)
    return df.assign(_k=key).sort_values(["_k", "family"], kind="stable").drop(columns="_k")


def fig_sizes(sizes: pd.DataFrame, out: Path) -> Path:
    kem = _ordered(sizes[sizes.job == "kem"]).assign(wire=lambda d: d.public_key_bytes + d.ciphertext_bytes)
    sig = _ordered(sizes[sizes.job == "sig"])
    fig, (a, b) = plt.subplots(1, 2, figsize=(10, 4.6))
    _hbars(a, kem.algorithm.tolist(), kem.wire.tolist(), kem.family.tolist(), "{:,.0f}")
    a.set_title("Key sharing: public key + ciphertext (bytes)")
    _hbars(b, sig.algorithm.tolist(), sig.signature_bytes.tolist(), sig.family.tolist(), "{:,.0f}")
    b.set_title("Signatures: signature size (bytes)")
    _family_legend(fig, sizes.family.unique().tolist())
    return _save(fig, out / "1_sizes.png")


def fig_compute(micro: pd.DataFrame, out: Path) -> Path:
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.6), sharex=False)
    for ax, job, title in ((axes[0], "kem", "Key sharing"), (axes[1], "sig", "Signatures")):
        d = _ordered(micro[micro.job == job])
        algs = list(dict.fromkeys(d.algorithm))
        for _, r in d.iterrows():
            ax.scatter(r.us_median, algs.index(r.algorithm), marker=OP_MARKERS[r.operation], s=42,
                       color=FAMILY_COLORS[r.family], edgecolor="white", linewidth=1.2, zorder=3)
        ax.set_yticks(range(len(algs)), algs)
        ax.invert_yaxis()
        ax.set_xscale("log")
        ax.set_xlabel("median time per operation (microseconds, log scale)")
        ax.set_title(f"{title}: compute time on this machine")
        _style(ax)
        ops = list(dict.fromkeys(d.operation))
        ax.legend(handles=[Line2D([], [], marker=OP_MARKERS[o], ls="", color=MUTED, label=o) for o in ops],
                  frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.13), ncol=len(ops), fontsize=8)
    fig.subplots_adjust(wspace=0.45)
    handles = [Patch(color=FAMILY_COLORS[f], label=FAMILY_LABELS[f]) for f in FAMILY_COLORS
               if f in micro.family.unique()]
    fig.legend(handles=handles, loc="lower center", ncol=len(handles), frameon=False, bbox_to_anchor=(0.5, -0.1))
    return _save(fig, out / "2_compute.png")


def fig_handshake(hs: pd.DataFrame, conn: pd.DataFrame, profile: str, out: Path) -> Path:
    payload = hs.payload_bytes.min()
    h = _ordered(hs[hs.payload_bytes == payload])
    c = conn[(conn.payload_bytes == payload) & (conn.profile == profile)].set_index("suite").reindex(h.suite)
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.8), sharey=True)
    fam = h.family.tolist()
    _hbars(axes[0], h.suite.tolist(), (h.total_bytes / 1024).tolist(), fam, "{:.1f} KiB")
    axes[0].set_title("Bytes per handshake")
    _hbars(axes[1], h.suite.tolist(), c.frames_median.tolist(), fam, "{:.0f}")
    axes[1].set_title("Radio frames sent")
    _hbars(axes[2], h.suite.tolist(), c.energy_median_mj.tolist(), fam, "{:.1f} mJ")
    axes[2].set_title("Device radio energy")
    fig.suptitle(f"Cost of one handshake on an {label_of(conn, profile)}", x=0.01, ha="left",
                 fontweight="bold", fontsize=11, y=1.02)
    _family_legend(fig, fam)
    return _save(fig, out / "3_handshake_cost.png")


def fig_connection(conn: pd.DataFrame, hs: pd.DataFrame, out: Path) -> Path:
    payload = conn.payload_bytes.min()
    order = _ordered(hs[hs.payload_bytes == payload]).suite.tolist()
    profiles = list(dict.fromkeys(conn.profile))
    fig, axes = plt.subplots(1, len(profiles), figsize=(3.4 * len(profiles) + 1.5, 4.8), sharey=True)
    axes = [axes] if len(profiles) == 1 else list(axes)
    for ax, prof in zip(axes, profiles):
        d = conn[(conn.payload_bytes == payload) & (conn.profile == prof)].set_index("suite").reindex(order)
        d["family"] = d.family.fillna("classical")
        unit, scale = ("ms", 1.0) if not d.connection_median_ms.max() >= 1000 else ("s", 1e-3)
        _hbars(ax, order, (d.connection_median_ms * scale).tolist(), d.family.tolist(),
               "{:.2f}" if unit == "s" else "{:.1f}")
        ax.set_title(label_of(conn, prof), fontsize=9.5)
        ax.set_xlabel(f"median connection time ({unit})")
    fig.suptitle(f"Time to a secure session ({payload}-byte sensor reading)", x=0.01, ha="left",
                 fontweight="bold", fontsize=11)
    _family_legend(fig, conn.family.unique().tolist())
    return _save(fig, out / "4_connection_time.png")


def fig_loss(sweep: pd.DataFrame, out: Path) -> Path:
    fig, (a, b) = plt.subplots(1, 2, figsize=(12, 4.2), gridspec_kw={"width_ratios": [1.4, 1], "wspace": 0.25})
    for suite, d in sweep.groupby("suite", sort=False):
        d = d.sort_values("frame_loss")
        color = FAMILY_COLORS[d.family.iloc[0]]
        x = d.frame_loss * 100
        a.plot(x, d.connection_median_ms / 1e3, marker="o", ms=5, lw=2, color=color)
        b.plot(x, d.success_rate * 100, marker="o", ms=5, lw=2, color=color)
        a.annotate(suite, (x.iloc[-1], d.connection_median_ms.iloc[-1] / 1e3), xytext=(6, 0),
                   textcoords="offset points", va="center", fontsize=8, color=TEXT)
    a.set_title("Median connection time vs radio loss")
    a.set_ylabel("seconds")
    hops = int(sweep.hops.iloc[0])
    b.set_title("Handshakes completed (within CoAP retries)")
    b.set_ylabel("% of attempts")
    b.set_ylim(max(0.0, min(90.0, sweep.success_rate.min() * 100 - 5)), 101)
    for ax in (a, b):
        ax.set_xlabel(f"frame loss per hop (%), {hops}-hop 802.15.4 mesh")
        _style(ax, "y")
        ax.spines["left"].set_visible(True)
    a.set_xlim(right=sweep.frame_loss.max() * 100 * 1.85)
    _family_legend(fig, sweep.family.unique().tolist())
    return _save(fig, out / "5_loss_sensitivity.png")


def fig_device_ram(guide: pd.DataFrame, out: Path) -> Path | None:
    mcu = guide[guide.basis.fillna("").str.startswith("pqm4")].dropna(subset=["device_ram_bytes"])
    tiers = list(dict.fromkeys(mcu.tier))
    if not tiers:
        return None
    rows = mcu.groupby("tier").size().max()
    fig, axes = plt.subplots(1, len(tiers), figsize=(5.5 * len(tiers), 1.9 + 0.45 * rows), squeeze=False,
                             gridspec_kw={"wspace": 0.7})
    for ax, tier in zip(axes[0], tiers):
        d = mcu[mcu.tier == tier]
        _hbars(ax, d.suite.tolist(), (d.device_ram_bytes / 1024).tolist(), d.family.tolist(), "{:.1f} KiB")
        budget = d.ram_budget_bytes.iloc[0] / 1024
        ax.axvline(budget, color=TEXT, lw=1.2, ls=(0, (4, 3)))
        ax.set_xlim(0, max(budget, d.device_ram_bytes.max() / 1024) * 1.3)
        ax.set_title(f"{tier}\ndashed line = crypto RAM budget ({budget:g} KiB)", fontsize=9.5)
        ax.set_xlabel("device RAM needed for the handshake (KiB)")
    fig.suptitle("Does a full post-quantum handshake fit? (pqm4 Cortex-M4 measurements)", x=0.01, ha="left",
                 fontweight="bold", fontsize=11, y=1.12)
    return _save(fig, out / "6_device_ram.png")


def _save(fig: plt.Figure, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path)
    plt.close(fig)
    return path


def make_figures(sizes: pd.DataFrame, micro: pd.DataFrame, hs: pd.DataFrame, conn: pd.DataFrame,
                 sweep: pd.DataFrame, guide: pd.DataFrame, out: Path) -> list[Path]:
    figs = [fig_sizes(sizes, out), fig_compute(micro, out),
            fig_handshake(hs, conn, representative_profile(conn), out),
            fig_connection(conn, hs, out)]
    if not sweep.empty:
        figs.append(fig_loss(sweep, out))
    ram = fig_device_ram(guide, out)
    return figs + ([ram] if ram else [])
