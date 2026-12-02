# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage primitives (PST12, docs/topics/architecture/power-stage-human-parity.md): member poses from a few knobs.

The anchor (controller IC, else the high-side switch) stays where it is. Each movable member (haslam.stage.poses.movable)
is placed by its role from knobs, never by a free grid search:

| Role | Pad targets (where each pad wants to be) | Knobs |
|---|---|---|
| input caps (hot-loop cell) | rail pad at the controller's VIN pin, ground pad at its PGND pin, pushed out along the pins' outward normal | `cin_gap` (mm), `cin_split` (alternate caps across the controller's VIN/PGND pin pairs) |
| rectifier / low side | switch-node pad at the SW pin, ground pad at the nearest input-cap ground pad | `rect_dir` (0-7, 45-degree steps) |
| inductor (switch-node cell) | switch-node pad beside the SW pin in direction `ind_dir`, the other pad beyond it | `ind_dir` (0-7), `ind_gap` (mm), `ind_flip` (which pad faces SW: start winding) |
| output caps | output pad at the inductor's output pad (direction `out_dir`), ground pad toward the input caps' ground | `out_dir` (0-7), `out_gap` (mm) |

A member is fitted to its two pad targets by a rigid fit over its four rotations (least squares of pad positions), then
legalized to the legal pose (haslam.stage.poses.Scene: courtyards, other nets' copper, holes, edge, rule areas) whose pads
are closest to their targets (the fit's own least-squares objective), found by a spiral search around the fit. Which
knobs are best is not judged here: the search (tools/research/power/search.py) asks the copper-aware quote and the
evaluator. (A pad-to-pad fast loop model scored poses here until its loop L was found to rank trials against the
evaluator; tag archive/pst-fast-pose-score.) Members are placed in loop order, each seeing the ones placed
before it. `poses(...)` returns ({uuid: (x, y, rot, side)}, notes); notes list members that could not be legalized
within `max_shift` (they keep their pose on the input board and the caller decides).
"""
from __future__ import annotations

import math

import numpy as np

from haslam.board import transform

KNOBS = {
    "cin_gap": (0.1, 2.0), "cin_split": (0, 1), "rect_dir": (0, 7), "ind_dir": (0, 7), "ind_gap": (0.1, 3.0),
    "ind_flip": (0, 1), "out_dir": (0, 7), "out_gap": (0.1, 3.0),
}
DEFAULT = dict(cin_gap=0.3, cin_split=0, rect_dir=0, ind_dir=0, ind_gap=0.5, ind_flip=0, out_dir=0, out_gap=0.4)


def _dir(k):
    a = math.radians(45.0 * (int(k) % 8))
    return math.cos(a), math.sin(a)


def _outward(fp, pad):
    """Unit vector from the footprint's centre to the pad (the pin's outward normal for a leaded or QFN part)."""
    dx, dy = pad.x - fp.x, pad.y - fp.y
    n = math.hypot(dx, dy) or 1.0
    return dx / n, dy / n


def _exit(anchor_court, x, y, dx, dy, gap):
    """The point `gap` mm beyond where the ray from (x, y) along (dx, dy) leaves the anchor's courtyard."""
    from shapely.geometry import LineString, Point
    if anchor_court is None or not anchor_court.buffer(1e-6).contains(Point(x, y)):
        return x + dx * gap, y + dy * gap
    far = LineString([(x, y), (x + dx * 100.0, y + dy * 100.0)])
    hit = far.intersection(anchor_court.exterior if hasattr(anchor_court, "exterior") else anchor_court.boundary)
    pts = [hit] if hit.geom_type == "Point" else list(getattr(hit, "geoms", []))
    if not pts:
        return x + dx * gap, y + dy * gap
    d = min(math.dist((x, y), (q.x, q.y)) for q in pts if hasattr(q, "x"))
    return x + dx * (d + gap), y + dy * (d + gap)


def _fit(fp, targets, rots):
    """Best (x, y, rot) putting the member's pads on `targets` ({pad number: (x, y)}) over rotations `rots`."""
    best = None
    for r in rots:
        offs = {p.number: transform.pad_xy(fp, p, 0.0, 0.0, r, fp.side) for p in fp.pads if p.number in targets}
        if not offs:
            continue
        cx = sum(targets[k][0] - offs[k][0] for k in offs) / len(offs)
        cy = sum(targets[k][1] - offs[k][1] for k in offs) / len(offs)
        err = sum((cx + offs[k][0] - targets[k][0]) ** 2 + (cy + offs[k][1] - targets[k][1]) ** 2 for k in offs)
        if best is None or err < best[0]:
            best = (err, cx, cy, r)
    return best[1:] if best else (fp.x, fp.y, fp.rot)


def _legalize(sc, fp, x, y, r, placed, step=0.1, max_shift=6.0, score=None):
    """The legal pose with the lowest `score(x, y, rot)` near the rigid fit (x, y, r).

    Poses are searched in rings around the fit (all four rotations), the ring spacing `step` and the search radius
    `max_shift` being a compute bound, not a physics rule. Without `score`, the first legal pose (nearest the fit)
    is taken; with it, every legal pose found within the radius competes and the lowest score wins. Placement passes
    the fit's own objective (squared pad-to-target distance), so the pose kept is the legal one closest to what the
    knobs asked for; which knobs are best is the search's question, answered by the quote and the evaluator."""
    rots = [r] + [q for q in (0.0, 90.0, 180.0, 270.0) if q != r]
    best = None

    def consider(xx, yy, q):
        nonlocal best
        if not sc.legal(fp, xx, yy, q, placed):
            return False
        v = score(xx, yy, q) if score else 0.0
        if best is None or v < best[0]:
            best = (v, xx, yy, q)
        return True

    for q in rots:
        if consider(x, y, q) and score is None:
            return x, y, q
    ring = 1
    while ring * step <= max_shift:
        d = ring * step
        n = max(8, int(2 * math.pi * d / max(step, d * 0.05)))     # angular resolution ~3 degrees far out
        hit = False
        for i in range(n):
            a = 2 * math.pi * i / n
            for q in rots:
                hit |= consider(x + d * math.cos(a), y + d * math.sin(a), q)
        if hit and score is None:
            break
        ring += 1 if ring < 20 else max(1, ring // 10)                # coarser far rings (compute bound)
    return None if best is None else best[1:]


def _operating_point(board, cell, facts=None):
    """I (A), f_sw (Hz), V (switch-node swing, V), D for the cell: the stage ledger's typical values (haslam.stage.ledger:
    intent, datasheet, schematic) where it has them, else the cell's own excite estimate. `facts` (opt-in; default
    None = unchanged): haslam.intent operating facts the ledger reads as its "intent" source, the same facts the
    caller hands the evaluator (haslam.excite.evaluate(intent=...))."""
    ex = cell.get("excite") or {}
    I, f, V, vo = ex.get("I"), ex.get("f_sw_Hz"), ex.get("V"), None
    src = {"intent": facts} if facts else None
    try:
        from haslam.stage.ledger import stage_facts
        fa = stage_facts(board, cell, src)

        def typ(k):
            v = fa.get(k)
            return v.get("value") if isinstance(v, dict) else None
        I = typ("I_out_A") or I
        f = typ("f_sw_Hz") or f
        V = typ("V_in_V") or typ("V_V") or V
        vo = typ("V_out_V")
    except Exception:  # noqa: BLE001 (the ledger is an improvement, the excite estimate a fallback)
        pass
    I, f, V = float(I or 1.0), float(f or 1e6), float(V or 12.0)
    t_i = ex.get("t_sw_ns")
    t_i = float(t_i) * 1e-9 if t_i else None
    try:
        from haslam.stage.ledger import stage_facts as _sf
        _ti = (_sf(board, cell, src).get("t_i_s") or {}).get("value")
        t_i = float(_ti) if _ti else t_i
    except Exception:  # noqa: BLE001
        pass
    t_i = t_i or 2e-9
    L_ind = None
    ind = next((fp for fp in board.footprints if fp.uuid == cell.get("inductor")), None)
    if ind is not None:
        from haslam.circuit.values import inductance
        L_ind = inductance(ind.value)
    cls = cell.get("class") or ""
    if vo and V:
        D = min(0.95, max(0.05, vo / V if cls != "boost" else 1 - V / vo))
    else:
        D = 0.5
    from haslam.physics.converter import ripple_pp
    dI = ripple_pp(V, D, L_ind, f) if L_ind else None
    dI = min(dI, 2 * I) if dI is not None else 0.3 * I      # no inductor value: a 30 % ripple design prior
    return dict(I=I, f=f, V=V, D=D, V_out=vo, t_i=t_i, L_ind=L_ind, dI=dI)


_PAD_DIMS = {}


def _pad_w(p):
    """(narrow, long) side (mm) of the pad's real copper (custom pads: their primitives, not the anchor size)."""
    hit = _PAD_DIMS.get(id(p))
    if hit is None or hit[0] is not p:
        from haslam.place.legalize import pad_shape
        x0, y0, x1, y1 = pad_shape(p).bounds
        hit = _PAD_DIMS[id(p)] = (p, (min(x1 - x0, y1 - y0), max(x1 - x0, y1 - y0)))
    return hit[1]


def _pads_on(fp, net):
    return [p for p in fp.pads if p.net == net]


def poses(board, cell, info, knobs=None, clearance=None, fills=None, max_shift=10.0, via_in_pad=None, facts=None):
    from haslam.stage.poses import Scene, _court, _order, movable
    k = dict(DEFAULT, **(knobs or {}))
    members = _order(cell, movable(board, cell, info))
    notes = dict(unplaced=[], roles={})
    if not members:
        return {}, notes
    if clearance is None:
        clearance = max(0.15, float(getattr(board.rules, "clearance", 0.0) or 0.0)) if board.rules else 0.2
    if via_in_pad is None:
        from haslam.stage.options import via_in_pad as _vip
        via_in_pad = _vip(getattr(board, "path", None))
    sc = Scene(board, cell, info, members, clearance, fills=fills, via_in_pad=via_in_pad)
    notes["via_in_pad_mode"] = via_in_pad
    by = {fp.uuid: fp for fp in board.footprints}
    anchor = by.get(cell.get("controller") or (cell.get("switches") or {}).get("high"))
    vin, sw, gnd, vout = info["vin"], info["sw"], info["gnd"], info["vout"]
    ac = _court(anchor, anchor.x, anchor.y, anchor.rot) if anchor else None
    if ac is not None and ac.geom_type == "MultiPolygon":
        ac = ac.convex_hull
    a_vin = _pads_on(anchor, vin) if anchor else []
    a_gnd = _pads_on(anchor, gnd) if anchor else []
    a_sw = _pads_on(anchor, sw) if anchor else []
    inc = set(cell.get("caps") or []) | set(cell.get("input_caps") or [])
    rect = {v for kk, v in (cell.get("switches") or {}).items() if kk in ("low", "rectifier") and v}
    outc = set(cell.get("output_caps") or [])
    placed, out = [], {}
    placed_pads = {}            # net -> [(x, y)] of members already placed
    op = _operating_point(board, cell, facts)
    from haslam.stage.copper import _via_spec
    cu_clear = _via_spec(board, gnd)[2]                       # the board's copper clearance rule
    notes["operating_point"] = op

    def put(fp, targets, role):
        x, y, r = _fit(fp, targets, (0.0, 90.0, 180.0, 270.0))
        c0 = _court(fp, fp.x, fp.y, fp.rot)
        size = math.hypot(c0.bounds[2] - c0.bounds[0], c0.bounds[3] - c0.bounds[1]) if c0 is not None else 2.0
        def sc_fn(xx, yy, q, f=fp):                      # the fit's objective: squared pad-to-target distance
            return sum(math.dist(transform.pad_xy(f, p, xx, yy, q, f.side), targets[p.number]) ** 2
                       for p in f.pads if p.number in targets)
        got = _legalize(sc, fp, x, y, r, placed, step=max(0.1, size / 40), max_shift=max(max_shift, 1.5 * size),
                        score=sc_fn)
        notes["roles"][fp.ref] = role
        if got is None:
            notes["unplaced"].append(fp.ref)
            got = (fp.x, fp.y, fp.rot)
        x, y, r = got
        out[fp.uuid] = (x, y, r, fp.side)
        placed.append((fp.uuid, _court(fp, x, y, r)))
        for p in fp.pads:
            if p.net:
                placed_pads.setdefault(p.net, []).append(transform.pad_xy(fp, p, x, y, r, fp.side))

    # the loop's order (haslam.circuit.structures cell "loop"): input cap -> VIN pin -> SW -> rectifier -> ground ->
    # input cap. An external rectifier / low side goes first, at the SW exit, its ground pad turned toward the VIN pin
    # so the input cap can close the loop between the VIN pin and that ground pad
    for fp in [m for m in members if m.uuid in rect]:
        ps, pg = _pads_on(fp, sw), _pads_on(fp, gnd)
        if not (ps and pg and a_sw):
            continue
        dx, dy = _dir(k["rect_dir"])
        s0 = a_sw[0]
        ts = _exit(ac, s0.x, s0.y, dx, dy, cu_clear + 0.5 * _pad_w(ps[0])[1])
        span = math.dist((ps[0].lx, ps[0].ly), (pg[0].lx, pg[0].ly))
        if a_vin:
            vx, vy = a_vin[0].x - ts[0], a_vin[0].y - ts[1]
            n = math.hypot(vx, vy) or 1.0
            tg = (ts[0] + vx / n * span, ts[1] + vy / n * span)
        else:
            tg = (ts[0] + dx * span, ts[1] + dy * span)
        put(fp, {ps[0].number: ts, pg[0].number: tg}, "rectifier")
    caps_in = [fp for fp in members if fp.uuid in inc]
    for i, fp in enumerate(caps_in):
        pv, pg = _pads_on(fp, vin), _pads_on(fp, gnd)
        if not (pv and pg and a_vin and a_gnd):
            continue
        # the controller's VIN/PGND pin pairs, closest first (a cap bridges a pair; on a QFN they can sit on different
        # sides, and only a close pair is reachable by one cap); with cin_split, cap i takes the i-th closest pair
        pairs = sorted(((math.dist((v.x, v.y), (g.x, g.y)), v, g) for v in a_vin for g in a_gnd), key=lambda t: t[0])
        j = (i if int(k["cin_split"]) else 0)
        _d, av, ag = pairs[j % len(pairs)]
        prev = [u for u in out if u in inc]
        if prev and not int(k["cin_split"]):
            # a second input cap on the same pins sits beside the first, its pads on the same nets side by side
            pu = prev[-1]
            pf = by[pu]
            pv_xy = [transform.pad_xy(pf, p, *out[pu][:3], pf.side) for p in pf.pads if p.net == vin]
            pg_xy = [transform.pad_xy(pf, p, *out[pu][:3], pf.side) for p in pf.pads if p.net == gnd]
            if pv_xy and pg_xy:
                ax_, ay_ = pg_xy[0][0] - pv_xy[0][0], pg_xy[0][1] - pv_xy[0][1]
                nrm = math.hypot(ax_, ay_) or 1.0
                ox, oy = -ay_ / nrm, ax_ / nrm               # beside: perpendicular to the cap's own axis
                step_ = _pad_w(fp.pads[0])[1] + cu_clear
                put(fp, {pv[0].number: (pv_xy[0][0] + ox * step_, pv_xy[0][1] + oy * step_),
                         pg[0].number: (pg_xy[0][0] + ox * step_, pg_xy[0][1] + oy * step_)}, "input_cap")
                continue
        nx, ny = _outward(anchor, av)
        g = float(k["cin_gap"]) + 0.5 * _pad_w(fp.pads[0])[1]
        tv = _exit(ac, av.x, av.y, nx, ny, g)
        rg = [transform.pad_xy(by[u], p, *out[u][:3], by[u].side) for u in out if u in rect
              for p in by[u].pads if p.net == gnd]
        if rg:                                   # close the loop on the rectifier's ground pad
            tg = min(rg, key=lambda q: math.dist(q, tv))
        else:
            mx, my = _outward(anchor, ag)
            tg = _exit(ac, ag.x, ag.y, mx, my, g)
        put(fp, {pv[0].number: tv, pg[0].number: tg}, "input_cap")
    ind = by.get(cell.get("inductor"))
    if ind is not None and ind in members and a_sw:
        ps, po = _pads_on(ind, sw), [p for p in ind.pads if p.net and p.net != sw]
        if ps and po:
            if int(k["ind_flip"]) and len(ind.pads) == 2:
                ps, po = po, ps                       # the other pad faces SW (start winding on the far pin)
            dx, dy = _dir(k["ind_dir"])
            span = math.dist((ps[0].lx, ps[0].ly), (po[0].lx, po[0].ly))
            s0 = a_sw[0]
            g = float(k["ind_gap"]) + 0.5 * _pad_w(ps[0])[1]
            ts = _exit(ac, s0.x, s0.y, dx, dy, g)
            to = (ts[0] + dx * span, ts[1] + dy * span)
            put(ind, {ps[0].number: ts, po[0].number: to}, "inductor")
    for fp in [m for m in members if m.uuid in outc]:
        po, pg = _pads_on(fp, vout), _pads_on(fp, gnd)
        if not (po and pg):
            continue
        # the first output cap at the inductor's output pad, each next one beside the previous (a row, not a pile);
        # the knob's direction first, then the next of the other seven whose fitted pose is legal as it stands
        base = (placed_pads.get(vout) or [(fp.x, fp.y)])[-1]
        gs = placed_pads.get(gnd)
        cg = (sum(q[0] for q in gs) / len(gs), sum(q[1] for q in gs) / len(gs)) if gs else None
        span = math.dist((po[0].lx, po[0].ly), (pg[0].lx, pg[0].ly))
        g = float(k["out_gap"]) + 0.5 * _pad_w(fp.pads[0])[1]
        ok = False
        for dd in range(8):
            dx, dy = _dir(int(k["out_dir"]) + dd)
            to = (base[0] + dx * g, base[1] + dy * g)
            vx, vy = (cg[0] - to[0], cg[1] - to[1]) if cg else (dx, dy)    # ground pad toward the stage's ground
            n = math.hypot(vx, vy) or 1.0
            tg = (to[0] + vx / n * span, to[1] + vy / n * span)
            x, y, r = _fit(fp, {po[0].number: to, pg[0].number: tg}, (0.0, 90.0, 180.0, 270.0))
            if sc.legal(fp, x, y, r, placed):
                put(fp, {po[0].number: to, pg[0].number: tg}, "output_cap")
                ok = True
                break
        if not ok:                                       # none legal as fitted: the knob's direction, legalized
            dx, dy = _dir(int(k["out_dir"]))
            to = (base[0] + dx * g, base[1] + dy * g)
            vx, vy = (cg[0] - to[0], cg[1] - to[1]) if cg else (dx, dy)
            n = math.hypot(vx, vy) or 1.0
            put(fp, {po[0].number: to, pg[0].number: (to[0] + vx / n * span, to[1] + vy / n * span)}, "output_cap")
    for fp in members:                                   # any member without a role keeps its input pose
        if fp.uuid not in out:
            out[fp.uuid] = (fp.x, fp.y, fp.rot, fp.side)
            placed.append((fp.uuid, _court(fp, fp.x, fp.y, fp.rot)))
            notes["roles"].setdefault(fp.ref, "kept")
    return out, notes
