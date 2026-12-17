# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Closed-loop copper search. Independent stress states are never added as watts."""

from collections import Counter

from haslam.route.critical_modules import DT_MAX_K
from haslam.route.drc import DrcError

SCREENS = ("phase_stress", "output_stress", "dc_screen")
# What a proposal can fail with as a model outcome, recorded as its rejection: a geometric or contract refusal
# (ValueError, its subclasses interface.WalledPorts / CoreFailure and numpy's LinAlgError), a numerical solve that
# does not resolve (ArithmeticError), a KiCad refill or DRC that fails (DrcError). Anything else (KeyError,
# AttributeError, TypeError, OSError, a bare RuntimeError) is a bug or a broken environment and propagates.
REJECTIONS = (ValueError, ArithmeticError, DrcError)


def paths(module):
    for field in SCREENS:
        for r in module[field]["results"]:
            if r["state"] == "nominal":
                yield (field, r.get("cell"), r["net"]), r


def stress(r):
    return max(
        r["rise_K"] / DT_MAX_K,
        r.get("max_via_util", 0.0) ** 2,
        (r.get("full_output_width_mm", 0.0) / max(r.get("port_width_mm", 1.0), 1e-9))
        ** 2,
    )


def summary(m):
    t = m["thermal"]
    return {
        "heat": t["state"],
        "peak_K": t.get("peak_rise_K"),
        "junction_C": t.get("junction_C"),
        "hot": t.get("high_parts"),
        "total_W": t.get("total_W"),
        "gain": t.get("gain"),
        "loop_W": sum(q["quote_W"] for q in m["quotes"].values()),
        "paths": [
            {
                "screen": k[0],
                "net": k[2],
                "loss_W": r["loss_W"],
                "rise_K": r["rise_K"],
                "width_mm": r.get("port_width_mm"),
                "via": r.get("max_via_util", 0),
                "overload": r["over_limit"],
            }
            for k, r in paths(m)
        ],
    }


def compare(before, after):
    """Require a resolved gain and defend every constraint, including partial repairs."""
    left, right = dict(paths(before)), dict(paths(after))
    if not left.keys() <= right.keys():
        return "lost path"
    if before["quotes"].keys() != after["quotes"].keys():
        return "changed loop set"
    if Counter((p["net"], p.get("current_A")) for p in before["ports"]) != Counter(
        (p["net"], p.get("current_A")) for p in after["ports"]
    ):
        return "changed boundary"
    import math

    if any(
        not math.isfinite(r[x])
        for r in right.values()
        for x in ("rise_K", "rise_delta_K", "loss_W", "loss_delta_W")
    ):
        return "nonfinite electrical result"
    better = False
    for key, r in right.items():
        a = left.get(key)
        if r["over_limit"] and (not a or not a["over_limit"]):
            return "new overload"
        if not a:
            continue
        if a.get("load_A") != r.get("load_A") or a.get("terminal") != r.get("terminal"):
            return "changed load"
        if a.get("meets_full_output") and not r.get("meets_full_output"):
            return "lost width"
        if r.get("max_via_util", 0) > max(1, a.get("max_via_util", 0)) + 1e-8:
            return "barrel regression"
        for v, err in (("rise_K", "rise_delta_K"), ("loss_W", "loss_delta_W")):
            gain = a[v] - r[v]
            band = a[err] + r[err]
            if gain < -band - 1e-10:
                return v + " regression"
            better |= gain > band + 1e-10
        better |= a["over_limit"] and not r["over_limit"]
    for cid, q in before["quotes"].items():
        new = after["quotes"][cid]
        if any(not math.isfinite(new[k]) for k in ("quote_W", "L_nH", "R_mohm")):
            return "nonfinite loop result"
        if new["quote_W"] > q["quote_W"] + 1e-12 or any(
            new[k] > q[k] + 1e-12 for k in ("L_nH", "R_mohm")
        ):
            return "loop regression"
        better |= new["quote_W"] < q["quote_W"] - 1e-8
    a, b = before["thermal"], after["thermal"]
    if b["state"] != "estimated":
        return "no finite coupled estimate"
    if any(
        not math.isfinite(b[k] or 0.0)
        for k in ("peak_rise_K", "junction_C", "total_W", "excess_K")
    ):
        return "nonfinite thermal result"
    if a["state"] not in ("estimated", "runaway"):
        return "missing baseline"
    if (
        a["load_scope"] != b["load_scope"]
        or b["solved_rails"] < a["solved_rails"]
        or set(b["unresolved_packages"]) - set(a["unresolved_packages"])
        or set(b["unresolved_rails"]) - set(a["unresolved_rails"])
    ):
        return "lost heat coverage"
    if a["state"] == "runaway":
        return None
    if a["packages"].keys() != b["packages"].keys():
        return "changed packages"
    if set(b["high_parts"]) - set(a["high_parts"]):
        return "new hot package"
    if any(
        b["packages"][k]["junction_C"] > v["junction_C"] + 1e-6
        for k, v in a["packages"].items()
        if k in a["high_parts"]
    ):
        return "hotter package"
    for k in ("junction_C", "peak_rise_K", "excess_K", "total_W"):
        if (b[k] or 0) > (a[k] or 0) + 1e-8:
            return k + " regression"
    better |= (
        a["peak_rise_K"] - b["peak_rise_K"] > 0.05 or a["total_W"] - b["total_W"] > 1e-5
    )
    return None if better else "within resolution"


