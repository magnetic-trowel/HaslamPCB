# SPDX-License-Identifier: GPL-3.0-or-later
"""Necessary RMS capacity on island bridges, before any contact fit."""
from collections import defaultdict

import numpy as np

from haslam.route.critical_physics import via_current
from .barrel_audit import _bridges, _inputs


def bundle_flows(loads, spans):
    """Collapse parallel barrels, preserving physical IDs and column signs.

    Each row of loads is one balanced unit pattern on common island indices.
    Returns an oriented transfer for the *total* current crossing each bridge.
    """
    loads = np.asarray(loads)
    if (loads.ndim != 2 or not loads.size or np.iscomplexobj(loads)
            or not np.isfinite(loads).all() or len({s.key for s in spans}) != len(spans)):
        raise ValueError("missing physical basis")
    groups = defaultdict(list)
    for s in spans:
        if not 0 <= min(s.a, s.b) <= max(s.a, s.b) < loads.shape[1]:
            raise ValueError("invalid island")
        groups[tuple(sorted((s.a, s.b)))].append(s)
    reps = [group[0] for group in groups.values()]
    forced = [_bridges(row, reps) for row in loads.astype(float)]
    return {tuple(s.key for s in group): np.array([x[group[0].key] for x in forced])
            for group in groups.values() if group[0].key in forced[0]}


def floor_amps(transfer, case):
    """Sharp per-cut lower bound allowing arbitrary complex source splits.

    Columns follow port_moves.solve. If two source coefficients differ,
    unconstrained sharing can null the AC on this cut. Otherwise KCL
    fixes it exactly, even in the presence of a separate winding ripple.
    """
    t = np.asarray(transfer)
    dc, pulse, z, fixed = map(np.asarray, case)
    if (z.ndim != 2 or not z.size or t.ndim != 1 or len(t) < z.shape[1]
            or np.iscomplexobj(dc) or np.iscomplexobj(t) or dc.shape != t.shape
            or pulse.shape != (len(z),) or fixed.shape != (len(z), len(t)-z.shape[1])
            or not all(np.isfinite(x).all() for x in [t, dc, pulse, z, fixed])):
        raise ValueError("inconsistent cut excitation")
    m = z.shape[1]
    determined = bool(np.all(t[:m] == t[0]))
    ac = np.linalg.norm(t[0]*pulse + fixed @ t[m:]) if determined else 0.
    return float(np.hypot(dc @ t, ac)), determined


def screen(board, fills, net, patterns, cases, *, rise=10.):
    """Use explicit per-column ref.pin injections on one refilled conductor.

    Rebuild after any change in copper, terminals, hole geometry or demand.
    A family can share a result only with invariant island and drive mappings.
    """
    cases = tuple(cases)
    if not cases or not 0 < rise < np.inf:
        raise ValueError("missing current cases or rise")
    columns = []
    edges = None
    for pattern in patterns:
        _, _, _, _, loads, spans, _ = _inputs(board, fills, net, pattern)
        if edges is not None and spans != edges:
            raise ValueError("unmatched island basis")
        edges = spans
        columns.append(loads)
    if not columns:
        raise ValueError("missing patterns")
    limits = {s.key: via_current(s.drill, dT=rise) for s in edges}
    for case in cases:
        floor_amps(np.zeros(len(columns)), case)
    rows = []
    for group, transfer in bundle_flows(columns, edges).items():
        capacity = sum(limits[k] for k in group)
        checks = [floor_amps(transfer, case) for case in cases]
        peak = max(x for x, _ in checks)
        rows.append(dict(spans=group, floor_A=peak, capacity_A=capacity,
                         fixed_ac=[b for _, b in checks], excess_A=max(0., peak-capacity)))
    return dict(net=net, bridges=rows, reject=any(x['excess_A'] > 1e-9 for x in rows),
                verified=False)
