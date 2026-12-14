# SPDX-License-Identifier: GPL-3.0-or-later
"""Remaining dissipation for a specified spatial heat distribution."""

import math

import numpy as np

from haslam import materials
from haslam.excite import heat
from haslam.route.critical_modules import DT_MAX_K


def headroom(scene, board_W, junction_W, *, rise=DT_MAX_K):
    """All cells and junctions compete. Incremental sources are fixed watts.

    Existing powers may have linear temperature feedback. The input heat pattern
    must be incremental and absent from the baseline. For example use the two
    arrays returned by contact_heat.partition on a host excluding that sheet.
    """
    b = np.asarray(board_W, float)
    p = np.asarray(junction_W, float)
    if (
        scene.isolated
        or scene.missing
        or scene.unknown
        or scene.plan.get("shortfalls")
        or any(row["state"] != "nominal" for row in scene.rows)
    ):
        raise ValueError("need a resolved host background")
    if (
        not math.isfinite(rise)
        or rise <= 0
        or b.shape != scene.q.shape
        or p.shape != scene.p.shape
        or not all(np.isfinite(x).all() and (x >= 0).all() for x in (b, p))
        or b[:, ~scene.grid.active].any()
    ):
        raise ValueError("invalid incremental heat")
    watt = float(b.sum() + p.sum())
    if not math.isfinite(watt) or watt <= 0:
        raise ValueError("need positive incremental watts")
    network = scene._network()
    amb = scene.plan["ambient"]
    a0 = 1 + materials.ALPHA_CU * (amb - materials.T_REF_C)

    background = scene.bypass_heat

    def solve(scale):
        fixed = scale * b
        if background is not None:
            fixed += background
        t, j, q, w, status = heat.etc_solve(
            network,
            fixed,
            scene.q,
            a0,
            scene.temps,
            pj=scene.p + scale * p,
            s=scene.s,
            tol=1e-7,
        )
        if not status["converged"] or not (
            np.isfinite(t).all() and np.isfinite(j).all()
        ):
            raise ArithmeticError("unstable thermal model")
        cooled = scene.plan["h"] * (scene.grid.pitch * 1e-3) ** 2 * (t[0] + t[-1]).sum()
        cooled += sum(
            (g * (t[k] - temp)).sum() for (k, g), temp in zip(scene.sinks, scene.temps)
        )
        cooled += sum(row[2] * v for row, v in zip(scene.junctions, j))
        if not math.isclose(
            cooled, q.sum() + w.sum() + fixed.sum(), rel_tol=1e-6, abs_tol=1e-8
        ):
            raise ArithmeticError("incremental heat mismatch")
        return np.r_[t[:, scene.grid.active].ravel(), j]

    t0 = solve(0.0)
    # The nonlinear peak can move. The field and every junction are affine
    # while current distribution, thermal conductances and slopes stay fixed.
    response = solve(1.0 / watt) - t0
    count = len(t0) - len(scene.refs)
    limit = np.r_[
        np.full(count, rise),
        [scene.plan["parts"][ref]["limit_C"] - amb for ref in scene.refs],
    ]
    slack = limit - t0
    if np.min(slack) < 0:
        return {"state": "baseline_exceeds", "verified": False, "additional_W": 0.0}
    ceilings = np.divide(
        slack, response, out=np.full_like(slack, np.inf), where=response > 0
    )
    i = int(ceilings.argmin())
    cap = float(ceilings[i])
    if not math.isfinite(cap):
        raise ArithmeticError("no finite boundary")
    edge = solve(cap / watt)
    if abs(float(np.max(edge - limit))) > 1e-4:
        raise ArithmeticError("boundary replay failed")
    if i < count:
        layer, offset = divmod(i, int(scene.grid.active.sum()))
        y, x = np.argwhere(scene.grid.active)[offset]
        g = scene.grid
        target = {
            "layer": g.names[layer],
            "xy_mm": [
                float(g.x0 + (x + 0.5) * g.pitch),
                float(g.y0 + (y + 0.5) * g.pitch),
            ],
        }
    else:
        target = {"package": scene.refs[i - count]}
    return {
        "state": "conditional",
        "verified": False,
        "additional_W": cap,
        "limiting": target,
        "pattern_W": watt,
        "scale": cap / watt,
        "peak_rise_K": float(edge[:count].max()),
    }
