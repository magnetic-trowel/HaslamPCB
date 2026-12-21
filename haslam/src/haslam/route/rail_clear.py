# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Rail clear: after routing, other nets' copper that keeps a power rail narrow is ripped out of the corridor the rail
needs, routed again around it, and the power pass widens the rail into the room.

    from haslam.route import rail_clear
    rep = rail_clear.run(input_path, board_path, workdir, deadline=..., reserve_s=...)

The power pass (haslam.route.power_copper, its efficiency optimization: haslam.route.copper_opt) sizes each rail's
copper by its current, but it can only widen into the room the routing left. On the full pipeline's boards the
signals beside the rails were worth 20 % of the rails' loss (the pass run with every signal track and via out of its
way), and their pads most of the rest.

1. Measure: the power pass as finish runs it, on the routed board; its rail loss is the optimization's own
   (copper_opt: each optimized net's selected loss_mw + side_mw, the sheet solver at the net's DC plan).
2. Corridors: every rail track the pass left below its width cap (the optimization's selected cap, clamped by the
   space) carries I^2 rho L (1/w - 1/cap) of avoidable loss; its corridor is the track buffered by cap/2 plus the
   space's largest clearance. Each connected piece of a rail's corridor on a layer is a candidate, and, when it
   holds more than one narrow track, so is each track's own corridor (a piece that fails may clear track by track).
   The corridor stops short of other nets' pads (they cannot move, and their nets need a way out).
