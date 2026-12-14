# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""External series R-L-C branch impedances (ohm) of the source and capacitors at positive frequencies."""
import numpy as np


def impedances(hz, series):
    """Per-branch external R, L, C in ohm, H, F. Use None for no series C."""
    f = np.asarray(hz, float)
    if f.ndim != 1 or not len(f) or not np.isfinite(f).all() or np.any(f <= 0):
        raise ValueError("invalid frequencies")
    z = 2j*np.pi*f
    columns = []
    for r, l, c in series:
        if not (0 <= r < np.inf and 0 <= l < np.inf and (c is None or 0 < c < np.inf)):
            raise ValueError("passive branches required")
        columns.append(r + z*l + (0 if c is None else 1/(z*c)))
    return np.column_stack(columns)
