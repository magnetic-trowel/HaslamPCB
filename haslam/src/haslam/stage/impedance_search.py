# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Circulating-mode frequencies of a source and capacitor bank, added to a sweep so narrow impedance peaks are
sampled."""
import numpy as np


def with_modes(hz, series):
    """Add lossless circulating-mode frequencies to a positive sweep.

    Diagonal external L only. The eliminated source current makes the
    source inductance a common term in all circulating modes. These samples
    can expose narrow peaks. Loss shifts the true extrema.
    """
    from scipy.linalg import eigvalsh

    grid = np.asarray(hz, float)
    if grid.ndim != 1 or not grid.size or not np.isfinite(grid).all() or min(grid) <= 0:
        raise ValueError("invalid sweep")
    if (
        len(series) < 2
        or series[0][2] is not None
        or any(not 0 < l < np.inf for _, l, _ in series)
        or any(c is None or not 0 < c < np.inf for _, _, c in series[1:])
    ):
        raise ValueError("missing reactive data")
    l = np.diag([v[1] for v in series[1:]]) + series[0][1]
    c = np.diag([1 / v[2] for v in series[1:]])
    modes = np.sqrt(eigvalsh(c, l)) / (2 * np.pi)
    return np.unique(np.r_[grid, modes[(modes >= grid.min()) & (modes <= grid.max())]])