3. Screen: a candidate's gain is the power pass's loss with the other nets' tracks and vias in it taken out of its
   space (the pass's own physics, seconds); only candidates with a gain go on, best first.
4. Clear by re-routing: those items are ripped, a guard zone of the rail's net over the corridor keeps them out, haslam's last mile
   and one Freerouting repair round route them again (hotloop.clear's re-route), the guards go. Kept when KiCad's
   DRC is no worse (unconnected, errors beyond the input's) and the measured rail loss is lower; else the board is
   restored. When the corridor walls a net in (more unconnected), it is tried once more at half the widening.
   After a kept clear the corridors are measured again; a candidate is tried once per board state.
5. Clear by moving parts: each part with another net's pad in a corridor is a candidate when it may move (not an
   IC, connector, locked or outline part: haslam.place.power_room.context's `fixed`). Its screen takes its pads and
   its own nets' copper in the corridor out; the attempt moves the part by the smallest legal steps off the corridor
   (power_room.Mover: courtyards, outline, other nets' locked copper, every hot loop within its cap; a part with no
   such step may push its movable neighbours, each by its own smallest legal step) and re-routes what they touch near
   it (haslam.route.power_repair.attempt, local rip), judged as in 4; one part at a time, at most MAX_ITEMS ripped.
Judged on the copper the rails end with: finish's power pass and reference planes planned without their gate, then
the measure (`finished`): a ground that `planes` pours carries what widened ground tracks would.

Time: wall seconds (_now): its steps are mostly KiCad and router subprocesses, which the counted clock charges by
fixed units (rail-clear-3: at a counted deadline, 15 runs went 400-1100 wall s into the wall the joint keeps for its
finish). An attempt starts only when its estimate (DRCs, the re-route, measures, at the wall costs measured in this
run) fits before `deadline` (wall, _now) less `reserve_s` (wall seconds the stages after it need) and one DRC (the
caller's check of the board). The board is changed in place.
Returns a report {base_mW, final_mW, attempts: [...], seconds}.
"""
from __future__ import annotations

import json
import math
import shutil
import time
from pathlib import Path

from haslam import budget as _budget
from haslam.budget import now as clock_now

_now = time.monotonic   # rail clear's own clock: wall seconds (module docstring, "Time")


def _clock_deadline(dl):
    """The wall deadline `dl` (_now) as a deadline on the run's counted clock (haslam.budget.now), for the repair and
    last-mile steps that take one: its wall left at the wall per counted second measured so far."""
    if math.isinf(dl):
        return dl
    return clock_now() + max(0.0, dl - _now()) / _budget.wall_rate()

GUARD = "haslam-crit:railclear:"     # hotloop.GUARD_PREFIX: hard keep-outs for other nets, dropped after the re-route
MAX_ITEMS = 60                        # hotloop.CLEAR_MAX_ITEMS: more ripped items than this re-route poorly
SCREEN = 2                            # candidates screened per attempt the time left allows


def _log(msg):
    print(f"[haslam.rail_clear {time.strftime('%H:%M:%S')}] {msg}", flush=True)


def _reroute_s(items):
    """hotloop._reroute_s: the last mile, a repair round, the last mile again: 60 s and 1.5 s per ripped item."""
    return 60.0 + 1.5 * items


def measure(board_path, drop=(), drop_fps=(), log=None):
    """(rail loss mW, the PowerCopper after its widening pass) of `board_path` with the routing items `drop` (uuids)
    and the pads of the footprints `drop_fps` (uuids) taken out of the pass's space: the screen's quick measure. The
    loss is the optimization's: every net it optimized."""
    from .power_copper import PowerCopper
    pc = PowerCopper(board_path, {}, log=log or (lambda *a, **k: None))
    if drop or drop_fps:
        drop, drop_fps = set(drop), set(drop_fps)
        pc.sp.remove([it for it in pc.sp.existing
                      if (it.kind in ("track", "via") and getattr(it, "uuid", None) in drop)
                      or (it.kind == "pad" and getattr(it, "fp", None) in drop_fps)])
    pc.vector_or_widen()
    return _loss(pc), pc


def _loss(pc):
    loss = 0.0
    for rep in (pc.stats.get("optimization") or {}).values():
        sel = (rep or {}).get("selected") or {}
        if sel.get("loss_mw") is not None:
            loss += float(sel["loss_mw"]) + float(sel.get("side_mw") or 0.0)
    return loss


def finished(board_path, wd, parts=("power", "planes")):
    """Rail loss mW of `board_path` as finish will leave it: its copper parts that change the rails (power copper,
    then the reference planes' pours) planned without their gate (finish's own way), then the measure. A ground
    poured by `planes` carries the current widened ground tracks would: the quick measure alone overstates a ground
    corridor's gain (silvia: -7 % measured before the pour, -2 % on the finished board)."""
    from . import power_copper, ref_planes
    wd = Path(wd)
    wd.mkdir(parents=True, exist_ok=True)
    cur = Path(board_path)
    q = lambda *a, **k: None   # noqa: E731
    if "power" in parts:
        out = wd / "power" / "board.kicad_pcb"
        out.parent.mkdir(exist_ok=True)
        power_copper.run(cur, out, workdir=wd / "power-wd", log=q, gate=False)
        _project(board_path, out)
        cur = out
    if "planes" in parts:
        out = wd / "planes" / "board.kicad_pcb"
        out.parent.mkdir(exist_ok=True)
        ref_planes.run(cur, out, workdir=wd / "planes-wd", log=q, gate=False)
        _project(board_path, out)
        cur = out
    return measure(cur)[0]


def _project(src, dst):
    for ext in (".kicad_pro", ".kicad_dru"):
        a, b = Path(src).with_suffix(ext), Path(dst).with_suffix(ext)
        if a.exists() and a.resolve() != b.resolve():
            shutil.copy2(a, b)


def corridors(pc):
    """[{net, dW, layer, geo, full, half, key, fps}] of the rails the pass left narrow, most watts first (module
    docstring, step 2): `geo` stops short of other nets' pads, `full` does not (a part move clears it), `half` is the
    half-widening retry, `fps` the footprints (uuid -> (ref, their pads' nets)) with another net's pad in `full` on the
    layer."""
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    from haslam import materials
    rails = pc.power | pc.ground
    cfg = pc.stats.get("optimization") or {}
    sp = pc.sp
    per = {}
    for t in pc.board.tracks:
        a = (pc.track_amps or {}).get(t.uuid)
        if t.net not in rails or not a:
            continue
        cap = ((cfg.get(t.net) or {}).get("selected") or {}).get("cap_mm") or pc.o["max_width"]
        cap = min(cap, sp.clamp_width(t.net, t.layer, cap))
        rho = materials.RHO_CU_OHM_MM / sp.tcu.get(t.layer, 0.035)
        for start, end, width, _u in pc.edits.get(t.uuid) or [(t.start, t.end, t.width, t.uuid)]:
            L = math.dist(start, end)
            if width >= cap - 1e-6 or L < 1e-6:
                continue
            dW = a * a * rho * L * (1 / width - 1 / cap)
            ln = LineString([start, end])
            per.setdefault((t.net, t.layer), []).append(
                (ln.buffer(cap / 2 + sp.max_need), dW, ln.buffer((width + cap) / 4 + sp.max_need)))
    ref_of = {fp.uuid: fp.ref for fp in pc.board.footprints}
    pads = [it for its in sp.pads_by_fp.values() for it in its]
    out = []
    for (n, layer), rows in per.items():
        u = unary_union([r[0] for r in rows])
        pieces = []
        for g in getattr(u, "geoms", [u]):
            mine = [r for r in rows if r[0].intersects(g)]
            pieces.append((g, sum(r[1] for r in mine), unary_union([r[2] for r in mine])))
            if len(mine) > 1:
                pieces += mine
        for full, dW, gh in pieces:
            other = [it for it in pads if it.net != n and layer in it.layers and it.geom.distance(full) < 1.0]
            g = full
            if other:
                g = full.difference(unary_union([it.geom.buffer(it.r + 2 * sp.max_need + 0.2) for it in other]))
            fps = {}
            for it in other:
                if it.fp and ref_of.get(it.fp) and it.geom.buffer(it.r).intersects(full):
                    fps[it.fp] = (ref_of[it.fp], {p.net for p in sp.pads_by_fp.get(it.fp, ()) if p.net})
            c = full.representative_point()
            out.append(dict(net=n, dW=dW, layer=layer, geo={layer: g} if not g.is_empty and g.area > 0.5 else {},
                            full={layer: full}, half={layer: g.intersection(gh)} if not g.is_empty else {},
                            key=(n, layer, round(c.x), round(c.y)), fps=fps))
    out.sort(key=lambda x: -x["dW"])
    return out


def foreign(listing, geo, rails, fixed):
    """The routing items (pcbnew_io.edit_routing rows) of other nets whose copper reaches into the corridor `geo`:
    not other rails, not the input's pre-routes (`fixed` uuids); router copper that came back locked counts."""
    from shapely.geometry import LineString, Point
    out = []
    for r in listing:
        if not r.get("net") or r["net"] in rails or r["uuid"] in fixed:
            continue
        if r["kind"] == "via":
            g = Point(r["pos"]).buffer(r["size"] / 2)
            if any(g.intersects(c) for c in geo.values()):
                out.append(r)
        elif r.get("layer") in geo and \
                LineString([r["a"], r["b"]]).buffer(float(r.get("width") or 0) / 2).intersects(geo[r["layer"]]):
            out.append(r)
    return out


def _clear(input_path, board, cd, net, geo, rails, fixed, info, opts, base, b_in, deadline, check, log):
    """Rip the foreign items in `geo`, guard it, re-route, drop the guards (module docstring, step 4). Returns
    (row, after DRC summary or None); the board is left as re-routed (the caller restores it when not kept)."""
    from haslam.board import pcbnew_io
    from . import constraints, critical_write as W, drc, repair, hotloop
    from .bridge import plane_policy
    cd.mkdir(parents=True, exist_ok=True)
    listing = pcbnew_io.edit_routing(board, cd / "listing.kicad_pcb")["routing"]
    fr = foreign(listing, geo, rails, fixed)
    row = dict(net=net, layers=sorted(geo), ripped=len(fr), nets=sorted({r["net"] for r in fr}))
    if not fr:
        return dict(row, why="no foreign copper in the corridor"), None
    if len(fr) > MAX_ITEMS:
        return dict(row, why=f"{len(fr)} items, more than {MAX_ITEMS} to re-route"), None
    rail_cu = [r["uuid"] for r in listing if r.get("net") in rails and not r.get("locked")]
    ripped = {r["net"] for r in fr}
    rel = [r["uuid"] for r in listing if r.get("net") in ripped and r.get("locked") and r["uuid"] not in fixed]
    W.edit(board, board, remove=[r["uuid"] for r in fr], lock=rail_cu or None, unlock=rel or None)
    prio = 1 + max([int(z.get("priority") or 0) for z in (info or {}).get("zones") or []] or [0])
    zones = [(net, layer, [list(part.exterior.coords)], f"{GUARD}{net}", prio, 0.0, {})
             for layer, g in geo.items() for part in getattr(g, "geoms", [g])
             if part.geom_type == "Polygon" and part.area > 0.5]
    W.append_items(board, board, zones=zones)
    o2 = dict(opts)
    o2["crit_zones"] = [z for z in pcbnew_io.zone_fills(board)["zones"] if hotloop.hard_zone(z.get("name"))]
    o2["fixed_uuids"] = sorted(set(fixed) | set(rail_cu))
    o2["rounds"] = 1
    p2 = constraints.plan(info, input_path, o2)
    p2.plane_policy = plane_policy(o2)
    p2.plane_cost = o2.get("plane_cost")
    p2.pad_shapes = o2.get("pad_shapes") or "kicad"
    shutil.copy2(Path(cd).parent / "kicad.dsn", cd / "kicad.dsn")
    cur = check(board, cd / "rip")
    rounds = []
    cdl = min(deadline, _now() + _reroute_s(len(fr)))
    cur = repair._last_mile(input_path, board, cd, p2, info, o2, _clock_deadline(cdl), rounds, drc.summary(cur), cur,
                            set(o2["fixed_uuids"]), log, base=b_in) or cur
    if drc.summary(cur)["unconnected"] and cdl - _now() > 60:
        rr = repair.loop(input_path, board, cd, p2, info, o2, deadline=_clock_deadline(cdl), log=log)
        cur = rr.pop("_report", None) or cur
    W.edit(board, board, drop_guards=True, unlock=rail_cu or None)
    sa = drc.summary(check(board, cd / "after"))
    row["back_in_corridor"] = len(foreign(pcbnew_io.edit_routing(board, cd / "listing2.kicad_pcb")["routing"],
                                          geo, rails, fixed))
    why = []
    if sa["unconnected"] > base["unconnected"]:
        why.append(f"unconnected {base['unconnected']} -> {sa['unconnected']}")
    if sa["errors"] > base["errors"] and not repair.errors_no_worse(sa, base, b_in):
        why.append(f"DRC errors {base['errors']} -> {sa['errors']}")
    row.update(after=dict(unconnected=sa["unconnected"], errors=sa["errors"]))
    return dict(row, why="; ".join(why)), sa


def _push(mover, ctx, ref, refs, why):
    """Move `ref` by its smallest legal step (power_room.Mover.relocate); when there is none, by the smallest step
    that is legal but for the courtyards of movable neighbours, each of which then moves by its own smallest legal
    step (one level of shoving: the jostle). All or nothing: False, and nothing moved, when a neighbour cannot move."""
    got = mover.relocate(ref)
    if got is not None:
        mover.set(ref, got[0], why)
        return True
    cy = mover.cy[ref]
    near = {r for r, g in mover.cy.items() if r != ref and r not in ctx.fixed and r not in refs
            and g.distance(cy) < mover.radius}
    got = mover.relocate(ref, ignore=near)
    if got is None:
        return False
    saved = (dict(mover.poses), dict(mover.cy), list(mover.moves))
    mover.set(ref, got[0], why)
    for n in sorted(near):
        g = mover.cy[n]
        if g.intersects(mover.cy[ref]) and g.intersection(mover.cy[ref]).area > 1e-5:
            got_n = mover.relocate(n)
            if got_n is None:
                mover.poses, mover.cy, mover.moves = saved
                return False
            mover.set(n, got_n[0], f"pushed by {ref}")
    return True


def _move(input_path, board, cd, c, refs, rails, base, b_in, deadline, check, log, t_check=0.0):
    """Move the parts `refs` (ref names) off the corridor `c["full"]` by the smallest legal steps (power_room.Mover:
    courtyards, the outline, other parts, other nets' locked copper and every hot loop within its cap) and re-route what they touch
    (power_repair.attempt). Returns (row, after DRC summary or None, the candidate board path or None)."""
    from shapely.ops import unary_union
    from haslam.board.kicad_file import load
    from haslam.place import power_room as PR
    from . import drc, repair, power_repair
    cd.mkdir(parents=True, exist_ok=True)
    row = dict(net=c["net"], layers=sorted(c["full"]), kind="move", parts=sorted(refs))
    b = load(board, rules=True)
    ctx = PR.context(b)
    corr = unary_union(list(c["full"].values()))
    reserves = [PR.Reserve("push", c["net"], "", corr, pin="rail corridor", courtyards=False)]
    # what the re-route cannot move: other nets' locked copper on the moved pads' layers (power_repair rips and
    # re-routes the unlocked copper a moved pad lands on, and zone fills flow around pads; a pad on locked copper shorts)
    from shapely.geometry import LineString, Point
    clr = float(b.rules.clearance or 0.0)
    lays = {l for r in refs for p in ctx.fps[r].pads for l in p.layers}
    on = (lambda l: True) if "*.Cu" in lays else (lambda l: l in lays)    # the moved pads' copper layers
    own = {p.net for r in refs for p in ctx.fps[r].pads if p.net}
    hard = {}
    for t in b.tracks:
        if t.locked and on(t.layer) and t.net not in own:
            hard.setdefault(t.net, []).append(LineString([t.start, t.end]).buffer(t.width / 2 + clr))
    for v in b.vias:
        if v.locked and v.net not in own:
            hard.setdefault(v.net, []).append(Point(v.x, v.y).buffer(v.size / 2 + clr))
    for n, cu in sorted(hard.items()):
        reserves.append(PR.Reserve("push", n, "", unary_union(cu), pin="locked copper", courtyards=False))
    mover = PR.Mover(ctx, ctx.poses0, reserves)
    stuck = []
    for ref in sorted(refs):
        if not _push(mover, ctx, ref, refs, f"off the {c['net']} corridor"):
            stuck.append(ref)          # a group move goes on without it; a single part's move ends here
    row.update(moves=mover.moves, stuck=stuck)
    if not mover.moves:
        return dict(row, why=f"{', '.join(stuck)}: no legal pose off the corridor"), None, None
    # what the move rips (its own nets near it, other nets its new pads touch): over MAX_ITEMS is a re-placement, not
    # a step aside (an 18-part group move ripped 304 items, ran 2 h and added 10 DRC errors); and it must fit the time
    rip, _t = power_repair.rip_items(b, {r for r in refs if mover.poses[r] != ctx.poses0[r]}, mover.poses, local=True)
    row["ripped"] = len(rip)
    if len(rip) > MAX_ITEMS:
        return dict(row, why=f"{len(rip)} items to re-route (over {MAX_ITEMS})"), None, None
    # its re-route is three steps (power_repair.attempt): the rails' joins, Freerouting and the last mile, the last two
    # with `rt` each (qubik-bmps: a move estimated without them ran 5 min into the joint's kept wall)
    left = deadline - _now()
    rt = power_repair.DEFAULTS["route_time"]
    need = _reroute_s(len(rip)) + 2 * rt + t_check
    if left < need:
        return dict(row, why=f"time: {left:.0f} s left, {need:.0f} s estimated"), None, None
    out, info = power_repair.attempt(Path(board), Path(input_path), mover.poses, cd, 0, rt,
                                     log=lambda *a, **k: None, local=True)
    row.update(ripped=info.get("ripped"), nets=info.get("nets"))
    sa = drc.summary(check(out, cd / "after"))
    why = []
    if sa["unconnected"] > base["unconnected"]:
        why.append(f"unconnected {base['unconnected']} -> {sa['unconnected']}")
    if sa["errors"] > base["errors"] and not repair.errors_no_worse(sa, base, b_in):
        why.append(f"DRC errors {base['errors']} -> {sa['errors']}")
    row.update(after=dict(unconnected=sa["unconnected"], errors=sa["errors"]))
    return dict(row, why="; ".join(why)), sa, Path(out)


def run(input_path, board_path, wd, deadline, reserve_s=0.0, opts=None, parts=("power", "planes"), log=_log,
        room=None):
    """Rail clear on the routed `board_path` (changed in place) with `input_path`'s rules and pre-routes (the module
    docstring); `parts`: finish's parts (the copper the rails end with: power, planes). Never raises: an error
    restores the board as it was before the attempt and ends the stage."""
    from haslam.board import pcbnew_io
    from haslam import hazards as H
    from haslam.board.kicad_file import load
    from haslam.place import power_room as PR
    from . import critical_write as W, drc, repair
    from .bridge import severities
    t0 = _now()
    wd = Path(wd)
    wd.mkdir(parents=True, exist_ok=True)
    board = Path(board_path)
    opts = dict(opts or {})
    parts = tuple(p for p in parts if p in ("power", "planes"))
    rep = dict(attempts=[], hazards=[])
    held_back = [float(reserve_s or 0.0)]     # wall seconds kept for later: reserve_s, then one DRC of the board

    def left():
        """Wall seconds left: to `deadline`, and to `room()` (the caller's live wall room) when given, less what is held
        back. Live: the joint's kept wall is its need at the run's measured wall rate, which rises while this stage
        spends wall its counted clock does not charge, so a deadline fixed at the start overran (rail-clear-4: 14
        runs)."""
        w = deadline - _now()
        if room is not None:
            w = min(w, room())
        return w - held_back[0]

    def stop():
        return _now() + left()
    snap, cur_loss = None, None
    if left() <= 0:
        rep["why"] = "no time left"
        return rep
    try:
        t1 = _now()
        q0, pc = measure(board)
        t_measure = _now() - t1
        rails = pc.power | pc.ground
        cands = corridors(pc)
        if not cands:
            rep["why"] = "no rail below its width cap"
            return rep
        if left() < 2 * t_measure:      # the finished judge is at least one more power pass, and a DRC follows
            rep["why"] = f"no time left: {left():.0f} s, a power pass {t_measure:.0f} s"
            return rep
        t1 = _now()
        cur_loss = finished(board, wd / "f0", parts)
        t_final = _now() - t1
        rep["base_mW"] = round(cur_loss, 4)
        info = pcbnew_io.export_dsn(input_path, wd / "kicad.dsn")
        opts.setdefault("severities", severities(input_path))

        def check(b, d):
            return drc.run(drc.stage_board(b, input_path, d), Path(d) / "drc.json", timeout=max(30, left()))
        t1 = _now()
        base = drc.summary(check(board, wd / "drc0"))
        t_drc = _now() - t1
        held_back[0] += t_drc     # the caller's DRC of the board this hands back (haslam.joint evaluates it)
        b_in = repair.input_errors(input_path, wd, _clock_deadline(stop())) if base["errors"] else {}
        fixed = {r["uuid"] for r in W.routing(input_path) if r.get("locked")}
        held = PR.context(load(board, rules=True), loops=False).fixed     # ICs, connectors, locked, outline parts
        tried, screened, k, state = set(), {("base", 0): q0}, 0, 0
        while True:
            listing = pcbnew_io.edit_routing(board, wd / "listing.kicad_pcb")["routing"]
            todo = []
            for c in cands:
                fr = foreign(listing, c["geo"], rails, fixed) if c["geo"] else []
                if fr and (c["key"], "route", state) not in tried:
                    todo.append(("route", c, fr, None))
                # one part at a time: its pads and its own nets' copper in the corridor (what its move re-routes); a
                # group move is a re-placement (fabiansteiner: 18 parts, 304 items re-routed, 2 h, 10 DRC errors)
                inside = foreign(listing, c["full"], rails, fixed)
                free = {u: (ref, nets) for u, (ref, nets) in c["fps"].items() if ref not in held}
                for u, (ref, nets) in sorted(free.items(), key=lambda kv: kv[1][0]):
                    if (c["key"], ref, state) not in tried:
                        todo.append(("move", c, [r for r in inside if r["net"] in nets], {u: ref}))
            if not todo:
                break
            per = 2 * t_drc + _reroute_s(len(todo[0][2])) + t_measure + t_final
            n_fit = len(todo) if math.isinf(left()) else max(1, int(left() // per))
            gains = []
            # screen the most avoidable watts first, as many as the time left could try (SCREEN per attempt)
            for kind, c, fr, movable in todo[:SCREEN * n_fit]:
                key = (c["key"], kind if kind == "route" else "+".join(sorted(movable.values())), state)
                if key not in screened:
                    if left() < t_measure:
                        break
                    if ("base", state) not in screened:
                        screened[("base", state)] = measure(board)[0]
                    q = measure(board, drop={r["uuid"] for r in fr}, drop_fps=set(movable or ()))[0]
                    screened[key] = screened[("base", state)] - q
                if screened[key] > 0:
                    gains.append((screened[key], kind, c, fr, movable))
            if not gains:
                break
            gain, kind, c, fr, movable = max(gains, key=lambda x: x[0])
            tried.add((c["key"], kind if kind == "route" else "+".join(sorted(movable.values())), state))
            est = t_drc + _reroute_s(len(fr)) + t_drc + t_final
            if left() < est:
                rep["stopped"] = f"time: {left():.0f} s left, {est:.0f} s estimated"
                break
            k += 1
            snap = wd / f"snap{k}.kicad_pcb"
            shutil.copy2(board, snap)
            ta = _now()
            cand = None
            if kind == "route":
                row, sa = _clear(input_path, board, wd / f"a{k}", c["net"], c["geo"], rails, fixed, info, opts, base,
                                 b_in, stop(), check, log)
                if row.get("why", "").startswith("unconnected") and c["half"] and left() >= est:
                    first = row
                    shutil.copy2(snap, board)
                    row, sa = _clear(input_path, board, wd / f"a{k}h", c["net"],
                                     {l: g for l, g in c["half"].items() if not g.is_empty}, rails, fixed, info, opts,
                                     base, b_in, stop(), check, log)
                    row["half_of"] = {x: first.get(x) for x in ("ripped", "why")}
                row["kind"] = "route"
            else:
                row, sa, cand = _move(input_path, board, wd / f"a{k}", c, set(movable.values()), rails, base, b_in, stop(),
                                      check, log, t_check=t_drc + t_final)
                if cand is not None and not row.get("why"):
                    shutil.copy2(cand, board)
            row["screen_mW"] = round(gain, 4)
            kept = False
            if sa is not None and not row.get("why"):
                loss = finished(board, wd / f"a{k}" / "finished", parts)
                row["loss_mW"] = [round(cur_loss, 4), round(loss, 4)]
                if loss < cur_loss:
                    kept = True
                    cur_loss, base = loss, sa
                    state += 1
                    cands = corridors(measure(board)[1])
                else:
                    row["why"] = "rail loss not lower"
            row.update(kept=kept, seconds=round(_now() - ta, 1))
            if not kept:
                shutil.copy2(snap, board)
            rep["attempts"].append(row)
            log(f"rail clear {kind} {c['net']} {row['layers']}: "
                + (f"{', '.join(row.get('parts') or [])} moved; " if kind == "move" else f"{row.get('ripped')} item(s); ")
                + (f"kept {row['loss_mW']}" if kept else f"reverted: {row['why']}"))
    except Exception as e:  # noqa: BLE001 - a post-pass never costs the routed board
        import traceback
        traceback.print_exc()
        rep["error"] = f"{type(e).__name__}: {e}"[:300]
        if snap is not None and snap.exists():
            shutil.copy2(snap, board)
        rep["hazards"].append(H.make("rail_clear_failed", "warn", "data",
                                     f"Clearing room beside the power rails failed: {rep['error']}"[:300],
                                     objects=["rail_clear"], fix="Report the board; it is kept as routed."))
    rep["final_mW"] = round(cur_loss, 4) if cur_loss is not None else None
    rep["kept"] = sum(a["kept"] for a in rep["attempts"])
    rep["moved"] = sorted({r for a in rep["attempts"] if a["kept"] for r in a.get("parts") or []})
    rep["seconds"] = round(_now() - t0, 1)
    return rep


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("input")
    ap.add_argument("board")
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--time", type=float, default=3600.0)
    a = ap.parse_args()
    r = run(a.input, a.board, a.workdir, deadline=_now() + a.time)
    print(json.dumps({k: v for k, v in r.items() if k != "hazards"}, default=str))
