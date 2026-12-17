# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Local output-current sensitivity at a fixed temperature target and impedance."""

import numpy as np

from haslam import materials as mat


def _dot(left, right):
    return sum(float(np.sum(a * b)) for a, b in zip(left, right, strict=True))


def _weights(target, loss, source_in, source_out, owner, vi, vo):
    """Two adjoints for the coupled thermal and port balance equations."""

    def direct(s):
        return s[0].sum() + s[1][owner].sum() + s[2]

    denominator = vi - direct(source_in) - _dot(loss, source_in[:2])
    if not np.isfinite(denominator) or denominator <= 1e-8:
        raise ValueError("unstable input power branch")
    factor = _dot(target, source_in[:2]) / denominator
    corrected = tuple(a + factor * b for a, b in zip(target, loss, strict=True))
    slope = _dot(corrected, source_out[:2]) + factor * (vo + direct(source_out))
    if not np.isfinite(slope) or slope <= 1e-8:
        raise ValueError("nonincreasing target temperature")
    return corrected, float(slope), float(denominator)


def field(scene, network, excite, iin, io, owners, vi, vo, *, ref=None, drill_mm=0.3):
    """Preserve all background thermal slopes. Only converter owners debit input."""
    if not np.isfinite(drill_mm) or drill_mm <= 0:
        raise ValueError("invalid drill")
    grid = scene.grid
    t, j, _, _, state = scene._steady(network)
    if not state["converged"]:
        raise ArithmeticError("no thermal equilibrium")
    owner = np.array([r in owners for r in scene.refs], bool)
    d = mat.ALPHA_CU * scene.q
    target = np.zeros_like(t)
    package = np.zeros_like(j)
    if ref is None:
        rise = t[:, grid.active].max()
        peak = grid.active & np.isclose(t, rise, atol=1e-9, rtol=0.0)
        if peak.sum() != 1:
            raise ValueError("board maximum has multiple active cells")
        target[peak] = 1.0
    else:
        index = scene.refs.index(ref)
        package[index] = 1.0
        rise = j[index]

    def adjoint(cells, junctions):
        return network.solve_shifted(cells, junctions, d_cells=d, d_j=scene.s)

    a = adjoint(target, package)
    b = adjoint(d, scene.s * owner)
    scale = 1 + mat.ALPHA_CU * (scene.plan["ambient"] - mat.T_REF_C + t)

    def sources(x, y):
        status = excite(x, y)
        if isinstance(status, str):
            raise ArithmeticError(f"current tangent crosses mode boundary: {status}")  # noqa: TRY004
        return (
            scene.q * scale + scene.bypass_heat,
            scene.p + scene.s * j,
            scene.external_ripple_W,
        )

    def difference(dx, dy):
        plus = sources(iin + dx, io + dy)
        minus = sources(iin - dx, io - dy)
        return tuple(
            (x - y) / (2 * (dx + dy)) for x, y in zip(plus, minus, strict=True)
        )

    try:
        si = difference(iin * 1e-4, 0.0)
        so = difference(0.0, io * 1e-4)
    finally:
        excite(iin, io)
    (lam, lj), slope, supply = _weights(a, b, si, so, owner, vi, vo)
    lam = lam / slope
    lj = lj / slope
    sheet = (
        -network.sheet_gradient(t, lam) * network.g_cu[:, None, None] / grid.pitch**2
    )
    conductance = (
        mat.K_CU
        * mat.barrel_area_mm2(drill_mm, mat.VIA_PLATING_MM)
        * 1e-3
        / np.asarray(grid.board.stackup.gaps)
    )
    barrel = np.sum(
        conductance[:, None, None] * np.diff(t, axis=0) * np.diff(lam, axis=0), axis=0
    )
    cooling = lam * t
    if not all(np.isfinite(x).all() for x in (sheet, barrel, cooling, lj * j)):
        raise ArithmeticError("nonfinite sensitivity")
    sheet[:, ~grid.active] = cooling[:, ~grid.active] = barrel[~grid.active] = np.nan
    return {
        "verified": False,
        "output_A": io,
        "input_A": iin,
        "target": ref or "board_peak",
        "rise_K": float(rise),
        "slope_K_A": slope,
        "input_residual_V": supply,
        "origin_mm": (grid.x0, grid.y0),
        "pitch_mm": grid.pitch,
        "layers": tuple(grid.names),
        "occupied": grid.lab >= 0,
        "drill_mm": drill_mm,
        "sheet_A_mm2": sheet,
        "barrel_A": barrel,
        "sink_A_per_W_K": cooling,
        "package_A_per_W_K": {
            r: float(x) for r, x in zip(scene.refs, lj * j, strict=True)
        },
    }


def summary(m):
    """Keep thermal-only suggestions separate from placement eligibility."""
    out = {k: v for k, v in m.items() if not isinstance(v, np.ndarray)}
    sites = {}
    for key in ("sheet_A_mm2", "barrel_A", "sink_A_per_W_K"):
        a = m[key]
        if key == "sheet_A_mm2":
            a = np.where(m["occupied"], np.nan, a)
        if key == "sink_A_per_W_K":
            a = a.copy()
            a[1:-1] = np.nan
        if not np.isfinite(a).any() or np.nanmax(a) <= 0:
            continue
        *layer, y, x = np.unravel_index(np.nanargmax(a), a.shape)
        sites[key] = {
            "value": float(np.nanmax(a)),
            "layer": m["layers"][layer[0]] if layer else "through",
            "xy_mm": [
                float(o + (v + 0.5) * m["pitch_mm"])
                for o, v in zip(m["origin_mm"], [x, y], strict=True)
            ],
        }
    out["thermal_only"] = sites
    return out


def agreement(fields):
    """Rank only common local leads. Never average disjoint physical sites."""
    out = {"verified": False, "scope": "near thermal edges only", "sites": {}}
    if not fields or any(not f for f in fields):
        return dict(out, state="missing_field")
    if len({f["target"] for f in fields}) != 1:
        return dict(out, state="different_limits")
    if len({f["pitch_mm"] for f in fields}) < 2:
        return dict(out, state="no_refinement")
    out.update(state="compared", target=fields[0]["target"])
    rows = [f["package_A_per_W_K"] for f in fields]
    keys = set(rows[0])
    if keys and all(set(row) == keys for row in rows):
        best = max(keys, key=lambda k: min(row[k] for row in rows))
        values = [row[best] for row in rows]
        runner = max((row[k] for row in rows for k in keys if k != best), default=0.0)
        if min(values) > max(0.0, runner):
            out["package_lead"] = {
                "ref": best,
                "range_A_per_W_K": [min(values), max(values)],
            }
    for name in ("sheet_A_mm2", "barrel_A", "sink_A_per_W_K"):
        sites = [f["thermal_only"].get(name) for f in fields]
        if not all(sites) or len({s["layer"] for s in sites}) != 1:
            out["sites"][name] = {"state": "unmatched"}
            continue
        centers = np.array([s["xy_mm"] for s in sites])
        radii = np.array([f["pitch_mm"] / 2 for f in fields])[:, None]
        lo, hi = (centers - radii).max(axis=0), (centers + radii).min(axis=0)
        out["sites"][name] = (
            {
                "state": "common_cell_area",
                "layer": sites[0]["layer"],
                "box_mm": [*lo.tolist(), *hi.tolist()],
            }
            if np.all(hi - lo > 1e-9)
            else {"state": "disjoint"}
        )
    return out
