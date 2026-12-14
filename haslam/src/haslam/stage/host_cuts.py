# SPDX-License-Identifier: GPL-3.0-or-later
"""Reject a family of DC demand splits using common forced barrel cuts."""

import numpy as np
from scipy.optimize import linprog


def bound(transfer, capacity):
    """Rows are oriented cuts, columns are explicit demand corners in amps.

    For any convex mix x and signed witness w with ||w||_1 <= 1,
    max(abs(A @ x)) >= w @ A @ x >= min(w @ A), with A in utilization.
    Only the recomputed witness can reject. A small lower bound proves
    nothing about actual sharing. No AC or heat inference.
    """
    if np.iscomplexobj(transfer) or np.iscomplexobj(capacity):
        raise ValueError("real DC corners required")
    a = np.asarray(transfer, dtype=float)
    c = np.asarray(capacity, dtype=float)
    if (
        a.ndim != 2
        or not a.size
        or c.shape != (len(a),)
        or not np.isfinite(a).all()
        or not np.isfinite(c).all()
        or min(c) <= 0
    ):
        raise ValueError("invalid cuts")
    with np.errstate(over="raise", invalid="raise"):
        a = a / c[:, None]
    n, k = a.shape
    # Maximize the smallest signed weighted utilization across all corners.
    result = linprog(
        np.r_[np.zeros(2 * n), -1.0],
        A_ub=np.vstack([np.c_[-a.T, a.T, np.ones(k)], np.r_[np.ones(2 * n), 0.0]]),
        b_ub=np.r_[np.zeros(k), 1.0],
        method="highs",
    )
    if not result.success:
        raise ValueError("unresolved cut bound")
    w = result.x[:n] - result.x[n : 2 * n]
    w /= max(1.0, np.linalg.norm(w, 1))
    projection = w @ a
    if not np.isfinite(projection).all():
        raise ValueError("invalid cut projection")
    floor = max(0.0, float(min(projection)))
    # Stay conservative near the threshold and under large cancellations.
    tolerance = max(1e-9, 32 * np.finfo(float).eps * n * float(np.abs(a).max()))
    return dict(
        lower_util=floor,
        reject=floor > 1 + tolerance,
        weights=w.tolist(),
        projection=projection.tolist(),
        verified=False,
    )


def screen(board, fills, net, corners, *, inputs, bundle_flows, rise=10.0):
    """Inject Stage 03 barrel_audit._inputs and port_cuts.bundle_flows.

    Use one immutable refill and balanced physical ref.pin maps at actual
    demand. The caller owns the convex hull and its coverage of the load.
    """
    from haslam.route.critical_physics import via_current

    if not 0 < rise < np.inf:
        raise ValueError("invalid rise")
    columns = []
    contact_maps = []
    edges = None
    for corner in corners:
        _, _, _, _, loads, spans, _ = inputs(board, fills, net, corner)
        if edges is not None and spans != edges:
            raise ValueError("changed cut basis")
        contact_maps.append(dict(corner))
        columns.append(loads)
        edges = spans
    if not columns:
        raise ValueError("missing demand")
    rows = bundle_flows(columns, edges)
    if not rows:
        return dict(verified=False, reject=False, reason="no forced cuts")
    limits = {s.key: via_current(s.drill, dT=rise) for s in edges}
    capacities = [sum(limits[j] for j in group) for group in rows]
    return dict(
        bound(list(rows.values()), capacities),
        spans=list(rows),
        rise_K=rise,
        net=net,
        corners=contact_maps,
        original_mm={s.uid: s.drill for s in edges},
        capacity_A=capacities,
        transfer_A=np.asarray(list(rows.values())).tolist(),
    )
