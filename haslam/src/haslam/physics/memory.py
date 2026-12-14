# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""How much memory a mesh may plan for, and the coarsest pitch that fits: no fixed cell, node or section caps.

A solver keeps its full resolution wherever the machine can hold it. `plan_bytes()` is the share of the memory
available to this process now that a solve may plan for (haslam.excite.hotloop._available_bytes: the host's
MemAvailable, the cgroup's hard limit less its use, the address-space limit less its size; WINDOW_HEADROOM of it,
the rest left to the allocator and the process). Each solver estimates its own peak from its size before it
allocates (its own measured per-node constant), and only where that is over the plan does it coarsen (`fit`) or
refuse, and it records why (`Coarsened`).
"""
from __future__ import annotations

import math


def plan_bytes():
    """Bytes a solve may plan for now, or None where no limit is readable (then nothing is coarsened)."""
    from haslam.excite.hotloop import WINDOW_HEADROOM, _available_bytes
    a = _available_bytes()
    return None if a is None else WINDOW_HEADROOM * a


def nlogn(n):
    n = max(float(n), 2.0)
    return n * math.log2(n)


def fit(pitch, estimate, *, available=None, step=2 ** 0.25):
    """(pitch, note) the finest pitch from `pitch` up whose estimate(pitch) bytes fit in the memory available
    (plan_bytes() when not given): `pitch` itself and note None when it fits or no limit is readable, else the pitch
    grown by `step` until it fits (a mesh's size falls as its pitch squared, so a quarter-octave step lands within
    about 19 % of the finest fitting pitch) and a note saying what was requested, estimated and available."""
    available = plan_bytes() if available is None else available
    need = estimate(pitch)
    if available is None or need <= available:
        return pitch, None
    p = pitch
    while estimate(p) > available:
        p *= step
    return p, dict(requested_mm=pitch, pitch_mm=p, estimated_bytes=float(need), available_bytes=float(available),
                   reason=f"the mesh at {pitch:g} mm needs about {need / 1e9:.3g} GB, {available / 1e9:.3g} GB "
                          f"available: coarsened to {p:.4g} mm")


def refuse_over(need, what, available=None):
    """A note (str) when `need` bytes are over the memory available for `what`, else None."""
    available = plan_bytes() if available is None else available
    if available is not None and need > available:
        return f"{what} needs about {need / 1e9:.3g} GB, {available / 1e9:.3g} GB available"
    return None
