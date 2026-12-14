# SPDX-License-Identifier: GPL-3.0-or-later
"""Matched isolated screens. Never authorize placement from these alone."""
from collections import Counter
from math import isclose, isfinite
from haslam.route.critical_modules import DT_MAX_K


def _rows(report, cases, scale):
    rows = {}
    for point in report["points"]:
        key = point["case"]
        if point["dcr_factor"] == scale and key in cases:
            grid = point["requested_pitch_mm"]
            if grid in rows.setdefault(key, {}):
                raise ValueError("duplicate condition")
            rows[key][grid] = point
    return rows


def _margin(row):
    limits = {"board": DT_MAX_K - row["peak_rise_K"]}
    for ref, part in row["packages"].items():
        limits["part/"+ref] = part["limit_C"] - part["junction_C"]
    if not all(map(isfinite, limits.values())):
        raise ValueError("nonfinite temperature")
    target = min(limits, key=limits.get)
    return limits[target], target


def compare(control, challenger, cases=None, *, scale=1.):
    """Resolve thermal margin and nominal loss separately, including mesh drift.

    Positive deltas favor the challenger. The last refinement change is an
    empirical resolution screen, not an error bound. Keep all failed cases.
    """
    if cases is None:
        cases = sorted({"nominal", "hot"} | set(control.get("case_names", ()))
                       | set(challenger.get("case_names", ()))
                       | {r["case"] for doc in (control, challenger) for r in doc["points"]})
    if "nominal" not in cases or len(set(cases)) != len(cases) or not isfinite(scale) or scale <= 0:
        raise ValueError("invalid scenario request")
    if not control.get("contract") or any(control[k] != challenger[k] for k in
                                          ("contract", "cell", "operating_point", "model")):
        raise ValueError("different source, operating point or model")
    pair = control, challenger
    rows = [_rows(doc, cases, scale) for doc in pair]
    failures, blockers, detail = [], [], {}
    levels = sorted({r["requested_pitch_mm"] for doc in pair for r in doc["points"]}
                    | set(control.get("levels", [])) | set(challenger.get("levels", [])))
    for i, doc in enumerate(pair):
        if doc["drc"]["errors"] or doc["drc"]["unconnected"]:
            failures.append([i, "geometry"])
    for name in cases:
        grids = [sorted(r.get(name, {})) for r in rows]
        if len(levels) < 2 or any(grid != levels for grid in grids):
            failures.append([name, "missing matched mesh levels"])
            continue
        records = detail[name] = []
        actual = []
        for pitch in grids[0]:
            a, b = points = [r[name][pitch] for r in rows]
            if any(a[k] != b[k] for k in ("ambient_C", "h_W_m2K", "sheet_pitch_mm")):
                raise ValueError("unmatched boundary or electrical pitch")
            if any(a.get(k, control[k]) != b.get(k, challenger[k]) for k in ("operating_point", "model")):
                raise ValueError("unmatched case evidence")
            if any(r["state"] != "conditional" for r in points):
                failures.append([name, pitch, a["state"], b["state"]])
                continue
            if not isclose(a["pitch_mm"], b["pitch_mm"], abs_tol=1e-10):
                failures.append([name, pitch, "different actual meshes"])
                continue
            actual.append(a["pitch_mm"])
            if set(a["packages"]) != set(b["packages"]) or set(a["widths"]) != set(b["widths"]):
                raise ValueError("unmatched package or terminal identities")
            if any(part["limit_C"] != b["packages"][ref]["limit_C"] for ref, part in a["packages"].items()):
                raise ValueError("unmatched package limits")
            for i, r in enumerate(points):
                if r["shortfalls"]:
                    blockers.append([i, name, pitch, "demand shortfall"])
                if not r["packages"] or len(r["widths"]) != 3:
                    failures.append([i, name, pitch, "incomplete contacts"])
                if not all(isfinite(v[k]) and v[k] > 0 for v in r["widths"].values()
                           for k in ("actual_mm", "required_mm")):
                    failures.append([i, name, pitch, "invalid width"])
                if any(v["narrow"] or v["actual_mm"] + .0001 < v["required_mm"] for v in r["widths"].values()):
                    blockers.append([i, name, pitch, "exit width"])
                op = r.get("operating_point", control["operating_point"])
                balance = r["input_A"]*op["V_in"] - op["I"]*op["V_out"] - r["total_W"]
                if not (abs(balance) <= 1e-5 and abs(r["energy_residual_W"]) <= 1e-5
                        and isclose(r["output_A"], op["I"]) and 0 <= r["copper_W"] <= r["total_W"]):
                    failures.append([i, name, pitch, "unbalanced or invalid loss"])
            margins = [_margin(r) for r in points]
            records.append(dict(pitch_mm=a["pitch_mm"], margins_K=[m[0] for m in margins],
                                targets=[m[1] for m in margins], copper_W=[r["copper_W"] for r in points]))
        if any(a >= b for a, b in zip(actual, actual[1:])):
            failures.append([name, "resolution did not improve"])
    result = dict(verified=False, scale=scale, failures=failures, blockers=blockers, cases=detail)
    if failures:
        return dict(result, state="incomplete", shortlist=False)
    worst = [[min((detail[n][j]["margins_K"][i], n) for n in cases)
              for i in range(2)] for j in range(len(levels))]
    thermal = [b[0]-a[0] for a, b in worst]
    watts = [r["copper_W"][0] - r["copper_W"][1] for r in detail["nominal"]]

    def contrast(changes):
        fine, coarse = changes[:2]
        drift = abs(fine-coarse)
        return dict(fine=fine, coarse=coarse, drift=drift,
                    levels=changes, reversal=any(fine*x < 0 for x in changes),
                    resolved=abs(fine) > drift and all(fine*x > 0 for x in changes))

    for i, (margin, case) in enumerate(worst[0]):
        if margin < 0:
            blockers.append([i, case, "thermal violation"])
        elif margin <= abs(margin-worst[1][i][0]) or any(r[i][0] <= 0 for r in worst):
            blockers.append([i, case, "margin within mesh drift"])
    saving, gain = contrast(watts), contrast(thermal)
    # Advise only on paired improvements. No controlling case can offset an
    # actual thermal or width violation in a different case.
    shortlist = (not blockers and saving["resolved"] and gain["resolved"]
                 and saving["fine"] > 0 and gain["fine"] > 0)
    parent = all(r.get("winding", {}).get("state") == "matched mean"
                 for group in rows for points in group.values() for r in points.values())
    return dict(result, state="blocked" if blockers else "conditional", worst=worst[0],
                parent_mean_confirmed=parent,
                shortlist=shortlist, nominal_saving_W=saving, worst_gain_K=gain,
                ranking_reversed=watts[0]*thermal[0] < 0)


