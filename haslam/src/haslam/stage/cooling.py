# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Necessary conditions for passive cooling at a fixed sustained load.

The model uses all priced board packages, two exposed faces, no heat
sink, nonnegative power slopes and a common ambient. Never use a partial
plan as evidence of a pass, or the isolated stage as the board area.
"""
import math

from haslam.route.critical_modules import DT_MAX_K


def diagnose(plan, goal=DT_MAX_K):
    """Lower bounds independent of copper topology. Return JSON-safe evidence.

    Test positive definiteness of K - diag(slope) on the subspace with
    equal board temperatures. For unit board rise the quadratic form is
    G + sum((J-1)^2/R - slope*J^2). Minimizing over each junction gives
    G - sum(slope/(1-R*slope)). A negative value excludes a stable model
    even with perfect copper spreading. At a cold board J >= R*W/(1-R*slope),
    so W/(1-R*slope) is a separate floor for the heat that must leave.
    """
    parts = plan["parts"]
    report = dict(scope="whole_board_priced_packages", unknown=list(plan.get("unknown", [])),
                  verified=False)
    if plan.get("sinks") or any(p.get("sink_G") for p in parts.values()):
        return dict(report, state="requires_sink_model")
    area, h = plan["area"], plan["h"]
    if not all(math.isfinite(x) and x > 0 for x in (area, h, goal)):
        return dict(report, state="invalid_boundary")
    if not parts:
        return dict(report, state="unknown_sources")
    feedback, power, local = {}, {}, []
    for ref, p in parts.items():
        w, s, r = p["W"], p["slope"], p["R"]
        if not all(math.isfinite(x) for x in (w, s, r)) or w < 0 or r <= 0 or s < 0:
            return dict(report, state="unsupported_package")
        denominator = 1 - s*r
        if denominator <= 0:
            local.append(ref)
        else:
            feedback[ref] = s / denominator
            power[ref] = w / denominator
    if local:
        return dict(report, state="junction_feedback_limit", packages=sorted(local))
    faces = 2 * area * 1e-6
    available = faces * h
    critical = math.fsum(feedback.values())
    watts = math.fsum(power.values())
    required = max(critical, watts / goal)
    if critical >= available:
        state = "unstable_even_with_ideal_spreading"
    elif watts > goal * available:
        state = "insufficient_surface_cooling"
    else:
        state = "not_ruled_out"
    return dict(report, state=state, goal_K=goal, available_W_K=available,
                stability_threshold_W_K=critical, stability_threshold_h_W_m2K=critical/faces,
                package_floor_W=watts, minimum_extra_W_K=max(0., required-available),
                minimum_h_W_m2K=required/faces, feedback_W_K=feedback,
                source={r: p.get("source") for r, p in parts.items()})
