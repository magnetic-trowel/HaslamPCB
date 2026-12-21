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
4. Clear: those items are ripped, a guard zone of the rail's net over the corridor keeps them out, haslam's last mile
   and one Freerouting repair round route them again (hotloop.clear's re-route), the guards go. Kept when KiCad's
   DRC is no worse (unconnected, errors beyond the input's) and the measured rail loss is lower; else the board is
   restored. When the corridor walls a net in (more unconnected), it is tried once more at half the widening.
   After a kept clear the corridors are measured again; a candidate is tried once per board state.

Time: an attempt starts only when its estimate (one DRC, the re-route's budget, one measure, at the costs measured in
this run) fits before `deadline` less `reserve_s` (what the stages after it need). The board is changed in place.
Returns a report {base_mW, final_mW, attempts: [...], seconds}.
"""
from __future__ import annotations

import json
import math
import shutil
import time
from pathlib import Path

from haslam.budget import now as clock_now

GUARD = "haslam-crit:railclear:"     # hotloop.GUARD_PREFIX: hard keep-outs for other nets, dropped after the re-route
MAX_ITEMS = 60                        # hotloop.CLEAR_MAX_ITEMS: more ripped items than this re-route poorly
SCREEN = 2                            # candidates screened per attempt the time left allows


def _log(msg):
    print(f"[haslam.rail_clear {time.strftime('%H:%M:%S')}] {msg}", flush=True)


def _reroute_s(items):
    """hotloop._reroute_s: the last mile, a repair round, the last mile again: 60 s and 1.5 s per ripped item."""
    return 60.0 + 1.5 * items


def measure(board_path, drop=(), log=None):
    """(rail loss mW, the PowerCopper after its widening pass) of `board_path` with the routing items `drop`
    (uuids) taken out of the pass's space. The loss is the optimization's: every net it optimized."""
    from .power_copper import PowerCopper
    pc = PowerCopper(board_path, {}, log=log or (lambda *a, **k: None))
    if drop:
        drop = set(drop)
        pc.sp.remove([it for it in pc.sp.existing if it.kind in ("track", "via") and getattr(it, "uuid", None) in drop])
    pc.vector_or_widen()
    loss = 0.0
    for rep in (pc.stats.get("optimization") or {}).values():
        sel = (rep or {}).get("selected") or {}
        if sel.get("loss_mw") is not None:
            loss += float(sel["loss_mw"]) + float(sel.get("side_mw") or 0.0)
    return loss, pc


def corridors(pc):
    """[(net, avoidable W, {layer: corridor}, key, {layer: half-width corridor})] of the rails the pass left narrow,
    most watts first (module docstring, step 2)."""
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
        for g, dW, gh in pieces:
            near = [it.geom.buffer(it.r + 2 * sp.max_need + 0.2) for it in pads
                    if it.net != n and layer in it.layers and it.geom.distance(g) < 1.0]
            if near:
                g = g.difference(unary_union(near))
            if not g.is_empty and g.area > 0.5:
                c = g.representative_point()
                out.append((n, dW, {layer: g}, (n, layer, round(c.x), round(c.y)), {layer: g.intersection(gh)}))
    out.sort(key=lambda x: -x[1])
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
    cdl = min(deadline, clock_now() + _reroute_s(len(fr)))
    cur = repair._last_mile(input_path, board, cd, p2, info, o2, cdl, rounds, drc.summary(cur), cur,
                            set(o2["fixed_uuids"]), log, base=b_in) or cur
    if drc.summary(cur)["unconnected"] and cdl - clock_now() > 60:
        rr = repair.loop(input_path, board, cd, p2, info, o2, deadline=cdl, log=log)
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


def run(input_path, board_path, wd, deadline, reserve_s=0.0, opts=None, log=_log):
    """Rail clear on the routed `board_path` (changed in place) with `input_path`'s rules and pre-routes (the module
    docstring). Never raises: an error restores the board as it was before the attempt and ends the stage."""
    from haslam.board import pcbnew_io
    from haslam import hazards as H
    from . import critical_write as W, drc, repair
    from .bridge import severities
    t0 = clock_now()
    wd = Path(wd)
    wd.mkdir(parents=True, exist_ok=True)
    board = Path(board_path)
    opts = dict(opts or {})
    rep = dict(attempts=[], hazards=[])
    stop = deadline - float(reserve_s or 0.0)

    def left():
        return stop - clock_now()
    snap = None
    try:
        t1 = clock_now()
        cur_loss, pc = measure(board)
        t_measure = clock_now() - t1
        rep["base_mW"] = round(cur_loss, 4)
        rails = pc.power | pc.ground
        cands = corridors(pc)
        if not cands:
            rep["why"] = "no rail below its width cap"
            return rep
        info = pcbnew_io.export_dsn(input_path, wd / "kicad.dsn")
        opts.setdefault("severities", severities(input_path))

        def check(b, d):
            return drc.run(drc.stage_board(b, input_path, d), Path(d) / "drc.json", timeout=max(30, left()))
        t1 = clock_now()
        base = drc.summary(check(board, wd / "drc0"))
        t_drc = clock_now() - t1
        b_in = repair.input_errors(input_path, wd, deadline) if base["errors"] else {}
        fixed = {r["uuid"] for r in W.routing(input_path) if r.get("locked")}
        tried, screened, k = set(), {}, 0
        while True:
            listing = pcbnew_io.edit_routing(board, wd / "listing.kicad_pcb")["routing"]
            todo = [(c, foreign(listing, c[2], rails, fixed)) for c in cands if (c[3], cur_loss) not in tried]
            todo = [(c, fr) for c, fr in todo if fr]
            if not todo:
                break
            gains = []
            # screen the most avoidable watts first, as many as the time left could clear (SCREEN per attempt)
            per = 2 * t_drc + _reroute_s(len(todo[0][1])) + 2 * t_measure
            n_fit = len(todo) if math.isinf(left()) else max(1, int(left() // per))
            for c, fr in todo[:SCREEN * n_fit]:
                key = (c[3], cur_loss)
                if key not in screened:
                    if left() < t_measure:
                        break
                    screened[key] = cur_loss - measure(board, drop={r["uuid"] for r in fr})[0]
                if screened[key] > 0:
                    gains.append((screened[key], c, fr))
            if not gains:
                break
            gain, c, fr = max(gains, key=lambda x: x[0])
            net, _w, geo, key, half = c
            tried.add((key, cur_loss))
            est = t_drc + _reroute_s(len(fr)) + t_drc + t_measure
            if left() < est:
                rep["stopped"] = f"time: {left():.0f} s left, {est:.0f} s estimated"
                break
            k += 1
            snap = wd / f"snap{k}.kicad_pcb"
            shutil.copy2(board, snap)
            ta = clock_now()
            row, sa = _clear(input_path, board, wd / f"a{k}", net, geo, rails, fixed, info, opts, base, b_in,
                             stop, check, log)
            if row.get("why", "").startswith("unconnected") and any(not g.is_empty for g in half.values()) \
                    and left() >= est:
                first = row
                shutil.copy2(snap, board)
                row, sa = _clear(input_path, board, wd / f"a{k}h", net,
                                 {l: g for l, g in half.items() if not g.is_empty}, rails, fixed, info, opts, base,
                                 b_in, stop, check, log)
                row["half_of"] = {x: first.get(x) for x in ("ripped", "why")}
            row["screen_mW"] = round(gain, 4)
            kept = False
            if sa is not None and not row.get("why"):
                loss, _pc = measure(board)
                row["loss_mW"] = [round(cur_loss, 4), round(loss, 4)]
                if loss < cur_loss:
                    kept = True
                    cur_loss, base = loss, sa
                    cands = corridors(_pc)
                else:
                    row["why"] = "rail loss not lower"
            row.update(kept=kept, seconds=round(clock_now() - ta, 1))
            if not kept:
                shutil.copy2(snap, board)
            rep["attempts"].append(row)
            log(f"rail clear {net} {row['layers']}: {row['ripped']} item(s); "
                f"{'kept ' + str(row['loss_mW']) if kept else 'reverted: ' + row['why']}")
    except Exception as e:  # noqa: BLE001 - a post-pass never costs the routed board
        import traceback
        traceback.print_exc()
        rep["error"] = f"{type(e).__name__}: {e}"[:300]
        if snap is not None and snap.exists():
            shutil.copy2(snap, board)
        rep["hazards"].append(H.make("rail_clear_failed", "warn", "data",
                                     f"Clearing room beside the power rails failed: {rep['error']}"[:300],
                                     objects=["rail_clear"], fix="Report the board; it is kept as routed."))
    rep["final_mW"] = round(cur_loss, 4) if "base_mW" in rep else None
    rep["kept"] = sum(a["kept"] for a in rep["attempts"])
    rep["seconds"] = round(clock_now() - t0, 1)
    return rep


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("input")
    ap.add_argument("board")
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--time", type=float, default=3600.0)
    a = ap.parse_args()
    r = run(a.input, a.board, a.workdir, deadline=clock_now() + a.time)
    print(json.dumps({k: v for k, v in r.items() if k != "hazards"}, default=str))
