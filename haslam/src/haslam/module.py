# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Layout modules: a reference layout (part poses, copper, vias) held around one anchor part.

    python -m haslam.module apply IN.kicad_pcb OUT.kicad_pcb MODULE.json --anchor REF [--at X,Y,ROT] [--report R.json]

A module file (schema "haslam.module/1", JSON) is drawn in the anchor footprint's library frame:

- anchor: {"pins": {pad number: role}}: roles name the anchor's nets; a role's board net is the net of that pad.
- nets (optional): {role: net name} for roles no anchor pad carries; used when the board has a net of that name.
- slots: [{"pads": [{"net": role, "x": mm, "y": mm}, ...]}]: one part each. The board part filling a slot has exactly
  those roles' nets on its pads; its pose is fitted so each of its pads lands on its role's point (rotation and
  translation by least squares), and the best fit within fit_tol wins.
- copper: [{"layer": "F.Cu", "net": role, "outline": [[x, y], ...]}]: written as zones (solid pad connection,
  priority `priority`), filled by KiCad like any zone; an item may carry its own "name", "priority" and "holes"
  ([[x, y], ...] each: the zone's own holes, e.g. around another net's via).
- vias: [{"x", "y", "net": role, "size", "drill"}], written locked; by default only those on the module's own copper
  of their net (the rest stitch the reference board's planes), and none on or near a held part's pad of another net.
- tracks (optional): [{"net": role, "layer", "width", "a": [x, y], "b": [x, y]}], written locked: the reference
  layout's own short links (a jumper under a piece of copper its layer cuts off); a via a track ends on is kept
  like one on the module's copper.
- every copper piece, less the held parts' courtyards, also becomes a rule area that keeps
  other footprints off it (tracks and vias may cross).
- applies: what the reference layout assumed (layers, copper weight, plane under it); recorded, not enforced.

`apply` moves the matched parts (haslam.board.pcbnew_io.write_poses), then locks them and the anchor and adds the
copper and vias in one pcbnew pass. A locked part is a fixed obstacle for the placer (haslam.place.problem), locked
vias are fixed wiring for the bridge, and zones are connection targets for the routers, so the rest of the flow places
and routes around the module unchanged. Opt-in: nothing in haslam reads a module unless asked.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from .board import transform as T

SCHEMA = "haslam.module/1"


def load(path):
    m = json.loads(Path(path).read_text())
    if m.get("schema") != SCHEMA:
        raise ValueError(f"{path}: schema {m.get('schema')!r}, expected {SCHEMA!r}")
    for k in ("anchor", "slots"):
        if k not in m:
            raise ValueError(f"{path}: no {k!r}")
    return m


def _fit(fp, targets):
    """Pose (x, y, rot) of footprint `fp` putting each pad on targets[pad number] (board mm); (pose, rms mm)."""
    pads = [p for p in fp.pads if p.number in targets]
    return _fit_lands(fp,pads,[targets[p.number] for p in pads])


def _fit_lands(fp,pads,dst):
    if not pads:
        return None, math.inf
    # Least-squares rigid registration, with KiCad's clockwise rotation.
    # The dot and cross products of centered points recover arbitrary angles.
    pts = [T.to_board(p.lx, p.ly, 0., 0., 0., fp.side) for p in pads]
    def center(points):
        return tuple(sum(axis)/len(points) for axis in zip(*points))
    cx, cy = center(pts)
    tx, ty = center(dst)
    dot = cross = 0.
    for (u,v),(x,y) in zip(pts,dst):
        dot += (u-cx)*(x-tx)+(v-cy)*(y-ty)
        cross += (v-cy)*(x-tx)-(u-cx)*(y-ty)
    deg = math.degrees(math.atan2(cross,dot)) % 360
    dx, dy = T.rotate(cx, cy, deg)
    x, y = tx-dx, ty-dy
    err = math.sqrt(sum(math.dist(T.to_board(p.lx,p.ly,x,y,deg,fp.side),q)**2
                        for p,q in zip(pads,dst)) / len(pads))
    return (x, y, deg), err


_FITS = {}      # id(module) -> (module, {(slot, part uuid, anchor side, part side): fit at the origin}); the module is
#                 held so its id is not reused


def plan(board, module, anchor, at=None, fit_tol=0.4, via_clearance=0.2, vias_on_copper=True, keepout_margin=0.05,
         inside=None):
    """{moves: {uuid: (x, y, rot, side)}, refs, zones, vias, slots, unmatched} for `module` held at `anchor` (a ref).
    at: (x, y, rot) of the anchor; default its pose on `board`. A part fills a slot only when its pads fit the slot's points
    within fit_tol mm rms (another package has another pad pitch: a 1206 in an 0603 slot fits at 0.78 mm and would sit
    on its neighbours); the best fit wins. inside: a polygon (board mm) the module's copper is clipped to (the board
    less its edge clearance): zones are cut to it, vias outside it dropped; None: no clipping."""
    fps = {f.ref: f for f in board.footprints}
    if anchor not in fps:
        raise ValueError(f"anchor {anchor} not on the board")
    a = fps[anchor]
    ax, ay, arot = (a.x, a.y, a.rot) if at is None else at
    side = a.side
    role_net = {}
    for p in a.pads:
        r = module["anchor"]["pins"].get(p.number)
        if r and p.net:
            role_net.setdefault(r, p.net)
    # roles no anchor pad carries (an output rail, a feedback node): the module's own role -> net names, when that net
    # is on this board (a module exported from this board; another board's names match nothing)
    names = {n for f in board.footprints for q in f.pads for n in [q.net] if n}
    for r, n in (module.get("nets") or {}).items():
        if r not in role_net and n in names:
            role_net[r] = n

    def B(x, y):
        return T.to_board(x, y, ax, ay, arot, side)
    moves = {a.uuid: (ax, ay, arot, side)}
    refs = [anchor]
    used = {anchor}
    out_slots, unmatched = [], []
    for i, s in enumerate(module["slots"]):
        nets = [role_net.get(p["net"]) for p in s["pads"]]
        if None in nets:
            unmatched.append(dict(slot=i, why="a role has no net on the anchor"))
            continue
        want = sorted(nets)
        best = None
        for f in board.footprints:
            if f.ref in used:
                continue
            # a slot lists the pads on a net (haslam.stage.macro); a footprint's netless pads (mounting or thermal
            # tabs without a number) are not counted, or an inductor with two mechanical pads never fills its slot
            if sorted(p.net for p in f.pads if p.net) != want or sum(1 for p in f.pads if p.net) != len(s["pads"]):
                continue
            # each slot pad -> the part's pad on that net (two pads on one net: in order); the fit is rigid in the
            # anchor's frame: found once with the anchor at the origin, then carried to the anchor's pose (the same
            # error; a pose search asks it of every candidate pose)
            key = (i, f.uuid, side, f.side, tuple((q.number, q.net, q.lx, q.ly) for q in f.pads),
                   tuple(role_net.get(sp["net"]) for sp in s["pads"]))
            ent = _FITS.setdefault(id(module), (module, {}))[1]
            if key not in ent:
                # Contact identity is physical. Several distinct holes can
                # carry one pin number on a multi-pitch footprint.
                pads, targets, taken = [], [], set()
                for sp in s["pads"]:
                    n = role_net[sp["net"]]
                    available = [(j,p) for j,p in enumerate(f.pads) if p.net==n and j not in taken]
                    def rank(item):
                        j,p = item
                        local = sp.get("land")
                        return (p.number!=sp.get("number"),
                                math.dist((p.lx,p.ly),local[:2]) if local else 0.,j)
                    j,p = min(available,key=rank)
                    pads.append(p)
                    targets.append(T.to_board(sp["x"], sp["y"], 0., 0., 0., side))
                    taken.add(j)
                ent[key] = _fit_lands(f,pads,targets)
            p0, err = ent[key]
            pose = None
            if p0 is not None:
                u, v = T.rotate(p0[0], p0[1], arot)
                pose = (ax + u, ay + v, (p0[2] + arot) % 360.0)
            # the part the slot names (haslam.stage.macro: its own board's reference) before any other that fits:
            # two capacitors of one package on the same nets fit equally, and need not be the same value
            named = s.get("ref") is not None and f.ref == s.get("ref")
            if err <= fit_tol and (best is None or (named, -err) > (best[3], -best[0])):
                best = (err, f, pose, named)
        if best is None:
            unmatched.append(dict(slot=i, nets=want, why=f"no part with these nets whose pads fit within {fit_tol} mm"))
            continue
        err, f, pose, _named = best
        ref = f.ref
        moves[f.uuid] = (*pose, f.side)
        used.add(ref)
        refs.append(ref)
        out_slots.append(dict(slot=i, ref=ref, rms_mm=round(err, 3)))
    zones = []
    flip = (lambda l: {"F.Cu": "B.Cu", "B.Cu": "F.Cu"}.get(l, l)) if T.side_sign(side) < 0 else (lambda l: l)
    for c in module.get("copper") or []:
        n = role_net.get(c["net"])
        if n is None:
            continue
        z = dict(net=n, layer=flip(c["layer"]), outline=[B(x, y) for x, y in c["outline"]],
                 holes=[[B(x, y) for x, y in h] for h in c.get("holes") or []])
        # optional: the zone's own name, fill priority and fill settings (haslam.stage.macro)
        for k in ("name", "priority", "min_thickness", "clearance", "connect"):
            if c.get(k) is not None:
                z[k] = c[k]
        if inside is not None:
            from shapely.geometry import Polygon
            g = Polygon(z["outline"], z["holes"]).buffer(0).intersection(inside)
            for piece in getattr(g, "geoms", [g]):
                if piece.geom_type == "Polygon" and piece.area > 1e-6:
                    zones.append(dict(z, outline=[list(c) for c in piece.exterior.coords][:-1],
                                      holes=[[list(c) for c in h.coords][:-1] for h in piece.interiors]))
            continue
        zones.append(z)
    # the held parts' pads at their new poses: a module via on (or within via_clearance of) a pad of another net is
    # dropped (the reference layout's pads may be smaller than the board's footprints')
    from shapely.geometry import Point, Polygon
    held_pads = []
    for f in board.footprints:
        if f.uuid not in moves:
            continue
        x0, y0, r0, s0 = moves[f.uuid]
        for p in f.pads:
            from haslam.place.legalize import pad_shape
            held_pads.append((p.net, T.place_geom(pad_shape(p), x0, y0, r0, s0)))
    tracks = []
    clipped_tracks = 0
    # the lanes of the stage's internal nets (haslam.stage.escape: both ends on held members, e.g. a bootstrap
    # capacitor's) are its own links: the synthesis kept its copper clear of them and judged the stage joined, so
    # they are held with it (an internal lane left to the router stayed open on the board). Lane tracks name their
    # board nets, not roles.
    internal = set(((module.get("knobs") or {}).get("_escapes") or {}).get("internal") or ()) \
        if isinstance((module.get("knobs") or {}).get("_escapes"), dict) else set()
    lane_tracks = [dict(t, _board_net=True) for t in ((module.get("lanes") or {}).get("tracks") or [])
                   if t.get("net") in internal]
    for t in list(module.get("tracks") or []) + lane_tracks:
        n = (t["net"] if t["net"] in names else None) if t.get("_board_net") else role_net.get(t["net"])
        if n is None:
            continue
        a_, b_ = B(*t["a"]), B(*t["b"])
        if inside is not None:
            from shapely.geometry import LineString
            if not inside.contains(LineString([a_, b_]).buffer(t["width"] / 2)):
                clipped_tracks += 1
                continue            # off the board (less its edge clearance)
        tracks.append(dict(net=n, layer=flip(t["layer"]), width=t["width"], a=list(a_), b=list(b_)))
    vias, dropped = [], 0
    # an internal net's lane changes layer through its own vias (lanes.vias, board net names): held with its tracks,
    # or the lane is two pieces on two layers (murex: every hold refused, its bootstrap net one item more open)
    lane_vias = [dict(v, _board_net=True) for v in ((module.get("lanes") or {}).get("vias") or [])
                 if v.get("net") in internal]
    for v in list(module.get("vias") or []) + lane_vias:
        n = (v["net"] if v["net"] in names else None) if v.get("_board_net") else role_net.get(v["net"])
        if n is None:
            continue
        x, y = B(v["x"], v["y"])
        center = Point(x, y)
        radius = v.get("size", 0.6) / 2 + via_clearance
        if inside is not None and not inside.contains(Point(x, y).buffer(v.get("size", 0.6) / 2)):
            dropped += 1        # off the board (less its edge clearance)
            continue
        on_track = any(t["net"] == n and min(math.dist(t["a"], (x, y)), math.dist(t["b"], (x, y))) <= v.get("size", 0.6) / 2
                       for t in tracks)
        if vias_on_copper and not on_track and \
                not any(z["net"] == n and Polygon(z["outline"], z.get("holes", [])).contains(Point(x, y)) for z in zones):
            dropped += 1        # off the module's own copper: the reference board's plane stitching, not the module's
            continue
        # Exact radial distance, including between polygonal buffer vertices.
        # Equality satisfies the clearance. Ignore sub-nanometre transform noise.
        if any(net != n and poly.distance(center) < radius - 1e-10 for net, poly in held_pads):
            dropped += 1
            continue
        vias.append(dict(net=n, x=x, y=y, size=v.get("size", 0.6), drill=v.get("drill", 0.3)))
    # footprints-only keep-outs over the module's copper, with the held parts cut out (KiCad's DRC would report a
    # held part inside its own module's keep-out): each held part's courtyard (else its pads' box + 0.5 mm) grown by
    # keepout_margin,
    # outlines without holes (a hole is split away along a vertical line through it)
    from shapely.geometry import box
    from shapely.ops import unary_union
    cut = []
    for f in board.footprints:
        if f.uuid not in moves:
            continue
        x0, y0, r0, s0 = moves[f.uuid]
        cys = [c for c in (getattr(f, "courtyard", None) or []) if not c.is_empty]
        if cys:
            for c in cys:
                for piece in getattr(c, "geoms", [c]):
                    ring = [T.to_board(u, v, x0, y0, r0, s0) for u, v in piece.exterior.coords]
                    cut.append(Polygon(ring).buffer(keepout_margin, join_style=2))
            continue
        pts = [T.to_board(p.lx + sx * p.size[0] / 2, p.ly + sy * p.size[1] / 2, x0, y0, r0, s0)
               for p in f.pads for sx in (-1, 1) for sy in (-1, 1)]
        if pts:
            xs, ys = [u for u, _ in pts], [v for _, v in pts]
            cut.append(box(min(xs), min(ys), max(xs), max(ys)).buffer(keepout_margin + 0.5, join_style=2))
    cut = unary_union(cut) if cut else None
    keepouts = []
    if module.get("reserve_routes"):
        # Cover exposed traces and via annuli as well as pours. Placers
        # otherwise fit unrelated parts into voids in a held power cell.
        from shapely.geometry import LineString
        for layer in ("F.Cu","B.Cu"):
            metal = [LineString([t["a"],t["b"]]).buffer(t["width"]/2 + via_clearance,quad_segs=4)
                     for t in tracks if t["layer"]==layer]
            metal.extend(Point(v["x"],v["y"]).buffer(v["size"]/2 + via_clearance,quad_segs=4)
                         for v in vias)
            g = unary_union(metal)
            if cut is not None:
                g = g.difference(cut)
            for piece in _simple(g):
                if piece.area > 0.01:
                    keepouts.append(dict(layer=layer,outline=[list(c) for c in piece.exterior.coords][:-1]))
    for z in zones:
        g = Polygon(z["outline"]).buffer(0)
        if cut is not None:
            g = g.difference(cut)
        for piece in _simple(g):
            if piece.area > 0.2:
                keepouts.append(dict(layer=z["layer"], outline=[list(c) for c in piece.exterior.coords][:-1]))
    return dict(moves=moves, refs=refs, zones=zones, vias=vias, vias_dropped=dropped, clipped_tracks=clipped_tracks, keepouts=keepouts,
                tracks=tracks, slots=out_slots, unmatched=unmatched)


def _simple(g):
    """Polygons without holes covering `g`: a polygon with a hole is split along a vertical line through the hole."""
    from shapely.geometry import LineString
    from shapely.ops import split
    todo = list(getattr(g, "geoms", [g])) if not g.is_empty else []
    out = []
    while todo:
        p = todo.pop()
        if p.geom_type != "Polygon" or p.is_empty:
            todo.extend(getattr(p, "geoms", []))
            continue
        if not p.interiors:
            out.append(p)
            continue
        hx = p.interiors[0].centroid.x
        y0, y1 = p.bounds[1] - 1, p.bounds[3] + 1
        todo.extend(split(p, LineString([(hx, y0), (hx, y1)])).geoms)
    return out


_PCBNEW = r'''
import json, sys, pcbnew
src, spec, dst = sys.argv[1:4]
s = json.load(open(spec))
import os, shutil, tempfile
# pcbnew.LoadBoard sets up the wx image handlers KiCad's reader needs: without it the plain reader aborts the process
# on a board with an embedded image ("Failed to read image data"; as pcbnew_bridge._warm_up)
_d = tempfile.mkdtemp(prefix="haslam-warm-")
with open(os.path.join(_d, "warm.kicad_pcb"), "w") as _f:
    _f.write('(kicad_pcb (version 20240108) (generator "pcbnew") (generator_version "8.0"))\n')
pcbnew.LoadBoard(os.path.join(_d, "warm.kicad_pcb"))
shutil.rmtree(_d, ignore_errors=True)
io = pcbnew.PCB_IO_MGR
b = io.Load(io.KICAD_SEXP, src)
mm = pcbnew.FromMM
for f in b.GetFootprints():
    if f.GetReference() in set(s["refs"]):
        f.SetLocked(True)
# the module names layers canonically (F.Cu); a board with user layer names returns those from GetLayerName
lay = {b.GetLayerName(i): i for i in range(pcbnew.PCB_LAYER_ID_COUNT)}
lay.update({b.GetStandardLayerName(i): i for i in range(pcbnew.PCB_LAYER_ID_COUNT)})
import uuid as _uuid
_taken = {t.m_Uuid.AsString() for t in b.GetTracks()} | {z.m_Uuid.AsString() for z in b.Zones()}
def _named(item, kind, spec_item):
    # a uuid from the item's content, not a random one: KiCad saves items in uuid order and haslam reads them back
    # in file order, so random uuids made the same copper come back in a different order from run to run
    n = 0
    while True:
        u = str(_uuid.uuid5(_uuid.NAMESPACE_URL, "haslam-module:%s:%s:%d" % (kind, json.dumps(spec_item, sort_keys=True), n)))
        n += 1
        if u not in _taken:
            break
    _taken.add(u)
    item.SetUuid(pcbnew.KIID(u))
for z in s["zones"]:
    zone = pcbnew.ZONE(b)
    zone.SetLayer(lay[z["layer"]])
    zone.SetNetCode(b.FindNet(z["net"]).GetNetCode())
    zone.SetAssignedPriority(int(z.get("priority", s.get("priority", 10))))
    zone.SetPadConnection({"thermal": pcbnew.ZONE_CONNECTION_THERMAL, "none": pcbnew.ZONE_CONNECTION_NONE,
                           "thru_hole_only": pcbnew.ZONE_CONNECTION_THT_THERMAL}.get(z.get("connect"),
                                                                                    pcbnew.ZONE_CONNECTION_FULL))
    # the fill settings the module was drawn and judged with; a module without them was drawn by haslam.stage.copper
    # (clearance 0: the net classes' and rules', min width STAGE_ZONE_MIN_THICKNESS), not at pcbnew's zone defaults
    zone.SetLocalClearance(mm(float(z.get("clearance") or 0.0)))
    zone.SetMinThickness(mm(float(z.get("min_thickness") or s["min_thickness"])))
    zone.SetIsRuleArea(False)
    ol = zone.Outline()
    oi = ol.NewOutline()
    for x, y in z["outline"]:
        ol.Append(mm(x), mm(y), oi, -1)
    for h in z.get("holes") or []:
        hi = ol.NewHole(oi)
        for x, y in h:
            ol.Append(mm(x), mm(y), oi, hi)
    zone.SetZoneName(z.get("name") or "module")
    b.Add(zone)
    _named(zone, "zone", z)
for k in s.get("keepouts", []):
    # other parts stay off the module's copper (haslam.place.problem: rule areas that keep out footprints are
    # obstacles); tracks and vias may cross it
    ka = pcbnew.ZONE(b)
    ka.SetIsRuleArea(True)
    ka.SetLayer(lay[k["layer"]])
    ka.SetDoNotAllowFootprints(True)
    ka.SetDoNotAllowTracks(False)
    ka.SetDoNotAllowVias(False)
    ka.SetDoNotAllowPads(False)
    ka.SetDoNotAllowZoneFills(False)
    ko = ka.Outline()
    ko.NewOutline()
    for x, y in k["outline"]:
        ko.Append(mm(x), mm(y))
    ka.SetZoneName("module keep-out")
    b.Add(ka)
    _named(ka, "keepout", k)
for v in s["vias"]:
    via = pcbnew.PCB_VIA(b)
    via.SetPosition(pcbnew.VECTOR2I(mm(v["x"]), mm(v["y"])))
    via.SetWidth(mm(v["size"]))
    via.SetDrill(mm(v["drill"]))
    via.SetNetCode(b.FindNet(v["net"]).GetNetCode())
    via.SetLocked(True)
    b.Add(via)
    _named(via, "via", v)
for t in s.get("tracks", []):
    tr = pcbnew.PCB_TRACK(b)
    tr.SetStart(pcbnew.VECTOR2I(mm(t["a"][0]), mm(t["a"][1])))
    tr.SetEnd(pcbnew.VECTOR2I(mm(t["b"][0]), mm(t["b"][1])))
    tr.SetWidth(mm(t["width"]))
    tr.SetLayer(lay[t["layer"]])
    tr.SetNetCode(b.FindNet(t["net"]).GetNetCode())
    tr.SetLocked(True)
    b.Add(tr)
    _named(tr, "track", t)
io.Save(io.KICAD_SEXP, dst, b)
print(json.dumps({"locked": len(s["refs"]), "zones": len(s["zones"]), "vias": len(s["vias"]),
                  "tracks": len(s.get("tracks", []))}))
'''


def apply(src, dst, module_path, anchor, at=None, priority=10, report=None, inside=None):
    from .board import pcbnew_io
    from .board.kicad_file import load as load_board
    m = load(module_path)
    p = plan(load_board(Path(src)), m, anchor, at=at, inside=inside)
    with tempfile.TemporaryDirectory(prefix="haslam-module-") as d:
        moved = Path(d) / "moved.kicad_pcb"
        pcbnew_io.write_poses(src, moved, {u: dict(x=x, y=y, rot=r, side=sd) for u, (x, y, r, sd) in p["moves"].items()})
        spec = Path(d) / "spec.json"
        from .stage.copper import STAGE_ZONE_MIN_THICKNESS    # what a module drawn without the setting used
        spec.write_text(json.dumps(dict(refs=p["refs"], zones=p["zones"], vias=p["vias"], keepouts=p["keepouts"],
                                        tracks=p["tracks"], priority=priority, min_thickness=STAGE_ZONE_MIN_THICKNESS)))
        script = Path(d) / "module_apply.py"
        script.write_text(_PCBNEW)
        r = subprocess.run([*pcbnew_io.kicad_python(), str(script), str(moved), str(spec), str(Path(dst).resolve())],
                           capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError(f"module apply failed: {r.stderr[-2000:]}")
    rep = dict(module=m.get("name"), anchor=anchor, at=at, slots=p["slots"], unmatched=p["unmatched"],
               zones=len(p["zones"]), vias=len(p["vias"]), tracks=len(p["tracks"]), vias_dropped=p["vias_dropped"],
               locked=p["refs"], applies=m.get("applies"))
    if report:
        Path(report).write_text(json.dumps(rep, indent=1))
    return rep


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m haslam.module", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("apply", help="hold a module around an anchor part")
    a.add_argument("input")
    a.add_argument("output")
    a.add_argument("module")
    a.add_argument("--anchor", required=True)
    a.add_argument("--at", help="X,Y,ROT of the anchor (default: its pose on the input)")
    a.add_argument("--priority", type=int, default=10, help="zone priority of the module's copper")
    a.add_argument("--report")
    a = ap.parse_args(argv)
    at = tuple(float(v) for v in a.at.split(",")) if a.at else None
    rep = apply(a.input, a.output, a.module, a.anchor, at=at, priority=a.priority, report=a.report)
    print(json.dumps({k: rep[k] for k in ("slots", "unmatched", "zones", "vias")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
