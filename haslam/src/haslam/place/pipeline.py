# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The placement pipeline: board -> problem -> brief -> macros -> seed -> anneal ->
legalize -> exact check -> poses.

    res = place(board, seed=0, time_s=300, physics=True)
    res.poses    # {uuid: (x, y, rot, side)} for every movable footprint
    res.report   # stage timings, costs, legality

Stages:
1. Problem (haslam.place.problem): movable and fixed parts, grid rectangles, outline cover.
2. Brief (haslam.circuit.brief, else haslam.place.stubs): net roles weight the nets (ground x0.1,
   power x0.2, H11) in both arms; with physics on, its structures become macros
   (haslam.place.clusters) and the place terms (haslam.physics.place_terms, else the stub)
   join the annealer's cost.
3. Seed (haslam.place.seed): quadratic placement of macros and parts, spreading, then a
   CP-SAT floorplan (macros as rigid items with their top-K layouts x 4 rotations).
4. Anneal (haslam.place.anneal): physics + routability + legality ramp + displacement, plus
   the protection-order rules of protected connector chains (physics arm). The physics is
   the place terms with utilization priced linearly and saturated beyond 3x budget
   (SA_U_SAT); the report's scorecard is the terms' own (linear sum and the official total
   with the over-budget barrier).
5. Legalize (haslam.place.legalize): windowed CP-SAT, then the exact polygon check. The
   annealed result is kept only if it is grid-legal after legalization and does not cost
   more than the legal seed; otherwise the seed is returned.

