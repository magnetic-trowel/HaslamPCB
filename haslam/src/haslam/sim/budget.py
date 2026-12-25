# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Budgets from the testbench: how much copper a structure may spend before a requirement fails.

The placer and the critical router price every structure as spend / allocation, with the
allocation from a closed form in haslam.physics.priors unless the brief's structure carries a
`budget` (haslam.physics.build Ctx.budget). This module derives that budget on the board's own
circuit wherever a testbench judges the structure, once per board, before or beside placement:

- cell: a series inductance is swept at the cell's insertion point (autotb LOOP_LINK) on the
  ideal circuit at every corner. The budget is the loop's ideal inductance (its capacitors'
  ESL, from the loop test) plus the largest added inductance at which every corner still meets
  the switch-node requirement.

Budgets are written beside the board (`board.budgets.json`) and reach a brief only through
`apply`, called by the methods that opt in (the critical router's --budgets). The evaluators
(score.py, critical_recheck) never apply them: they keep the closed-form allocations, so a
method's score is not changed by its own budgets.
"""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path

from haslam.physics import priors as PR

from .autotb import LOOP_LINK
from .testbench import fmt

SWEEP_NH = (0.0, 0.25, 0.5, 1.0, 2.0, 4.0, 8.0, 16.0, 32.0)
QUANTITY = {"cell": "L_nH"}                          # the brief budget key each kind sets
# the stand-in's uncertain physics, each across its physical range: body-diode recovery (transit
# time) and C_oss loss. The budget is the conservative one; it is used only if the lenient one is
# within ROBUST_RATIO of it (else it rests on part data the board does not give)
VARIANTS = {"conservative": dict(tt="20n", r_oss=0.05), "lenient": dict(tt="2n", r_oss=1.0)}
ROBUST_RATIO = 3.0
# requirement sources a budget may rest on; a prior bound gives a budget no better than the
# closed-form allocation (which then stays)
TRUSTED = ("human", "board_rule", "datasheet", "board_value", "schematic", "standard")


def _with_l(t, nh, variant=None):
    """Test t with nh of series loop inductance at its insertion point (0: the 0 V link), and the
    stand-in variant's diode transit time and C_oss loss."""
    u = copy.deepcopy(t)
    u.id = f"{t.id}@L={fmt(nh)}n" + (f"@{variant}" if variant else "")
    v = VARIANTS.get(variant)

    def sub(ln):
        w = ln.split()
        if not w:
            return ln
        if w[0] == LOOP_LINK and nh > 0:
            return f"L{LOOP_LINK[1:]} {w[1]} {w[2]} {nh}n"
        if v and ln.startswith(".model haslam_body "):
            return re.sub(r"tt=\S+", f"tt={v['tt']}", ln)
        if v and re.match(r"Ross[hl] ", ln):
            return " ".join(w[:3] + [f"{v['r_oss']:g}"])
        return ln
    u.lines = [sub(ln) for ln in t.lines]
    return u


def _crossing(points, op, bound):
    """Largest L (nH) of the sorted (L, value) points at which `value op bound` still holds, by linear
    interpolation to the first failure; (L, note)."""
    ok = (lambda v: v <= bound) if op in ("<=", "<") else (lambda v: v >= bound)
    last = None
    for L, v in points:
        if v is None:
            return (last[0] if last else 0.0), f"did not converge at {fmt(L)} nH"
        if not ok(v):
            if last is None:
                return 0.0, f"fails with no added inductance ({fmt(v)} against {fmt(bound)})"
            (l0, v0), l1 = last, L
            return l0 + (l1 - l0) * (bound - v0) / (v - v0), ""
        last = (L, v)
    return points[-1][0], f"holds up to {fmt(points[-1][0])} nH, the sweep's end"


def _floors(ctx, sids):
    """{structure id: body floor nH} by the router's loop model on the board as placed."""
    from haslam.route.critical_recheck import RoutedBoard, cell_body_floor
    rb = RoutedBoard(ctx.b, fills=None, brief=ctx.brief)
    st = {s.get("id"): s for s in ctx.brief.get("structures") or []}
    return {sid: cell_body_floor(rb, st[sid]) for sid in sids if sid in st}


def cell_budgets(tests, ctx, jobs=8, timeout=600):
    """{structure id: budget dict} for the cell tests (kind cell with a requirement and the
    insertion point), from their sweep on the ideal circuit (ctx.rb is not used). Each budget has
    a `status`: ok (apply() uses it) or the reason it must not be used."""
    from .evaluate import evaluate
    cells = [t for t in tests if t.kind == "cell" and t.structure and not t.unknown and t.requires
             and any(ln.startswith(LOOP_LINK + " ") for ln in t.lines)]
    loops = {t.id[len("loop:"):]: t for t in tests if t.kind == "loop" and not t.unknown}
    floors = _floors(ctx, {t.structure for t in cells})
    plan = [_with_l(t, nh, v) for t in cells for v in VARIANTS for nh in SWEEP_NH]
    plan += [loops[t.id] for t in cells if t.id in loops]
    ideal_ctx = copy.copy(ctx)
    ideal_ctx.rb = None
    rep = evaluate(plan, ideal_ctx, jobs=jobs, timeout=timeout)
    by_id = {r["id"]: r for r in rep["tests"]}
    out = {}
    for t in cells:
        q = t.requires[0]
        worst = "hi" if q.op in ("<=", "<") else "lo"       # the requirement holds at every corner iff here
        lp = by_id.get(f"loop:{t.id}")
        l0 = ((lp or {}).get("info", {}).get("loop_nH", {}).get("ideal") or {}).get("typ")
        per, unknown = {}, {}
        for v in VARIANTS:
            points, failed, missing, missing_s = [], [], [], []
            for nh in SWEEP_NH:
                r = by_id[f"{t.id}@L={fmt(nh)}n@{v}"]
                row = next(x for x in r["requirements"] if x["meas"] == q.meas)
                if any(p.startswith("ideal") for p in r.get("problems") or []):
                    failed.append(fmt(nh))
                val = (row.get("ideal") or {}).get(worst)
                if row.get("ideal_status") == "error" or val is None:
                    # a corner without a value: the extreme over the rest is not the worst corner,
                    # so the sweep stops here (a missing measurement is a failure)
                    missing.append(nh)
                    missing_s.append(fmt(nh))
                    val = None
                points.append((nh, val))
            extra, note = _crossing(points, q.op, q.bound)
            if failed:
                note = "; ".join(x for x in (note, f"corners failed at {', '.join(failed)} nH") if x)
            # sweep points past the first failing one do not move the crossing
            ok = (lambda x: x <= q.bound) if q.op in ("<=", "<") else (lambda x: x >= q.bound)
            stop = next((nh for nh, x in points if x is not None and not ok(x)), SWEEP_NH[-1])
            missing = [m for m, nh in zip(missing_s, missing) if nh <= stop]
            if missing:
                unknown[v] = missing
            per[v] = dict(added_nH=round(extra, 4), note=note, sweep=points)
        if l0 is None:
            b = dict(value=None, status="no reference: the loop test did not run")
        else:
            cons, len_ = (l0 + per[v]["added_nH"] for v in ("conservative", "lenient"))
            floor = floors.get(t.structure)
            src_kind = q.src.split(":", 1)[0]
            why = []                                      # every reason not to use it
            if src_kind not in TRUSTED:
                why.append(f"prior bound ({src_kind}): the closed-form allocation stays")
            if floor is not None and cons < floor:
                why.append(f"below the parts' own {fmt(floor)} nH: the requirement or the stand-in is wrong")
            for v, nhs in unknown.items():
                # the budget is the largest addition at which every corner holds: a corner that did
                # not give its value leaves that unknown (functional-evaluator.md 5a)
                why.append(f"corners failed in the {v} sweep at {', '.join(nhs)} nH: not every corner known")
            if cons <= 0 or len_ / cons > ROBUST_RATIO:
                why.append(f"stand-in dependent ({fmt(cons)} to {fmt(len_)} nH): needs the parts' recovery and C_oss data")
            status = "; ".join(why) or "ok"
            b = dict(value=round(cons, 4), unit="nH", **{"class": "sim"}, status=status,
                     basis=(f"simulated: {t.id}, {q.meas} {q.op} {fmt(q.bound)} at every corner, conservative "
                            f"stand-in: {fmt(per['conservative']['added_nH'])} nH above the {fmt(l0)} nH of its "
                            f"capacitors"),
                     detail=dict(test=t.id, ideal_loop_nH=l0, lenient_nH=round(len_, 4), floor_nH=floor,
                                 bound=q.bound, src=q.src, variants=per))
        prev = out.get(t.structure)
        if prev is None or (b.get("value") is not None and (prev.get("value") is None or b["value"] < prev["value"])):
            out[t.structure] = b                             # a structure's phases: the tightest
    return out


def prior_of(brief, sid):
    """The closed-form allocation the placer would use for structure sid (for comparison)."""
    s = next((x for x in brief.get("structures") or [] if x.get("id") == sid), None)
    if s is None or s.get("kind") != "commutation_cell":
        return None
    ex = s.get("excite") or {}
    nets = brief.get("nets") or {}
    # the switch stands off the bus's magnitude: a -12 V cell's budget is a +12 V one's; an inverting cell's
    # bus is V_in + |V_out| (PR.cell_bus)
    v, _ = PR.cell_bus_v_in(s, lambda n: (nets.get(n) or {}).get("volts"))
    return PR.hot_loop_budget(s.get("class") or "unknown", v, t_sw_ns=ex.get("t_sw_ns"), v_abs=PR.budget_v_abs(ex),
                              i_out=ex.get("I")).value


def write(budgets, path, board_sha="", testbench_sha=""):
    Path(path).write_text(json.dumps(dict(version=1, board_sha256=board_sha, testbench_sha256=testbench_sha,
                                          budgets=budgets), indent=1) + "\n")


def load(path):
    return json.loads(Path(path).read_text()).get("budgets") or {}


def apply(brief, budgets):
    """Put each budget whose status is ok on its brief structure (`budget[L_nH]`); returns the ids
    applied."""
    done = []
    for s in brief.get("structures") or []:
        b = budgets.get(s.get("id"))
        if b is None or b.get("status") != "ok":
            continue                         # a budget with a reason not to use it is never applied
        key = QUANTITY.get("cell") if s.get("kind") == "commutation_cell" else None
        if key is None:
            continue
        s.setdefault("budget", {})[key] = {k: b[k] for k in ("value", "unit", "basis", "class")}
        done.append(s["id"])
    return done
