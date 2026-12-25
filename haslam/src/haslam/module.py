# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Layout modules: a reference layout (part poses, copper, vias) held around one anchor part.

    python -m haslam.module apply IN.kicad_pcb OUT.kicad_pcb MODULE.json --anchor REF [--at X,Y,ROT] [--report R.json]

A module file (schema "haslam.module/1", JSON) is drawn in the anchor footprint's library frame:

- frame (written by the stage export): "anchor front side up": coordinates and layer names both as if the anchor stood on
  the front; for an anchor on the back `plan` mirrors the coordinates and the whole layer stack (In1 <-> the last
  inner layer). An export for a back-side anchor that does not state it is refused.
- anchor: {"pins": {pad number: role}}: roles name the anchor's nets; a role's board net is the net of that pad.
- nets (optional): {role: net name} for roles no anchor pad carries; used when the board has a net of that name.
- slots: [{"pads": [{"net": role, "x": mm, "y": mm}, ...]}]: one part each. The board part filling a slot has exactly
  those roles' nets on its pads; its pose is fitted so each of its pads lands on its role's point (rotation searched in
  1 degree steps, position by least squares), and the best fit within fit_tol wins.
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
FRAME = "anchor front side up"      # the "frame" haslam.stage.macro.export writes (_checked_frame)


def _checked_frame(module, side):
    """Raise for a stage export held on the back whose file does not state its frame: before the frame was written, the
    export mirrored a back-side stage's coordinates but kept the board's own layer names, so its copper would be held on
    the far side of the board from its parts. A module drawn by hand (no source cell) is in the documented frame."""
    cell = (module.get("source") or {}).get("cell")
    if cell and T.side_sign(side) < 0 and module.get("frame") != FRAME:
        raise ValueError(f"module of {cell} for a back-side anchor was written before modules stated their frame: its "
                         "layers may be on the wrong side; export it again (haslam.stage.macro.export)")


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
    if not pads:
        return None, math.inf
    best = (None, math.inf)
    tx = sum(targets[p.number][0] for p in pads) / len(pads)
    ty = sum(targets[p.number][1] for p in pads) / len(pads)
    for deg in range(360):
        # with the footprint at (0, 0, deg) its pads sit at to_board(local); shift so the centroids meet
        pts = [T.to_board(p.lx, p.ly, 0.0, 0.0, float(deg), fp.side) for p in pads]
        cx = sum(u for u, _ in pts) / len(pts)
        cy = sum(v for _, v in pts) / len(pts)
        x, y = tx - cx, ty - cy
        err = math.sqrt(sum((u + x - targets[p.number][0]) ** 2 + (v + y - targets[p.number][1]) ** 2
                            for (u, v), p in zip(pts, pads)) / len(pads))
        if err < best[1] - 1e-9:
            best = ((x, y, float(deg)), err)
    return best


_FITS = {}      # id(module) -> (module, {(slot, part uuid, anchor side, part side): fit at the origin}); the module is
#                 held so its id is not reused


