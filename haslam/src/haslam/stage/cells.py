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
| output caps (a boost's: its input caps) | output pad at the inductor's output pad (direction `out_dir`), ground pad toward the input caps' ground; a boost's first: at the controller's input-rail and ground pins (`cin_split`: the next-closest pin pair) | `out_dir` (0-7), `out_gap` (mm), `cin_split`, `cin_gap` |
| bootstrap cap (`bootstrap=True` only) | pin pad at the controller's bootstrap pin, along the pin's outward normal, switch-node pad toward the nearest switch-node pad | none (the pinout decides) |

A member is fitted to its two pad targets by a rigid fit over its four rotations (least squares of pad positions).
When that pose is illegal (haslam.stage.poses.Scene: courtyards, other nets' copper, holes, edge, rule areas), it goes
to the legal pose nearest its targets (the fit's least-squares objective) over the whole board (Scene.place), so a
member is unplaced only when the board has no room for it. aim="ray" instead takes the first legal pose along the
knob's direction from the fit (`rect_dir`, the VIN pin's outward normal, `ind_dir`, `out_dir`); measured on ten boards
it moved members 0 to 2 mm farther from their targets on average for at most 0.06 more distinct poses per knob set
(blocked directions mostly leave the board and fall back to the nearest pose), so it is not the default. Which knobs
are best is not judged here: the search (tools/research/power/search.py) asks the copper-aware quote and the
evaluator. (A pad-to-pad fast loop model scored poses here until its loop L was found to rank trials against the
evaluator; tag archive/pst-fast-pose-score.) Members are placed in loop order, each seeing the ones placed before it;
when one finds no room (an earlier member took it), the stage is placed again with that member first. `poses(...)`
returns ({uuid: (x, y, rot, side)}, notes); notes list the members still without a legal pose (they keep their pose on
the input board and the caller decides), the order when it changed, and the members unplaced by the first pass.
"""
from __future__ import annotations

from haslam.stage import stage_anchor
import math

import numpy as np

from haslam.board import transform

KNOBS = {
    "cin_gap": (0.1, 2.0), "cin_split": (0, 1), "rect_dir": (0, 7), "ind_dir": (0, 7), "ind_gap": (0.1, 3.0),
    "ind_flip": (0, 1), "out_dir": (0, 7), "out_gap": (0.1, 3.0),
}
DEFAULT = dict(cin_gap=0.3, cin_split=0, rect_dir=0, ind_dir=0, ind_gap=0.5, ind_flip=0, out_dir=0, out_gap=0.4)
_KNOB0 = DEFAULT        # (the knob merge below: a trial's knob values, not run settings)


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


def _legalize(sc, fp, x, y, r, placed, step=None, max_shift=None):
    """The legal pose nearest the pose (x, y, r): the pads' squared distance to where they are at that pose, over the
    four rotations and the whole board (haslam.stage.poses.Scene.place), or None when the board has none.
    (`step`, `max_shift`: the former ring search's compute bounds, ignored; kept for callers.)"""
    targets = {p.number: transform.pad_xy(fp, p, x, y, r, fp.side) for p in fp.pads}
    return sc.place(fp, targets, placed)


def loop_quote(row, current, frequency):
    """Loop energy per cycle times frequency plus the existing quarter-cycle I²R surrogate."""
    L, R = row.get("L_nH"), row.get("R_mohm")
    if row.get("state") != "ok" or any(v is None or not math.isfinite(v) or v < 0
                                       for v in (L, R, current, frequency)):
        return None
    return 0.5 * L * 1e-9 * current ** 2 * frequency + current ** 2 * 0.25 * R * 1e-3


def _operating_point(board, cell, facts=None):
    """I (A), f_sw (Hz), V (switch-node swing, V), D for the cell: the stage ledger's typical values (haslam.stage.ledger:
    intent, datasheet, schematic) where it has them, else the cell's own excite estimate. `facts` (opt-in; default
    None = unchanged): haslam.intent operating facts the ledger reads as its "intent" source, the same facts the
    caller hands the evaluator (haslam.excite.evaluate(intent=...))."""
    ex = cell.get("excite") or {}
    I, f, V, vo = ex.get("I"), ex.get("f_sw_Hz"), ex.get("V"), None
    sources = {}
    src = {"intent": facts} if facts else None
    fa = None
    try:
        from haslam.stage.ledger import stage_facts
        fa = stage_facts(board, cell, src)

        def typ(k):
            v = fa.get(k)
            return v.get("value") if isinstance(v, dict) else None
        sources = {key: fa[key].get("source") for key in ("I_out_A", "I_switch_A", "V_in_V", "V_out_V", "V_V", "f_sw_Hz")
                   if isinstance(fa.get(key), dict)}
        I = typ("I_out_A") or I
        f = typ("f_sw_Hz") or f
        V = typ("V_in_V") or V
        vo = typ("V_out_V")
    except Exception:  # noqa: BLE001 (the ledger is an improvement, the excite estimate a fallback)
        pass
    I, f, V = float(I or 1.0), float(f or 1e6), float(V or 12.0)
    t_i = ex.get("t_sw_ns")
    t_i = float(t_i) * 1e-9 if t_i else None
    try:
        if fa is None:                        # (the ledger failed above: as before, ask it again)
            from haslam.stage.ledger import stage_facts as _sf
            fa = _sf(board, cell, src)
        _ti = (fa.get("t_i_s") or {}).get("value")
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
    from haslam.physics.converter import ripple_pp, inductor_ripple
    # Duty uses the input rail. Volt-seconds and capacitive loss use the switching bus.
    vin = V
    swing = (fa or {}).get("V_V")
    V = (swing.get("value") if isinstance(swing, dict) else None) or (vo if cls == "boost" and vo else vin)
    dI = ripple_pp(V, D, L_ind, f) if L_ind else None
    switch = ((fa or {}).get("I_switch_A") or {}).get("value")
    # For a plain boost the inductor carries the input (commutated) current.
    IL = (switch if switch is not None else I / (1 - D)) if cls == "boost" else I
    if not IL:
        basis, dI = "static or unknown leg", None
    elif cls == "boost" and vo and vo <= vin:
        basis, dI = "outside boost region", None
    elif dI is None:
        basis, dI = "30% prior", 0.3 * IL
    else:
        basis = "ideal CCM" if dI <= 2 * IL else "diode DCM estimate"
        dI = inductor_ripple(IL, dI)
    return dict(I=I, I_switch=switch, f=f, V=V, D=D, V_in=vin, ripple_basis=basis,
                V_out=vo, t_i=t_i, L_ind=L_ind, dI=dI, sources=sources)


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


def poses(board, cell, info, knobs=None, clearance=None, fills=None, max_shift=None, via_in_pad=None, facts=None,
          aim="nearest", margin=None, bootstrap=False, driven=False):
    """({uuid: (x, y, rot, side)}, notes) for the stage's movable members from `knobs` (module docstring).

    aim="nearest": a member whose fitted pose is illegal goes to the legal pose nearest its targets
    (haslam.stage.poses.Scene.place); "ray": to the first legal pose along its knob's direction. Members are
    placed in loop order; when one finds no legal pose, the stage is placed again with that member first (a member
    placed earlier took the only room it had), and the order with the fewest unplaced members is kept.
    `margin` (else knobs["margin"], else synthesis' default): the stage-region margin the copper synthesis will cut
    with, so the scene knows which of the human stage-net copper surely goes. (`max_shift`: the former ring search's
    compute bound, ignored: the search covers the board. `clearance`: unused, KiCad's rules decide clearances.)
    """
    from haslam.stage.poses import Scene, _court, _order, movable
    # a trial's knob values (the synthesis search space), not run settings: the run's --set reaches the stage
    # through joint.stages' stage_* keys
    k = {**_KNOB0, **(knobs or {})}
    members = _order(cell, movable(board, cell, info, bootstrap=bootstrap, driven=driven))
    notes = dict(unplaced=[], roles={})
    if not members:
        return {}, notes
    if via_in_pad is None:
        from haslam.stage.options import via_in_pad as _vip
        via_in_pad = _vip(getattr(board, "path", None))
    if margin is None:
        margin = (knobs or {}).get("margin")
    sc = Scene(board, cell, info, members, clearance, fills=fills, via_in_pad=via_in_pad, margin=margin)
    notes["via_in_pad_mode"] = via_in_pad
    by = {fp.uuid: fp for fp in board.footprints}
    anchor = by.get(stage_anchor(cell))
    vin, sw, gnd, vout = info["vin"], info["sw"], info["gnd"], info["vout"]
    ac = _court(anchor, anchor.x, anchor.y, anchor.rot) if anchor else None
    if ac is not None and ac.geom_type == "MultiPolygon":
        ac = ac.convex_hull
    a_ctl = anchor                         # the controller: its own pins (bootstrap, drive) stay its own
    ac_ctl = ac
    # the part whose pins the loop's members are posed at: the anchor, or, for a controller outside the hot loop (no
    # switch-node pin: it drives external switches), the high-side switch, at its pose once posed (role "driven")
    # (the control switch: a buck's high side, a boost's low side, whose loop is its output: hot rail vout)
    boost = (cell.get("class") or "") == "boost"
    hot, cold = (vout, vin) if boost else (vin, vout)
    sws = cell.get("switches") or {}
    pin_part = anchor
    if anchor is not None and not _pads_on(anchor, sw):
        for key in (("low", "high") if boost else ("high", "low")):
            q = by.get(sws.get(key))
            if q is not None and q is not anchor and _pads_on(q, sw):
                pin_part = q
                break
    pin_moves = pin_part is not anchor and pin_part in members

    class _P:                             # a pad of the pin part at its posed place
        def __init__(self, p, xy):
            self.number, self.net, self.x, self.y, self.lx, self.ly = p.number, p.net, xy[0], xy[1], p.lx, p.ly

    class _C:
        def __init__(self, x, y):
            self.x, self.y = x, y

    def pins(st):
        """(centre, courtyard, hot-rail pads, gnd pads, sw pads) of the pin part as it stands in state `st`."""
        if pin_part is None:
            return None, None, [], [], []
        if pin_part is anchor or not pin_moves or pin_part.uuid not in st["out"] or pin_part.uuid in st["kept"]:
            c = _court(pin_part, pin_part.x, pin_part.y, pin_part.rot)
            c = c.convex_hull if c is not None and c.geom_type == "MultiPolygon" else c
            return pin_part, c, _pads_on(pin_part, hot), _pads_on(pin_part, gnd), _pads_on(pin_part, sw)
        x, y, r, side = st["out"][pin_part.uuid]
        c = _court(pin_part, x, y, r)
        c = c.convex_hull if c is not None and c.geom_type == "MultiPolygon" else c
        pp = {n: [_P(p, transform.pad_xy(pin_part, p, x, y, r, side)) for p in pin_part.pads if p.net == n]
              for n in (hot, gnd, sw)}
        return _C(x, y), c, pp[hot], pp[gnd], pp[sw]
    has_sw = bool(pin_part is not None and _pads_on(pin_part, sw))
    # the loop's capacitors by the nets they bridge: hot rail to ground (the hot loop's, a buck's input and a boost's
    # output caps), the other rail to ground (a buck's output, a boost's input caps)
    caps_all = list(dict.fromkeys(list(cell.get("caps") or []) + list(cell.get("input_caps") or [])
                                  + list(cell.get("output_caps") or [])))
    inc = {u for u in caps_all if u in by and _pads_on(by[u], hot) and _pads_on(by[u], gnd)}
    outc = {u for u in caps_all if u in by and u not in inc and _pads_on(by[u], cold) and _pads_on(by[u], gnd)}
    # the rectifier / other switch: from the switch node to ground (a buck's), or to the hot rail (a boost's diode or
    # synchronous high side)
    rect = {v for kk, v in sws.items() if v and (kk in ("low", "rectifier") or (boost and kk == "high"))}
    rect.discard(pin_part.uuid if pin_part is not None else None)
    op = _operating_point(board, cell, facts)
    from haslam.stage.copper import _via_spec
    cu_clear = _via_spec(board, gnd)[2]                       # the board's copper clearance rule
    notes["operating_point"] = op

    # each member's targets from the state of the members placed before it: fn(st) -> (role, targets, ray) or None
    def f_drv(fp):
        def fn(st):
            # a switch the controller drives: its drive pad (gate) at the controller's drive pin, pushed out along
            # the pin's normal, its stage-net pads beyond it (the gate loop as short as the pinout allows); the
            # loop's other members are then posed at its pins
            gp = [p for p in fp.pads if p.net and p.net not in set(info["nets"]) and _pads_on(a_ctl, p.net)]
            sp = [p for p in fp.pads if p.net in (hot, sw)] or [p for p in fp.pads if p.net == gnd]
            if not (gp and sp and a_ctl is not None):
                return None
            ap = _pads_on(a_ctl, gp[0].net)[0]
            nx, ny = _outward(a_ctl, ap)
            tg = _exit(ac_ctl, ap.x, ap.y, nx, ny, cu_clear + 0.5 * _pad_w(gp[0])[1])
            span = math.dist((gp[0].lx, gp[0].ly), (sp[0].lx, sp[0].ly))
            return "driven", {gp[0].number: tg, sp[0].number: (tg[0] + nx * span, tg[1] + ny * span)}, (nx, ny)
        return fn

    def f_rect(fp):
        def fn(st):
            anchor, ac, a_vin, a_gnd, a_sw = pins(st)
            ps = _pads_on(fp, sw)
            pg = _pads_on(fp, gnd) or _pads_on(fp, hot)     # its other loop pad: ground (buck), hot rail (boost)
            if not (ps and pg and a_sw):
                return None
            # the loop's order (haslam.circuit.structures cell "loop"): input cap -> VIN pin -> SW -> rectifier ->
            # ground -> input cap. The rectifier / low side sits at the SW exit, its ground pad turned toward the VIN
            # pin so the input cap can close the loop between the VIN pin and that ground pad (a boost's diode: its
            # output pad turned toward the switch's ground pin, the output cap closing the loop there)
            a_to = a_vin if pg[0].net == gnd else a_gnd
            dx, dy = _dir(k["rect_dir"])
            s0 = a_sw[0]
            ts = _exit(ac, s0.x, s0.y, dx, dy, cu_clear + 0.5 * _pad_w(ps[0])[1])
            span = math.dist((ps[0].lx, ps[0].ly), (pg[0].lx, pg[0].ly))
            if a_to:
                vx, vy = a_to[0].x - ts[0], a_to[0].y - ts[1]
                n = math.hypot(vx, vy) or 1.0
                tg = (ts[0] + vx / n * span, ts[1] + vy / n * span)
            else:
                tg = (ts[0] + dx * span, ts[1] + dy * span)
            return "rectifier", {ps[0].number: ts, pg[0].number: tg}, (dx, dy)
        return fn

    def f_cin(fp):
        def fn(st):
            anchor, ac, a_vin, a_gnd, a_sw = pins(st)
            out = st["out"]
            i = st["n_cin"]
            st["n_cin"] += 1
            pv, pg = _pads_on(fp, hot), _pads_on(fp, gnd)
            rg = [transform.pad_xy(by[u], p, *out[u][:3], by[u].side) for u in out if u in rect
                  and u not in st["kept"] for p in by[u].pads if p.net == gnd]
            rh = [transform.pad_xy(by[u], p, *out[u][:3], by[u].side) for u in out if u in rect
                  and u not in st["kept"] for p in by[u].pads if p.net == hot]
            if pv and pg and a_gnd and not a_vin and rh:
                # the pin part has no hot-rail pin (a boost's low-side switch): the cap's ground pad at its ground pin,
                # the loop closing on the rectifier's hot-rail pad
                ag = a_gnd[0]
                nx, ny = _outward(anchor, ag)
                g = float(k["cin_gap"]) + 0.5 * _pad_w(fp.pads[0])[1]
                tg = _exit(ac, ag.x, ag.y, nx, ny, g)
                return "input_cap", {pg[0].number: tg, pv[0].number: min(rh, key=lambda q: math.dist(q, tg))}, (nx, ny)
            if not (pv and pg and a_vin and (a_gnd or rg)):
                return None
            if not a_gnd:
                # the pin part has no ground pin (an external high-side switch): the loop closes on the rectifier's
                # ground pad
                av = a_vin[0]
                nx, ny = _outward(anchor, av)
                g = float(k["cin_gap"]) + 0.5 * _pad_w(fp.pads[0])[1]
                tv = _exit(ac, av.x, av.y, nx, ny, g)
                return "input_cap", {pv[0].number: tv, pg[0].number: min(rg, key=lambda q: math.dist(q, tv))}, (nx, ny)
            # the controller's VIN/PGND pin pairs, closest first (a cap bridges a pair; on a QFN they can sit on
            # different sides, and only a close pair is reachable by one cap); with cin_split, cap i takes the i-th
            # closest pair
            pairs = sorted(((math.dist((v.x, v.y), (g.x, g.y)), v, g) for v in a_vin for g in a_gnd),
                           key=lambda t: t[0])
            j = (i if int(k["cin_split"]) else 0)
            _d, av, ag = pairs[j % len(pairs)]
            prev = [u for u in out if u in inc and u not in st["kept"]]
            if prev and not int(k["cin_split"]):
                # a second input cap on the same pins sits beside the first, its pads on the same nets side by side
                pu = prev[-1]
                pf = by[pu]
                pv_xy = [transform.pad_xy(pf, p, *out[pu][:3], pf.side) for p in pf.pads if p.net == hot]
                pg_xy = [transform.pad_xy(pf, p, *out[pu][:3], pf.side) for p in pf.pads if p.net == gnd]
                if pv_xy and pg_xy:
                    ax_, ay_ = pg_xy[0][0] - pv_xy[0][0], pg_xy[0][1] - pv_xy[0][1]
                    nrm = math.hypot(ax_, ay_) or 1.0
                    ox, oy = -ay_ / nrm, ax_ / nrm               # beside: perpendicular to the cap's own axis
                    step_ = _pad_w(fp.pads[0])[1] + cu_clear
                    return "input_cap", {pv[0].number: (pv_xy[0][0] + ox * step_, pv_xy[0][1] + oy * step_),
                                         pg[0].number: (pg_xy[0][0] + ox * step_, pg_xy[0][1] + oy * step_)}, (ox, oy)
            nx, ny = _outward(anchor, av)
            g = float(k["cin_gap"]) + 0.5 * _pad_w(fp.pads[0])[1]
            tv = _exit(ac, av.x, av.y, nx, ny, g)
            rg = [transform.pad_xy(by[u], p, *out[u][:3], by[u].side) for u in out if u in rect
                  and u not in st["kept"] for p in by[u].pads if p.net == gnd]
            if rg:                                   # close the loop on the rectifier's ground pad
                tg = min(rg, key=lambda q: math.dist(q, tv))
            else:
                mx, my = _outward(anchor, ag)
                tg = _exit(ac, ag.x, ag.y, mx, my, g)
            return "input_cap", {pv[0].number: tv, pg[0].number: tg}, (nx, ny)
        return fn

    def f_ind(ind):
        def fn(st):
            anchor, ac, a_vin, a_gnd, a_sw = pins(st)
            ps, po = _pads_on(ind, sw), [p for p in ind.pads if p.net and p.net != sw]
            if not (ps and po and a_sw):
                return None
            if int(k["ind_flip"]) and len(ind.pads) == 2:
                ps, po = po, ps                       # the other pad faces SW (start winding on the far pin)
            dx, dy = _dir(k["ind_dir"])
            span = math.dist((ps[0].lx, ps[0].ly), (po[0].lx, po[0].ly))
            s0 = a_sw[0]
            g = float(k["ind_gap"]) + 0.5 * _pad_w(ps[0])[1]
            ts = _exit(ac, s0.x, s0.y, dx, dy, g)
            to = (ts[0] + dx * span, ts[1] + dy * span)
            return "inductor", {ps[0].number: ts, po[0].number: to}, (dx, dy)
        return fn

    def f_cout(fp):
        def fn(st):
            po, pg = _pads_on(fp, cold), _pads_on(fp, gnd)
            if not (po and pg):
                return None
            # the first output cap at the inductor's output pad, each next one beside the previous (a row, not a
            # pile); the knob's direction first, then the next of the other seven whose fitted pose is legal as it
            # stands
            if boost and a_ctl is not None and not any(u in outc and u not in st["kept"] for u in st["out"]):
                # a boost's controller is supplied from its input rail: the first input cap bridges the controller's
                # own input-rail and ground pins, as a buck's hot-loop cap bridges VIN and PGND (pushed out along the
                # pin's normal by cin_gap), so the switch current returning through the controller's ground pin does
                # not swing its supply against its ground (the evaluator's supply observer at those pins); with
                # cin_split, on the next-closest pin pair (the input caps split over the controller's pins)
                cv, cgp = _pads_on(a_ctl, cold), _pads_on(a_ctl, gnd)
                if cv and cgp:
                    pairs = sorted(((math.dist((v.x, v.y), (q.x, q.y)), v, q) for v in cv for q in cgp),
                                   key=lambda t: t[0])
                    _d, av, ag = pairs[int(k["cin_split"]) % len(pairs)]
                    nx, ny = _outward(a_ctl, av)
                    g = float(k["cin_gap"]) + 0.5 * _pad_w(fp.pads[0])[1]
                    tv = _exit(ac_ctl, av.x, av.y, nx, ny, g)
                    mx, my = _outward(a_ctl, ag)
                    tg = _exit(ac_ctl, ag.x, ag.y, mx, my, g)
                    return "output_cap", {po[0].number: tv, pg[0].number: tg}, (nx, ny)
            pp = st["placed_pads"]
            base = (pp.get(cold) or [(fp.x, fp.y)])[-1]
            gs = pp.get(gnd)
            cg = (sum(q[0] for q in gs) / len(gs), sum(q[1] for q in gs) / len(gs)) if gs else None
            span = math.dist((po[0].lx, po[0].ly), (pg[0].lx, pg[0].ly))
            g = float(k["out_gap"]) + 0.5 * _pad_w(fp.pads[0])[1]

            def tgt(dd):
                dx, dy = _dir(int(k["out_dir"]) + dd)
                to = (base[0] + dx * g, base[1] + dy * g)
                vx, vy = (cg[0] - to[0], cg[1] - to[1]) if cg else (dx, dy)    # ground pad toward the stage's ground
                n = math.hypot(vx, vy) or 1.0
                return {po[0].number: to, pg[0].number: (to[0] + vx / n * span, to[1] + vy / n * span)}, (dx, dy)
            for dd in range(8):
                t, d = tgt(dd)
                x, y, r = _fit(fp, t, (0.0, 90.0, 180.0, 270.0))
                if sc.legal(fp, x, y, r, st["placed"]):
                    return "output_cap", t, d
            t, d = tgt(0)                                # none legal as fitted: the knob's direction, legalized
            return "output_cap", t, d
        return fn

    def f_boot(fp):
        def fn(st):
            # the bootstrap capacitor (bootstrap=True): its pin pad at the anchor's bootstrap pin, pushed out along
            # the pin's normal like an input cap, its switch-node pad turned toward the nearest switch-node pad
            # placed so far (the anchor's SW pin, the inductor): the gate-charge loop pin - capacitor - SW is as
            # short as the pinout allows. No knob: the pinout decides.
            ps = _pads_on(fp, sw)
            pb = [p for p in fp.pads if p.net and p.net != sw]
            ab = _pads_on(anchor, pb[0].net) if (anchor and pb) else []
            if not (ps and pb and ab):
                return None
            nx, ny = _outward(anchor, ab[0])
            tb = _exit(ac, ab[0].x, ab[0].y, nx, ny, cu_clear + 0.5 * _pad_w(pb[0])[1])
            near = [(q.x, q.y) for q in pins(st)[4]] + list(st["placed_pads"].get(sw) or [])
            span = math.dist((ps[0].lx, ps[0].ly), (pb[0].lx, pb[0].ly))
            if near:
                q = min(near, key=lambda c: math.dist(c, tb))
                vx, vy = q[0] - tb[0], q[1] - tb[1]
                n = math.hypot(vx, vy) or 1.0
                ts = (tb[0] + vx / n * span, tb[1] + vy / n * span)
            else:
                ts = (tb[0] + nx * span, tb[1] + ny * span)
            return "bootstrap", {pb[0].number: tb, ps[0].number: ts}, (nx, ny)
        return fn

    plan = [(pin_part, f_drv(pin_part))] if pin_moves else []
    plan += [(fp, f_rect(fp)) for fp in members if fp.uuid in rect]
    plan += [(fp, f_cin(fp)) for fp in members if fp.uuid in inc]
    ind = by.get(cell.get("inductor"))
    if ind is not None and ind in members and has_sw:
        plan.append((ind, f_ind(ind)))
    plan += [(fp, f_cout(fp)) for fp in members if fp.uuid in outc]
    plan += [(fp, f_boot(fp)) for fp in members if fp.uuid == cell.get("bootstrap_cap")]     # after the power parts
    seen = set()
    plan = [e for e in plan if not (e[0].uuid in seen or seen.add(e[0].uuid))]

    best, order = _place_plan(sc, plan, members, aim, blocks=_submodules(board, cell, pin_part, rect | inc, outc),
                              aux=_auxiliary(cell))
    notes["roles"] = best["roles"]
    notes["unplaced"] = best["unplaced"]
    if [e[0].ref for e in order] != [e[0].ref for e in plan]:
        notes["order"] = [e[0].ref for e in order]
    notes["unplaced_first_pass"] = best["first_pass"]
    if best["held"]:
        notes["held"] = best["held"]
    if best["pushes"]:
        notes["pushes"] = best["pushes"]
    return best["out"], notes


def _uuids(x):
    """Every footprint uuid in a structure field (a uuid, a [uuid, pad] loop entry, lists of either)."""
    if isinstance(x, str):
        return [x]
    if isinstance(x, dict):
        return [u for v in x.values() for u in _uuids(v)]
    if isinstance(x, (list, tuple)):
        return _uuids(x[0]) if len(x) == 2 and isinstance(x[0], str) and not isinstance(x[1], dict) \
            and (isinstance(x[1], (list, int)) or len(str(x[1])) < 8) else [u for v in x for u in _uuids(v)]
    return []


def _submodules(board, cell, pin_part, hot, cold):
    """The stage's submodules, each moved only as a whole (haslam.stage.cells._push_block): sets of footprint uuids
    from the structures the circuit reading already gives (haslam.circuit.structures): the cell's hot loop (its loop's
    parts, its switches and hot-rail caps), its output filter (the inductor and the cold-rail caps), its bootstrap cap
    with its resistor, each snubber, and each decoupling cluster (a decap structure: a part and its caps); overlapping
    ones merge. A submodule holding the anchor or a part outside the stage's members does not move."""
    fps = {fp.uuid for fp in board.footprints}
    groups = []
    loop = {u for u in _uuids(cell.get("loop") or []) if u in fps}
    groups.append(loop | set(hot) | ({pin_part.uuid} if pin_part is not None else set()))
    groups.append(({cell["inductor"]} if cell.get("inductor") else set()) | set(cold))
    boot = {u for u in (cell.get("bootstrap_cap"), cell.get("bootstrap_r")) if u}
    groups.append(boot)
    for sn in cell.get("snubbers") or []:
        groups.append(set(_uuids(sn)))
    try:
        from haslam.circuit.brief import build
        for st_ in build(board, facts=False).get("structures") or []:
            if st_.get("kind") == "decap":
                groups.append({st_.get("ic")} | set(st_.get("caps") or []))
    except Exception:  # noqa: BLE001 (no circuit reading: the cell's own groups)
        pass
    groups = [{u for u in g if u in fps} for g in groups]
    groups = [g for g in groups if len(g) > 1]
    merged = []
    for g in groups:
        for m in [m for m in merged if m & g]:
            merged.remove(m)
            g = g | m
        merged.append(g)
    return merged


def _auxiliary(cell):
    """The cell's second-step members (haslam.circuit.structures._cell_members): bootstrap cap and resistor, snubbers,
    charge-pump caps."""
    return {u for u in _uuids([cell.get("bootstrap_cap"), cell.get("bootstrap_r"), cell.get("snubbers") or [],
                               cell.get("charge_pump_caps") or []]) if u}


def _objective(fp, pose, targets):
    """Scene.place's objective: the squared distance (mm^2) of the member's pads at `pose` from their targets."""
    x, y, r = pose[:3]
    return sum(math.dist(transform.pad_xy(fp, p, x, y, r, fp.side), targets[p.number]) ** 2
               for p in fp.pads if p.number in targets)


def _settle(sc, fp, targets, ray, st, chain):
    """The pose of `fp` for its `targets` in state `st`, pushing placed members aside when that lowers the stage's
    objective (the sum over members of _objective). Returns (cost, pose or None, moves {uuid: pose}, dcost): cost is
    the member's own objective, dcost the change of the pushed members' (a push-and-shove legalization: a member
    whose best pose, with the other members ignored, collides with some of them takes it, and each member it collides
    with goes to its own best pose among the rest; a pushed member (`chain` not empty) shoves others in turn only when
    it finds no pose among them, and `chain`, the members already moving in this push, are never pushed back, so a
    push is at most as deep as the stage has members). Escape lanes (st["lanes"]) are obstacles while any pose keeps
    clear of them.
    A push is priced in the members' own roles after it: a member's pad targets follow the members it is posed at
    (an input cap's ground pad at the rectifier's), so when a push moves one of those, the pusher's and each pushed
    member's targets are derived again in the state after the push (st["retarget"]) and the push is taken only when the
    stage's objective with those targets drops; a push that moves the part a member is posed at pays for the member's
    own displaced loop. Returns (cost, pose, moves, dcost, targets {uuid: pad targets after the push})."""
    inf = float("inf")
    me = fp.uuid
    for lanes in ((True, False) if st["lanes"] else (False,)):
        obst = [e for e in st["placed"] if e[0] != me] + (st["lanes"] if lanes else [])
        base = sc.place(fp, targets, obst, ray=ray)
        best = (_objective(fp, base, targets) if base else inf, base, {}, 0.0, {})
        # a member of another submodule moves only with its whole submodule (_push_block), so one holding a part
        # that does not move (the anchor, a part outside the stage's members) is no one's to shove
        mine_b = st["blk"].get(me)
        # and an auxiliary member (the cell's second-step parts: bootstrap, snubbers, whose currents are the gate
        # charge and the edge's ringing, not the converted power) shoves only auxiliary members and parts without a role
        push = [e for e in st["placed"] if e[0] in st["tg"] and e[0] != me and e[0] not in chain
                and (st["blk"].get(e[0]) in (None, mine_b) or st["blk"][e[0]] not in st["fixed_blk"])
                and (me not in st["aux"] or e[0] in st["aux"] or e[0] not in st["fn"])]
        fits = sc.fits(fp, targets)
        low = min(f[2] for f in fits.values()) if fits else inf
        if chain and base is not None:
            push = []                                    # pushed and placed among the rest: no further shove
        if push and best[0] > low + 1e-9:
            # only the members within reach of a pose that beats the one found can be in its way
            from shapely.geometry import box
            reach = sc._reach(fp)
            zone = [box(cx - rad, cy - rad, cx + rad, cy + rad) for cx, cy, err, n in fits.values()
                    if err < best[0] for rad in [math.sqrt(max(best[0] - err, 0.0) / n) + reach]] \
                if math.isfinite(best[0]) else None
            if zone is not None:
                push = [e for e in push if e[1] is not None and any(z.intersects(e[1]) for z in zone)]
        if push and best[0] > low + 1e-9:
            pu = {e[0] for e in push}
            rest = [e for e in obst if e[0] not in pu]
            free = sc.place(fp, targets, rest, ray=ray)
            c_free = _objective(fp, free, targets) if free else inf
            if c_free < best[0] - 1e-9:
                hit = [e for e in push if sc.member_conflict(fp, *free, [e])]
                got = _push(sc, st, fp, free, hit, chain | {me})
                if got is not None:
                    # the pusher's own targets after the push (the members it is posed at may have moved)
                    t2 = st["retarget"](me, got[0], targets)
                    c2 = _objective(fp, free, t2) if t2 is not None else inf
                    # the members left where they stand whose targets follow a moved one pay for it too
                    moved = dict(got[0], **{me: tuple(free)})
                    dep, tgs = 0.0, dict(got[2], **{me: t2})
                    for e in st["placed"]:
                        v = e[0]
                        if v in moved or v not in st["tg"] or len(e) < 3:
                            continue
                        tv = st["retarget"](v, moved, st["tg"][v])
                        if tv is None:
                            dep = inf
                            break
                        if tv is not st["tg"][v]:
                            dep += _objective(st["by"][v], e[2], tv) - _objective(st["by"][v], e[2], st["tg"][v])
                            tgs[v] = tv
                    if c2 + got[1] + dep < best[0] + best[3] - 1e-9:
                        best = (c2, free, got[0], got[1] + dep, tgs)
        if best[1] is not None:
            return best
    return best


def _push(sc, st, fp, pose, hit, chain):
    """Move each member of `hit` (placed entries colliding with `fp` at `pose`) to its best pose among the others
    (_settle, pushing further), each for its targets derived again with the members moved so far (st["retarget"]).
    Returns ({uuid: pose}, change of their objective, {uuid: targets}) or None when one finds no pose."""
    moves, dcost, tgs = {}, 0.0, {}
    placed0 = st["placed"]
    try:
        cur = [e for e in placed0 if e[0] != fp.uuid] + [(fp.uuid, st["occ"](fp, *pose), tuple(pose))]
        for e in hit:
            u = e[0]
            if not any(q[0] == u for q in cur):
                continue
            f = st["by"][u]
            if not sc.member_conflict(fp, *pose, [next(q for q in cur if q[0] == u)]):
                continue                                         # an earlier push moved it out of the way
            bl = st["blk"].get(u)
            if bl is not None and bl != st["blk"].get(fp.uuid):
                # a submodule moves as one rigid block (its internal geometry kept), priced for every part it moves
                got = _push_block(sc, st, fp, pose, bl, chain, cur, moves)
                if got is None:
                    return None
                mv, dc, tg = got
                moves.update(mv)
                tgs.update(tg)
                dcost += dc
                cur = [q for q in cur if q[0] not in mv] + \
                    [(v, st["occ"](st["by"][v], *mv[v]), tuple(mv[v])) for v in mv]
                continue
            st["placed"] = cur
            old = _objective(f, next(q for q in cur if q[0] == u)[2], st["tg"][u])
            tu = st["retarget"](u, dict(moves, **{fp.uuid: tuple(pose)}), st["tg"][u])
            if tu is None:
                return None
            c, np_, mv, dc, tg = _settle(sc, f, tu, None, st, chain)
            if np_ is None:
                return None
            moves.update(mv)
            tgs.update(tg)
            moves[u] = np_
            tgs[u] = tu
            dcost += c - old + dc
            cur = [q for q in cur if q[0] != u and q[0] not in mv]
            cur += [(v, st["occ"](st["by"][v], *mv[v]), tuple(mv[v])) for v in mv]
            cur.append((u, st["occ"](f, *np_), tuple(np_)))
        return moves, dcost, tgs
    finally:
        st["placed"] = placed0


def _push_block(sc, st, fp, pose, bl, chain, cur, moves):
    """Translate the submodule `bl` (its placed parts in `cur`) out of the way of `fp` at `pose`, rigidly: the nearest
    legal translation along each of eight directions (the first the push points along: from the pusher to the block's
    centre), stepped by the board's copper clearance up to the pusher's and the block's own extents (enough to clear
    the pusher in any direction), and of those the one with the least change of the moved parts' objective (each
    for its targets derived again after the move). Returns ({uuid: pose}, dcost, {uuid: targets}) or None."""
    from shapely.ops import unary_union
    movers = [q for q in cur if q[0] in bl and q[0] != fp.uuid]
    if not movers or any(q[0] in chain for q in movers):
        return None
    others = [q for q in cur if q[0] not in bl]
    box = unary_union([q[1] for q in movers if q[1] is not None])
    if box.is_empty:
        return None
    bx0, by0, bx1, by1 = box.bounds
    pc = st["occ"](fp, *pose)
    px0, py0, px1, py1 = pc.bounds if pc is not None else (pose[0], pose[1], pose[0], pose[1])
    reach = math.hypot(bx1 - bx0, by1 - by0) + math.hypot(px1 - px0, py1 - py0)
    step = st["step"]
    a0 = math.atan2((by0 + by1) / 2 - pose[1], (bx0 + bx1) / 2 - pose[0])
    best = None
    for k in range(8):
        a = a0 + k * math.pi / 4
        dx, dy = math.cos(a), math.sin(a)
        d = step
        while d <= reach + 1e-9:
            if all(sc.legal(st["by"][q[0]], q[2][0] + dx * d, q[2][1] + dy * d, q[2][2], others) for q in movers):
                mv = {q[0]: (q[2][0] + dx * d, q[2][1] + dy * d, q[2][2]) for q in movers}
                allm = dict(moves, **mv, **{fp.uuid: tuple(pose)})
                dc, tg = 0.0, {}
                for q in movers:
                    f = st["by"][q[0]]
                    tu = st["retarget"](q[0], allm, st["tg"][q[0]])
                    if tu is None:
                        dc = float("inf")
                        break
                    dc += _objective(f, mv[q[0]], tu) - _objective(f, q[2], st["tg"][q[0]])
                    tg[q[0]] = tu
                if best is None or dc < best[1]:
                    best = (mv, dc, tg)
                break
            d += step
    return best if best is not None and math.isfinite(best[1]) else None


def _place_plan(sc, plan, members, aim="ray", blocks=None, aux=()):
    """Place `plan` ([(fp, fn)], fn(state) -> (role, pad targets, ray direction) or None) in order, each member seeing
    every other member where it stands: the ones placed before it at their poses, the ones held (a member without a
    role, or one left at its input pose overlapping the others) at their input poses; a member still to be placed is
    about to move and is no obstacle. A member may push placed ones aside when that lowers the stage's objective
    (_settle). Member courtyards keep out of the escape lanes of the stage's signal pads (Scene.lanes_of) where they
    can. When some find no legal pose, again with them first (an earlier member took their room), keeping the order
    with the fewest unplaced; when a member ends at its input pose where others were placed, again with it held there
    from the start (at most once per member). Members not in the plan keep their input pose.
    Returns (state, order): state has out {uuid: pose}, roles, unplaced, first_pass (unplaced in plan order), held
    (refs held at their input pose from the start) and pushes (members moved aside by a later one)."""
    from haslam.stage.poses import _court
    by = {fp.uuid: fp for fp in members}
    in_plan = {fp.uuid for fp, _ in plan}
    lanes = list(sc.fixed_lanes()) if hasattr(sc, "fixed_lanes") else []
    # submodules: {uuid: frozenset of the block}; a block holding a part that is not a member does not move
    blk, fixed_blk = {}, set()
    for b_ in blocks or []:
        fb = frozenset(b_)
        for u in fb:
            if u in by:
                blk[u] = fb
        if any(u not in by for u in fb):
            fixed_blk.add(fb)
    step = 0.0
    if blk:
        from haslam.stage.copper import _via_spec
        step = _via_spec(sc.board, sc.info["gnd"])[2]           # the board's copper clearance rule

    def occ(fp, x, y, r):
        c = _court(fp, x, y, r)
        ln = sc.lanes_of(fp, x, y, r) if hasattr(sc, "lanes_of") else None
        return c if ln is None or c is None else c.union(ln)

    def home(fp):
        return {p.number: transform.pad_xy(fp, p) for p in fp.pads}

    def run(order, held):
        st = dict(out={}, placed=[], placed_pads={}, n_cin=0, kept=set(), roles={}, unplaced=[], tg={}, seq=[],
                  lanes=lanes, occ=occ, by=by, pushes=0, fn={}, vis={}, n0={}, blk=blk, fixed_blk=fixed_blk,
                  step=step, aux=set(aux))

        def put(fp, pose):
            x, y, r = pose
            st["out"][fp.uuid] = (x, y, r, fp.side)
            st["placed"] = [e for e in st["placed"] if e[0] != fp.uuid] + [(fp.uuid, occ(fp, x, y, r), (x, y, r))]

        def pads():
            st["placed_pads"] = {}
            for u in st["seq"]:
                if u in st["kept"] or u not in st["out"]:
                    continue
                f = by[u]
                x, y, r, side = st["out"][u]
                for p in f.pads:
                    if p.net:
                        st["placed_pads"].setdefault(p.net, []).append(transform.pad_xy(f, p, x, y, r, side))
        def retarget(u, moves, current):
            """Member u's pad targets with the members in `moves` ({uuid: (x, y, rot)}) at those poses: its role
            function asked again as it saw the stage when placed (the same members visible, the same input-cap
            index); a member without a role keeps `current` (its input pose). None: the role has no targets there."""
            fn = st["fn"].get(u)
            if fn is None or not any(v in moves for v in st["vis"][u]):
                return current
            saved = {k: st[k] for k in ("out", "placed_pads", "n_cin", "placed", "seq")}
            try:
                st["out"] = dict(st["out"], **{v: (*mv[:3], by[v].side) for v, mv in moves.items()})
                st["placed"] = [e for e in st["placed"] if e[0] not in moves and e[0] != u] + \
                    [(v, occ(by[v], *mv[:3]), tuple(mv[:3])) for v, mv in moves.items() if v != u]
                st["seq"] = st["vis"][u]
                pads()
                st["n_cin"] = st["n0"][u]
                spec = fn(st)
                return spec[1] if spec else None
            finally:
                st.update(saved)
        st["retarget"] = retarget
        for u in held:                                       # held at the input pose from the start
            fp = by[u]
            put(fp, (fp.x, fp.y, fp.rot))
            st["tg"][u] = home(fp)
        for fp, fn in order:
            mine = [e for e in st["placed"] if e[0] == fp.uuid]
            st["placed"] = [e for e in st["placed"] if e[0] != fp.uuid]      # about to move: no obstacle to itself
            n0 = st["n_cin"]
            spec = fn(st)
            if spec is None:
                st["placed"] += mine
                continue
            role, targets, ray = spec
            st["roles"][fp.ref] = role
            st["fn"][fp.uuid], st["vis"][fp.uuid], st["n0"][fp.uuid] = fn, list(st["seq"]), n0
            _c, got, moves, _d, tgs = _settle(sc, fp, targets, ray if aim == "ray" else None, st, frozenset())
            targets = tgs.get(fp.uuid, targets)
            if got is None:
                st["unplaced"].append(fp.ref)
                st["kept"].add(fp.uuid)
                got = (fp.x, fp.y, fp.rot)
            for u, pose in moves.items():
                put(by[u], pose)
            for u, t in tgs.items():
                if u != fp.uuid:
                    st["tg"][u] = t
            st["pushes"] += len(moves)
            st["tg"][fp.uuid] = targets if fp.uuid not in st["kept"] else home(fp)
            put(fp, got)
            st["seq"].append(fp.uuid)
            pads()
        for fp in members:                                   # any member without a role keeps its input pose
            if fp.uuid not in st["out"]:
                put(fp, (fp.x, fp.y, fp.rot))
                st["roles"].setdefault(fp.ref, "kept")
            elif fp.uuid in held and fp.ref not in st["roles"]:
                st["roles"][fp.ref] = "kept"
        return st

    def stale(st, held):
        """Members left at their input pose that collide with another member's pose: they must be held from the
        start (the others were placed without seeing them)."""
        out = []
        for fp in members:
            u = fp.uuid
            if u in held or (u in in_plan and fp.ref in st["roles"] and st["roles"][fp.ref] != "kept"
                             and u not in st["kept"]):
                continue
            if sc.member_conflict(fp, fp.x, fp.y, fp.rot, [e for e in st["placed"] if e[0] != u and e[0] in by]):
                out.append(u)
        return out

    held = [fp.uuid for fp in members if fp.uuid not in in_plan]     # no role to play: held where they stand
    while True:
        order = list(plan)
        best = run(order, held)
        first_pass = list(best["unplaced"])
        first = []
        while best["unplaced"] and len(first) < len(plan):
            # the member that found no room goes before the others (behind the ones moved forward already)
            ref = next((r for r in best["unplaced"] if r not in [f.ref for f, _ in first]), None)
            if ref is None:
                break
            first.append(next(e for e in order if e[0].ref == ref))
            order2 = first + [e for e in plan if e not in first]
            st = run(order2, held)
            if len(st["unplaced"]) < len(best["unplaced"]):
                best, order = st, order2
        more = stale(best, held)
        if not more:
            break
        held += more
    best["first_pass"] = first_pass
    best["held"] = [by[u].ref for u in held]
    return best, order


def legalize(board, cell, info, poses_in, clearance=None, fills=None, via_in_pad=None, aim="nearest", margin=None):
    """Member poses from elsewhere (a library template: {uuid: (x, y, rot, side)}) made legal: each member goes to the
    legal pose nearest its given pose (its pads' squared distance to where the template puts them), in loop order
    with the same retry as poses() (a member without room is placed first);
    a member the template does not map is fitted to its own input pose; one it puts on the other side is unplaced
    (moving a part across sides is not a placement this does). `margin`: the synthesis' stage-region margin (default
    its default). Returns ({uuid: pose}, notes) as poses() does."""
    from haslam.stage.poses import Scene, _order, movable
    members = _order(cell, movable(board, cell, info))
    notes = dict(unplaced=[], roles={})
    if not members:
        return {}, notes
    if via_in_pad is None:
        from haslam.stage.options import via_in_pad as _vip
        via_in_pad = _vip(getattr(board, "path", None))
    sc = Scene(board, cell, info, members, clearance, fills=fills, via_in_pad=via_in_pad, margin=margin)

    flipped = [fp for fp in members if fp.uuid in poses_in and poses_in[fp.uuid][3] != fp.side]

    def fn_of(fp):
        x, y, r, _side = poses_in.get(fp.uuid, (fp.x, fp.y, fp.rot, fp.side))
        tg = {p.number: transform.pad_xy(fp, p, x, y, r, fp.side) for p in fp.pads}
        return lambda st: ("template" if fp.uuid in poses_in else "kept", tg, None)
    plan = [(fp, fn_of(fp)) for fp in members if fp not in flipped]
    best, order = _place_plan(sc, plan, [fp for fp in members if fp not in flipped], aim)
    notes["roles"] = best["roles"]
    notes["unplaced"] = best["unplaced"] + [fp.ref for fp in flipped]     # a side change is not a placement
    if [e[0].ref for e in order] != [e[0].ref for e in plan]:
        notes["order"] = [e[0].ref for e in order]
    notes["unplaced_first_pass"] = best["first_pass"]
    if best["held"]:
        notes["held"] = best["held"]
    if best["pushes"]:
        notes["pushes"] = best["pushes"]
    return best["out"], notes