def winding_audit(point, model, plan):
    """Compare the parent DC winding terminals with this isolated CCM point.

    A mismatch is a coverage gap, never permission to inject a missing load.
    """
    if point.get("state") != "conditional":
        return dict(state="unresolved")
    ref = model["ind"]
    winding = {k: v for k, v in point["mean_injection"].items() if k.rsplit(".", 1)[0] == ref}
    if len(winding) != 2 or not all(isfinite(x) and x != 0 for x in winding.values()):
        return dict(state="unresolved")
    injected = plan["injection"]
    pairs = {k: dict(parent_A=injected.get(k), cycle_A=v) for k, v in winding.items()}
    if any(injected.get(k) is None or not isfinite(injected[k]) for k in winding):
        return dict(state="unresolved", terminals=pairs)
    same = all(isclose(injected[k], v, abs_tol=1e-6) for k, v in winding.items())
    return dict(state="matched mean" if same else "different mean", terminals=pairs)


def host_evidence(report, module, variant):
    """Require actual retention, not just an early pick or zero opens.

    Supply the exact stage document's module and intended variant index.
    May establish connectivity only. Capacity and thermal gates stay separate.
    """
    stages = report.get("stages") or {}
    held = [m for m in stages.get("placed", ()) if m.get("name") == module["name"]]
    if len(held) != 1:
        return "missing or released stage"
    m = held[0]
    if m.get("variant") != variant or m.get("dropped"):
        return "different or partial variant"
    if (not module["cells"] or not module["parts"] or not module["ports"]
            or set(m["cells"]) != set(module["cells"]) or set(m["parts"]) != set(module["parts"])
            or Counter(p["net"] for p in m["ports"]) != Counter(p["net"] for p in module["ports"])):
        return "membership or terminal mismatch"
    final = stages.get("final") or {}
    if (final.get("status") != "connected_after_refill" or final.get("errors") != {}
            or final.get("unconnected") != 0 or final.get("unauthorized_vias") != 0
            or final.get("invalid") != []):
        return "incomplete or failed host checks"
    records = [x for x in final.get("stages", ()) if x["stage"] == module["name"]]
    if (len(records) != 1 or records[0].get("changed_pads") is not False
            or records[0].get("required") != len(module["ports"])
            or any(records[0].get(k) != [] for k in ("missing", "missing_or_narrow_tracks", "unknown_current"))):
        return "incomplete or failed terminal checks"
    return "retained"


def package_probe(host, fills, plan, point, model, *, report, module, variant, pitch=.35, budget=14500):
    """Conditional package-only sensitivity on an independently checked host.

    Preserve parent flows, package contacts, limits and all other heat. Never
    combine these results with the isolated copper map. The caller must match
    the source, cell, ambient and cooling and verify host retention first.
    """
    from copy import deepcopy
    from . import thermal

    status = host_evidence(report, module, variant)
    if status != "retained":
        raise ValueError(status)
    if (point["state"] != "conditional" or point["ambient_C"] != plan["ambient"]
            or point["h_W_m2K"] != plan["h"]):
        raise ValueError("unmatched operating state")
    refs = {model[k] for k in ("ctrl", "rect", "ind") if model.get(k)}
    if (refs != set(point["packages"]) or not refs <= set(module["parts"])
            or not refs <= {f.ref for f in host.footprints}):
        raise ValueError("package mismatch")
    probe = dict(plan, parts=deepcopy(plan["parts"]))
    for ref, other in point["packages"].items():
        part = probe["parts"][ref]
        if (part["source"] != "model" or other["source"] != "model"
                or any(part[k] != other[k] for k in ("R", "sink_G", "limit_C"))):
            raise ValueError("cannot replace package model")
        for key in ("W", "slope", "loss_W"):
            if not isfinite(other[key]) or other[key] < 0:
                raise ValueError("invalid source")
            part[key] = other[key]
    scene = thermal.Scene(host, fills, probe, pitch=pitch, budget=budget)
    if not refs <= set(scene.refs):
        raise ValueError("missing thermal contact")
    result = thermal.summarize(scene, scene.solve())
    return dict(result, scope="host package sensitivity with unchanged parent copper currents",
                winding=winding_audit(point, model, plan), verified=False)