def plan(board, module, anchor, at=None, fit_tol=0.4, via_clearance=0.2, vias_on_copper=True, keepout_margin=0.05,
         inside=None):
    """{moves: {uuid: (x, y, rot, side)}, refs, zones, vias, slots, unmatched, sealed} for `module` held at `anchor` (a
    ref). sealed: the nets a held pad has no way out for (_exits).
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
    _checked_frame(module, side)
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
                targets, taken = {}, set()
                for sp in s["pads"]:
                    n = role_net[sp["net"]]
                    for p in f.pads:
                        if p.net == n and p.number not in taken:
                            targets[p.number] = T.to_board(sp["x"], sp["y"], 0.0, 0.0, 0.0, side)
                            taken.add(p.number)
                            break
                ent[key] = _fit(f, targets)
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
    n_cu = len(getattr(getattr(board, "stackup", None), "copper", None) or ()) or 2
    flip = (lambda l: T.flip_layer(l, n_cu)) if T.side_sign(side) < 0 else (lambda l: l)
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
    from shapely.geometry import LineString, Point, Polygon
    from .place.legalize import pad_shape
    held_pads = []
    for f in board.footprints:
        if f.uuid not in moves:
            continue
        x0, y0, r0, s0 = moves[f.uuid]
        # a pad without a copper layer (a thermal pad's paste opening) is no copper
        held_pads += [(p.net, T.place_geom(pad_shape(p), x0, y0, r0, s0)) for p in f.pads
                      if not getattr(p, "layers", None) or any(l.endswith(".Cu") for l in p.layers)]
    tracks = []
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
            if not inside.contains(LineString([a_, b_]).buffer(t["width"] / 2)):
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
        disk = Point(x, y).buffer(v.get("size", 0.6) / 2 + via_clearance)
        if inside is not None and not inside.contains(Point(x, y).buffer(v.get("size", 0.6) / 2)):
            dropped += 1        # off the board (less its edge clearance)
            continue
        on_track = any(t["net"] == n and min(math.dist(t["a"], (x, y)), math.dist(t["b"], (x, y))) <= v.get("size", 0.6) / 2
                       for t in tracks)
        if vias_on_copper and not on_track and \
                not any(z["net"] == n and Polygon(z["outline"]).contains(Point(x, y)) for z in zones):
            dropped += 1        # off the module's own copper: the reference board's plane stitching, not the module's
            continue
        if any(net != n and poly.intersects(disk) for net, poly in held_pads):
            dropped += 1
            continue
        vias.append(dict(net=n, x=x, y=y, size=v.get("size", 0.6), drill=v.get("drill", 0.3)))
    # a held part's pad on a net none of the module's copper carries (a controller's FB, SS, PG or comp pin, a
    # bootstrap capacitor's BST) has to reach the rest of its net through held copper the router may not cross: a lane
    # is cut out of that copper and the net's track held along it. After the vias: a pour one of them joins to
    # another layer has its way, and the lanes go round the others
    zones, exits, sealed = _exits(board, zones, moves, held_pads, inside, linked={t["net"] for t in tracks}, vias=vias,
                                  tracks=tracks)
    for e in exits:
        on_lane = [v for v in vias if v["net"] != e["net"] and _via_gap(board, v, e) < -1e-6]
        dropped += len(on_lane)         # a pad with no other way out (_exits): the lane takes their place
        vias = [v for v in vias if v not in on_lane]
        for a_, b_ in zip(e["path"], e["path"][1:]):
            tracks.append(dict(net=e["net"], layer=e["layer"], width=e["width"], a=list(a_), b=list(b_)))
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
    for z in zones:
        g = Polygon(z["outline"]).buffer(0)
        if cut is not None:
            g = g.difference(cut)
        for piece in _simple(g):
            if piece.area > 0.2:
                keepouts.append(dict(layer=z["layer"], outline=[list(c) for c in piece.exterior.coords][:-1]))
    return dict(moves=moves, refs=refs, zones=zones, vias=vias, vias_dropped=dropped, keepouts=keepouts,
                exits=[{k: v for k, v in e.items() if k not in ("lane", "path", "clearance")} for e in exits],
                tracks=tracks, slots=out_slots, unmatched=unmatched, sealed=sealed)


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


def _exit_path(o, held, near, hull, blocked, inside, pitch, goal=None):
    """The least-copper way from point `o` out of a stage's held copper on one layer, on a raster of `pitch` mm:
    (copper crossed in mm of path, path length mm, [(x, y)]) or None. A raster point is crossed copper where a track
    there would be within its clearance of the held copper (in `near`); `blocked` (other nets' pads grown by the lane's
    half width) and points off `inside` cannot be taken; the way ends at the first point outside `hull` (the held
    copper's convex hull grown by the half width), or with `goal` (a polygon) at the first point in it. Least copper
    first, then the shortest (8-connected Dijkstra)."""
    import heapq
    import numpy as np
    from shapely import contains_xy
    from shapely.ops import unary_union
    minx, miny, maxx, maxy = unary_union([hull, o.buffer(pitch)] + ([goal] if goal is not None else [])).bounds
    # `o` is a raster point: rounded to the nearest one, a fine-pitch pin's start fell into its neighbour's clearance
    j0, i0 = math.ceil((o.x - minx) / pitch) + 1, math.ceil((o.y - miny) / pitch) + 1
    xs = o.x + pitch * (np.arange(j0 + math.ceil((maxx - o.x) / pitch) + 2) - j0)
    ys = o.y + pitch * (np.arange(i0 + math.ceil((maxy - o.y) / pitch) + 2) - i0)
    xx, yy = np.meshgrid(xs, ys)
    cop = contains_xy(near, xx, yy)
    bad = contains_xy(blocked, xx, yy) if blocked is not None and not blocked.is_empty else np.zeros_like(cop)
    if inside is not None:
        bad |= ~contains_xy(inside, xx, yy)
    out = ~contains_xy(hull, xx, yy) if goal is None else contains_xy(goal, xx, yy)
    ny, nx = cop.shape
    best = {(i0, j0): (0.0, 0.0)}
    prev = {}
    q = [(0.0, 0.0, i0, j0)]
    steps = [(di, dj, pitch * math.hypot(di, dj)) for di in (-1, 0, 1) for dj in (-1, 0, 1) if di or dj]
    while q:
        c, d, i, j = heapq.heappop(q)
        if best.get((i, j)) != (c, d):
            continue
        if out[i, j]:
            path = [(xs[j], ys[i])]
            while (i, j) in prev:
                i, j = prev[(i, j)]
                path.append((xs[j], ys[i]))
            return c, d, path[::-1]
        for di, dj, L in steps:
            a_, b_ = i + di, j + dj
            if not (0 <= a_ < ny and 0 <= b_ < nx) or bad[a_, b_]:
                continue
            k = (c + (L if cop[a_, b_] else 0.0), d + L)
            if k < best.get((a_, b_), (math.inf, math.inf)):
                best[(a_, b_)] = k
                prev[(a_, b_)] = (i, j)
                heapq.heappush(q, (k[0], k[1], a_, b_))
    return None


def _via_gap(board, via, exit_):
    """How far the track of `exit_` (_exits) stays beyond its clearance from a via of another net (mm; < 0: too near)."""
    from shapely.geometry import LineString, Point
    from .stage.copper import net_clearance
    c = max(exit_["clearance"], net_clearance(board, via["net"]))
    return LineString(exit_["path"]).distance(Point(via["x"], via["y"])) - via["size"] / 2 - exit_["width"] / 2 - c


def _pad_layers(pad, copper):
    """The copper layers of `copper` a pad is on."""
    ls = getattr(pad, "layers", None) or ()
    if any("*" in l and l.endswith(".Cu") for l in ls) or \
            (getattr(pad, "kind", None) == "thru_hole" and getattr(pad, "drill", None)):
        return list(copper)
    return [l for l in copper if l in ls]


def _exits(board, zones, moves, held_pads, inside, linked=(), vias=(), tracks=()):
    """(zones, exits, sealed): the module's `zones` with a lane cut, and the net's track to be held along it, where the other
    nets' held copper on a held pad's layer would otherwise keep it from the rest of its net:
    - a net none of the zones carries and no module track joins (`linked`) that reaches a part that is not held: a
      lane from each of its held pads out of the held copper;
    - such a net only held parts carry (a bootstrap capacitor's BST): a lane from each of its pads after the first to
      the ones already joined;
    - a net with a held pour that reaches a part that is not held (a half bridge's switch node boxed in by its ground
      pour): one lane, from the held pad whose way out cuts the least, unless one of its pads has a way out that
      crosses no other net's held copper (its pour joins the rest). The module's own vias of the net (`vias`) count
      as its pads: a pour with a via to its plane, or to an open layer, is not boxed in.
    A pad or via is free, and nothing is cut for it, when one of its layers carries no other net's held copper and is a
    layer to route on (`routable`): a through-hole pad under a pour on the front only leaves on the back.
    Only the other nets' held copper counts as crossed and is cut: a net's own pour is its own way. Lanes are laid one
    net after another and a lane already laid blocks the others on its layer (the larger of the two clearances); a
    net the lanes before it leave with no way is laid first in the next try, and of the orders tried the one that
    strands the fewest nets, then cuts the least held copper, is kept.

    A lane is the least-copper way (_exit_path) from the pad's centre on one of the pad's layers, as a strip whose half
    width is the net's class track width / 2 plus the net's clearance: a track of the net's width fits with the zone
    fill clearing it. It keeps that clearance from the other nets' held pads and `tracks` and stays on the board. It goes
    round the other nets' `vias` too (they are the hot loop's own); only when that strands a net are the lanes laid
    as if the vias were not there, and plan drops the ones they take. Of the pad's
    layers the one whose lane cuts the least held copper (mm^2) wins; nothing is cut or held when a way crosses none (the
    router takes it), but the later lanes keep clear of that way (for a net with a pour: of the shortest one, when no
    pad or via of it is free). The raster pitch is half the lane's half width (a resolution, not a physics number).
    exits: [{net, pad, layer, lane, cut_mm2, width, clearance, path}]; plan lays the net's track along `path` with the stage
    (held like its copper: a lane left empty is taken by the other nets' routing before this net's).
    sealed: the nets of `ends` still without a way: the held pads or tracks of other nets fence them in."""
    from shapely.geometry import LineString, Point, Polygon
    from shapely.ops import unary_union
    from .route.width_human import class_width
    from .stage.copper import net_clearance
    zone_nets = {z["net"] for z in zones}
    outside = set()                         # nets with a pad on a part that is not held
    for f in board.footprints:
        if f.uuid not in moves:
            outside.update(q.net for q in f.pads if q.net)
    by_layer = {}                           # layer -> [(net, polygon)] of the held copper
    for z in zones:
        by_layer.setdefault(z["layer"], []).append((z["net"], Polygon(z["outline"], z.get("holes") or []).buffer(0)))
    union = {l: unary_union([g for _n, g in gs]) for l, gs in by_layer.items() if gs}
    others = {}

    def other(l, n):                        # the held copper on layer l of every net but n
        if (l, n) not in others:
            others[(l, n)] = unary_union([g for m, g in by_layer.get(l, ()) if m != n])
        return others[(l, n)]
    track_min = float(getattr(getattr(board, "rules", None), "track_min", 0.0) or 0.0)
    copper = list(getattr(getattr(board, "stackup", None), "copper", None) or ["F.Cu", "B.Cu"])
    kinds = getattr(board, "layers", None) or {}

    def routable(l, n, o):
        """Whether net n can go on from point o on layer l: an outer layer, or an inner one that is no plane of another
        net there (its own plane joins it)."""
        if l in (copper[0], copper[-1]):
            return True
        here = {z.net for z in getattr(board, "zones", None) or () if l in z.layers and z.outline.covers(o)}
        return n in here or not (here or kinds.get(l) == "power")

    ends = {}                               # net -> [(name, its own clearance, centre, layers, copper)]: pads, then vias

    def end(name, n, local, o, layers, g):
        ls = [l for l in layers if routable(l, n, o)]
        ends.setdefault(n, []).append((name, local, o, layers, [l for l in ls if l in union and not other(l, n).is_empty],
                                       any(l not in union or other(l, n).is_empty for l in ls), g))
    for f in board.footprints:
        if f.uuid not in moves:
            continue
        x0, y0, r0, s0 = moves[f.uuid]
        for q in f.pads:
            if not q.net or (q.net in zone_nets and q.net not in outside) or (q.net not in zone_nets and q.net in linked):
                continue
            layers = _pad_layers(q, copper)
            if not layers:
                continue                    # no copper (a paste opening)
            o = Point(T.to_board(q.lx, q.ly, x0, y0, r0, s0))
            g = next((g for net_, g in held_pads if net_ == q.net and g.buffer(1e-6).contains(o)), o.buffer(1e-3))
            end(f"{f.ref}.{q.number}", q.net, getattr(q, "clearance", None) or 0.0, o, layers, g)
    for v in vias:
        if v["net"] in ends and v["net"] in zone_nets:
            o = Point(v["x"], v["y"])
            end("via", v["net"], 0.0, o, copper, o.buffer(v["size"] / 2))

    def lay(order, round_vias):
        """(exits, cut, stuck nets) with the lanes laid in `order`: each lane blocks the later ones."""
        exits, cut, stuck = [], {}, []
        laid = []                           # (net, layer, spine, width, clearance) of the lanes already laid
        for n in order:
            internal = n not in outside
            poured = n in zone_nets             # its pour joins its held pads: one way out for the whole net
            if internal and len(ends[n]) < 2:
                continue
            joined = []                         # internal: what the net's later pads join, [(layers, copper)]
            joined_free = False                 # ... and whether the router reaches it off the held copper
            found, free, lost = None, False, False
            open_way = None                     # poured: the shortest way of its pads that crosses no held copper
            for k, (name, local, o, layers, boxed, open_, mine) in enumerate(ends[n]):
                if (internal and k == 0) or (open_ and (joined_free or not internal)):
                    joined.append((layers, mine))
                    joined_free = joined_free or open_
                    if poured and open_:
                        free, open_way = True, None
                        break                   # the net leaves here, whatever its other pads do
                    continue
                c = net_clearance(board, n, local)
                w = class_width(board, n) or track_min
                h = w / 2 + c
                if h <= 0:
                    joined.append((layers, mine))
                    continue
                blocked = [g.buffer(h) for net_, g in held_pads if net_ != n]
                if round_vias:
                    blocked += [Point(v["x"], v["y"]).buffer(v["size"] / 2 + max(c, net_clearance(board, v["net"])) + w / 2)
                                for v in vias if v["net"] != n]
                on_board = inside.buffer(-w / 2) if inside is not None else None
                best, ways = None, 0
                for l in boxed:
                    goal = unary_union([g for ls, g in joined if l in ls]) if internal else None
                    if goal is not None and goal.is_empty:
                        continue
                    cu = other(l, n)
                    # another net's lane or module track on this layer keeps the larger of the two clearances
                    bl = unary_union(blocked + [sp.buffer(wo / 2 + max(c, co) + w / 2)
                                                for m, ll, sp, wo, co in laid if m != n and ll == l] +
                                     [LineString([t["a"], t["b"]]).buffer(
                                         t["width"] / 2 + max(c, net_clearance(board, t["net"])) + w / 2)
                                      for t in tracks if t["net"] != n and t["layer"] == l])
                    # raster points stand h / 2 apart (h / sqrt(2) on a diagonal), so a step between two of them dips
                    # at most h / 16 into a blocked outline (its corners are rounded at h or more)
                    way = _exit_path(o, cu, cu.buffer(h), union[l].convex_hull.buffer(h), bl.buffer(h / 16), on_board,
                                     h / 2, goal=goal)
                    if way is None:
                        continue
                    ways += 1
                    if way[0] <= 0:
                        best = None             # a way that crosses no other net's held copper: the router takes it
                        free = True
                        # one point: the pad stands outside the held copper, no lane comes between it and the board
                        kept = (n, l, LineString(way[2]), w, c) if len(way[2]) > 1 else None
                        if poured:
                            if open_way is None or way[1] < open_way[0]:
                                open_way = (way[1], kept)
                        elif kept:
                            laid.append(kept)
                        break
                    spine = LineString(way[2]).simplify(h / 4)
                    if spine.intersection(bl).length > 1e-9 or not (on_board is None or on_board.covers(spine)):
                        spine = LineString(way[2]).simplify(0)      # the straightened way cuts a corner it may not
                    lane = spine.buffer(h)
                    a = sum(g.intersection(lane).area for m, g in by_layer[l] if m != n)
                    if best is None or a < best[0]:
                        best = (a, l, lane, spine, w, c)
                joined.append((layers, mine))
                joined_free = joined_free or open_
                lost = lost or not ways
                if not ways and not poured:
                    stuck.append(n)
                if best is None or best[0] <= 1e-6:
                    continue
                if poured:                      # the pad whose way out cuts the least
                    if found is None or best[0] < found[0][0]:
                        found = (best, name)
                    continue
                keep(n, name, best, exits, cut, laid)
                joined.append(([best[1]], best[3].buffer(best[4] / 2)))
            if open_way is not None and open_way[1]:
                laid.append(open_way[1])
            if poured and found is not None and not free:
                keep(n, found[1], found[0], exits, cut, laid)
            elif poured and found is None and not free and lost:
                stuck.append(n)
        return exits, cut, stuck

    def keep(n, name, way, exits, cut, laid):
        a, l, lane, spine, w, c = way
        laid.append((n, l, spine, w, c))
        cut.setdefault(l, []).append((n, lane))
        exits.append(dict(net=n, pad=name, layer=l, lane=lane, cut_mm2=round(a, 4), width=w, clearance=c,
                          path=[[float(x), float(y)] for x, y in spine.coords]))

    # lanes are laid one net after another: a net left with no way by the lanes before it is laid first next time,
    # until an order repeats; the order that strands the fewest nets, then cuts the least held copper, is kept
    best = None
    for round_vias in (True, False) if vias else (True,):
        order, seen = list(ends), set()
        while tuple(order) not in seen:
            seen.add(tuple(order))
            exits, cut, stuck = lay(order, round_vias)
            key = (len(set(stuck)), not round_vias, sum(e["cut_mm2"] for e in exits))
            if best is None or key < best[0]:
                best = (key, exits, cut, sorted(set(stuck)))
            if not stuck:
                break
            first = list(dict.fromkeys(stuck))
            order = first + [n for n in order if n not in first]
        if not best[0][0]:
            break
    _key, exits, cut, sealed = best
    if not cut:
        return zones, exits, sealed
    out = []
    for z in zones:
        mine = [g for n, g in cut.get(z["layer"], ()) if n != z["net"]]     # a net's own lane leaves its pour whole
        if not mine:
            out.append(z)
            continue
        g = Polygon(z["outline"], z.get("holes") or []).buffer(0).difference(unary_union(mine))
        for piece in getattr(g, "geoms", [g]):
            if piece.geom_type == "Polygon" and piece.area > 1e-6:
                out.append(dict(z, outline=[list(c) for c in piece.exterior.coords][:-1],
                                holes=[[list(c) for c in r.coords][:-1] for r in piece.interiors]))
    return out, exits, sealed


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
