# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Return vias: a reference-net via next to each signal layer change that has none (finish part `return_vias`).

    python -m haslam.route.return_vias IN OUT [--report R.json] [--no-gate]

haslam.physics.return_path finds the layer changes of a judged net whose two reference layers are the same net with no
via or through pad of it nearby (`return_via` findings: the return current spreads between the planes to the nearest
one, L = mu0 t / pi ln(d / r)). This pass puts a via of the reference net at the nearest legal spot (critical_space.Space:
clearances, holes, edges) where the reference net's fill already covers half the via's land on both reference layers (so
the planes reach the barrel). It looks as far out as a via still helps: it either brings the step on the signal,
L / (Z0 t_r), under the critic's info floor, or lowers it by at least that floor. A fast edge (0.5 ns and below on a
1 mm plane gap) has its floor nearer than two vias can stand, so there the nearest spot is the aim, and the row says
what it reached (`dv`, `dv_after`). A via placed for one layer change serves its neighbours too.

A differential pair's crossing gets a mirrored set: one via equally far from both legs (on
their perpendicular bisector), or two vias that are mirror images across that bisector; never one beside a single leg, which turns differential
signal into common mode (haslam.physics.return_path). For the same reason no via goes nearer to a pair's leg than to the
via it serves. A finding with no legal spot is reported (`unfixed`) and left.

