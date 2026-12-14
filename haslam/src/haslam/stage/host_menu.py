# SPDX-License-Identifier: GPL-3.0-or-later
"""Paired host diagnostics. Keep route evidence separate from qualification."""

from collections import Counter
from copy import deepcopy

from .exploration import geometry


def menu(early, late, context):
    """Build independent forced arms and release. Never splice pose and copper."""
    if not context or not early["cells"] or not early["parts"]:
        raise ValueError("missing experiment context or membership")
    arms = {"release": None}
    for key, source in (("early", early), ("late", late)):
        if (
            source["name"] != early["name"]
            or Counter(source["cells"]) != Counter(early["cells"])
            or set(source["parts"]) != set(early["parts"])
        ):
            raise ValueError("different stage")
        if not source.get("interface_complete") or not source["ports"]:
            raise ValueError("incomplete stage")
        m = deepcopy(source)
        for field in ("alternatives", "feedback"):
            m.pop(field, None)
        # Keep an exact integer in JSON, independent of arm order.
        m["variant"] = int(geometry(m, context)[:13], 16)
        arms[key] = m
    return arms


def _ports(m):
    return Counter(
        tuple(p.get(k) for k in ("net", "w_mm", "current_A", "design_current_A"))
        for p in m["ports"]
    )


def inspect(report, module):
    """Audit a single forced run. Missing judge or final evidence fails closed."""
    row = dict(retained=False, connected=False, qualified=False)
    stages = report.get("stages") or {}
    placed = stages.get("placed", [])
    if module is not None:
        if len(placed) != 1:
            return dict(row, reason="missing or extra stage")
        held = placed[0]
        if (
            held.get("name") != module["name"]
            or held.get("dropped")
            or held.get("variant") != module["variant"]
            or Counter(held.get("parts", [])) != Counter(list(module["parts"]))
            or Counter(held.get("cells", [])) != Counter(module["cells"])
            or not held.get("ports")
            or _ports(held) != _ports(module)
        ):
            return dict(row, reason="changed stage or interface")
        row["retained"] = True
    elif placed:
        return dict(row, reason="unexpected stage")
    judge = report.get("judge") or {}
    if (
        judge.get("invalid") != 0
        or judge.get("unconnected") != 0
        or judge.get("counts") != {}
    ):
        return dict(row, reason="missing or failed judge")
    if module is None:
        return dict(row, connected=True, reason="release control")
    final = stages.get("final") or {}
    audits = final.get("stages") or []
    if (
        final.get("status") != "connected_after_refill"
        or final.get("errors") != {}
        or final.get("unconnected") != 0
        or final.get("unauthorized_vias") != 0
        or final.get("invalid") != []
        or len(audits) != 1
    ):
        return dict(row, reason="missing or failed refill")
    a = audits[0]
    if (
        a.get("stage") != module["name"]
        or a.get("changed_pads") is not False
        or a.get("required") != len(module["ports"])
        or a.get("missing") != []
        or a.get("missing_or_narrow_tracks") != []
    ):
        return dict(row, reason="terminal mismatch")
    row["connected"] = True
    if a.get("unknown_current") != [] or any(
        p.get("current_A") is None for p in module["ports"]
    ):
        return dict(row, reason="unresolved terminal current")
    return dict(row, reason="independent capacity and thermal checks required")


def export_path(board, fills, net, injection, amps, *, pitch=0.25, detail_barrels=False):
    """Audit one specified signed external load on actual refilled host copper."""
    from math import isclose, isfinite, fsum
    from . import dc_screen
    from haslam.route.critical_modules import DT_MAX_K

    if (
        not net
        or not isfinite(amps)
        or amps <= 0
        or not isfinite(pitch)
        or pitch <= 0
        or any(not isfinite(v) or v == 0 for v in injection.values())
        or not isclose(fsum(injection.values()), 0, abs_tol=1e-9)
        or not isclose(fsum(v for v in injection.values() if v > 0), amps, abs_tol=1e-9)
    ):
        raise ValueError("expected balanced contacts at declared load")
    contacts = Counter()
    for f in board.footprints:
        for p in f.pads:
            key = f"{f.ref}.{p.number}"
            if key in injection:
                if p.net != net:
                    raise ValueError("wrong contact net")
                contacts[key] += 1
    if contacts != Counter(list(injection)):
        raise ValueError("missing or ambiguous contact")
    rows = dc_screen.screen(board, fills, [], injection, pitch=pitch, detail_barrels=detail_barrels)
    if len(rows) != 1 or rows[0]["net"] != net:
        raise ValueError("missing or unexpected path")
    r = rows[0]
    ok = (
        r.get("state") == "nominal"
        and r.get("over_limit") is False
        and all(
            isfinite(r.get(k, float("nan"))) and r[k] >= 0
            for k in ("rise_K", "drop_mV", "loss_W", "rise_delta_K")
        )
    )
    return dict(
        path=r,
        load_A=amps,
        contacts=dict(injection),
        within_limit=ok and r["rise_K"] + r["rise_delta_K"] <= DT_MAX_K,
        qualified=False,
    )


def host_intent(document):
    """For a separate experiment copy, activate existing stage assembly policy.

    Without a stage knob Elastic can grant large ground pads automatic
    thermal vias, in conflict with the final assembly audit.
    """
    out = deepcopy(document)
    stage = out.setdefault("knobs", {}).setdefault("stage", {})
    if not isinstance(stage, dict):
        raise ValueError("invalid stage policy")
    return out


def audit(report, module, board, policy, fills, net, injection, amps):
    """Recheck the same source permissions even when no rigid stage remains."""
    from . import assembly

    result = inspect(report, module)
    result["assembly"] = assembly.check_board(board, policy)
    result["screened"] = False
    judge = report.get("judge") or {}
    if (
        judge.get("invalid") == 0
        and judge.get("unconnected") == 0
        and judge.get("counts") == {}
    ):
        result.update(export_path(board, fills, net, injection, amps))
        result["screened"] = (
            result["connected"] and not result["assembly"] and result["within_limit"]
        )
    return result


def finalists(arms):
    """Shortlist for further analysis only, from a single matched seed.

    Keep nondominated options on export drop and rise with mesh drift.
    Missing evidence never displaces the release fallback.
    """
    if "release" not in arms:
        raise ValueError("missing release control")
    candidates = {}
    scenario = None
    for key, row in arms.items():
        if not row.get("screened"):
            continue
        path = row["path"]
        signature = path["net"], row["contacts"], row["load_A"]
        if scenario is not None and signature != scenario:
            raise ValueError("different load scenarios")
        scenario = signature
        candidates[key] = path["rise_K"] + path["rise_delta_K"], path["drop_mV"]
    return sorted(
        key
        for key, (rise, drop) in candidates.items()
        if not any(
            r <= rise and d <= drop and (r < rise or d < drop)
            for r, d in candidates.values()
        )
    )
