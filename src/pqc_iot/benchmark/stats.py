"""Descriptive statistics used everywhere: mean, median, std, min, max, p95."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np


def summarize(values: Sequence[float], prefix: str = "") -> dict[str, float]:
    if len(values) == 0:
        raise ValueError("cannot summarize an empty sample")
    arr = np.asarray(values, dtype=float)
    return {
        f"{prefix}n": int(arr.size),
        f"{prefix}mean": float(arr.mean()),
        f"{prefix}median": float(np.median(arr)),
        f"{prefix}std": float(arr.std(ddof=1)) if arr.size > 1 else 0.0,
        f"{prefix}min": float(arr.min()),
        f"{prefix}max": float(arr.max()),
        f"{prefix}p95": float(np.percentile(arr, 95)),
    }