In finish (a default part, haslam.route.finish.PARTS) it runs with gate=False and its vias go through finish's one DRC
gate as journal entries, one per signal via or pair (a mirrored set stays or goes as one); standalone it gates itself (DRC by type and unconnected, all or nothing).
"""
from __future__ import annotations
from haslam import settings as _settings

import argparse
import json
import math
import shutil
import tempfile
from pathlib import Path

from shapely.geometry import Point
from shapely.ops import unary_union
from shapely.prepared import prep

from haslam.budget import now as clock_now

from . import critical_write as W

DEFAULTS = dict(
    step=0.1,               # mm between candidate rings
    n_ang=24,               # candidates per ring at least
    max_vias=200,           # vias the pass adds at most
    cover=0.5,              # share of the via's land the reference fill must already cover on both layers (the
                            # refill then joins the barrel; a spot the fill does not reach is no return)
)


def candidates(x, y, r_sig, r_via, reach, step=0.1, n_ang=24):
    """Via centres around a signal via at (x, y), nearest first: rings from the two barrels touching to `reach`. Rings
    are `step` apart up to 1 mm and `step` of their radius beyond (the inductance goes with the log of the distance)."""
    out = []
    d = r_sig + r_via + step
    while d <= reach + 1e-9:
        gap = step * max(1.0, d)
        m = max(n_ang, int(2 * math.pi * d / gap))
        out += [(d, x + d * math.cos(2 * math.pi * k / m), y + d * math.sin(2 * math.pi * k / m)) for k in range(m)]
        d += gap
    return out


def pair_candidates(p, q, r_sig, r_via, reach, pitch, step=0.1, n_ang=24):
    """[(d, [(x, y), ...])] the via sets that leave a pair's legs at `p` and `q` alike, nearest first (d: from each leg
    to its nearest via of the set): one via on the perpendicular bisector, or two that mirror each other across it, at
    least `pitch` apart."""
    s = math.dist(p, q)
    mx, my = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
    ux, uy = ((q[0] - p[0]) / s, (q[1] - p[1]) / s) if s > 0 else (1.0, 0.0)
    out, last = [], None
    for d, x, y in candidates(p[0], p[1], r_sig, r_via, reach, step, n_ang):
        if d != last:
            last = d
            if d > s / 2:
                b = math.sqrt(d * d - s * s / 4)
                out += [(d, [(mx - uy * b * sg, my + ux * b * sg)]) for sg in (1, -1)]
        a = (x - mx) * ux + (y - my) * uy         # along the pair's axis; negative on p's side
        if 2 * -a >= pitch:
            out.append((d, [(x, y), (x - 2 * a * ux, y - 2 * a * uy)]))
    return out


def best_spot(f, legs, d_now, legal, r_sig, r_via, pitch, step=0.1, n_ang=24):
    """(d, [(x, y), ...]) the nearest legal via, or the nearest legal set at a pair's two `legs`, that helps the
    return_via finding `f`, whose nearest return is now d_now away: it brings dV/V under DV_INFO, or lowers it by at
    least DV_INFO. (None, []) without one. `legal(x, y)`: whether a via may stand there."""
    from haslam.physics import return_path as RP
    now, reach = RP.dv_at(f, d_now), min(d_now, RP.RETURN_MM[1])
    if len(legs) == 1:
        sets = ((d, [(x, y)]) for d, x, y in candidates(*legs[0], r_sig, r_via, reach, step, n_ang))
    else:
        sets = pair_candidates(*legs, r_sig, r_via, reach, pitch, step, n_ang)
    for d, pts in sets:
        after = RP.dv_at(f, d)
        if after >= RP.DV_INFO and now - after < RP.DV_INFO:
            break
        if all(legal(x, y) for x, y in pts):
            return d, pts
    return None, []


def plan(board_path, opts=None, log=print):
    """(vias [(net, x, y, size, drill, uuid, locked)], rows, findings): the vias of each fixable return_via finding."""
    from haslam.board import pcbnew_io
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.physics import return_path as RP
    from .arcs import fix_space_arcs
    from .bridge import severities
    from .critical_recheck import fills_of
    from .critical_space import Space
    o = _settings.merge("return_vias", DEFAULTS, opts)
    path = Path(board_path).resolve()
    board = load(path)
    brief = build(board)
    fills = fills_of(path)
    res = RP.analyze(board, brief=brief, fills=fills)
    todo = [f for f in res["findings"] if f["kind"] == "return_via"]
    if not todo:
        return [], [], res
    with tempfile.TemporaryDirectory(prefix="haslam-rv-") as d:
        info = pcbnew_io.export_dsn(path, Path(d) / "board.dsn")
    sp = Space(board, info, sev=severities(path), opts=dict(no_corridors=False))
    fix_space_arcs(sp, board.tracks)
    sig = {v.uuid: v for v in board.vias}
    vias, rows, fill = [], [], {}
    for f in todo:
        if len(vias) >= o["max_vias"]:
            break
        v, net = sig.get(f["via"]), f["ref_net"]
        D, dr = sp.via_size(net)
        rv = D / 2
        for ly in f["ref_layers"]:
            if (net, ly) not in fill:
                g = unary_union(fills.get(net, {}).get(ly) or [])
                fill[(net, ly)] = (g, prep(g))
        cover = [fill[(net, ly)] for ly in f["ref_layers"]]
        w = sig.get(f.get("pair_via"))
        legs = [(q.x, q.y) for q in (v, w) if q is not None]
        # vias this pass has already placed for other layer changes serve this one too
        d_now = max(min([f["nearest_return_mm"]] + [math.dist(q, (a[1], a[2])) for a in vias if a[0] == net]) for q in legs)
        now = RP.dv_at(f, d_now)
        row = dict(via=f["via"], net=f["net"], ref_net=net, dv=f["dv"], within_mm=f["return_within_mm"])
        if w is not None:
            row["pair_net"] = f["pair_net"]
        rows.append(row)
        if now < RP.DV_INFO:
            row.update(dv_after=round(now, 4), served=True)
            continue

        def legal(x, y):
            disc = Point(x, y).buffer(rv)
            if not all(p.contains(disc) or g.intersection(disc).area >= o["cover"] * disc.area for g, p in cover):
                return False
            own = min(math.dist(q, (x, y)) for q in legs)
            if any(math.dist(leg, (x, y)) < own - 1e-6 for legs_ in res["pair_crossings"] for leg in legs_):
                return False
            return not sp.via_violations(net, x, y, size=D, drill=dr, first=True)
        dist, pts = best_spot(f, legs, d_now, legal, max(q.size for q in (v, w) if q is not None) / 2, rv,
                              max(D, sp.same_net_via_pitch(net)) + 0.01, o["step"], o["n_ang"])
        if not pts:
            row["unfixed"] = "no legal spot the reference fill reaches on both layers, near enough to help"
            continue
        uids = [W.new_uuid() for _ in pts]
        for uid, (x, y) in zip(uids, pts):
            sp.add_via(net, x, y, owner=("return-via", f["via"]), size=D, drill=dr, uuid=uid)
            vias.append((net, x, y, D, dr, uid, False))
        row.update(at=[round(c, 3) for c in pts[0]], dist_mm=round(dist, 2), dv_after=round(RP.dv_at(f, dist), 4),
                   uuid=uids[0])
        if len(pts) > 1:
            row.update(at2=[round(c, 3) for c in pts[1]], uuid2=uids[1])
    log(f"[return-vias] {len(vias)} vias for {sum('uuid' in r for r in rows)} of {len(todo)} layer changes")
    return vias, rows, res


def run(input_path, output_path, opts=None, workdir=None, timeout=900, log=print, gate=True):
    """Plan and write the return vias. gate=False (haslam.route.finish): no DRC; rep["_entries"] holds one journal
    entry per signal via. gate=True: KiCad DRC before and after, the vias kept only when no type gets worse."""
    from . import journal as J
    t0 = clock_now()
    inp = Path(input_path).resolve()
    wd = Path(workdir or tempfile.mkdtemp(prefix="haslam-rv-"))
    wd.mkdir(parents=True, exist_ok=True)
    staged = W.stage(inp, wd / "in", "board")
    if inp.with_suffix(".haslam_intent.json").exists():       # the brief reads stated edges (t_r_s) from it
        shutil.copy2(inp.with_suffix(".haslam_intent.json"), staged.with_suffix(".haslam_intent.json"))
    vias, rows, res = plan(staged, opts, log)
    rep = dict(board=str(inp), planned=len(vias), findings=res["summary"].get("by_kind", {}).get("return_via", 0),
               unfixed=sum(1 for r in rows if "unfixed" in r), served=sum(1 for r in rows if r.get("served")), rows=rows, score_in=res["summary"].get("score"))
    out = Path(output_path)
    cand = wd / "out" / "board.kicad_pcb"
    cand.parent.mkdir(parents=True, exist_ok=True)
    if vias:
        W.append_items(staged, cand, vias=vias)
    else:
        shutil.copy2(staged, cand)
    text, new = staged.read_text(encoding="utf-8"), cand.read_text(encoding="utf-8")
    if not gate:
        J.write(new, out, inp)
        keys = {r[k]: "rv:" + r["via"] for r in rows for k in ("uuid", "uuid2") if k in r}
        rep.update(kept=len(vias), gate=False, total_s=round(clock_now() - t0, 2),
                   _entries=J.diff_entries("return_vias", text, new, keys))
        return rep
    from . import drc
    worse = False
    if vias:
        for ext in (".kicad_pro", ".kicad_dru"):
            if staged.with_suffix(ext).exists():
                shutil.copy2(staged.with_suffix(ext), cand.with_suffix(ext))
        s0 = drc.summary(drc.run(staged, wd / "in.drc.json", timeout=timeout))
        s1 = drc.summary(drc.run(cand, wd / "out.drc.json", timeout=timeout))
        worse = s1["unconnected"] > s0["unconnected"] or any(n > s0["by_type"].get(k, 0)
                                                             for k, n in s1["by_type"].items())
        rep.update(drc_in=s0, drc_out=s1)
    shutil.copy2(staged if worse else cand, out)
    for ext in (".kicad_pro", ".kicad_dru", ".haslam_intent.json"):
        s_ = inp.with_suffix(ext)
        if s_.exists() and s_.resolve() != out.with_suffix(ext).resolve():
            shutil.copy2(s_, out.with_suffix(ext))
    rep.update(kept=0 if worse else len(vias), gate=True, total_s=round(clock_now() - t0, 2))
    log(f"[return-vias] {len(vias)} vias {'dropped (DRC worse)' if worse else 'kept'}")
    return rep


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m haslam.route.return_vias", description=__doc__.split("\n\n")[0])
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--report")
    ap.add_argument("--no-gate", action="store_true")
    a = ap.parse_args(argv)
    rep = run(a.input, a.output, gate=not a.no_gate)
    rep.pop("_entries", None)
    if a.report:
        Path(a.report).write_text(json.dumps(rep, indent=1))
    print(json.dumps({k: rep[k] for k in ("findings", "planned", "kept", "unfixed")}))


if __name__ == "__main__":
    main()
