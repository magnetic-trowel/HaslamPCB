# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Necessary junction conditions for the full-board, two-face thermal model."""

import math


def junction_bounds(plan):
    """Best-case self heating on an isothermal board with no external sinks.

    Short all substrate nodes and suppress all other nonnegative sources.
    Effective thermal resistance from each junction can only fall (Rayleigh
    monotonicity). With ambient dissipation W and slope s, rise T therefore
    satisfies T >= (R_package + 1/(2 h A)) (W + s T). This is a conditional
    diagnostic, never a permit, and does not describe an isolated scene's rim.
    """
    if plan.get("sinks") or any(p.get("sink_G") for p in plan["parts"].values()):
        return {"state": "external_sink"}
    h, area, ambient = plan["h"], plan["area"], plan["ambient"]
    if not all(math.isfinite(x) for x in (h, area, ambient)) or min(h, area) <= 0:
        return {"state": "invalid_boundary"}
    out = {}
    for ref, p in plan["parts"].items():
        w, s, r, limit = (p[k] for k in ("W", "slope", "R", "limit_C"))
        if (
            any(x is None or not math.isfinite(x) for x in (w, s, r, limit))
            or min(w, s, r) < 0
        ):
            return {"state": "unsupported_source"}
        if not w:
            continue
        theta = r + 1e6 / (2 * h * area)
        gain = s * theta
        rise = limit - ambient
        headroom = rise / (w + s * rise) - r if rise > 0 else -r
        minimum = ambient + w * theta / (1 - gain) if gain < 1 else None
        out[ref] = dict(
            state=(
                "unstable_lower_bound"
                if minimum is None
                else "above_limit" if minimum > limit else "not_ruled_out"
            ),
            limit_C=limit,
            minimum_junction_C=minimum,
            self_gain=gain,
            minimum_h_W_m2K=1e6 / (2 * area * headroom) if headroom > 0 else None,
            minimum_area_mm2=1e6 / (2 * h * headroom) if headroom > 0 else None,
            source=p.get("source"),
            resistance_source=p.get("R_source"),
        )
    return dict(
        state="conditional" if out else "no_sources",
        area_mm2=area,
        ambient_C=ambient,
        h_W_m2K=h,
        parts=out,
    )