Budgets: `time_s` is the wall time the caller allows (haslambench's --timeout). The pipeline
plans to finish in min(0.85 * time_s - 10, 20 s + 3 s per movable part), so small boards
do not idle away a long timeout. The annealer budgets CPU seconds; CP-SAT stages wall
seconds with `workers` threads.
"""
from __future__ import annotations

import collections

from haslam.budget import frame as budget_frame
from haslam.budget import lap, now as clock_now
import os
import time
from dataclasses import dataclass, field

import numpy as np

from . import clusters, cpsat, edges, seed as seedmod
from .anneal import Annealer, make_annealer
from . import exact as exactmod
from . import zones as zonesmod
from .legalize import exact_check, legalize
from .problem import PLACE_SEVERITY, Problem, fixed_text
from .state import State, grid_violations
from .stubs import make_brief, make_terms

ROLE_KIND = {"ground": "ground", "rail": "power", "power": "power"}
ANCHOR_AREA_SHARE = 0.05   # parts over this share of the board are tested for a spot (_anchor_tight_parts)
ANCHOR_SPOTS = 800         # ... and this many spots judged by the exact check (near edges, then spread)
REL_SEED_W = 20.0          # floorplan displacement weight of a part an intent's relation pulls (others: 1)
ANCHOR_KICAD_TRIES = 3     # exact-only spots (no grid-free one) KiCad's DRC judges before a part is fixed there
FLOORPLAN_MAX_ITEMS = 40   # above this the global HPWL floorplan rarely finds a solution in time
ROLE_WEIGHT = {"clock": 1.5, "high_speed": 1.5, "analog": 1.2, "rf": 1.5, "switch_node": 1.0}


@dataclass
class Result:
    poses: dict
    report: dict = field(default_factory=dict)
    state: object = None
    problem: object = None
    terms: object = None         # the place terms the scorecard uses (None: no structures)
    order: list = field(default_factory=list)    # the protection-order rules
    brief: dict | None = None    # the circuit brief placement used (haslam.hazards: net voltages)
    verified: dict | None = None  # place(verify=...): what the caller's check said of the board as written
    relations: object = None     # the compiled relations placement applied (haslam.place.relations.Bundle)
    rigid: list = field(default_factory=list)    # physics macros the exact repairs move as blocks (place_repair_rigid)
    rigid_mm: float = 0.0


SA_U_SAT = 3.0   # see place(): utilization saturates beyond this in the annealer's terms
ANNEAL_LENGTH = 4  # planned moves, times the schedule's own (engine.FastAnnealer.run), in time of their own
SILK_W = 1.0     # the annealer's silkscreen term (silk_on projects): overlap / mean part area


def _default_workers():
    env = os.environ.get("HASLAM_WORKERS")
    if env:
        return max(1, int(env))
    return max(1, min(4, (os.cpu_count() or 2) // 2))


def plan_budget(time_s, n_movable):
    cap = 20.0 + 3.0 * n_movable
    return max(5.0, min(0.85 * float(time_s) - 10.0, cap))


def _net_kinds(brief):
    kinds = {}
    for name, d in ((brief or {}).get("nets") or {}).items():
        role = (d or {}).get("role") if isinstance(d, dict) else d
        if role in ROLE_KIND:
            kinds[name] = ROLE_KIND[role]
        elif role in ("no_connect",):
            kinds[name] = "signal"
        elif role:
            kinds[name] = "signal"
    return kinds


def _net_roles(brief):
    out = {}
    for name, d in ((brief or {}).get("nets") or {}).items():
        out[name] = (d or {}).get("role") if isinstance(d, dict) else d
    return out


def _severity_mode(board, board_path, opts):
    """The project's HASLAM_PLACE_SEVERITY text variable, else opts['place_severity'], else None (the
    environment, else the default: resolve_severity)."""
    tv = (getattr(getattr(board, "rules", None), "haslam_vars", None) or {}).get("HASLAM_PLACE_SEVERITY")
    if tv or (opts or {}).get("place_severity"):
        return tv or opts["place_severity"]
    return None      # Problem._severities: the environment, else the default


def body_hazards(rep, P, st):
    """(Re)compute the relaxed-body hazards of a report at the state's poses (Problem.
    relaxed_body_hazards); the KiCad loop calls it again after moving parts."""
    hz = [h for h in rep.get("hazards", []) if h.get("code") not in ("body_overlap", "body_relaxed")]
    rep["hazards"] = hz + P.relaxed_body_hazards(st)
    return rep["hazards"]


def _escalate(P, st, workers, seed, log, time_s, relax_ok=False, hard_end=None, rigid=(), phys=None):
    """Legality before wishes: drop the routing margin, then (relax_ok: relax_bodies 'escalate'
    or 'auto') let bodies without courtyards overlap (KiCad does not check them), legalizing
    again after each step. Returns the steps taken with what each left illegal. `hard_end`
    (monotonic seconds; the severity ladder's rungs): no step starts after it, and none runs past it.
    `rigid`, `phys`: legalize's physics structures (blocks, tie-break)."""
    steps = []
    for step in ("escape bands off", "margin 0") + (("bodies relaxed",) if relax_ok else ()):
        if not grid_violations(st):
            break
        if step == "escape bands off":
            if not getattr(P, "escape_on", False):
                continue
            P.set_escape(P.escape, on=False)
        elif step == "margin 0":
            if P.margin <= 0:
                continue
            P.set_margin(0.0)
        else:
            relaxed = P.relax_bodies()
            if not relaxed:
                continue
        ts = time_s
        if hard_end is not None:
            ts = min(time_s, hard_end - clock_now())
            if ts < 1.0:
                steps.append(dict(step=step, skipped="time"))
                break
        r = legalize(P, st, time_s=ts, workers=workers, seed=seed, log=log, window_share=0.5, rigid=rigid, phys=phys)
        steps.append(dict(step=step, end_violators=r.get("end_violators"), violations=r.get("violations")))
        if step == "bodies relaxed":
            steps[-1]["relaxed"] = relaxed          # data; hazards: Problem.relaxed_body_hazards
        if log:
            log(f"escalation: {step}, {r.get('end_violators')} parts still illegal")
    return steps


def _seed_state(P, macros, net_w, seed, log, partition=False, jitter=0.0, zones=None, zone_w=0.0):
    """Quadratic + spread: an initial state (macros at their best layout). `partition`
    spreads by recursive bisection of the free cells (density-feasible, for big boards)
    instead of pairwise repulsion. `jitter` > 0 moves every object by a normal offset of
    jitter x the board's span (seeded) before the spread: a different start for the
    floorplan and the annealer (--probe-select's candidates)."""
    objs, owner = seedmod._objects(P, macros)
    pos = seedmod.quadratic(P, objs, owner, net_w)
    # connectors are anchors: pinned inside the nearest edge, then the rest re-solved
    wmax = max([net_w.get(net.i, net.weight) for net in P.nets] or [1.0])
    anchors = seedmod.connector_anchors(P, objs, pos, weight=5.0 * wmax)
    if anchors:
        pos = seedmod.quadratic(P, objs, owner, net_w, anchors=anchors)
    if zones is not None and zone_w > 0:
        # parts with pads on a fixed zone's net toward that zone (haslam.place.zones), twice:
        # the second pass from where the first one put them
        for _ in range(2):
            za = zonesmod.seed_anchors(zones, P, objs, pos, weight=zone_w * wmax)
            if not za:
                break
            pos = seedmod.quadratic(P, objs, owner, net_w, anchors={**za, **anchors})
    # big packages (or macros) with many pads on fixed zones go where their zones are, and stay
    lay_k = {i: off[2] for mac in macros for i, off in mac.layouts[0].offsets.items()}
    pinned = zonesmod.pin_packages(zones, P, objs, pos, rot_of=lay_k) if (zones is not None and zone_w > 0) else {}
    pin_spread = {o: (x, y, box) for o, (x, y, _, box) in pinned.items()}
    if jitter > 0:
        x0, y0, x1, y1 = P.outline.bounds
        rng = np.random.default_rng(seed)
        pos = pos + rng.normal(0.0, jitter * max(x1 - x0, y1 - y0), pos.shape)
        pos[:, 0] = np.clip(pos[:, 0], x0, x1)
        pos[:, 1] = np.clip(pos[:, 1], y0, y1)
    if partition:
        pos = seedmod.partition_spread(P, objs, pos, pinned=pin_spread)
    else:
        pos = seedmod.spread(P, objs, pos, owner, net_w, seed=seed)
    st = State(P)
    lay_of = {}
    for mac in macros:
        for i, off in mac.layouts[0].offsets.items():
            lay_of[i] = off
    for o, (members, w, h, rel) in enumerate(objs):
        for i in members:
            dx, dy = rel[i]
            X, Y = P.grid_of(pos[o, 0] + dx, pos[o, 1] + dy)
            st.X[i], st.Y[i] = X, Y
            st.K[i] = lay_of.get(i, (0, 0, 0))[2] if i in lay_of else 0
    for o, (_, _, poses, _) in pinned.items():
        for i, (X, Y, k) in poses.items():
            st.X[i], st.Y[i], st.K[i] = X, Y, k
    # the regional floorplan keeps them (it minimizes HPWL alone)
    P.zone_pinned = {i for o in pinned for i in pinned[o][2]}
    return st, objs


def hot_loop_hazards(rows):
    """Hazards (the shared report schema) for commutation loops whose estimated inductance lets the switch
    node ring past the switch's absolute maximum (haslam.physics.criteria): block when the rating is the
    part's, warn when it is the prior's. Over the derated line but under V_abs is the term's own
    over-budget price, not a hazard here (the routed evaluator reports it)."""
    out = []
    for r in rows:
        info = r.get("info") or {}
        if r.get("kind") != "commutation" or not info.get("L_abs_nH"):
            continue
        L, la = float(r.get("value", 0.0)), float(info["L_abs_nH"])
        if L <= la:
            continue
        known = bool(info.get("V_abs_known"))
        # block only when both ends are the board's: the part's rating and a named input voltage. On an
        # unnamed rail V_in is a prior (priors.cell_v_in), so the ring past V_abs is an estimate: warn.
        sure = known and not info.get("V_in_prior")
        out.append(dict(code="hot_loop_over_abs_max", severity="block" if sure else "warn", category="electrical",
                        message=(f"{r.get('id')}: the hot loop's estimated {L:.2g} nH lets the switch node ring past "
                                 f"its {info.get('V_abs'):g} V absolute maximum (at most {la:.2g} nH)"
                                 + ("" if known else "; the rating is a prior, the part may be rated higher")
                                 + (f"; the input voltage {info.get('V_in'):g} V is a prior (the rail has no named "
                                    f"voltage)" if info.get("V_in_prior") else "")),
                        objects=list(r.get("members") or [])[:8],
                        evidence=dict(L_nH=round(L, 3), L_abs_nH=round(la, 3), V_in=info.get("V_in"),
                                      V_abs=info.get("V_abs"), V_abs_source=info.get("V_abs_source") or ("part" if known else "prior"),
                                      V_in_source="prior" if info.get("V_in_prior") else "board",
                                      limit_source="haslam.physics.criteria: peak <= V_abs (derate 1)"),
                        fix="place the input capacitor beside the switch and its ground pin, same side, with the "
                            "return on the adjacent plane" + ("" if known else "; or state the switch's V_max")
                            + ("; or name the input rail's voltage" if info.get("V_in_prior") else "")))
    return out


def physics_summary(terms, poses, breakdown=True):
    """Physics scorecard: the annealer's linear total, the official total with the
    over-budget barrier (priors.phi), and per-structure utilization."""
    rows = terms.breakdown(poses)
    try:
        from haslam.physics.priors import Knobs, phi
        beta = Knobs().barrier
    except ImportError:
        def phi(u, b):
            return u
        beta = 0.0
    lin = sum(float(r.get("confidence", 1.0)) * float(r.get("util", r.get("utilization", 0.0))) for r in rows)
    off = sum(float(r.get("confidence", 1.0)) * phi(float(r.get("util", r.get("utilization", 0.0))), beta)
              for r in rows)
    out = dict(total_linear=round(lin, 4), total=round(off, 4), structures=len(rows),
               over_budget=sum(1 for r in rows if float(r.get("util", r.get("utilization", 0.0))) > 1.0))
    hz = hot_loop_hazards(rows)
    if hz:
        out["hazards"] = hz
    if breakdown:
        out["breakdown"] = [dict(id=r.get("id"), kind=r.get("kind"), util=round(float(r.get("util", r.get("utilization", 0.0))), 4),
                                 value=round(float(r.get("value", 0.0)), 4), unit=r.get("unit"),
                                 members=r.get("members", [])[:8]) for r in rows[:40]]
    return out


# The severity ladder (haslam-exact-legality.md, "Severity ladder"): strict first, level_c only when
# strict cannot fit. On 113 boards whose projects waive checks (decide-ab, legality-ab2, k=2) strict
# was legal under the real rules on 46% of runs against level_c's 28%, but left 12 boards with
# placement shorts against 6: when the drawn courtyards do not fit, the placer piles parts up.
LADDER = "strict_then_level_c"
LADDER_STRICT_SHARE = 0.55   # strict's share of the caller's time; level_c gets the rest (>= 45%)
LADDER_MIN_S = 20.0          # a level_c rung with less time left than this is not started
LADDER_MAX_UTIL = 1.0        # strict is skipped when drawn courtyards fill more than the board on a side
LADDER_KICAD_FRAC = 0.15     # each rung keeps this share of its time (at least LADDER_KICAD_MIN_S, at most
LADDER_KICAD_MIN_S = 30.0    # half) for the caller's check: KiCad's DRC loop and the write
ELECTRICAL = ("shorting_items", "clearance", "hole_clearance")   # errors that make a board not work


def resolve_severity(board, board_path=None, opts=None):
    """The placement legality mode: the project's HASLAM_PLACE_SEVERITY text variable, else
    opts['place_severity'], else the HASLAM_PLACE_SEVERITY environment variable, else
    PLACE_SEVERITY. One of 'strict_then_level_c', 'strict', 'level_c', 'board'."""
    mode = _severity_mode(board, board_path, opts) or os.environ.get("HASLAM_PLACE_SEVERITY") or PLACE_SEVERITY
    mode = str(mode).strip().lower().replace("-", "_")
    if mode not in (LADDER, "strict", "level_c", "board"):
        raise ValueError(f"place severity {mode!r}: '{LADDER}', 'strict', 'level_c' or 'board'")
    return mode


def waives_courtyards(board):
    """The board's project downgrades courtyards_overlap: the only case where level_c differs
    from strict (Problem._severities: cy_shrink)."""
    sev = getattr(getattr(board, "rules", None), "severities", None) or {}
    return sev.get("courtyards_overlap", "error") != "error"


def placement_errors(res):
    """{type: count} of the placement errors a result leaves: the exact check's findings, and
    KiCad's errors the placer can repair on the board as written (report kicad_verdict, set by
    haslam.cli's KiCad loop). Both often name the same error, so a type counts the larger of the two."""
    rep = res.report
    out = {}
    ex = rep.get("exact")
    for v in ex if isinstance(ex, list) else ():
        t = v.get("type", "?")
        out[t] = out.get(t, 0) + 1
    for t, n in ((rep.get("kicad_verdict") or {}).get("by_type") or {}).items():
        out[t] = max(out.get(t, 0), int(n))
    return out


def rung_key(errs):
    """Better is smaller: no shorts or clearance errors first, then fewer of them, then fewer
    placement errors (soldiercrab: strict 18 shorts and 18 clearance but 56 errors in all against
    level_c's 16 and 9 in 78, mostly mask bridges; the total alone kept strict)."""
    el = sum(errs.get(t, 0) for t in ELECTRICAL)
    return (el > 0, el, sum(errs.values()))


def kicad_checked(res):
    """KiCad's DRC judged the result as written (the caller's verify ran its loop)."""
    return (res.verified or {}).get("clean") is not None and "kicad_verdict" in res.report


def rung_rank(res):
    """Smaller is better: a KiCad-judged rung first (an exact-check count alone never beats
    KiCad's: openaio's unjudged strict rung had 3 electrical findings and 38-55 shorts), then
    rung_key of KiCad's placer errors when judged, else of placement_errors."""
    ck = kicad_checked(res)
    errs = dict((res.report.get("kicad_verdict") or {}).get("by_type") or {}) if ck else placement_errors(res)
    return (0 if ck else 1,) + rung_key(errs)


def courtyard_margin_overlaps(P, st, min_area=1e-4, max_pairs=40):
    """Pairs of parts (at least one movable) whose drawn courtyards, deflated as KiCad's DRC does,
    overlap at the state's poses: [(ref, ref, mm^2, layer)], largest first. Under level_c these
    are the margins the take-in let neighbours share."""
    from shapely.strtree import STRtree
    from haslam.board import transform
    defl = float(getattr(P, "max_error", 0.0) or 0.0)
    by_layer = {}
    for p in P.parts:
        x, y, rot, side = st.pose(p.i)
        own_l, opp_l = transform.courtyard_layers(p.fp, side)
        for which, layer in (("own", own_l), ("opposite", opp_l)):
            for g in transform.courtyard(p.fp, x, y, rot, side, which=which, deflate=defl) or ():
                if g is not None and not g.is_empty:
                    by_layer.setdefault(layer, []).append((p.i, g))
    out = []
    for layer, items in by_layer.items():
        tree = STRtree([g for _, g in items])
        for a, (i, g) in enumerate(items):
            for b in tree.query(g):
                b = int(b)
                j, h = items[b]
                if b <= a or j == i or not (P.parts[i].movable or P.parts[j].movable):
                    continue
                area = g.intersection(h).area
                if area > min_area:
                    out.append((P.parts[i].ref, P.parts[j].ref, round(area, 4), layer))
    out.sort(key=lambda r: -r[2])
    return out[:max_pairs]


def _rung_summary(res, seconds):
    errs = placement_errors(res)
    return dict(severity=res.report.get("severity_used"), legal=not errs, errors=sum(errs.values()),
                by_type=errs, electrical=sum(errs.get(t, 0) for t in ELECTRICAL),
                relax_bodies=res.report.get("relax_bodies"), hpwl=res.report.get("hpwl"),
                kicad_verified=kicad_checked(res),
                kicad_errors=(res.report.get("kicad_verdict") or {}).get("by_type") if kicad_checked(res) else None,
                seconds=round(seconds, 1))



CHAN_UTIL_FULL = 0.65    # place_chan_util_gate: the channel term at full weight up to this utilization,
CHAN_UTIL_OFF = 0.70     # scaled linearly to zero here (chan-room: placements start failing at 0.70 in both arms)


def max_movable_utilization(P):
    """The movable parts' area over the free area, on the fuller side (Problem.utilization)."""
    return float(max(P.utilization()))


def util_gate(P):
    """The channel term's weight factor on a board this full: 1 at or below CHAN_UTIL_FULL, 0 at or
    above CHAN_UTIL_OFF, linear between. chan-room (7 crowded boards, outlines scaled from native
    down to 0.45, 396 placements): no placement fails in either arm below 0.65 (0 of 168); from
    0.70 a third fail in both arms, and chan3 then makes the failures worse (part-to-part shorts
    752 against 568), not more frequent. So the term is off where placements start to fail."""
    u = max_movable_utilization(P)
    return min(1.0, max(0.0, (CHAN_UTIL_OFF - u) / (CHAN_UTIL_OFF - CHAN_UTIL_FULL)))


def header_gate(P, st):
    """The movable edge headers (haslam.place.crowded: header_row) with no grid-legal spot on the board
    (fits_nowhere), by reference; empty when there are none. place_chan_header_gate switches the
    channel term off on such a board: its placement is infeasible with or without the term, and in
    chan-gated-m6 every extra part-to-part short of the term was such a header stacked on another
    part (xenon HEAD1, qt-py JP1/JP3, itsybitsy-rp2040 JP4; chan-gate-guard: itsybitsy-m0 JP4 at
    utilization 0.674, inside the utilization ramp). A failing detector leaves the term on."""
    from . import crowded
    try:
        return sorted(P.parts[i].ref for i in crowded.edge_headers(P) if crowded.fits_nowhere(P, st, i))
    except Exception:       # noqa: BLE001 - a gate, never lose the placement over it
        return []


def _channel_weight(P, st, w_chan, zone_tab, kw, board_path, opts):
    """The routing-channel term's weight, its pad-to-edge table (place_chan_edge 1:
    exact.channel_edge_term, else None), its report (the halo overlap of pairs with a movable
    part at the anneal's seed, / A0, and the edge part at weight 1) and the edge table at
    weight 1 for the final report.

    A cap on the weight from the seed's cost (place_chan_cap, tried on this branch) does not
    work: the seed's overlap is that of the unlegalized start (dvhx 19 x A0, fm4dd 50 x A0)
    and says nothing about the pinches the anneal ends with, so any cap on it switches the
    term off."""
    from haslam.route.constraints import setting
    edge_on = float(setting("place_chan_edge", board_path, opts) or 0.0) > 0
    gate = float(setting("place_chan_util_gate", board_path, opts) or 0.0) > 0
    w_set = w_chan
    util = None
    if gate:
        w_chan = w_chan * util_gate(P)
        util = round(max_movable_utilization(P), 4)
    hdr_gate = float(setting("place_chan_header_gate", board_path, opts) or 0.0) > 0
    stuck = None
    if hdr_gate and w_chan > 0:
        stuck = header_gate(P, st)
        if stuck:
            w_chan = 0.0
    A0 = exactmod.mean_part_area(P)
    ov0, np0 = exactmod.channel_overlap(P, exactmod.channel_grid(P, weight=1.0), st.X, st.Y, st.K)
    c = zone_tab.c if zone_tab is not None else zonesmod.raster_cell(P)
    e1 = exactmod.channel_edge_term(P, 1.0, A0, c) if edge_on else None
    edge0 = float(sum(e1.part(i, st.X[i], st.Y[i], st.K[i]) for i in P.mov)) if e1 is not None else 0.0
    rep = dict(w_chan=w_chan, w_set=w_set, util_gate=gate, util=util, header_gate=hdr_gate, stuck_headers=stuck,
               edge=edge_on, A0=round(A0, 3), seed_overlap=round(ov0 / A0, 5), seed_pairs=np0,
               seed_edge=round(edge0, 5))
    edge_tab = None
    if e1 is not None and w_chan > 0:
        edge_tab = exactmod.channel_edge_term(P, w_chan, A0, c)
        rep.update(e1.info, edge_weight=w_chan)
    return w_chan, edge_tab, rep, e1


def _channel_final(P, st, rep, e1):
    """The channel report after the anneal: halo overlap of pairs with a movable part (/ A0)
    and the edge part at weight 1 (e1: the edge table at weight 1, or None)."""
    ov, npairs = exactmod.channel_overlap(P, exactmod.channel_grid(P, weight=1.0), st.X, st.Y, st.K)
    rep.update(final_overlap=round(ov / rep["A0"], 5), final_pairs=npairs)
    if e1 is not None:
        rep["final_edge"] = round(float(sum(e1.part(i, st.X[i], st.Y[i], st.K[i]) for i in P.mov)), 5)


def place(board, seed=0, time_s=300.0, physics=True, brief=None, workers=None, log=None, anneal=True,
          edge_mate=False, anneal_args=None, angle_step=None, fixed=(), board_path=None, opts=None,
          verify=None, relations=None):
    """Place the unlocked footprints of `board` within `time_s` seconds (resolve_severity picks
    the legality profile). The default, 'strict_then_level_c', places at 'strict' with body
    relaxation off, in LADDER_STRICT_SHARE of the time; when that leaves placement errors
    (placement_errors: the exact check, and KiCad's verdict when `verify` gives one) it places
    again from a fresh seed at 'level_c', with relax_bodies as set, in the time left, and keeps
    level_c unless strict was better (rung_rank: a KiCad-judged rung first, then rung_key of
    KiCad's counts). Strict is skipped, and level_c gets the whole time, when drawn courtyards
    cover more than the board on a side (LADDER_MAX_UTIL). Each rung ends its placement
    LADDER_KICAD_FRAC of its share early (hard_end), for `verify`. Order of softening: strict courtyards, then
    Level C courtyards, then (relax_bodies 'escalate') bodies freed to their pads, the riskiest.
    A project that does not waive courtyards_overlap has level_c = strict: one strict rung, with
    relax_bodies as set. `verify(res, end)`: the caller's check of a rung (haslam.cli: write the
    board and run KiCad's DRC loop until `end`, monotonic seconds), called on each rung of a
    two-rung ladder; its return value is kept as res.verified. Report: severity_used,
    severity_ladder, and a severity_fallback hazard when the fallback ran. `relations`: an
    intent's compiled relations (haslam.place.relations.Bundle), applied in every rung.

    The work clock counts from zero inside (haslam.budget.frame): the result does not depend on what the
    process did before the call."""
    with budget_frame():
        res = _place(board, seed=seed, time_s=time_s, physics=physics, brief=brief, workers=workers, log=log,
                     anneal=anneal, edge_mate=edge_mate, anneal_args=anneal_args, angle_step=angle_step,
                     fixed=fixed, board_path=board_path, opts=opts, verify=verify, relations=relations)
        repack_after(res, time_s=time_s, seed=seed, board_path=board_path, opts=opts, log=log)
        return res


REPACK_MAX_S = 30.0     # exact_repack: at most this long, after the placement's own time
REPACK_FRAC = 0.1       # and at most this share of the next stage's time (opts next_stage_s, else time_s)


def repack_after(res, time_s, seed=0, board_path=None, opts=None, log=None):
    """With setting exact_repack: when the placement ends with exact findings, haslam.place.repack on
    min(REPACK_MAX_S, REPACK_FRAC x the next stage's time), time beyond the placement's own that the
    caller takes from the next stage (the joint loop's routing: it routes in what is left; haslam place:
    its KiCad loop). The repack keeps a packing only if the findings fall; then the report's exact
    check, grid verdict, HPWL and physics are redone and the poses updated, and a caller's KiCad
    verdict (res.verified) is dropped, as it judged the board before. A placement that ends legal,
    and every one the repack cannot improve, is left as it is."""
    from haslam.route.constraints import setting
    rep = res.report
    if not int(setting("exact_repack", board_path, opts)) or not rep.get("exact"):
        return
    P, st = res.problem, res.state
    if P is None or st is None:
        return
    nxt = float((opts or {}).get("next_stage_s") or time_s)
    share = min(REPACK_MAX_S, REPACK_FRAC * nxt)
    from .repack import repack
    try:
        rr = repack(P, st, time_s=share, seed=seed, log=log)
    except Exception as e:      # noqa: BLE001 - a repair pass; never lose the placement
        rep["exact_repack"] = dict(error=f"{type(e).__name__}: {e}", time_s=round(share, 1))
        return
    rr["time_s"] = round(share, 1)
    rep["exact_repack"] = rr
    if not rr.get("kept"):
        return
    rep["exact"] = exact_check(P, st)
    rep.update(grid_verdict(P, st, rep["exact"]))
    rep["hpwl"] = round(st.hpwl(), 2)
    rep["hpwl_signal"] = round(st.hpwl(signal_only=True), 2)
    res.poses.update(st.poses())
    res.verified = None
    try:
        final_physics(res)
    except Exception as e:      # noqa: BLE001 - a report field; never lose the placement
        rep["physics_error"] = f"{type(e).__name__}: {e}"


def _place(board, seed=0, time_s=300.0, physics=True, brief=None, workers=None, log=None, anneal=True,
           edge_mate=False, anneal_args=None, angle_step=None, fixed=(), board_path=None, opts=None,
           verify=None, relations=None):
    log = log or (lambda *a, **k: None)
    kw = dict(seed=seed, physics=physics, workers=workers, log=log, anneal=anneal, edge_mate=edge_mate,
              anneal_args=anneal_args, angle_step=angle_step, fixed=fixed, board_path=board_path, opts=opts,
              relations=relations)
    from haslam.route.constraints import setting
    split_mode = int(setting("barrier_split", board_path, opts))
    if split_mode >= 1:
        # a board split by voids or all-layer keepouts: each region placed on its own (haslam.place.barriers);
        # 2 also probes that each region can legalize its parts first, moving those it cannot (fit_split)
        from . import barriers
        t_split = clock_now()
        split = barriers.true_split(board)
        skipped, fit = None, None
        kw2 = {k: v for k, v in kw.items() if k not in ("seed", "log")}
        kw2["opts"] = dict(opts or {}, anneal_own_time=False)     # the regions share one time
        if split is not None and split.over_capacity:
            log(f"barrier split skipped: regions {split.over_capacity} cannot hold their parts")
            skipped = dict(skipped="over_capacity", regions=len(split.regions), over_capacity=split.over_capacity)
        elif split is not None and split_mode >= 2:
            fitted, fit = barriers.fit_split(place, board, split, seed=seed, time_s=barriers.PROBE_FRAC * float(time_s),
                                             log=log, **kw2)
            if fitted is None:
                skipped = dict(skipped="unfit", regions=len(split.regions), fit=fit)
            split = fitted
        # mode 1 keeps its whole budget as before; mode 2 gives the regions what the probes left
        left = time_s if fit is None else max(float(time_s) - (clock_now() - t_split), 0.5 * float(time_s))
        if split is not None and skipped is None:
            res = barriers.place_split(place, board, split, seed=seed, time_s=left, log=log, verify=verify, **kw2)
            if fit is not None:
                res.report["barrier_split"]["fit"] = fit
            # guard: no part may collide with a part of another region on the merged board (each region sees only
            # itself and the fixed parts that reach it); otherwise the board is placed whole instead, as for an
            # unfit split
            bad = barriers.merge_findings(board, res.poses, split.regions)
            if not bad:
                return res
            log(f"barrier split dropped: {len(bad)} collisions across regions on the merged board, "
                f"e.g. {bad[0].get('type')} {bad[0].get('refs')}")
            skipped = dict(skipped="illegal_merge", regions=len(split.regions), findings=len(bad),
                           examples=[dict(type=f.get("type"), refs=f.get("refs")) for f in bad[:10]])
            if fit is not None:
                skipped["fit"] = fit
        if skipped is not None:
            opts = dict(opts or {}, barrier_split=0)
            res = place(board, seed=seed, time_s=left, physics=physics, brief=brief, workers=workers, log=log,
                        anneal=anneal, edge_mate=edge_mate, anneal_args=anneal_args, angle_step=angle_step,
                        fixed=fixed, board_path=board_path, opts=opts, verify=verify, relations=relations)
            res.report["barrier_split"] = skipped
            return res
    mode = resolve_severity(board, board_path, opts)
    if mode != LADDER:
        return _place_rung(board, time_s=time_s, brief=brief, severity=mode, **kw)
    ladder = dict(mode=LADDER, strict_share=LADDER_STRICT_SHARE)
    if not waives_courtyards(board):
        res = _place_rung(board, time_s=time_s, brief=brief, severity="strict", **kw)
        ladder.update(rungs=1, fallback=None,
                      note="the project does not waive courtyards_overlap, so level_c is the same as strict")
        res.report["severity_ladder"] = ladder
        return res
    t0 = clock_now()
    end = t0 + float(time_s)
    src = None
    if brief is None:           # once for both rungs
        try:
            brief, src = make_brief(board)
        except Exception as e:  # noqa: BLE001 - comprehension must not stop placement
            log(f"brief failed ({type(e).__name__}: {e}); placing without it")
            brief, src = {}, "none"

    def kicad_reserve(share):
        # the end of a rung's share kept for the caller's check (KiCad's DRC loop, the write)
        return 0.0 if verify is None else min(0.5 * share, max(LADDER_KICAD_MIN_S, LADDER_KICAD_FRAC * share))
    t_strict = LADDER_STRICT_SHARE * float(time_s)
    res1 = kicad_reserve(t_strict)
    ladder.update(kicad_reserve_s=round(res1, 1))
    log(f"severity ladder: strict first ({t_strict:.0f} s of {float(time_s):.0f} s, {res1:.0f} s of it for KiCad), "
        "level_c if it cannot fit")
    r1 = _place_rung(board, time_s=t_strict - res1, brief=brief, severity="strict", relax="off",
                     hard_end=t0 + t_strict - res1, max_util=LADDER_MAX_UTIL, **kw)
    aborted = r1.report.get("aborted")
    if (opts or {}).get("anneal_own_time"):
        end += r1.report.get("anneal_extra_s", 0.0)
        t_strict += r1.report.get("anneal_extra_s", 0.0)
    if src is not None:
        r1.report["brief"]["source"] = src
    if aborted:
        e1 = {}
        ladder["strict"] = dict(severity="strict", skipped=aborted,
                                utilization=(r1.report.get("problem") or {}).get("utilization"),
                                seconds=round(clock_now() - t0, 1))
        why = dict(errors=None, by_type={}, source="occupancy", reason=aborted)
        log(f"severity ladder: strict skipped ({aborted}); level_c with the whole time")
    else:
        if verify is not None and r1.poses:
            r1.verified = verify(r1, t0 + t_strict)
        e1 = placement_errors(r1)
        ladder["strict"] = _rung_summary(r1, clock_now() - t0)
        if not e1:
            ladder.update(rungs=1, fallback=None)
            r1.report["severity_ladder"] = ladder
            return r1
        why = dict(errors=sum(e1.values()), by_type=e1,
                   source="exact check and KiCad DRC" if kicad_checked(r1) else "exact check")
    ladder["fallback"] = why
    left = end - clock_now()
    if not aborted:
        log(f"severity ladder: strict left {why['errors']} placement errors {e1}; level_c with {left:.0f} s left")
    if left < LADDER_MIN_S and not aborted:
        ladder.update(rungs=1, skipped=f"{left:.0f} s left, under {LADDER_MIN_S:.0f} s")
        r1.report["severity_ladder"] = ladder
        r1.report.setdefault("hazards", []).append(dict(
            code="severity_fallback", severity="warn", category="assembly",
            message=(f"Placed with drawn courtyards (strict), which left {why['errors']} placement errors; "
                     "too little time was left to try IPC Level C courtyards (level_c)."),
            objects=[], evidence=dict(used="strict", strict_errors=e1, seconds_left=round(left, 1)),
            fix="Re-place with more time, or with --severity level_c."))
        return r1
    t1 = clock_now()
    res2 = kicad_reserve(left)
    r2 = _place_rung(board, time_s=left - res2, brief=brief, severity="level_c", hard_end=t1 + left - res2, **kw)
    if verify is not None and r2.poses:
        r2.verified = verify(r2, end)
    e2 = placement_errors(r2)
    ladder["level_c"] = _rung_summary(r2, clock_now() - t1)
    both = sum(r.report.get("anneal_extra_s") or 0.0 for r in (r1, r2))      # the kept rung reports both
    r1.report["anneal_extra_s"] = r2.report["anneal_extra_s"] = round(both, 1)
    if src is not None:
        r2.report["brief"]["source"] = src
    # a rung KiCad has judged beats one only the exact check has; two judged rungs compare KiCad's counts
    keep_c = bool(aborted) or rung_rank(r2) < rung_rank(r1)
    res = r2 if keep_c else r1
    ladder.update(rungs=1 if aborted else 2, chosen="level_c" if keep_c else "strict",
                  seconds=round(clock_now() - t0, 1))
    res.report["severity_ladder"] = ladder
    if keep_c:
        P, st = r2.problem, r2.state
        pairs = courtyard_margin_overlaps(P, st) if (P is not None and st is not None) else []
        refs = []
        for a, b, _, _ in pairs:
            refs += [r for r in (a, b) if r not in refs]
        left_cy = e2.get("courtyards_overlap", 0)
        what = (f"Drawn courtyards (strict) cannot fit: {aborted}, so strict was not tried. " if aborted else
                f"Drawn courtyards (strict) did not fit: strict left {why['errors']} placement errors "
                f"({', '.join(f'{k} {v}' for k, v in sorted(e1.items()))}). ")
        res.report.setdefault("hazards", []).append(dict(
            code="severity_fallback", severity="warn" if left_cy else "info", category="assembly",
            message=(what + f"haslam placed with IPC Level C courtyards (level_c): each courtyard taken in by "
                     f"{P.cy_shrink:.2f} mm, as the project waives courtyards_overlap. {len(pairs)} pairs of parts "
                     "share courtyard margin" + (f"; {left_cy} courtyard overlaps remain even so." if left_cy else ".")),
            objects=refs[:40],
            evidence=dict(used="level_c", courtyard_shrink_mm=P.cy_shrink, strict_errors=e1, level_c_errors=e2,
                          strict_skipped=aborted or None,
                          margin_pairs=[dict(a=a, b=b, mm2=m, layer=ly) for a, b, m, ly in pairs],
                          source="haslam.place.pipeline LADDER; IPC-7351 courtyard excess B 0.25 / C 0.10 mm"),
            fix="Check the listed parts' spacing for assembly, give the board more room, or re-place with "
                "--severity strict (full courtyards; the dense parts may then collide)."))
    else:
        res.report.setdefault("hazards", []).append(dict(
            code="severity_fallback", severity="info", category="assembly",
            message=(f"Drawn courtyards (strict) left {why['errors']} placement errors; IPC Level C courtyards "
                     f"(level_c) were tried and left {sum(e2.values())}, no better, so the strict placement is kept."),
            objects=[], evidence=dict(used="strict", strict_errors=e1, level_c_errors=e2),
            fix="Give the board more room, fix parts in place, or remove parts."))
    log(f"severity ladder: kept {ladder['chosen']} (strict {None if aborted else rung_rank(r1)}, "
        f"level_c {rung_rank(r2)})")
    return res


def _place_rung(board, seed=0, time_s=300.0, physics=True, brief=None, workers=None, log=None, anneal=True,
                edge_mate=False, anneal_args=None, angle_step=None, fixed=(), board_path=None, opts=None,
                severity=None, relax=None, hard_end=None, max_util=None, relations=None):
    """One placement at one legality profile (place() runs one or two of these). `severity`:
    'strict', 'level_c' or 'board' (None: _severity_mode); `relax`: a relax_bodies mode that
    overrides the setting (the strict rung of the severity ladder runs with 'off'). The ladder's
    rungs only: `hard_end` (monotonic seconds) caps the stages that otherwise take a minimum
    time (escalation, final legalization, the closed loop and its diagnosis, the order and silk
    passes), so a rung ends in its share; `max_util`: return at once, with report['aborted'] and
    no poses, when the parts' occupancy on a side is over this fraction of the board (they
    cannot all fit). `relations`: the intent's compiled relations (haslam.place.relations): held parts
    fixed, edge pins, rotation sets, order rules, label-term pulls and keep-away overlap classes;
    report: relations_applied (with haslam's own default rows, D-...)."""
    t0 = clock_now()

    def cap(s):     # a stage's time, within hard_end
        return s if hard_end is None else max(1.0, min(s, hard_end - clock_now()))

    def late():
        return hard_end is not None and clock_now() >= hard_end - 1.0
    log = log or (lambda *a, **k: None)
    workers = workers or _default_workers()
    rep = dict(seed=seed, time_s=time_s, physics=physics, workers=workers, stages={})

    def stage(name, t):
        rep["stages"][name] = round(clock_now() - t, 3)
        lap(name)           # the ledger's side row for this step (haslam.budget.lap)

    def trace(name, state):
        # physics after each stage that can move parts (anneal, legalize, the exact repairs),
        # so a physics-blind stage's cost shows in the report (audit P6)
        if report_terms is not None:
            physics_trace(rep, name, report_terms, {p.uuid: state.pose(p.i) for p in P.parts})

    # ---- brief (net roles for both arms; structures only with physics)
    t = clock_now()
    src = "given"
    if brief is None:
        try:
            brief, src = make_brief(board)
        except Exception as e:  # comprehension must not stop placement
            log(f"brief failed ({type(e).__name__}: {e}); placing without it")
            brief, src = {}, "none"
    rejected = getattr(board.rules, "dru_rejected", "") if board.rules else ""
    if rejected:   # kicad_file.read_rules: KiCad drops the file, so no custom rules apply
        rep["dru_rejected"] = rejected
        log(f"rules: KiCad drops the .kicad_dru ({rejected}); placing with net-class and board rules only")
    rep["brief"] = dict(source=src, structures=len((brief or {}).get("structures") or []),
                        labels=len((brief or {}).get("labels") or []))
    if (brief or {}).get("intent_use"):
        rep["intent_use"] = brief["intent_use"]      # each intent term and knob, and which stage reads it
    stage("brief", t)

    t = clock_now()
    # Footprints that carry Edge.Cuts but sit in the staging area: the task does not say where
    # the board edge they draw goes. Held where they are and reported (default), or, with
    # edge_mate, put where their open pieces close the outline exactly.
    mated = edges.mate(board, log=log) if edge_mate else {}
    if mated:
        rep["edge_mated"] = {u: list(p) for u, p in mated.items()}
    # Footprints carrying Edge.Cuts are fixed obstacles (spec-5 tasks keep them in place and
    # score moving them as illegal); staged ones cannot be placed: the board is flagged.
    held = [fp for fp in board.footprints if fp.edge_cuts and not fp.locked]
    staged = [fp for fp in held if not fp.on_board]
    if staged:
        rep["outline_incomplete"] = sorted(fp.ref for fp in staged)
        log(f"outline_incomplete: staged footprints carry Edge.Cuts ({', '.join(rep['outline_incomplete'][:8])}); "
            "held off the board, the board cannot be legal")
    # parts held at their input pose by the caller (haslam place --fix / --fix-class: the board's
    # mechanical interface): fixed obstacles like locked parts, their nets still pulling
    fixed = set(fixed or ())
    rel = relations
    if rel is None and (brief or {}).get("relations"):
        # the board's own intent file (<stem>.haslam_intent.json, read into the brief): its relations, compiled
        # here as `haslam place --intent` does; a name it gets wrong is reported, and placement goes on without
        from .relations import from_brief
        rel, err = from_brief(board, brief, board_path, opts)
        if err:
            rep["relations_error"] = err
            log(f"intent file relations not applied: {err}")
        dropped = ((brief or {}).get("relations") or {}).get("dropped")
        if dropped:                 # rows that failed their own shape check; the rest of the intent applies
            rep["relations_dropped"] = dropped
            log(f"intent file: {len(dropped)} relation(s) dropped: "
                + "; ".join(f"{d['id']}: {d['error']}" for d in dropped[:5]))
    if rel is not None:
        rel.applied, rel.struct_parts = {}, {}
        fixed |= set(rel.hold)
        rep["relations_applied"] = dict(held=sorted(rel._ref(u) for u in rel.hold), defaults=[],
                                        rotations={rel._ref(u): v for u, v in rel.rotations.items()})
    if fixed:
        staged_fixed = sorted(fp.ref for fp in board.footprints if fp.uuid in fixed and not fp.on_board)
        rep["fixed"] = dict(n=len(fixed), refs=sorted(fp.ref for fp in board.footprints if fp.uuid in fixed)[:80])
        if staged_fixed:
            rep["fixed"]["staged"] = staged_fixed
            log(f"fixed parts off the board (they stay there): {', '.join(staged_fixed[:8])}")
    # user-facing connectors (USB, barrel, audio, RJ, video: on an edge on every human board,
    # haslam.place.edge_check) the caller left free: pinned to the board edge, facing out, at the
    # free edge spot nearest their seed position, then held like fixed parts (audit P4)
    from haslam.route.constraints import setting
    edge_mode = int(setting("connector_edge", board_path, opts))
    pinned = {}
    if edge_mode >= 2 or (rel is not None and rel.pins):
        board, pinned = _pin_edge_connectors(board, brief, held, fixed, angle_step, seed, rep, log,
                                             auto=edge_mode >= 2, relations=rel)
        fixed = fixed | set(pinned)
    if rel is not None and rel.near_pins:
        # required near to a fixed part's pin (a decap at a locked sensor): placed first within its distance,
        # then held like a fixed part (as an on_edge pin)
        board, npin = _pin_near(board, brief, held, fixed, angle_step, rep, log, rel)
        fixed = fixed | set(npin)
        pinned = {**pinned, **npin}
    # header rows spanning a board side (Feather, ItsyBitsy, QT Py): pinned to a parallel edge,
    # then held like fixed parts (haslam.place.crowded; off by default)
    # and (place_edge_slot) every movable part whose courtyard cannot fit the board
    hdr_on = bool(int(setting("place_edge_headers", board_path, opts)))
    slot_on = bool(int(setting("place_edge_slot", board_path, opts)))
    if hdr_on or slot_on:
        board, hdr = _pin_edge_headers(board, brief, held, fixed, angle_step, rep, log, headers=hdr_on,
                                       unfit=slot_on, board_path=board_path, opts=opts)
        fixed = fixed | set(hdr)
        pinned = {**pinned, **hdr}
    grid_step = None

    def build(b, frozen):
        P_ = Problem.build(b, grid=grid_step, net_kinds=_net_kinds(brief), held={fp.uuid for fp in held} | frozen,
                           angle_step=angle_step, severity=severity or _severity_mode(board, board_path, opts),
                           part_rotations=rel.rotations if rel is not None else None,
                           custom_pad_copper=float(setting("place_custom_pad_copper", board_path, opts) or 0.0) > 0)
        if rel is not None and rel.kin:
            # required regions: hard keep-ins every later stage honours (Problem.set_keep_in)
            kin = P_.set_keep_in(rel.keep_in(P_))
            rep["relations_applied"]["keep_in"] = sorted(P_.parts[i].ref for i in kin)
        return P_

    P = build(board, fixed)
    # near capacity the grid's outward rounding costs the room that is missing: one step finer
    from . import crowded as crowdedmod
    fine_u = float(setting("place_fine_grid_util", board_path, opts) or 0.0)
    g_fine = crowdedmod.finer_grid(P, fine_u) if fine_u > 0 else None
    if g_fine is not None:
        rep["fine_grid"] = dict(util=round(max(P.utilization()), 4), from_mm=P.g, to_mm=g_fine)
        grid_step = g_fine
        P = build(board, fixed)
    if int(setting("anchor_tight", board_path, opts)):
        anchored, hung = _anchor_tight_parts(P, rep, log, board_path=board_path)
        if anchored:
            # held like fixed parts from here on; every other stage works around them
            from . import edge_check
            board = edge_check.with_poses(board, anchored)
            fixed = fixed | set(anchored)
            pinned = {**pinned, **anchored}
            P = build(board, fixed)
            P.allow_overhang([p.i for p in P.parts if p.movable and p.ref in hung])
    # parts haslam fixed itself (edge pins, anchored tight parts): KiCad errors among them are the placement's
    P.haslam_placed = {p.i for p in P.parts if p.uuid in pinned}
    rep["severity"] = dict(mode=P.severity_mode, project_downgrades=dict(P.downgraded))
    rep["severity_used"] = P.severity_mode
    rep.setdefault("hazards", []).extend(P.severity_hazards())
    if fixed_text(board):
        # board-level copper text: KiCad's glyphs for the exact check (and the silk texts with
        # them, one pcbnew call)
        rep["silk_text"] = exactmod.refine_silk_text(P, log=log)
    if angle_step:
        rep["angle_step"] = angle_step
    # relax_bodies (haslam-exact-legality.md, "Bodies"): 'escalate' (default, decide-ab tier 1) frees the
    # body of a part without a courtyard to its pads only when legalization or the floorplan fails;
    # 'off' keeps it as an obstacle always (10 pp less probe completion on 52 dense boards); 'auto' also up front on a board over 95% full (the old behaviour)
    from haslam.route.constraints import setting
    relax_mode = str(relax or setting("relax_bodies", board_path, opts)).strip().lower()
    if relax_mode not in ("off", "escalate", "auto"):
        raise ValueError(f"relax_bodies {relax_mode!r}: 'off', 'escalate' or 'auto'")
    relax_ok = relax_mode != "off"
    rep["relax_bodies"] = relax_mode
    if relax_mode == "auto" and max(P.utilization()) > 0.95:
        rep["bodies_relaxed"] = P.relax_bodies()       # too full to treat bodies as obstacles
    from haslam.route.constraints import setting
    margin = float(setting("place_margin", board_path, opts))
    if margin < 0:
        margin = P.auto_margin()
    else:
        rep["margin_set"] = margin
    # haslam.place.margin_gate: the margin only on boards dense per copper layer, and within each
    # region's own room (sub-boards between cutouts, rule-area walls)
    from . import margin_gate as MG
    gate_t = float(setting("place_margin_gate", board_path, opts))
    if margin > 0 and gate_t > 0:
        keep, why = MG.gate(board, gate_t)
        rep["margin_gate"] = dict(keep=keep, why=why, margin_mm=round(margin, 3))
        if not keep:
            margin = 0.0
    if margin > 0 and int(setting("place_margin_regions", board_path, opts)):
        from .problem import margin_for_util
        P.margin_cap, rep["margin_regions"] = MG.caps(P, margin_for_util)
    P.set_margin(margin)
    # escape bands (haslam.place.escape_band): 1 a soft annealer term against parts unrelated to the
    # package, 2 hard occupancy against every part, 0 off
    from . import escape_band as EB
    band_mode = int(setting("escape_band", board_path, opts))
    eb, rep["escape_bands"] = EB.bands(P, board_path, opts, log)
    ef = EB.fanout(P, board_path, opts, log)
    if ef:
        rep["escape_fanout"] = {P.parts[i].ref: len(rs) for i, rs in ef.items()}
    soft_bands = eb if band_mode == 1 else {}
    hard_bands = dict(eb) if band_mode >= 2 else {}
    # heat sinks (haslam.place.heat): a part sink's body is hard occupancy on its side, like a band
    from . import heat as heatmod
    op = heatmod.operating(board_path, opts)
    if op:
        sb, rep["heat_sinks"] = heatmod.sink_bands(P, op)
        for i, b in sb.items():
            hard_bands[i] = tuple(max(x, y) for x, y in zip(hard_bands.get(i, (0.0, 0.0, 0.0, 0.0)), b))
    if hard_bands or ef:
        P.set_escape(hard_bands, fanout=ef)
    roles = _net_roles(brief)
    fast = {n for n, d in ((brief or {}).get("nets") or {}).items() if isinstance(d, dict) and d.get("subrole") == "fast_edge"}
    few = float(setting("fast_edge_weight", board_path, opts))
    for net in P.nets:
        net.weight *= few if net.name in fast else ROLE_WEIGHT.get(roles.get(net.name), 1.0)
    if fast:
        # a trade-off, not a fix: shorter fast-edge nets (fewer over t_r/2) for more total wirelength
        rep["fast_edge"] = dict(nets=len(fast & {n.name for n in P.nets}), weight=few,
                                decision="weighted" if few != 1.0 else "plain signals",
                                consequence=("nets whose driver edge can ring on this board are kept short at the cost of "
                                             "total wirelength" if few != 1.0 else "fast-edge nets placed as plain signals: "
                                             "check the edge_ringing_risk hazards"),
                                override="HASLAM_FAST_EDGE_WEIGHT (project text variable) or opts fast_edge_weight; 1 = off")
    bparts = (brief or {}).get("parts") or {}
    for p in P.parts:
        p.kind = (bparts.get(p.uuid) or {}).get("kind", "")
    stage("problem", t)
    rep["problem"] = P.summary()
    if max_util is not None and max(rep["problem"].get("utilization") or [0.0]) > max_util:
        u = max(rep["problem"]["utilization"])
        rep["aborted"] = f"occupancy {u:.3f} of the board on a side, over {max_util:g}: the parts cannot all fit"
        log(f"{P.severity_mode}: {rep['aborted']}")
        rep["seconds"] = round(clock_now() - t0, 2)
        return Result(poses={}, report=rep, state=None, problem=P)
    n = len(P.mov)
    budget = plan_budget(time_s, n)
    rep["budget_s"] = round(budget, 1)
    deadline = t0 + budget
    log(f"problem: {n} movable, {len(P.parts) - n} fixed, {len(P.nets)} nets, grid {P.g} mm, budget {budget:.0f}s")
    if n == 0:
        # nothing left to place, but parts fixed here (edge-pinned connectors, anchored tight parts) still move:
        # without them a board whose only free part was anchored kept it at its staged pose, off the board
        st = State(P)
        rep.update(legal_grid=True, exact=exact_check(P, st))
        return Result(poses={**mated, **pinned}, report=rep, state=st, problem=P)

    # ---- physics: place terms (both arms report them; only the physics arm optimizes them),
    #      structures -> macros
    macros, terms, report_terms, order = [], None, None, []
    anneal_args = dict(anneal_args or {})
    terms_knobs = anneal_args.pop("terms_knobs", None) or {}
    seed_jitter = float(anneal_args.pop("seed_jitter", 0.0) or 0.0)
    t = clock_now()
    if not (brief or {}).get("structures"):
        tsrc = "none (no structures in the brief)"     # nothing to price: skip the build
        rep["scorecard"] = dict(total_linear=0.0, total=0.0, structures=0, over_budget=0)
        rep["scorecard_seed"] = dict(rep["scorecard"])
    else:
        try:
            # the annealer prices utilization linearly (no over-budget barrier) and saturates
            # it beyond 3x budget (log tail), so a structure far over budget for any
            # placement keeps a gradient without outbidding the rest. On the 7 split-B
            # boards with place terms x 2 seeds: linear scorecard 23.2 vs 23.6 with the
            # terms' own u_sat 10, same HPWL, buck hot loops 6.7 vs 8.0 nH (olimex, human
            # 5.9) and 1.70 vs 1.78 nH (noisecard)
            knobs = dict(u_sat=SA_U_SAT)
            from haslam.route.constraints import setting
            pp = str(setting("power_pull", board_path, opts)).strip().lower()
            if pp not in ("off", "bulk", "i2r", "both"):
                raise ValueError(f"power_pull {pp!r}: 'off', 'bulk', 'i2r' or 'both'")
            if pp != "off":
                knobs["power_pull"] = pp
            if pp in ("i2r", "both"):
                # every pad's own current: the evaluator's DC plan under the board's facts (operating facts, else its
                # intent file, else class priors); a held stage's module states its nets' currents (stage_feeds)
                from haslam.excite.beliefs import board_facts
                from haslam.physics import feeds as FE
                try:
                    inj = FE.pad_currents(board, board_facts(heatmod.operating(board_path, opts) or None,
                                                             str(board_path) if board_path else None) or None)
                except Exception as e:      # noqa: BLE001 - no plan: only the stated currents, reported
                    inj = {}
                    log(f"power_pull: no DC plan ({type(e).__name__}: {e})")
                inj.update((opts or {}).get("stage_feeds") or {})
                knobs["power_feeds"] = inj
            if setting("distribution", board_path, opts):
                knobs["distribution"] = True
            knobs.update(terms_knobs)
            report_terms, tsrc = make_terms(board, brief, barrier=0.0, **knobs)
        except Exception as e:
            log(f"place terms failed ({type(e).__name__}: {e})")
            report_terms, tsrc = None, "none"
    stage("terms", t)
    if physics:
        t = clock_now()
        terms = report_terms
        structs = clusters.structures(P, brief)
        macros = clusters.build_macros(P, structs, time_s=min(0.1 * budget, 30.0), workers=workers,
                                       seed=seed, log=log, terms=terms)
        smods = (opts or {}).get("stage_module_dir") or os.environ.get("HASLAM_STAGE_MODULES")
        if smods:  # opt-in (PST4): synthesized power stages as macro layouts; rigid: the stage's layout only
            from haslam.stage.macro import add_module_layouts
            rep["stage_module_layouts"] = add_module_layouts(P, macros, smods, log=log,
                                                             rigid=bool((opts or {}).get("stage_rigid")))
        order = clusters.protection_order(P, brief)
        P.order_rules = order          # the closed loop's repair keeps them (haslam.place.exact)
        if rel is not None:
            rel.set_physics(P, structs)
        rep["physics_terms"] = dict(source=tsrc, structures=len(structs), macros=len(macros),
                                    macro_sizes=[len(m.members) for m in macros], order_rules=len(order))
        # nets inside structures are critical: pull them together harder in the seed
        crit = set()
        for s in structs:
            for (ia, pa), (ib, pb), w in s.segs:
                for (i, pads) in ((ia, pa), (ib, pb)):
                    for k in pads:
                        j = P.parts[i].pad_net[k]
                        if j >= 0:
                            crit.add(j)
        for j in crit:
            if P.nets[j].kind == "signal":
                P.nets[j].weight *= 2.0
        stage("macros", t)
    if rel is not None:
        # the intent's order relations join the protection-order rules; a default rule (D-order-<part>)
        # the intent switched off is dropped
        kept = []
        for rule in order:
            rid = f"D-order-{P.parts[rule[1][0]].ref}"
            if rel.default_on(rid):
                kept.append(rule)
                rep["relations_applied"]["defaults"].append(dict(
                    id=rid, kind="order", uuid=P.parts[rule[1][0]].uuid,
                    path=[(P.parts[i].uuid, list(ks)) for i, ks in rule], why="protected connector chain"))
        order = kept + rel.order_for(P)
        P.order_rules = order
    # the intent's pulls (regions, near a label or a fixed part, soft edges): the seed starts each pulled
    # part at its target and the floorplan holds it there (displacement weight REL_SEED_W), since the
    # annealer's local moves rarely carry a part across the board; the annealer then prices them
    rel_pulls = rel.anchors_for(P) if rel is not None else {}
    net_w = {net.i: net.weight for net in P.nets}

    # ---- fixed copper zones (haslam.place.zones): the seed's anchors and annealer's table (None
    # when off or nothing to price), and the report's (every part, both terms, any weights)
    t = clock_now()
    zone_pull = float(setting("zone_pull", board_path, opts))
    zone_keep = float(setting("zone_keepout", board_path, opts))
    zone_tab = zonesmod.build(P, pull=zone_pull, keepout=zone_keep) if (zone_pull > 0 or zone_keep > 0) else None
    zone_rep = zone_tab if (zone_tab is not None and zone_pull > 0 and zone_keep > 0) else zonesmod.build(P)
    stage("zones", t)

    # ---- seed: quadratic + spread, then CP-SAT floorplan
    t = clock_now()
    free_macros = [m for m in macros if not m.anchored]
    # legalization after the anneal keeps the physics structures (haslam.place.legalize): macros
    # move whole, and physics breaks ties between equal-displacement repairs
    from haslam.route.constraints import setting_env
    keep = float(setting_env("place_legalize_structures", board_path, opts)) > 0
    rigid = [list(m.members) for m in free_macros] if keep else []
    lphys = _phys_total(terms, P) if keep and terms is not None else None
    rigid_mm = float(setting_env("place_repair_rigid", board_path, opts))
    rigid_r = [list(m.members) for m in free_macros] if rigid_mm > 0 else []
    n_items = len(free_macros) + len(P.mov) - sum(len([i for i in m.members if P.parts[i].movable])
                                                   for m in free_macros)
    big = n_items > FLOORPLAN_MAX_ITEMS
    st, _ = _seed_state(P, free_macros, net_w, seed, log, partition=big, jitter=seed_jitter,
                        zones=zone_tab, zone_w=zone_pull)
    in_mac = {i for m in macros for i in m.members}
    for i, (tg, _r, _w) in rel_pulls.items():
        if i not in in_mac:
            st.X[i], st.Y[i] = tg[int(st.K[i])]
    for mac in macros:
        if mac.anchored:   # members start at their layout around the locked anchor
            a = P.parts[mac.anchor]
            ax, ay = a.x0, a.y0
            for i, (dx, dy, k) in mac.layouts[0].offsets.items():
                if P.parts[i].movable:
                    X, Y = P.grid_of(ax + dx * P.g, ay + dy * P.g)
                    st.X[i], st.Y[i], st.K[i] = X, Y, k
    stage("seed_spread", t)
    t = clock_now()
    items = []
    in_macro = set()
    for mac in macros:
        if mac.anchored:
            continue
        a = mac.anchor
        it = clusters.macro_item(P, mac, int(st.X[a]), int(st.Y[a]), 0)
        items.append(it)
        in_macro.update(mac.members)
    for i in P.mov:
        if i not in in_macro:
            items.append(cpsat.single(P, i, int(st.X[i]), int(st.Y[i]), int(st.K[i]),
                                      weight=REL_SEED_W if i in rel_pulls else 1.0))
    sol, model = None, None
    retries = []
    if len(items) <= FLOORPLAN_MAX_ITEMS:
        # small boards: CP-SAT places everything at once (NoOverlap2D, 4 rotations, macros with
        # their layouts), minimizing weighted HPWL with a little displacement from the spread
        fp_time = max(2.0, 0.25 * (deadline - clock_now()))
        sol, model = seedmod.floorplan(P, items, fp_time, workers=workers, seed=seed, w_wl=1.0, w_disp=0.05,
                                       net_w=net_w, log=log)
        rep["floorplan"] = dict(status=model.status, seconds=round(model.wall, 2), items=len(items),
                                infeasible=model.infeasible_items)
        # a proven infeasibility (not a timeout) frees the macros, then shrinks the margin, then
        # lets bodies without courtyards overlap
        for m2 in ([margin] if macros else []) + [margin / 2, 0.0] + (["relax"] if relax_ok else []):
            if sol is not None or model.status != "INFEASIBLE":
                break
            if m2 == "relax":
                if not P.relax_bodies():
                    break
                rep["bodies_relaxed"] = True
                m2 = 0.0
            bands_dropped = False
            if m2 == 0.0 and getattr(P, "escape_on", False):
                P.set_escape(P.escape, on=False)        # the bands go with the margin
                rep["escape_bands_dropped"] = "floorplan infeasible"
                bands_dropped = True
            if m2 < P.margin or (m2 == P.margin and (macros or rep.get("bodies_relaxed") or bands_dropped)):
                P.set_margin(m2)
                items = [cpsat.single(P, i, int(st.X[i]), int(st.Y[i]), int(st.K[i])) for i in P.mov]
                sol, model = seedmod.floorplan(P, items, max(2.0, 0.15 * (deadline - clock_now())),
                                               workers=workers, seed=seed, w_wl=1.0, w_disp=0.05,
                                               net_w=net_w, log=log)
                retries.append(dict(margin=m2, status=model.status, seconds=round(model.wall, 2)))
    else:
        rep["floorplan"] = dict(status="skipped", items=len(items),
                                reason=f"more than {FLOORPLAN_MAX_ITEMS} items: windowed legalization of the spread")
    if retries:
        rep["floorplan_retry"] = retries
    if sol is not None:
        for it, (X, Y, v) in zip(items, sol):
            for i, (dx, dy, k) in it.variants[v].items():
                if P.parts[i].movable:
                    st.X[i], st.Y[i], st.K[i] = X + dx, Y + dy, k
    stage("floorplan", t)
    viol = grid_violations(st)
    if viol:
        t = clock_now()
        # big boards: the bisection spread is density-feasible, so the greedy fit does it
        # (windows would spend the budget on hundreds of small overlaps)
        rep["legalize_seed"] = legalize(P, st, time_s=max(3.0, 0.15 * (deadline - clock_now())),
                                        workers=workers, seed=seed, log=log, window_share=0.0 if big else 0.6)
        if grid_violations(st):
            rep["legalize_seed_escalation"] = _escalate(P, st, workers, seed, log, max(3.0, 0.1 * budget), relax_ok,
                                                        hard_end=hard_end)
        stage("legalize_seed", t)
    if big and not grid_violations(st) and clock_now() < deadline - 0.5 * budget:
        # big boards: CP-SAT floorplans region by region (the global one stops at
        # FLOORPLAN_MAX_ITEMS); legal in, legal out
        t = clock_now()
        rep["regional_floorplan"] = seedmod.regional_refine(
            P, st, free_macros, net_w, time_s=min(60.0, 0.15 * (deadline - clock_now())), workers=workers,
            seed=seed, log=log, hold=getattr(P, "zone_pinned", ()))
        stage("regional_floorplan", t)
    seed_state = st.copy()
    seed_legal = not grid_violations(seed_state)
    rep["seed"] = dict(legal=seed_legal, hpwl=round(st.hpwl(), 2))

    if zone_rep is not None:
        rep["zones_seed"] = _zone_summary(zonesmod.report(P, seed_state, zone_rep))
    # nets the seed left across a void or an all-layer keepout pull harder in the annealer (haslam.place.barriers)
    from . import barriers as barriersmod
    w_bar = float(setting("barrier_net_weight", board_path, opts))
    if w_bar > 1.0:
        rep["barrier_reweight"] = barriersmod.reweight_crossing(P, seed_state, w_bar)
    # ---- anneal
    final = seed_state
    if anneal:
        t = clock_now()
        kw = dict(w_phys=1.0 if terms is not None else 0.0, order=order,
                  w_cong=float(setting("place_w_cong", board_path, opts)),
                  w_xing=float(setting("place_w_xing", board_path, opts)),
                  xing_from=float(setting("place_xing_from", board_path, opts)))
        kw.update(anneal_args or {})
        if terms is None:
            kw["w_phys"] = 0.0
        rep["w_cong"] = float(kw.get("w_cong", 0.0) or 0.0)
        rep["w_xing"] = float(kw.get("w_xing", 0.0) or 0.0)
        # parts named by board silk labels beside their label: by default the kinds validated on
        # the human placements (numbered rows) at a modest weight; anneal_args w_label and
        # label_kinds widen or switch it off (w_label 0)
        from . import labels as labelsmod
        kinds = tuple(kw.pop("label_kinds", None) or ((labelsmod.KINDS if "w_label" in (anneal_args or {})
                                                        else labelsmod.DEFAULT_KINDS)))
        kw.setdefault("w_label", labelsmod.DEFAULT_WEIGHT)
        assoc = (brief or {}).get("labels") or []
        if float(kw["w_label"] or 0.0) > 0 and assoc:
            kw["labels"] = labelsmod.anchors(P, assoc, kinds=kinds)
            if kw["labels"]:
                rep["labels"] = dict(associations=len(assoc), kinds=list(kinds), anchored=len(kw["labels"]),
                                     w_label=kw["w_label"])
        # hot parts into region sinks (haslam.place.heat), on the same term; a labelled part keeps its label
        if op:
            pulls, rep["heat_pulls"] = heatmod.pull_anchors(P, op, board_path, opts)
            if pulls:
                lab = dict(kw.get("labels") or {})
                for i_, a_ in pulls.items():
                    lab.setdefault(i_, a_)
                kw["labels"] = lab
                if not float(kw.get("w_label") or 0.0) > 0:
                    kw["w_label"] = labelsmod.DEFAULT_WEIGHT
        if rel is not None:
            # the intent's pulls (regions, near a label or a fixed part, soft edges) on the same term: a
            # label default the intent switched off (D-label-<ref>), or on a part a relation pulls, goes
            lab = {}
            pulls = rel_pulls
            assoc_by = {a["part"]: a for a in assoc}
            for i_, a_ in (kw.get("labels") or {}).items():
                p_ = P.parts[i_]
                rid = f"D-label-{p_.ref}"
                if i_ in pulls or (p_.uuid in assoc_by and not rel.default_on(rid)):
                    continue
                lab[i_] = a_
                if p_.uuid in assoc_by:
                    rep["relations_applied"]["defaults"].append(dict(id=rid, kind="near", uuid=p_.uuid,
                                                                     label=assoc_by[p_.uuid]["label"],
                                                                     why=assoc_by[p_.uuid].get("evidence")))
            lab.update(pulls)
            kw["labels"] = lab
            if pulls and not float(kw.get("w_label") or 0.0) > 0:
                kw["w_label"] = labelsmod.DEFAULT_WEIGHT
        # soft overlaps: silkscreen where the project makes it an error (on KiCad's glyphs) and
        # routing channels between parts' pads (haslam.place.exact.channel_grid)
        w_silk = float(kw.pop("w_silk", SILK_W) or 0.0)
        w_chan = float(kw.pop("w_chan", setting("place_w_chan", board_path, opts)) or 0.0)
        grids = []
        if exactmod.silk_on(P) and w_silk > 0:
            if "silk_text" not in rep:
                rep["silk_text"] = exactmod.refine_silk_text(P, log=log)
            grids.append(exactmod.silk_grid(P, weight=w_silk))
            rep["silk_term"] = dict(parts=len(grids[-1]), w_silk=w_silk)
        edge_tab = chan_e1 = None
        if w_chan > 0:
            w_eff, edge_tab, rep["channel_term"], chan_e1 = _channel_weight(P, st, w_chan, zone_tab, kw,
                                                                            board_path, opts)
            if w_eff > 0:     # a gated-off term adds nothing to the anneal (the run equals control's)
                grids.append(exactmod.channel_grid(P, weight=w_eff))
                rep["channel_term"]["parts"] = len(grids[-1])
        if soft_bands:
            w_band = float(setting("escape_band_w", board_path, opts))
            grids.append(EB.escape_grid(P, soft_bands, weight=w_band))
            rep["escape_term"] = dict(packages=len(soft_bands), parts=len(grids[-1]), w_band=w_band)
        from haslam.route.electrical import loads
        room = int(setting("power_room", board_path, opts))
        declared = loads(board_path) if room == 2 else {}
        if room == 1 or (room == 2 and declared):
            # room for power copper in front of small power pins (haslam.place.power_room): a soft term
            from . import power_room as PRm
            pr_grid, rep["power_room_term"] = PRm.escape_grid(
                P, loads=declared, declared_only=room == 2, weight=float(setting("power_room_w", board_path, opts)),
                length=float(setting("power_room_len", board_path, opts)))
            if pr_grid:
                grids.append(pr_grid)
        if rel is not None and rel.keep:
            grids.append(rel.keep_grid(P))
            rep["relations_applied"]["keep_away"] = len(rel.keep)
        if grids:
            kw["silk"] = exactmod.soft_grid(*grids)
            kw["w_silk"] = 1.0
        # the board's fixed copper zones (haslam.place.zones): pads over their own nets' zones,
        # other nets' pads out of outer zones they would bridge
        if zone_tab is not None and float(kw.get("w_zone", 1.0) or 0.0) > 0:
            kw.setdefault("w_zone", 1.0)
            kw["zones"] = zone_tab
            rep["zone_term"] = dict(zone_tab.info, w_zone=kw["w_zone"])
        # the channel term's pad-to-edge part rides on the zone table (a unary keep-out)
        if edge_tab is not None and float(kw.get("w_zone", 1.0) or 0.0) > 0:
            kw.setdefault("w_zone", 1.0)
            kw["zones"] = zonesmod.merge(kw.get("zones"), edge_tab)
        kw.setdefault("hard_fixed", float(setting_env("place_anneal_hard_fixed", board_path, opts)) > 0)
        # the relation term (haslam.place.relations.rules): near between movable parts and groups
        rel_rules = rel.rules(P) if rel is not None else []
        if rel_rules:
            kw["relations"] = rel_rules
            kw.setdefault("w_rel", 1.0)
            rep["relations_applied"]["term"] = dict(rules=len(rel_rules), w_rel=kw["w_rel"])
        ann = make_annealer(P, st.copy(), terms=terms, macros=[m for m in macros if not m.anchored], seed=seed,
                            log=log, **kw)
        if anneal_args:
            rep["anneal_args"] = dict(anneal_args)
        seed_cost = ann.cost(ann.lam1) if seed_legal else None
        seed_terms = ann.terms_report()
        cpu = max(1.0, 0.6 * (deadline - clock_now() - 3.0))
        length = ANNEAL_LENGTH
        if not (opts or {}).get("anneal_own_time"):
            # the caller's time_s is a limit: only the part of it the plan leaves idle lengthens the anneal, and a
            # rung of the severity ladder leaves its idle time to the next one
            idle = t0 + 0.85 * float(time_s) - 10.0 - deadline if hard_end is None else 0.0
            length = min(length, 1.0 + max(0.0, idle) / cpu)
        ta = clock_now()
        # wall clock too: on a loaded host CPU seconds lag behind the caller's timeout
        arep = ann.run(cpu_s=length * cpu, moves_per_part=int(length * 4000), max_per_part=int(length * 20000),
                       deadline=deadline - 0.1 * budget + (length - 1) * cpu)
        # what the longer schedule took is its own: the stages after it keep the time they had
        extra = (clock_now() - ta) * (1 - 1 / length)
        deadline += extra
        if hard_end is not None and (opts or {}).get("anneal_own_time"):
            hard_end += extra
        rep["anneal_extra_s"] = round(extra, 1)
        q = float(setting_env("place_anneal_quench", board_path, opts))
        if q > 0 and ann.leg_total > 0:
            # the anneal ended with overlaps: raise the legality weight on its own cost before the
            # physics-blind grid legalizer takes over (haslam.place.engine.FastAnnealer.quench)
            arep["quench"] = ann.quench(int(q * (arep.get("planned_moves") or 0)))
            if log:
                log(f"anneal quench: legality {arep['quench'].get('leg_start')} -> {arep['quench'].get('leg_end')} "
                    f"in {arep['quench'].get('moves')} moves")
        ann.write_back()
        # the channel report in every run (w_chan 0 too: the mechanism measure of an A/B's control)
        rep.setdefault("channel_term", dict(w_chan=0.0, A0=round(exactmod.mean_part_area(P), 3)))
        _channel_final(P, ann.st, rep["channel_term"], chan_e1)
        rep["anneal"] = arep
        stage("anneal", t)
        t = clock_now()
        cand = ann.st
        trace("seed", seed_state)
        trace("anneal", cand)
        if grid_violations(cand):
            rep["legalize"] = legalize(P, cand, time_s=max(3.0, deadline - clock_now()), workers=workers,
                                       seed=seed, log=log, rigid=rigid, phys=lphys)
            trace("legalize", cand)
        stage("legalize", t)
        if not grid_violations(cand):
            # cost of the legal candidate, same weights and normalization as the seed's
            cand_cost, cand_terms = ann.evaluate(cand)
            rep["anneal_cost"] = dict(seed=None if seed_cost is None else round(seed_cost, 5),
                                      annealed=round(cand_cost, 5), seed_terms=seed_terms, annealed_terms=cand_terms)
            if seed_cost is None or cand_cost <= seed_cost + 1e-9 or not seed_legal:
                final = cand
            else:
                rep["anneal_kept_seed"] = True
        elif not seed_legal:
            final = cand
    st = final
    if anneal and int(setting("power_approach", board_path, opts)) and not grid_violations(st):
        # room for power copper at the pin (haslam.place.power_room.ApproachTerm): a gated low-temperature
        # refinement of the annealed placement with the approach term added to its cost
        t = clock_now()
        try:
            rep["power_approach"] = _power_approach(P, st, terms, kw, macros, seed, log, board, board_path, opts)
        except Exception as e:      # noqa: BLE001 - a refinement; never lose the placement
            rep["power_approach"] = dict(error=f"{type(e).__name__}: {e}")
        stage("power_approach", t)
    viol = grid_violations(st)
    if viol:
        rep["legalize_escalation"] = _escalate(P, st, workers, seed, log, max(3.0, 0.1 * budget), relax_ok,
                                               hard_end=hard_end, rigid=rigid, phys=lphys)
        viol = grid_violations(st)
    if viol and (P.margin > 0 or getattr(P, "escape_on", False)):
        # the routing margin and the escape bands are wishes, legality is not: judge (and repair)
        # without them
        if getattr(P, "escape_on", False):
            P.set_escape(P.escape, on=False)
            rep["escape_bands_dropped"] = "final legality"
        P.set_margin(0.0)
        rep["margin_dropped"] = True
        viol = grid_violations(st)
    if viol and clock_now() < deadline + 0.1 * budget and not late():
        rep["legalize_final"] = legalize(P, st, time_s=cap(max(3.0, 0.1 * budget)), workers=workers, seed=seed,
                                         log=log, rigid=rigid, phys=lphys)
        viol = grid_violations(st)
    if rep.get("legalize_escalation") or rep.get("legalize_final"):
        trace("legalize_escalation", st)
    if float(setting("place_untangle", board_path, opts)) > 0:
        # ratsnest crossings HPWL does not see (haslam.place.crossings): swaps of interchangeable
        # parts and half turns that add no grid violator; physics is never worsened. Grid
        # violators need not stop it (the grid is conservative: bodies, rounding)
        t = time.monotonic()
        from .crossings import untangle
        hold = {i for rule in (order or ()) for (i, _) in rule}
        hold |= set(kw.get("labels") or {}) if anneal else set()
        hold |= set(getattr(P, "zone_pinned", ()) or ())
        try:
            rep["untangle"] = untangle(P, st, terms=report_terms, zones=zone_tab, hold=hold,
                                       x_mm=float(setting("place_untangle_x_mm", board_path, opts)),
                                       time_s=cap(min(20.0, max(2.0, 0.1 * budget))), log=log)
        except Exception as e:      # noqa: BLE001 - a polish pass; never lose the placement
            rep["untangle"] = dict(error=f"{type(e).__name__}: {e}")
        viol = grid_violations(st)
        trace("untangle", st)
        stage("untangle", t)
    rep["legal_grid"] = not viol
    rep["margin_mm"] = P.margin
    t = clock_now()
    rep["exact"] = exact_check(P, st)
    stage("exact_check", t)
    if rep["exact"]:
        # closed loop: legality is not a score; repair against the exact check until it is
        # clean or the caller's time (less the writer's share) is up, then say why not
        t = clock_now()
        # leave the KiCad DRC its share (haslam.cli runs it on the written board): ~0.1 s a part
        reserve = min(0.2 * float(time_s), 5.0 + 0.1 * len(P.parts))
        left = max(5.0, t0 + 0.9 * float(time_s) - 15.0 - reserve - t)
        if hard_end is None:
            rep["closed_loop"] = exactmod.close_loop(P, st, time_s=left, log=log, rigid=rigid_r, rigid_mm=rigid_mm)
        else:
            rep["closed_loop"] = exactmod.close_loop(P, st, time_s=cap(left), log=log, deadline=hard_end,
                                                     rigid=rigid_r, rigid_mm=rigid_mm)
        rep["exact"] = exact_check(P, st)
        stage("closed_loop", t)
        trace("closed_loop", st)
    if order and not late():
        # protection-order rules an annealer cut short left broken: the protection part to the
        # nearest clean spot that keeps them, the physics total bounded (haslam.place.exact)
        t = clock_now()
        reserve = min(0.2 * float(time_s), 5.0 + 0.1 * len(P.parts))
        # a few seconds even when the stages ran over (a loaded host is when it is needed)
        left = cap(max(5.0, min(0.05 * budget + 5.0, t0 + 0.9 * float(time_s) - 15.0 - reserve - t)))
        phys = None
        if report_terms is not None:
            def phys():
                return physics_summary(report_terms, {p.uuid: st.pose(p.i) for p in P.parts},
                                       breakdown=False)["total_linear"]
        try:
            rep["order_fix"] = exactmod.fix_order(P, st, time_s=left, phys=phys, log=log)
        except Exception as e:      # noqa: BLE001 - a polish pass; never lose the placement
            rep["order_fix"] = dict(error=f"{type(e).__name__}: {e}")
        if rep["order_fix"].get("moved"):
            rep["exact"] = exact_check(P, st)
            trace("order_fix", st)
        stage("order_fix", t)
    if exactmod.silk_on(P) and not late():
        # silkscreen where the project makes it an error: a soft pass, legality kept
        t = clock_now()
        if "silk_text" not in rep:
            rep["silk_text"] = exactmod.refine_silk_text(P, log=log)
        reserve = min(0.2 * float(time_s), 5.0 + 0.1 * len(P.parts))
        left = cap(max(5.0, min(0.15 * budget + 10.0, t0 + 0.9 * float(time_s) - 15.0 - reserve - t)))
        phys = None
        if report_terms is not None:
            def phys():
                return physics_summary(report_terms, {p.uuid: st.pose(p.i) for p in P.parts},
                                       breakdown=False)["total_linear"]
        try:
            rep["silk_fix"] = exactmod.fix_silk(P, st, time_s=left, phys=phys, log=log)
        except Exception as e:      # noqa: BLE001 - a polish pass; never lose the placement
            rep["silk_fix"] = dict(error=f"{type(e).__name__}: {e}")
        if rep["silk_fix"].get("moved"):
            rep["exact"] = exact_check(P, st)
            trace("silk_fix", st)
        stage("silk_fix", t)
    rep.update(grid_verdict(P, st, rep["exact"]))
    body_hazards(rep, P, st)
    try:
        rep["input_locked_errors"] = locked_input_errors(P, st, exclude=set(pinned) | set(mated))
        if rep["input_locked_errors"]["count"]:
            rep.setdefault("hazards", []).append(input_locked_hazard(rep["input_locked_errors"]))
    except Exception as e:      # noqa: BLE001 - a report field; never lose the placement
        rep["input_locked_errors"] = dict(error=f"{type(e).__name__}: {e}")
    if zone_rep is not None:
        rep["zones"] = zonesmod.report(P, st, zone_rep)
    rep["barrier_crossings"] = barriersmod.crossings(P, st)
    rep["hpwl"] = round(st.hpwl(), 2)
    rep["hpwl_signal"] = round(st.hpwl(signal_only=True), 2)
    try:
        from .hpwl_report import outliers as hpwl_outliers
        rep["hpwl_outliers"] = hpwl_outliers(P, st)     # signal nets stretched across the board (read-only)
    except Exception as e:      # noqa: BLE001 - a report field; never lose the placement
        rep["hpwl_outliers"] = f"error: {type(e).__name__}: {e}"
    try:
        from .crossings import count as crossing_count
        rep["crossings"] = crossing_count(P, st)       # ratsnest crossings of the placement, HPWL's blind spot
    except Exception as e:      # noqa: BLE001 - a report field; never lose the placement
        rep["crossings"] = f"error: {type(e).__name__}: {e}"
    res = Result(poses={}, report=rep, state=st, problem=P, terms=report_terms, order=order, brief=brief,
                 rigid=rigid_r, rigid_mm=rigid_mm)
    final_physics(res)
    if report_terms is not None and "physics_error" not in rep:
        try:
            rep["scorecard_seed"] = physics_summary(report_terms, {p.uuid: seed_state.pose(p.i) for p in P.parts},
                                                    breakdown=False)
        except Exception as e:
            rep["physics_error"] = f"{type(e).__name__}: {e}"
    rep["seconds"] = round(clock_now() - t0, 2)
    poses = st.poses()
    poses.update(mated)          # held fixed here, but movable in the file: write them too
    poses.update(pinned)
    res.poses = poses
    res.relations = rel
    if rel is not None:
        rep["relations_applied"]["notes"] = {k: v[:6] for k, v in rel.applied.items()}
        if (rep["relations_applied"].get("term") or {}).get("rules"):
            from .relations import rules_report
            r_ = rules_report(st, rel.rules(P))
            rep["relations_applied"]["term"].update(met=r_["met"], unmet=[x["id"] for x in r_["rows"]
                                                                        if x["excess_mm"] > 1e-6][:20])
    if edge_mode >= 1:
        edge_hazards(rep, board, poses)
    antenna_hazards(rep, board, poses)
    return res


def _power_approach(P, st, terms, kw, macros, seed, log, board, board_path, opts):
    """Setting power_approach: anneal again from the legal annealed state `st` at a low start temperature
    (power_approach_t0 x the usual rule), legality at its final weight throughout, with ApproachTerm added to the
    physics terms; the result replaces `st` only when it is legal, the summed approach drops by >= 20 % and >= 1 mm
    (face_partner's gate) and no hot loop (power_room.hot_loops) grows beyond LOOP_CAP x its length in `st`."""
    from haslam.route.constraints import setting
    from . import power_room as PRm
    ctx = PRm.context(board)
    poses0 = st.poses(movable_only=False)
    obst = set()
    if terms is not None:
        u2r = {fp.uuid: fp.ref for fp in board.footprints}
        obst = {u2r[u] for u in terms.parts() if u in u2r}
    ap = PRm.ApproachTerm(board, poses0, weight=float(setting("power_approach_w", board_path, opts)),
                          obstacles=obst, ctx=ctx)
    out = dict(pins=[f"{a}.{b} -> {d}" for a, b, _n, d, _w in ap.pins])
    if not ap.pins:
        return out
    mm0 = ap.total_mm(poses0)
    loops0 = ctx.loop_lengths(ap._poses(poses0), ap.loops)
    hot = ("commutation", "decap")

    def phys_hot(poses):
        if terms is None:
            return {}
        return {r.get("id"): float(r.get("value", 0.0)) for r in terms.breakdown(poses) if r.get("kind") in hot}
    ph0 = phys_hot(poses0)
    kw2 = dict(kw)
    kw2["w_phys"] = 1.0
    ann = make_annealer(P, st.copy(), terms=PRm.WithApproach(terms, ap, poses0), seed=seed + 7919, log=log,
                        macros=[m for m in macros if not m.anchored], **kw2)
    ann.lam0 = ann.lam1
    n = max(1, len(getattr(ann, "mov", None) or getattr(ann, "active", None) or P.parts))
    moves = int(float(setting("power_approach_moves", board_path, opts)) * n)
    arep = ann.run(cpu_s=1e9, max_moves=moves, t0_scale=float(setting("power_approach_t0", board_path, opts)))
    ann.write_back(use_best_legal=True)
    cand = ann.st
    poses1 = cand.poses(movable_only=False)
    mm1 = ap.total_mm(poses1)
    loops1 = ctx.loop_lengths(ap._poses(poses1), ap.loops)
    ratio = {k: round(loops1[k] / loops0[k], 3) for k in loops1 if loops0.get(k)}
    ph1 = phys_hot(poses1)
    pratio = {k: round(ph1[k] / v, 3) for k, v in ph0.items() if v > 0 and k in ph1}
    legal = not grid_violations(cand)
    keep = legal and mm1 <= 0.8 * mm0 and mm0 - mm1 >= 1.0 and all(r <= PRm.LOOP_CAP + 1e-9 for r in ratio.values()) \
        and all(r <= PRm.LOOP_CAP + 1e-9 for r in pratio.values())
    out.update(approach_mm=[round(mm0, 2), round(mm1, 2)], per_pin=[[a, b, round(c, 2)] for a, b, c in
                                                                  ap.costs(poses1)],
               loop_ratio=ratio, physics_ratio=pratio, legal=legal, kept=keep, moves=arep.get("moves"), accept=arep.get("accept"),
               moved=sorted(ap.u2r.get(u, u) for u in poses1 if poses1[u] != poses0.get(u)))
    if keep:
        st.X[:], st.Y[:], st.K[:] = cand.X, cand.Y, cand.K
    if log:
        log(f"power_approach: approach {mm0:.1f} -> {mm1:.1f} mm, loops {ratio}, physics {pratio}, legal {legal}: "
            f"{'kept' if keep else 'dropped'}")
    return out


def _zone_summary(r):
    return {k: v for k, v in r.items() if k != "by_net"}


def _anchor_tight_parts(P, rep, log, board_path=None):
    """Big parts with no spot the grid calls free of the fixed geometry alone (outline, locked
    parts, rule areas; every other movable part aside): the annealer and the legalizer can
    never make them legal, on 3 boards whose human layout is clean, a Pico module, an ESP32
    dev board and a sensor carrier, not once in 15-19 runs. Their courtyard may hang over the
    edge, as the human's does (Problem.allow_overhang; KiCad checks copper against the edge),
    and the grid's rectangles of a fixed through-hole part are a conservative cover, so the
    exact check judges the spot. Biggest first, each at the first exactly clean spot hugging
    an edge (the rest of the board stays in one piece) and then fixed like a locked part.
    Returns ({uuid: pose}, refs of tight parts left to the normal stages, which keep the
    overhang: a part with no exactly clean spot is not fixed)."""
    t0 = time.monotonic()
    area = max(1e-9, float(P.outline.area))
    # a part with neither a courtyard nor a connected pad is a logo or similar: relax_bodies frees it, and fixing it
    # would wall off the board. A module drawn with a body and no courtyard (vik-pmw3360's sensor carrier) is a part.
    real = lambda p: p.has_courtyard or any(q.net for q in p.fp.pads)  # noqa: E731
    big = sorted((i for i in P.mov if real(P.parts[i]) and P.parts[i].area > ANCHOR_AREA_SHARE * area),
                 key=lambda i: -P.parts[i].area)
    if not big:
        return {}, []
    P.set_margin(0.0)
    st = State(P)
    skip = set(P.mov)
    S, pad = exactmod._tables(P, st, skip)
    tight = [i for i in big if not exactmod._candidates(P, st, i, S, pad, list(range(len(P.parts[i].rots))), 0.0, 1)]
    if not tight:
        return {}, []
    E = exactmod.ExactModel(P, st)
    poses, rows = {}, []
    for i in tight:
        p = P.parts[i]
        ks = list(range(len(p.rots)))
        hung = P.allow_overhang([i])
        cands = exactmod._candidates(P, st, i, S, pad, ks, 0.0, ANCHOR_SPOTS, edge=True)
        grid_free = bool(cands)
        if not cands:
            S0, pad0 = exactmod._tables(P, st, skip, obstacles=False)
            cands = exactmod._candidates(P, st, i, S0, pad0, ks, 0.0, ANCHOR_SPOTS, edge=True)
        # every pad centre on the board: the straddle allowance (outside_ok) lets a castellated module's second
        # pad row hang off the edge, which KiCad's DRC does not flag but the benchmark counts against the human
        # layout (loop-legal-ab2: three module carriers lost legality that way)
        clean = (c for c in cands if _pads_on_board(P, st, i, c) and not E.findings_at(i, c[1], c[2], c[3], first=True))
        row = dict(ref=p.ref, overhang=bool(hung), grid_free=grid_free, tried=len(cands))
        if grid_free:
            spot = next(clean, None)
        else:
            # only the exact check vouches for these spots, and it has blind spots (melexinvn: a hole
            # clearance it passed and KiCad flagged, on a part the control legalized anyway): KiCad's
            # DRC must agree before the part is fixed, else it keeps the overhang only
            spot, row["kicad"] = None, []
            for c in clean:
                if len(row["kicad"]) >= ANCHOR_KICAD_TRIES:
                    break
                ok, why = _kicad_agrees(P, st, i, c, board_path)
                row["kicad"].append(why)
                if ok:
                    spot = c
                    break
                if why.startswith("no KiCad"):
                    break
        row["anchored"] = spot is not None
        rows.append(row)
        if spot is None:
            log(f"anchor: {p.ref}: no spot to fix it at ({len(cands)} tried{', KiCad: ' + '; '.join(row['kicad']) if row.get('kicad') else ''})")
            continue
        E.set_pose(i, spot[1], spot[2], spot[3])
        poses[p.uuid] = st.pose(i)
        skip.discard(i)
        S, pad = exactmod._tables(P, st, skip)
        log(f"anchor: {p.ref} fixed at {poses[p.uuid][:3]} (no spot free of the fixed parts)")
    rep["anchored"] = dict(uuids=sorted(poses), parts=rows, seconds=round(time.monotonic() - t0, 2))
    return poses, [r["ref"] for r in rows if not r["anchored"]]


def _pads_on_board(P, st, i, spot):
    """Whether every pad centre of part i at `spot` ((cost, X, Y, K)) lies inside the outline."""
    import shapely
    saved = (st.X[i], st.Y[i], st.K[i])
    st.X[i], st.Y[i], st.K[i] = spot[1], spot[2], spot[3]
    try:
        xy = st.pins_xy(i)
    finally:
        st.X[i], st.Y[i], st.K[i] = saved
    return bool(len(xy) == 0 or shapely.contains_xy(P.outline, xy[:, 0], xy[:, 1]).all())


def _kicad_agrees(P, st, i, spot, board_path):
    """(ok, why): KiCad's DRC of the input board with part i alone moved to `spot` ((cost, X, Y, K)) names no
    placement error of part i, with the fixed placement profile's checks at error severity."""
    if not board_path:
        return False, "no KiCad: no board path"
    import tempfile
    from pathlib import Path

    from haslam.route import drc as kdrc

    from .legalize import kicad_violations, violation_parts
    from .problem import FIXED_ERROR_CHECKS
    from .writer import write
    saved = (st.X[i], st.Y[i], st.K[i])
    st.X[i], st.Y[i], st.K[i] = spot[1], spot[2], spot[3]
    try:
        kdrc.kicad_cli()
        d = Path(tempfile.mkdtemp(prefix="haslam-anchor-"))
        write(board_path, d / "moved.kicad_pcb", {P.parts[i].uuid: st.pose(i)})
        staged = kdrc.stage_board(d / "moved.kicad_pcb", board_path, d / "drc")
        kdrc.promote_severities(staged, list(FIXED_ERROR_CHECKS))
        bad = collections.Counter(v["type"] for v in kicad_violations(kdrc.run(staged, staged.parent / "drc.json"))
                                  if i in violation_parts(P, st, v))
        return (not bad), (", ".join(f"{k} {n}" for k, n in sorted(bad.items())) or "clean")
    except Exception as e:      # noqa: BLE001 - no verdict: the part keeps the overhang only
        return False, f"no KiCad: {type(e).__name__}: {str(e)[:80]}"
    finally:
        st.X[i], st.Y[i], st.K[i] = saved


def _pin_edge_connectors(board, brief, held, fixed, angle_step, seed, rep, log, auto=True, relations=None):
    """The edge connectors' poses from a quick seed (quadratic with connector anchors, spread)
    on a throwaway Problem; returns (board with them moved there, {uuid: pose}). auto: haslam's own
    pins (user-facing connectors, D-edge-<ref> rows); relations: an intent's on_edge pins, on the
    edge and facing it names (they replace a default pin of the same part)."""
    from . import edge_check
    locked = {fp.uuid for fp in board.footprints if fp.locked}
    by_ref = {fp.uuid: fp.ref for fp in board.footprints}
    want = {u for u in edge_check.edge_parts(board, edge_check.PIN_KINDS)
            if u not in fixed and u not in locked} if auto else set()
    spec = {}
    if relations is not None:
        want = {u for u in want if u not in relations.pins and relations.default_on(f"D-edge-{by_ref[u]}")}
        for u in sorted(want):
            rep["relations_applied"]["defaults"].append(dict(id=f"D-edge-{by_ref[u]}", kind="on_edge", uuid=u,
                                                             why="user-facing connector (connector_edge)"))
        for u, (lines, facing, rid, edge) in relations.pins.items():
            if u not in fixed and u not in locked:
                want.add(u)
                spec[u] = (lines, facing, rid, edge)
    if not want:
        return board, {}
    try:
        P0 = Problem.build(board, net_kinds=_net_kinds(brief), held={fp.uuid for fp in held} | set(fixed),
                           angle_step=angle_step, part_rotations=relations.rotations if relations is not None else None)
        idx = [p.i for p in P0.parts if p.movable and p.uuid in want]
        if not idx:
            return board, {}
        net_w = {net.i: net.weight for net in P0.nets}
        st0, _ = _seed_state(P0, [], net_w, seed, log, partition=len(P0.mov) > FLOORPLAN_MAX_ITEMS)
        from .relations import NORMAL
        toward = relations.pin_targets() if relations is not None else {}
        pspec = {p.i: (spec[p.uuid][0], spec[p.uuid][1], NORMAL.get(spec[p.uuid][3]), toward.get(p.uuid))
                 for p in P0.parts if p.uuid in spec}
        poses, failed = edge_check.pin_poses(P0, st0, idx, log=log, spec=pspec)
        for p in P0.parts:
            if p.uuid in spec:
                relations.applied.setdefault(spec[p.uuid][2], []).append(
                    f"{p.ref}: " + ("pinned" if p.uuid in poses else f"not pinned ({failed.get(p.ref)})"))
    except Exception as e:      # noqa: BLE001 - placing without the pin beats not placing
        rep["edge_pinned"] = dict(error=f"{type(e).__name__}: {e}")
        return board, {}
    by = {fp.uuid: fp.ref for fp in board.footprints}
    rep["edge_pinned"] = dict(pinned=sorted(by[u] for u in poses), failed=failed, uuids=sorted(poses))
    return (edge_check.with_poses(board, poses) if poses else board), poses


def _pin_near(board, brief, held, fixed, angle_step, rep, log, relations):
    """Parts of required near relations to a fixed part (Bundle.near_pins) at the free spot nearest their
    target that meets the relation (pad to pad or courtyard gap within its distance), on a throwaway
    Problem with every other movable part off the board; returns (board with them moved there, {uuid:
    pose}). A part with no such spot is left to the placer (the relation's pull, soft) and said so."""
    from . import edge_check
    from . import exact as exactmod
    from .state import State
    locked = {fp.uuid for fp in board.footprints if fp.locked}
    want = {u: x for u, x in relations.near_pins.items() if u not in fixed and u not in locked}
    if not want:
        return board, {}
    poses, failed = {}, {}
    try:
        P0 = Problem.build(board, net_kinds=_net_kinds(brief), held={fp.uuid for fp in held} | set(fixed),
                           angle_step=angle_step, part_rotations=relations.rotations)
        P0.set_keep_in(relations.keep_in(P0))
        st0 = State(P0)
        by = {p.uuid: p for p in P0.parts}
        E = exactmod.ExactModel(P0, st0)
        for q in P0.mov:            # every movable part off the board: only fixed parts and pins placed so far count
            E.set_pose(q, exactmod.PARK, exactmod.PARK, int(st0.K[q]))
        done = []
        for u, x in sorted(want.items(), key=lambda t: t[1].id):
            p = by.get(u)
            if p is None or not p.movable:
                continue
            tg, _r = relations._target(P0, p, ("near", x))
            E.set_pose(p.i, tg[0][0], tg[0][1], 0)
            S, pad = exactmod._tables(P0, st0, set(P0.mov) - set(done))
            ks = list(range(len(p.rots)))
            best = None
            for k in ks:            # from the target of each rotation: the nearest grid-free spots
                st0.X[p.i], st0.Y[p.i], st0.K[p.i] = tg[k][0], tg[k][1], k
                for c, X, Y, kk in exactmod._candidates(P0, st0, p.i, S, pad, [k], 0.0, 400):
                    st0.X[p.i], st0.Y[p.i], st0.K[p.i] = X, Y, kk
                    d = relations.near_distance(x, P0, st0, p.i)
                    if d > relations.target_mm(x) + 1e-6:
                        continue
                    if E.findings_at(p.i, X, Y, kk, first=True):
                        continue
                    key = (d, c)
                    if best is None or key < best[0]:
                        best = (key, X, Y, kk)
                    break
            if best is None:
                failed[p.ref] = f"no clean spot within {relations.target_mm(x):.2f} mm of {x.b.name}"
                E.set_pose(p.i, exactmod.PARK, exactmod.PARK, 0)
                x.enforced = "soft"
                x.how = f"label-term pull toward {x.b.name} (not pinned: {failed[p.ref]})"
                relations.applied.setdefault(x.id, []).append(f"{p.ref}: not pinned ({failed[p.ref]})")
                continue
            E.set_pose(p.i, best[1], best[2], best[3])
            done.append(p.i)
            poses[u] = st0.pose(p.i)
            relations.applied.setdefault(x.id, []).append(f"{p.ref}: pinned {best[0][0]:.2f} mm from {x.b.name}")
    except Exception as e:      # noqa: BLE001 - placing without the pin beats not placing
        rep["near_pinned"] = dict(error=f"{type(e).__name__}: {e}")
        for x in want.values():
            x.enforced, x.how = "soft", f"label-term pull toward {x.b.name} (pinning failed)"
        return board, {}
    refs = {fp.uuid: fp.ref for fp in board.footprints}
    rep["near_pinned"] = dict(pinned=sorted(refs[u] for u in poses), failed=failed, uuids=sorted(poses))
    if log and (poses or failed):
        log(f"near pins: {len(poses)} placed at their fixed pin, {len(failed)} not ({', '.join(sorted(failed)[:6])})")
    return (edge_check.with_poses(board, poses) if poses else board), poses


def _pin_edge_headers(board, brief, held, fixed, angle_step, rep, log, headers=True, unfit=False, board_path=None,
                      opts=None):
    """Edge headers (haslam.place.crowded.edge_headers) and/or the movable parts whose courtyard
    cannot fit (unfit) pinned flush along a board side, on a throwaway Problem; returns (board
    with them moved there, {uuid: pose})."""
    from . import crowded, edge_check
    from .state import State
    from haslam.route.constraints import setting
    try:
        P0 = Problem.build(board, net_kinds=_net_kinds(brief), held={fp.uuid for fp in held} | set(fixed),
                           custom_pad_copper=float(setting("place_custom_pad_copper", board_path, opts) or 0.0) > 0,
                           angle_step=angle_step)
        st0 = State(P0)
        found = crowded.edge_headers(P0) if headers else {}
        hdr = {i: v for i, v in found.items() if crowded.fits_nowhere(P0, st0, i)}
        # the other header rows of a board whose header fits nowhere go to the edges with it (a
        # Feather's two rows: pinning one left the other free, and parts stacked against it)
        if hdr and int(setting("place_edge_header_pairs", board_path, opts)):
            hdr = dict(found)
        if unfit:
            for i, v in crowded.not_fitting(P0).items():
                hdr.setdefault(i, v)
        if not hdr:
            return board, {}
        poses, failed = crowded.pin_headers(P0, st0, hdr, log=log,
                                            clear=bool(int(setting("place_edge_pose_clear", board_path, opts))))
    except Exception as e:      # noqa: BLE001 - placing without the pin beats not placing
        rep["edge_headers"] = dict(error=f"{type(e).__name__}: {e}")
        return board, {}
    by = {fp.uuid: fp.ref for fp in board.footprints}
    rep["edge_headers"] = dict(found=sorted(P0.parts[i].ref for i in found),
                               fit_nowhere=sorted(P0.parts[i].ref for i in hdr), pinned=sorted(by[u] for u in poses),
                               failed=failed, uuids=sorted(poses))
    return (edge_check.with_poses(board, poses) if poses else board), poses


def locked_input_errors(P, st, exclude=(), max_items=200):
    """The exact check's findings that involve only parts the input fixes (locked, or carrying Edge.Cuts) with
    each other or with the board (its edge, keepouts): errors of the input that no placement can change, which
    the score leaves out of legality (score 14, user decision 2026-11-22). Parts haslam itself pinned (`exclude`,
    uuids: connectors pinned to the edge, mated outline parts) are not the input's. Returns {count, items:
    [{type, parts, at, detail}]}, `at` the first part's position in mm."""
    from .exact import ExactModel
    excl = set(exclude or ())
    fixed = [p.i for p in P.parts if not p.movable and p.uuid not in excl]
    if not fixed:
        return dict(count=0, items=[])
    found = ExactModel(P, st).check(parts=fixed, max_items=max_items)
    items = []
    for f in found:
        idx = f.get("parts") or []
        if not idx or any(P.parts[q].movable or P.parts[q].uuid in excl for q in idx):
            continue
        p0 = P.parts[idx[0]]
        items.append(dict(type=f["type"], parts=list(f["refs"]), at=[round(float(p0.x0), 2), round(float(p0.y0), 2)],
                          detail=f.get("detail") or ""))
    return dict(count=len(items), items=items)


def input_locked_hazard(info, shown=12):
    """The hazard (shared schema) that tells the caller which errors were left out of legality because they
    involve only locked parts: kind, parts and place of each, and that the method cannot fix them."""
    items = info.get("items") or []
    lines = [f"{it['type']} {'/'.join(it['parts'])} at ({it['at'][0]}, {it['at'][1]})" for it in items[:shown]]
    more = f" and {len(items) - shown} more" if len(items) > shown else ""
    return dict(code="input_locked_errors", severity="info", category="data",
                message=(f"{info['count']} error(s) left out of legality: they involve only locked parts (with each other, "
                         f"the board edge or a keepout), so they are input errors no placement can fix: "
                         + "; ".join(lines) + more + "."),
                objects=sorted({r for it in items for r in it["parts"]}),
                evidence=dict(count=info["count"], items=items[:50],
                              source="haslam.place.pipeline.locked_input_errors; score 14 placement_errors_locked"),
                fix="None in the placement: move or unlock the part in the design, or accept it as the design's own.")


def edge_hazards(rep, board, poses):
    """rep['hazards'] gets a connector_off_edge entry for each user-facing connector haslam placed
    (`poses`: {uuid: pose} of the parts haslam moved) away from the board edge
    (haslam.place.edge_check; audit P4). Earlier entries of that code are replaced, so a caller that
    moved parts again (the KiCad loop) calls it again."""
    from . import edge_check
    hz = [h for h in rep.get("hazards", []) if h.get("code") != "connector_off_edge"]
    try:
        hz += edge_check.hazards(board, moved=set(poses), poses=poses)
    except Exception as e:      # noqa: BLE001 - a check must not cost the placement
        hz.append(dict(code="edge_check_failed", severity="info", category="data",
                       message=f"the connector edge check failed ({type(e).__name__}: {e})", objects=[]))
    if hz:
        rep["hazards"] = hz


def antenna_hazards(rep, board, poses):
    """rep['hazards'] gets an antenna_space_changed entry for each part carrying an antenna whose free space the
    placement (`poses`: {uuid: pose} of the parts placed) filled with parts the input kept out of it: the antenna
    must be re-simulated (haslam.place.antenna). Earlier entries of that code are replaced, as edge_hazards does."""
    from . import antenna
    hz = [h for h in rep.get("hazards", []) if h.get("code") != "antenna_space_changed"]
    try:
        hz += antenna.hazards(board, poses)
    except Exception as e:      # noqa: BLE001 - a check must not cost the placement
        hz.append(dict(code="antenna_check_failed", severity="info", category="data",
                       message=f"the antenna free-space check failed ({type(e).__name__}: {e})", objects=[]))
    if hz:
        rep["hazards"] = hz


def _phys_total(terms, P):
    """state -> the placement physics (linear utilization summed over structures, as
    physics_trace reports it): legalize's tie-break between equal-displacement repairs."""
    def f(state):
        rows = terms.breakdown({p.uuid: state.pose(p.i) for p in P.parts})
        return sum(float(r.get("confidence", 1.0)) * float(r.get("util", r.get("utilization", 0.0))) for r in rows)
    return f


def physics_trace(rep, name, terms, poses):
    """Append the physics after stage `name` to rep['physics_trace']: the linear total and the
    utilization summed per structure kind (decap loops, crystals, ...). Never raises: a
    diagnostic must not cost the placement."""
    try:
        rows = terms.breakdown(poses)
        kinds = {}
        for r in rows:
            u = float(r.get("confidence", 1.0)) * float(r.get("util", r.get("utilization", 0.0)))
            k = str(r.get("kind"))
            kinds[k] = round(kinds.get(k, 0.0) + u, 4)
        rep.setdefault("physics_trace", []).append(
            dict(stage=name, total_linear=round(sum(kinds.values()), 4), by_kind=kinds))
    except Exception as e:      # noqa: BLE001
        rep.setdefault("physics_trace", []).append(dict(stage=name, error=f"{type(e).__name__}: {e}"))


def final_physics(res):
    """The report's protection_order and scorecard for where res.state stands now (place()
    at its end; haslam.cli again after a KiCad DRC round moved parts)."""
    P, st, rep = res.problem, res.state, res.report
    if res.order:
        chk = Annealer(P, st.copy(), terms=None, w_cong=0.0, order=res.order)
        rep["protection_order"] = dict(rules=len(res.order), violated=chk.order_violations())
    if res.terms is not None:
        try:
            rep["scorecard"] = physics_summary(res.terms, {p.uuid: st.pose(p.i) for p in P.parts})
            # the scorecard's hazards at the top, once (source "scorecard"): a second call, after the
            # KiCad rounds moved parts, replaces the first call's, which describe poses no longer written
            sc_hz = [dict(h, source="scorecard") for h in rep["scorecard"].pop("hazards", None) or []]
            rep["hazards"] = [h for h in rep.get("hazards", []) if h.get("source") != "scorecard"] + sc_hz
        except Exception as e:
            rep["physics_error"] = f"{type(e).__name__}: {e}"
        try:
            pd = pdn_report(res.terms, {p.uuid: st.pose(p.i) for p in P.parts})
            if pd is not None:
                # like the scorecard's: a second call (after the KiCad rounds) replaces the first's findings
                pd_hz = [dict(h, source="pdn") for h in pd.pop("hazards", None) or []]
                rep["pdn"] = pd
                rep["hazards"] = [h for h in rep.get("hazards", []) if h.get("source") != "pdn"] + pd_hz
        except Exception as e:      # noqa: BLE001 - a report-only screen; never lose the placement
            rep["pdn"] = dict(error=f"{type(e).__name__}: {e}")


def pdn_report(terms, poses):
    """haslam.excite.pdn's screen of the placement: each rail's Z(f) with the capacitors' loops at these poses
    (the place terms' decap loops), or None when the terms were built without a board. Report-only: it
    changes no placement."""
    board = getattr(terms, "board", None)
    if board is None:
        return None
    from haslam.excite import pdn
    t0 = time.perf_counter()
    loops = pdn.loops_from_breakdown(terms.breakdown(poses))
    out = pdn.compact(pdn.screen(board, terms.brief, loops=loops, stage="placement"))
    out["seconds"] = round(time.perf_counter() - t0, 2)
    return out


def grid_verdict(P, st, exact):
    """The grid model is a conservative prefilter (bodies stand in for missing courtyards,
    rectangles round outward to cells, pads carry clearance and mask room, courtyards stay
    inside the outline); KiCad judges copper, holes and courtyards. legal_grid: no grid
    violator the exact check confirms; grid_conservative: violators only the grid sees, by
    class (no courtyard, relaxed, other)."""
    gv = set(grid_violations(st))
    confirmed = {q for v in exact or [] for q in v.get("parts", [])}
    only = sorted(gv - confirmed)
    cls = {}
    for i in only:
        p = P.parts[i]
        k = "no_courtyard" if not p.has_courtyard else "relaxed" if getattr(p, "relaxed", False) else "rounding"
        cls.setdefault(k, []).append(p.ref)
    return dict(legal_grid=not (gv & confirmed),
                grid_conservative=dict(count=len(only), by_class={k: v[:10] for k, v in cls.items()}))