def proposals(m, cells):
    """Rebuild priorities from the latest sheet, barrel and temperature residuals."""
    rows = sorted(
        paths(m),
        key=lambda item: (
            item[1]["over_limit"],
            stress(item[1]) if item[1]["over_limit"] else item[1]["loss_W"],
        ),
        reverse=True,
    )
    hot = [r for (field, _, _), r in rows if field != "dc_screen" and r["over_limit"]]
    heat = m["thermal"]
    requests = heat["requests"] if "opportunities" in heat else sorted(heat["requests"], key=lambda q: -q["gain_K"])
    # Try coupled correction first where both constraints are active.
    if hot:
        nets = tuple(dict.fromkeys(r["net"] for r in hot))
        if requests:
            yield ("launch", nets, 1.0, requests[0])
        yield ("flare", nets, 1.0, None)
        yield ("crossing", nets, 1.0, None)
        yield ("reopen", nets, 1.0, None)
        yield ("flare", nets, 1.18, None)
        yield ("launch", nets, 1.0, None)
        if requests:
            yield ("reopen", nets, 1.0, requests[0])
        if len(nets) > 1:
            for n in nets:
                yield ("launch", (n,), 1.0, None)
        yield ("launch", nets, 1.35, None)
    switch = {c.get("sw") for c in cells}
    grow = tuple(
        dict.fromkeys(
            r["net"]
            for (field, _, _), r in rows
            if field == "output_stress" and r["net"] not in switch
        )
    )
    if requests and grow:
        yield ("grow", grow, 1.6, requests[0])
    if requests:
        yield ("spread", (), 1.0, requests[0])
    if grow:
        yield ("grow", grow, 1.6, None)
    for q in requests[1:]:
        yield ("spread", (), 1.0, q)
    for (field, _, n), r in rows:
        if field != "dc_screen" and n not in switch and r["loss_W"] > r["loss_delta_W"]:
            yield ("grow", (n,), 1.25, None)


def fine_check(before, after):
    """Reject a gain that changes sign on a matched, finer thermal grid."""
    if before["pitch_mm"] != after["pitch_mm"]:
        return "unmatched mesh"
    if after["state"] != "estimated":
        return "no finite fine-grid solution"
    import math

    if any(
        not math.isfinite(after[k] or 0.0)
        for k in ("peak_rise_K", "junction_C", "total_W")
    ):
        return "nonfinite fine-grid solution"
    if before["state"] == "runaway":
        return None
    if before["state"] != "estimated":
        return "no fine-grid baseline"
    if set(after["high_parts"]) - set(before["high_parts"]):
        return "new fine-grid package violation"
    if any(
        (after[k] or 0.0) > (before[k] or 0.0) + 1e-8
        for k in ("junction_C", "peak_rise_K", "total_W")
    ):
        return "fine-grid regression"
    return None


def search(seed, evaluate, cells, limit, expired, confirm=None, *, options_for=None, followup=None, planner=None):
    """Every tried move consumes budget. Replan on acceptance and back off on rejection."""
    import time
    from itertools import chain

    if planner and options_for:
        raise ValueError("choose a single proposal source")
    current = seed
    history = []
    options = None
    for i in range(limit):
        if expired():
            break
        if options is None:
            if planner:
                try:
                    options = iter(tuple(planner(current, cells)))
                except REJECTIONS as exc:
                    history.append({"step": i + 1, "kind": "planning", "rejection": str(exc)})
                    break
                if expired():
                    break
            else:
                options = options_for(current) if options_for else proposals(current[0], cells)
        move = next(options, None)
        if move is None:
            break
        kind, nets, scale, q = move
        direct = planner is not None and kind in ("neck", "direct_pose", "via")
        row = {
            "step": i + 1,
            "kind": kind,
            "nets": nets,
            "scale": scale,
            "spread": None if direct else q and q["layer"],
            **({kind: q} if direct else {}),
        }
        start = time.monotonic()
        try:
            trial = evaluate(current, move, i, row)
            if row.get("obligations"):
                raise ValueError("pending reroute")
            row.update(
                metrics=summary(trial[0]), rejection=compare(current[0], trial[0])
            )
            if row["rejection"] is None and confirm:
                row["rejection"] = confirm(current, trial, row)
            if row["rejection"] is None:
                current = trial
                options = None
            elif followup is not None:
                options = chain(followup(current, trial, row), options)
        except REJECTIONS as exc:
            row["rejection"] = f"{type(exc).__name__}: {exc}"
        # A rejected request can disrupt a commutation loop. Try a different
        # layer or a local branch before spending another solve on that layer.
        if not direct and kind not in ("pose", "extend", "joint") and q and row["rejection"] in ("loop regression", "fine-grid regression"):
            options = iter(
                sorted(
                    options, key=lambda x: bool(x[3] and x[3].get("layer") == q["layer"])
                )
            )
        if not direct and row.get("blocked") and q and kind not in ("pose", "extend", "joint", "infill"):
            options = chain([("infill", (), 1.0, q)], options)
        if row.get("retry_protected"):
            # Keep the trees that could not be reconnected. If the joint
            # proposal still fails, retry each driven terminal independently.
            if len(nets) > 1:
                singles = [("launch", (n,), 1.0, None) for n in nets]
                options = chain(
                    [move], singles, [x for x in options if x not in singles]
                )
            else:
                options = chain([move], options)
        if kind == "pose" and row.get("retry_inside_hull") and not q.get("bound_tree"):
            # Charge the full reroute as another step. Preserve the current
            # snapshot, pose and load, changing only the routing domain.
            options = chain([(kind, nets, scale, dict(q, bound_tree=True))], options)
        retry = row.pop("retry_profile", None)
        if planner and retry and row["rejection"] and row.get("foreign_losses"):
            options = chain([retry], options)
            row["retry_margin_mm"] = retry[3]["margin_mm"]
        if row.get("retry_clearance"):
            options = chain([move], options)
        row["seconds"] = time.monotonic() - start
        history.append(row)
    return current, history


def refine_repairs(seeds, qualified, refine, recheck):
    """A capacity repair creates fresh copper. Revisit only that new geometry.

    Keep the already qualified repair if the post-repair search loses any
    final check. A failed recheck must never trigger another repair cycle.
    """
    seen = {str(path) for _, path in seeds}
    result = []
    for i, pair in enumerate(qualified):
        if str(pair[1]) in seen:
            result.append(pair)
            continue
        proposed = refine(pair, i)
        if proposed[1] == pair[1] or (
            proposed[0]["path_screen"]["state"] != "overload" and recheck(proposed, i)
        ):
            result.append(proposed)
        else:
            result.append(pair)
    return result


def redundant_growth(existing, proposed):
    """Drop branch-only proposals already covered by equivalent top pours.

    A higher competing priority could change a refill even for a smaller
    shape. In that case keep the proposal and run the complete simulation.
    """
    from haslam.board.model import rings_to_poly

    for net, layer, rings, name, _, minimum, options in proposed:
        if name != "stage-branch":
            return False
        shape = rings_to_poly(rings)
        others = max(
            (z.priority or 0 for z in existing if layer in z.layers and z.net != net),
            default=-1,
        )
        # The KiCad writer rounds vertices to 1 nm.
        if not any(
            z.name == name
            and z.net == net
            and z.layers == [layer]
            and (z.priority or 0) > others
            and z.connect == "solid"
            and z.clearance == options["clearance"]
            and z.min_thickness == (minimum or 0.1)
            and z.outline is not None
            and z.outline.buffer(1e-6).covers(shape)
            for z in existing
        ):
            return False
    return bool(proposed)
