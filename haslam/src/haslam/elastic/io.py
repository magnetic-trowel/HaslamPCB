# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Board <-> Design for haslam.elastic: read an unplaced board, write the engine's result, ask KiCad's DRC.

    design = load("board.kicad_pcb", modules=None, intent=None, ground_vias="auto")
    rep = write(design, drawn, "out/board.kicad_pcb")          # poses, tracks, vias, module copper
    verdict = judge("out/board.kicad_pcb", design)             # unconnected, errors, Pushes

    python -m haslam.elastic.io info BOARD [--modules M.json] [--intent I.json]

Reading reuses haslam's loader (haslam.board.kicad_file), pad copper as the placer builds it
(haslam.place.legalize.pad_shape: library frame, custom pads and holes included), the circuit brief
(haslam.circuit.brief) for tensions and the DC plan (haslam.excite.dc.planned_injections, as
haslam.route.constraints.current_widths) for current-sized widths. Writing reuses haslam.place.writer
(poses) and haslam.route.critical_write (tracks, vias, zones as KiCad 10 text). Judging reuses
haslam.route.drc (kicad-cli with zone refill) and haslam.drc_items (reading item descriptions).

Frames: a footprint's library frame is the Body's local frame, and a board pose (x, y, rot, side) of the file
maps it to the board with the same formula as Body.to_board (haslam.board.transform), so a back-side part needs
no re-expression: its pads stay in the library frame with front-side layer names.

Ground vias belong to the part (`ground_vias`): a surface-mount pad of a poured net that needs a via to reach its
pour gets a via slot in its body's local frame, right beside the pad: a via (`Copper` on every layer) and a strap
(`Copper` on the pad's layer) that ride with the body, grow its keep-clear outline and are written as a real via and
track. 'auto': pads with no pour of their net on their own layer (or only a partial one), and the ground pads of ICs
and of the brief's decoupling and hot-loop capacitors (on a board poured on both sides the via ties the two pours
together at the part and shortens the decoupling loop); 'all': every such pad; 'none': no slots. The slots are
listed in `design.ground_slots` [{body, pad, net, via (local x, y), size, drill, strap_width, copper (via index[,
strap index])}] and on each body (`body.ground_slots`); inside-pad slots require an explicit via-in-pad policy. A pin within SHARE_REACH of a same-net pin that has a slot shares that via.

The DC plan's per-pad currents are kept as `design.pad_currents` {"REF.NUM": A, positive into the copper} (empty
when the plan does not build); haslam.elastic.ground solves the ground sheet with them.

Obstacles are the staged flow's own reading of the board: copper drawn on it (haslam.place.problem.drawn_copper,
fixed_text) is `design.board_copper`, copper graphics of a footprint and its rule areas ride with its body
(`_part_graphics`, `Body.keepouts`), and a pad keeps its own clearance (`PadShape.clearance`).

Explicit optimization limits override inferred loads. Invalid policies raise ValueError.
Approximations and skipped input are listed in `design.notes`.
"""
from __future__ import annotations

import argparse
import copy
import dataclasses
import json
import math
import re
import shutil
import sys
import tempfile
from collections import Counter
from pathlib import Path

import numpy as np
from shapely import affinity
from shapely.geometry import LineString, MultiPolygon, Point, Polygon
from shapely.ops import unary_union

from haslam.board import transform
from haslam.board.kicad_file import load as load_board

from .model import ALL, Body, Copper, Design, NetSpec, PadShape, Push, ViaSite

PLANE_SHARE = 0.6        # a zone covering more of the outline than this owns its layer
HOT_TENSION, SIGNAL_TENSION, SUPPLY_TENSION = 3.0, 1.0, 0.3
HOT_KINDS = ("commutation_cell", "decap", "crystal", "oscillator")
# DRC types that are a placement's doing (haslam.drc_items.PLACER_TYPES) become Pushes between bodies
MODULE_ZONE_PRIORITY = 100   # module copper wins over a board pour of another net
PROJECT_EXT = (".kicad_pro", ".kicad_dru", ".haslam_intent.json")


# ----------------------------------------------------------------------------------------------- reading
def _poly(g):
    """One valid Polygon from any area geometry (largest piece; hull when pieces are apart)."""
    if g is None or g.is_empty:
        return None
    if not g.is_valid:
        g = g.buffer(0)
    if isinstance(g, Polygon):
        return g
    polys = [p for p in getattr(g, "geoms", []) if isinstance(p, (Polygon, MultiPolygon))]
    if not polys:
        return None
    u = unary_union(polys)
    return u if isinstance(u, Polygon) else u.convex_hull


def _pieces(g):
    """The Polygons of an area geometry."""
    g = g if g.is_valid else g.buffer(0)
    return [p for p in getattr(g, "geoms", [g]) if isinstance(p, Polygon) and not p.is_empty]


def _copper_layers(names, copper):
    return [n for n in names if n in copper]


def _part_pads(fp, copper, notes):
    """[PadShape] of a footprint in its library frame with front-side layer names."""
    from haslam.place.legalize import hole_shape, pad_shape
    n = len(copper)
    out = []
    for p in fp.pads:
        if p.kind == "np_thru_hole" or (p.drill and not _copper_layers(p.layers, copper)):
            h = hole_shape(p) if p.drill else None
            if h is None or h.is_empty:
                continue
            out.append(PadShape(fp.ref, p.number, "", h, (ALL,), drill=float(p.drill),
                                clearance=float(p.clearance or 0.0)))
            continue
        lays = _copper_layers(p.layers, copper)
        if not lays:
            continue                    # paste/mask-only apertures carry no copper
        try:
            g = _poly(pad_shape(p))
        except Exception as e:          # noqa: BLE001 - an odd pad degrades to its bounding square
            notes.append(f"{fp.ref}.{p.number}: pad shape failed ({type(e).__name__}); used a square")
            g = None
        if g is None:
            w = max(p.size or (0.2, 0.2)) or 0.2
            g = Point(p.lx, p.ly).buffer(w / 2, cap_style="square")
        if p.drill and p.kind == "thru_hole":
            layers = (ALL,)
        else:
            if fp.side == "B":          # the file names the layers at the part's side; the Body wants the front's
                lays = [transform.flip_layer(l, n) for l in lays]
            layers = tuple(l for l in copper if l in lays)
        if p.layer_shapes:
            notes.append(f"{fp.ref}.{p.number}: padstack per-layer shapes; the default shape is used on all layers")
        out.append(PadShape(fp.ref, p.number, p.net or "", g, layers, drill=float(p.drill or 0.0),
                            clearance=float(p.clearance or 0.0)))
    return out + _part_graphics(fp, out, copper, notes)


def _part_graphics(fp, pads, copper, notes):
    """A footprint's copper graphics (logos, printed antennas, copper shapes) as unnumbered lands. KiCad gives them no
    net, so they keep every net away; one that touches pads of one net is that net's copper. One that joins pads of
    several nets (a net tie) would wall the tie's own pads in: left out, with a note."""
    out = []
    for ly in ("F.Cu", "B.Cu"):              # the library frame's layers, the body's
        if ly not in copper:
            continue
        for g in (fp.graphics or {}).get(ly, ()):
            g = _poly(g)
            if g is None:
                continue
            nets = {p.net for p in pads if (p.through or ly in p.layers) and p.shape.intersects(g)}
            if len(nets) > 1:
                notes.append(f"{fp.ref}: copper graphic on {ly} joins pads of {len(nets)} nets; left out")
                continue
            out.append(PadShape(fp.ref, "", next(iter(nets), ""), g, (ly,)))
    return out


def _part_keepouts(fp, areas, copper):
    """Body.keepouts of a movable footprint from the rule areas it owns (haslam.board Keepout, at the file's pose)."""
    from haslam.place.problem import geom_to_lib
    out = []
    for g, lays, kinds in areas:
        if fp.side == "B":
            lays = tuple(transform.flip_layer(ly, len(copper)) for ly in lays)
        out.append((geom_to_lib(g, fp.x, fp.y, fp.rot, fp.side), lays, kinds))
    return out


def _rule_area(k, copper):
    """(polygon, copper layers, kinds) of a rule area, None when it keeps nothing out of a copper layer."""
    what = {w for w, on in (("tracks", k.tracks), ("vias", k.vias), ("footprints", k.footprints),
                            ("pads", k.pads), ("pours", k.copperpour)) if on}
    g = _poly(k.outline)
    if g is None or not what:
        return None
    return g, tuple(l for l in (k.layers or []) if l in copper) or tuple(copper), what


def _part_outline(fp, pads, notes):
    polys = list(fp.courtyard) or list(fp.body)
    g = _poly(unary_union(polys)) if polys else None
    if g is None:
        shapes = [p.shape for p in pads]
        if shapes:
            g = unary_union(shapes).convex_hull.buffer(0.25, join_style="mitre")
            notes.append(f"{fp.ref}: no courtyard or body; outline = pad hull + 0.25 mm")
    elif not fp.courtyard:
        notes.append(f"{fp.ref}: no courtyard; outline from the body extent")
    return g


def _is_through(fp, pads):
    return "through_hole" in (fp.attrs or []) or any(p.through for p in pads)


def _intent_doc(intent):
    if intent is None or isinstance(intent, dict):
        return intent
    from haslam.intent import facts as F
    return F.load_doc(intent)


def _currents(board, path, intent, notes, pad_out=None):
    """{net: A} of the DC plan the physics scores (positive pad currents summed per net); {} when unknown.
    `pad_out`: a dict filled with the plan's per-pad currents {"REF.NUM": A, positive into the copper}."""
    try:
        from haslam.excite import dc as DC
        from haslam.excite.beliefs import board_facts
        from haslam.route import power_copper as PC
        doc = _intent_doc(intent)
        facts = board_facts(doc if doc is not None else PC._operating(path), str(path))
        inj = DC.planned_injections(board, facts) or {}
    except Exception as e:              # noqa: BLE001 - no plan: class widths
        notes.append(f"currents: DC plan unavailable ({type(e).__name__}: {str(e)[:80]}); class widths only")
        return {}
    if pad_out is not None:
        pad_out.update({k: float(v) for k, v in inj.items()})
    net_of = {f"{f.ref}.{q.number}": q.net for f in board.footprints for q in f.pads if q.net}
    amps = {}
    for tok, a in inj.items():
        if a > 0 and net_of.get(tok):
            amps[net_of[tok]] = amps.get(net_of[tok], 0.0) + a
    return amps


def _brief_tensions(board, notes):
    """{net: tension} from the circuit brief: hot-loop, decoupling and crystal nets HOT, ground and rails
    SUPPLY, the rest SIGNAL. None when the brief does not build."""
    try:
        from haslam.place.stubs import make_brief
        brief, _src = make_brief(board)
    except Exception as e:              # noqa: BLE001 - no brief: every net 1.0
        notes.append(f"tension: circuit brief failed ({type(e).__name__}: {str(e)[:80]}); all nets 1.0")
        return None, {}
    roles = {n: (r or {}).get("role") for n, r in (brief.get("nets") or {}).items()}
    by_uuid = {f.uuid: f for f in board.footprints}
    hot = set()

    def pin_nets(entry):
        """Nets of [uuid, pin or [pins]] entries."""
        if not (isinstance(entry, (list, tuple)) and len(entry) >= 2 and isinstance(entry[0], str)):
            return set()
        fp = by_uuid.get(entry[0])
        if fp is None:
            return set()
        pins = entry[1] if isinstance(entry[1], list) else [entry[1]]
        return {q.net for q in fp.pads if q.number in map(str, pins) and q.net}

    for s in brief.get("structures") or []:
        if s.get("kind") not in HOT_KINDS:
            continue
        for k in ("rail", "sw", "net"):
            if isinstance(s.get(k), str):
                hot.add(s[k])
        for k in ("nets",):
            hot.update(x for x in s.get(k) or [] if isinstance(x, str))
        for e in s.get("loop") or []:
            hot |= pin_nets(e)
        if s.get("kind") in ("crystal", "oscillator"):
            # every net of the resonator and its load caps but ground
            for k in ("crystal", "part", "load_caps", "load_caps_xin", "load_caps_xout", "caps"):
                v = s.get(k)
                for u in (v if isinstance(v, list) else [v]):
                    fp = by_uuid.get(u) if isinstance(u, str) else None
                    if fp is not None:
                        hot.update(q.net for q in fp.pads if q.net)
    out = {}
    for n in board.nets:
        r = roles.get(n)
        if r == "ground":
            out[n] = SUPPLY_TENSION
        elif n in hot or r == "switch_node":
            out[n] = HOT_TENSION
        elif r == "rail":
            out[n] = SUPPLY_TENSION
        else:
            out[n] = SIGNAL_TENSION
    return brief, out


def _outline(board, notes):
    polys = [p for p in board.outline if p is not None and not p.is_empty]
    if not polys:
        notes.append("no Edge.Cuts outline; using the footprints' bounding box + 5 mm")
        pts = [(q.x, q.y) for f in board.footprints for q in f.pads] or [(0, 0), (50, 50)]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return Polygon.from_bounds(min(xs) - 5, min(ys) - 5, max(xs) + 5, max(ys) + 5)
    u = unary_union(polys)
    if isinstance(u, Polygon):
        return u
    big = max(u.geoms, key=lambda g: g.area)
    notes.append(f"outline has {len(u.geoms)} separate pieces; kept the largest ({big.area:.0f} mm2)")
    return big


def _load_modules(modules):
    if modules is None:
        return []
    if isinstance(modules, (str, Path)):
        d = json.loads(Path(modules).read_text())
        return d.get("modules", d) if isinstance(d, dict) else d
    return list(modules)


def _track_limits(board, path):
    """net -> (min width, max width or None, clearance) of its tracks as the board's rules resolve them
    (haslam.route.legal_via), for copper a module draws before the nets' specs exist (its escapes); None without
    rules."""
    if board.rules is None:
        return None
    from haslam.route.legal_via import BoardVias
    lv = BoardVias.of(board, path)

    def limits(net):
        _w, lo, hi = lv.track(net)
        return lo, hi, lv.clearance(net)
    return limits


def _module_body(m, parts, copper_names, notes, net_refs=None, limits=None):
    """One Body from a module spec and the plain bodies of its parts (library frame, keyed by ref)."""
    n = len(copper_names)
    name = m.get("name") or "module"
    pads, outlines, areas, poses, both = [], [], [], {}, False
    for ref, pose in (m.get("parts") or {}).items():
        pb = parts.get(ref)
        if pb is None:
            notes.append(f"module {name}: part {ref} not on the board (or already in another module); skipped")
            continue
        lx, ly, lrot = (float(v) for v in pose[:3])
        lside = pose[3] if len(pose) > 3 else "F"
        aff = transform.affine(lx, ly, lrot, lside)
        for p in pb.pads:
            lays = p.layers if (ALL in p.layers or lside == "F") else tuple(
                l for l in copper_names if l in {transform.flip_layer(x, n) for x in p.layers})
            pads.append(dataclasses.replace(p, shape=affinity.affine_transform(p.shape, aff), layers=lays))
        for g, lays, kinds in pb.keepouts:
            areas.append((affinity.affine_transform(g, aff), lays if lside == "F" else
                          tuple(transform.flip_layer(x, n) for x in lays), kinds))
        if pb.outline is not None:
            outlines.append(affinity.affine_transform(pb.outline, aff))
        poses[ref] = (lx, ly, lrot, lside)
        both = both or pb.both_sides
    cu = []
    for c in m.get("copper") or []:
        # a stage's copper keeps its holes and its zone priority (haslam.elastic.stages); plain module copper as before
        staged = c.get("priority") is not None
        g = _poly(Polygon(c["outline"], [h for h in c.get("holes") or [] if len(h) >= 3] if staged else None))
        if g is not None:
            cu.append(Copper(c.get("net", ""), g, tuple(c.get("layers") or ()),
                             priority=int(c["priority"]) if staged else None))
    vias = []
    for v in m.get("vias") or []:
        cu.append(Copper(v.get("net", ""), Point(v["x"], v["y"]).buffer(float(v["size"]) / 2, quad_segs=16), (ALL,)))
        vias.append(ViaSite(v.get("net", ""), float(v["x"]), float(v["y"]), float(v["size"]), float(v["drill"])))
    u = unary_union(outlines + [c.shape for c in cu])
    outline = u if isinstance(u, Polygon) else (u.convex_hull if not u.is_empty else None)
    ang = m.get("angles")
    b = Body(name, tuple(poses), pads, outline, copper=cu, part_poses=poses,
             angles=tuple(float(a) for a in ang) if ang else None, both_sides=both, keepouts=areas)
    b.module_vias = vias         # model.Copper has no drill: the writer reads the vias' sizes from here
    if m.get("ports") or m.get("keep") or m.get("cells"):
        from . import stages
        stages.attach(b, m, copper_names, notes, net_refs=net_refs, limits=limits)
    return b


def anchored(fp) -> bool:
    """A footprint no placement may move: locked by the designer, or carrying Edge.Cuts (a slot, notch or card edge
    drawn by the footprint is part of the board outline). haslambench's scorer holds the same set fixed
    (pcbnew_ops._anchored) and so do haslam's placers (place.barriers)."""
    return bool(fp.locked or fp.edge_cuts)


POSE_TOL = 1e-6      # mm and degrees: a pose kept within this is the same pose


def _pin_module(mb, held) -> bool:
    """Fix module body `mb` at the pose that puts its anchored members (`held`: ref -> their plain Body at the
    file pose) where they are. False when no one pose does that for all of them."""
    ref, pb = next(iter(held.items()))
    lx, ly, lrot, lside = mb.part_poses[ref]
    side = pb.side if lside == "F" else ("B" if pb.side == "F" else "F")
    mb.side, mb.x, mb.y = side, 0.0, 0.0
    mb.theta = (pb.theta - lrot if side == "F" else pb.theta + lrot) % 360.0
    (ox, oy), = mb.to_board([(lx, ly)])
    mb.x, mb.y = pb.x - float(ox), pb.y - float(oy)
    for r, q in held.items():
        x, y, rot, s = mb.part_pose(r)
        if s != q.side or abs(x - q.x) > POSE_TOL or abs(y - q.y) > POSE_TOL or \
                abs((rot - q.theta + 180.0) % 360.0 - 180.0) > POSE_TOL:
            return False
    mb.fixed = True
    return True


def load(path, modules=None, intent=None, ground_vias="none", optimization=None) -> Design:
    """The Design of an unplaced board (see the module docstring). `modules`: a JSON path or list of module
    specs; `intent`: a haslam.intent/1 path or dict (default: the board's own intent file); `ground_vias`:
    'auto' | 'all' | 'none', which pads of poured nets get a via slot on their part."""
    path = str(path)
    notes = []
    board = load_board(path, rules=True)
    copper = list(board.stackup.copper) if board.stackup and board.stackup.copper else \
        [l for l, t in (board.layers or {}).items() if l.endswith(".Cu")] or ["F.Cu", "B.Cu"]
    rules = board.rules
    if rules is None:
        notes.append("no rules; KiCad defaults assumed")
    outline = _outline(board, notes)
    cx, cy = outline.centroid.x, outline.centroid.y
    if board.tracks or board.vias:
        notes.append(f"ignored existing routing: {len(board.tracks)} tracks, {len(board.vias)} vias")

    # rule areas: a movable footprint's own move with it (Body.keepouts), the others are walls
    keepouts, carried = [], {}
    fp_owner = {fp.uuid: fp for fp in board.footprints}
    for k in board.keepouts:
        area = _rule_area(k, copper)
        if area is None:
            continue                    # a placement rule area keeps nothing out
        if k.footprint and k.footprint in fp_owner and not anchored(fp_owner[k.footprint]):
            carried.setdefault(k.footprint, []).append(area)
        else:
            keepouts.append(area)

    # plain bodies, keyed by a unique reference
    plain, uuids, locked = {}, {}, set()
    for fp in board.footprints:
        ref = fp.ref or "REF"
        if ref in plain:
            k = 2
            while f"{ref}#{k}" in plain:
                k += 1
            notes.append(f"duplicate reference {ref}: second one named {ref}#{k}")
            ref = f"{ref}#{k}"
        pads = _part_pads(fp, copper, notes)
        for p in pads:
            p.ref = ref
        ol = _part_outline(fp, pads, notes)
        if ol is None:
            notes.append(f"{ref}: no pads, courtyard or body; not a body (left where it is)")
            continue
        if not fp.pads:
            notes.append(f"{ref}: footprint without pads (an outline-only obstacle)")
        b = Body(ref, (ref,), pads, ol, part_poses={ref: (0.0, 0.0, 0.0, "F")}, both_sides=_is_through(fp, pads),
                 keepouts=_part_keepouts(fp, carried.get(fp.uuid, ()), copper))
        if anchored(fp):
            b.x, b.y, b.theta, b.side, b.fixed = float(fp.x), float(fp.y), float(fp.rot), fp.side, True
            locked.add(ref)
        else:
            b.x, b.y, b.theta, b.side = cx, cy, 0.0, fp.side
        plain[ref] = b
        uuids[ref] = fp.uuid

    bodies = []
    taken = set()
    specs = _load_modules(modules)
    net_refs = {}                 # net -> the parts with a pad on it (a stage module's interface: haslam.elastic.stages)
    limits = _track_limits(board, path) if specs else None
    if specs:
        for r, pb in plain.items():
            for p in pb.pads:
                if p.net:
                    net_refs.setdefault(p.net, set()).add(r)
    for m in specs:
        avail = {r: plain[r] for r in (m.get("parts") or {}) if r in plain and r not in taken}
        mb = _module_body(m, avail, copper, notes, net_refs=net_refs, limits=limits)
        if not mb.refs:
            notes.append(f"module {mb.name}: no parts; skipped")
            continue
        held = sorted(locked & set(mb.refs))
        if held:
            # an anchored part may not move, so its module may not either: pinned where that part sits, or, when
            # the module's frame cannot put every anchored member at its own pose, not used (parts stay plain)
            if not _pin_module(mb, {r: plain[r] for r in held}):
                notes.append(f"module {mb.name}: anchored parts {held} do not sit at the module's relative poses; "
                             f"module not used")
                continue
            notes.append(f"module {mb.name}: anchored parts {held}: the module is fixed where they sit")
        else:
            mb.x, mb.y = cx, cy
        taken |= set(mb.refs)
        bodies.append(mb)
    bodies += [b for r, b in plain.items() if r not in taken]

    # nets
    brief, tension = _brief_tensions(board, notes)
    pad_currents = {}
    amps = _currents(board, path, intent, notes, pad_currents)
    ncs = rules.netclasses if rules else {}
    default = ncs.get("Default")
    track_min = (rules.track_min if rules and rules.track_min else 0.0) or 0.15
    zone_nets = {z.net for z in board.zones if z.net and not z.footprint}
    pins = {}
    for bi, b in enumerate(bodies):
        # a stage module's nets with a port, or joined to their pour by its own vias, are reached at the port only: its
        # other pads of the net are joined by its copper already (haslam.elastic.stages)
        closed = getattr(b, "port_closed", None) or ()
        for pi, p in enumerate(b.pads):
            if p.net and pi not in closed:
                pins.setdefault(p.net, []).append((bi, pi))
    from . import power
    from haslam.route.power_copper import _operating
    from haslam.excite.beliefs import board_facts
    try:
        operating = board_facts(_intent_doc(intent) if intent is not None else _operating(path), path)
    except (OSError, ValueError, TypeError) as exc:
        notes.append(f"part currents unavailable: {exc}")
        operating = {}
    policy = power.currents(board, brief, operating, optimization, amps, pad_currents, notes)
    from haslam.route.electrical import loads
    from haslam.physics import operating_copper
    declared = loads(path)
    specs = policy["nets"] if policy else {}
    tcu = board.stackup.cu_thickness if board.stackup else []
    thickness = min(tcu[0], tcu[-1]) if tcu else 0.035
    nets = {}
    for name, plist in pins.items():
        bn = board.nets.get(name)
        nc = ncs.get(bn.netclass if bn else "Default") or default

        def get(attr, fallback):
            v = getattr(nc, attr, None) if nc is not None else None
            if v is None and default is not None:
                v = getattr(default, attr, None)
            return float(v) if v is not None else fallback
        width = get("track_width", 0.25)
        a = float(amps.get(name, 0.0))
        width = max(width, track_min)
        nets[name] = NetSpec(name, width=width, clearance=get("clearance", 0.2), neck=min(track_min, width),
                             tension=tension.get(name, SIGNAL_TENSION), plane=name in zone_nets, pins=plist,
                             current=a, via_size=get("via_diameter", 0.6), via_drill=get("via_drill", 0.3),
                             copper_mm=thickness, power_limits=specs.get(name), seed_width=width)
        if name in declared and name not in specs:
            nets[name].reserve_mm = operating_copper.target({}, declared[name], thickness, 0.)
        if a > 0:
            ns = nets[name]
            ns.width = max(width, power.target(ns))

    single = sorted(n for n, s in nets.items() if len(s.pins) < 2)
    if single:
        notes.append(f"{len(single)} nets with one pad (kept, nothing to route): {', '.join(single[:4])}"
                     f"{' ...' if len(single) > 4 else ''}")

    # pours: every board zone of a net, clipped to the board. A layer with a pour belongs to that pour's net
    # (the planner joins the net's pads to it); two nets pouring one layer: the larger area keeps the layer
    pours, poured, pour_rules = [], {}, {}
    for z in board.zones:
        if not z.net or z.footprint or z.outline is None:
            continue
        for layer in z.layers or []:
            # the pour's own settings: its clearance to other nets can exceed the classes' (solar-small: 0.5 mm),
            # and a thermal pad needs room for its spokes
            pour_rules[(z.net, layer)] = dict(name=z.name, clearance=float(z.clearance or 0.0),
                                              min_thickness=float(z.min_thickness or 0.0), connect=z.connect,
                                              priority=int(z.priority or 0))
        clip = z.outline.intersection(outline) if z.outline.is_valid else z.outline.buffer(0).intersection(outline)
        for layer in z.layers or []:
            if layer not in copper:
                continue
            for g in getattr(clip, "geoms", [clip]):
                if isinstance(g, Polygon) and not g.is_empty:
                    pours.append((z.net, layer, g))
                    poured.setdefault(layer, {}).setdefault(z.net, 0.0)
                    poured[layer][z.net] += g.area
    plane_layers = {}
    for layer in copper:
        areas = poured.get(layer)
        if not areas:
            continue
        net = max(areas, key=areas.get)
        plane_layers[layer] = net
        if len(areas) > 1:
            notes.append(f"{layer}: pours of {', '.join(f'{n} {a:.0f} mm2' for n, a in sorted(areas.items()))}; "
                         f"plane layer of {net} (largest)")
        share = areas[net] / max(outline.area, 1e-9)
        if share < PLANE_SHARE:
            notes.append(f"{layer}: {net} pour covers {share:.0%} of the board (a partial plane: see design.pours)")

    from haslam.place.problem import COURTYARD_LEVEL_C_SHRINK, drawn_copper, fixed_text
    drawn = [(g, net, ly) for ly, g, net in drawn_copper(board)] + \
        [(g, net, ("F.Cu", "B.Cu")[side]) for side, g, net in fixed_text(board)]
    d = Design(bodies=bodies, nets=nets, outline=outline, layers=copper, plane_layers=plane_layers,
               edge_clearance=float(rules.edge_clearance) if rules and rules.edge_clearance else 0.3,
               min_clearance=float(rules.clearance) if rules and rules.clearance else 0.15,
               min_width=track_min, keepouts=keepouts, source=path,
               board_copper=[(q, net, ly) for g, net, ly in drawn if ly in copper for q in _pieces(g)],
               max_error=float(getattr(rules, "max_error", 0.0) or 0.005),
               # as the placer's default profile (Problem._severities): a waived check keeps IPC Level C courtyards
               courtyard_shrink=COURTYARD_LEVEL_C_SHRINK if rules and rules.severity("courtyards_overlap") != "error" else 0.0,
               uuids={r: uuids[r] for b in bodies for r in b.refs if r in uuids})
    d.notes = notes
    d.brief = brief
    d.pours = pours
    d.pour_rules = pour_rules
    d.pad_currents = pad_currents
    d.power_policy = policy
    if board.stackup:
        d.board_thickness = board.stackup.thickness
    for n in specs:
        if n not in nets:
            raise ValueError(f"No routable pads for power net {n}")
        ns = nets[n]
        if len(ns.pins) == 2:
            ns.width = max(ns.width, power.target(ns, math.dist(*(d.pad_point(*p) for p in ns.pins))))
    _attach_rules(d, board, path, notes)
    d.ground_slots = []
    if ground_vias not in (None, False, "none"):
        add_ground_slots(d, "all" if ground_vias == "all" else "auto")
    return d


# ----------------------------------------------------------------------------------------------- rules
def _rule_info(board, copper):
    """The rules input haslam.route.constraints.rule_board takes, from the board model (haslam.route.legal_via)."""
    from haslam.route.legal_via import rule_info
    return rule_info(board, copper)


R_EDGE = dict(type="Graphic", copper=False, connected=False, layer="Edge.Cuts", layers=["Edge.Cuts"])


def _items(info, net, layer):
    """A track and an SMD pad of `net` on `layer` as rule items (pads may match Type == 'Pad' rules)."""
    from haslam.route.constraints import net_item
    nc = info["nets"].get(net, {}).get("netclass", "Default")
    pad = dict(type="Pad", net=net, netclass=nc, constituents=nc.split(","), copper=True, connected=True,
               pad_type="SMD", fab_property="None", ref=None, lib=None, drilled=False, plated=True,
               override=None, local=None, layers=[layer])
    return [net_item(info, net, "track", layer), pad]


def _legal_vias(d, board, path, info, rb, notes):
    """Every net's via and track width as the board's rules allow them (haslam.route.legal_via, the resolvers of the
    default flow's routing plan): its class via where legal, else the smallest legal via no smaller than it; widths
    inside the resolved [min, max]. Every stage that
    lays a via of a net (plan, realise, negotiate, grounds, power, warm start) takes NetSpec.via_size/via_drill;
    a replaced class via is noted once per class (and among the report's hazards)."""
    from haslam.route.legal_via import BoardVias
    vias = BoardVias(board, path, info=info, rb=rb)
    for name, ns in d.nets.items():
        ns.via_size, ns.via_drill = vias.via(name, (ns.via_size, ns.via_drill))
        ns.via_min = vias.smallest(name)
        # tracks too: never under the resolved minimum width (custom rules included) nor over a maximum; the neck
        # (the narrowest stretch into a pad) never under the minimum either
        _w, lo, hi = vias.track(name, opt=ns.seed_width or ns.width)
        for k in ("width", "seed_width"):
            v = max(getattr(ns, k), lo)
            setattr(ns, k, max(hi, lo) if hi is not None and v > hi else v)
        ns.neck = min(max(ns.neck, lo), ns.width)
    notes.extend(f"rules: {m}" for m in vias.notes)


def _attach_rules(d, board, path, notes):
    """design.pair_clearance(a, b), design.hole_clearance and design.hole_rules from KiCad's rule resolution
    as haslam's router ports it (haslam.route.rules via constraints.rule_board): board minimums, net classes
    and the custom .kicad_dru rules, with the project's ignored checks."""
    fallback = lambda a, b: max([d.nets[n].clearance for n in (a, b) if n in d.nets] or [d.min_clearance])  # noqa: E731
    d.pair_clearance, d.hole_clearance, d.hole_rules, d.rule_board = fallback, 0.0, {}, None
    try:
        from haslam.route import constraints as C
        from haslam.route import rules as R
        info = _rule_info(board, d.layers)
        rb = C.rule_board(info, path)
    except Exception as e:      # noqa: BLE001 - no rule engine: class clearances only
        notes.append(f"rules: resolution failed ({type(e).__name__}: {str(e)[:80]}); pair_clearance = class max")
        d.hole_clearance = float(board.rules.hole_clearance or 0.0) if board.rules else 0.0
        return
    d.rule_board = rb
    _legal_vias(d, board, path, info, rb, notes)
    cache = {}
    # Speed: a big board carries hundreds of custom rules (liion-balancer 341); resolving all of them for every
    # pair cost ~0.1 s a pair. Two exact reductions, both dropping only rules that cannot match the pair (a rule
    # that does not match cannot win, so KiCad's order and "a custom winner is final" are kept):
    # 1. a rule whose condition is nothing but NetName == 'literal' tests (&&, ||) matches only nets it names;
    #    when it tests both A and B, only pairs of named nets;
    # 2. a custom rule that names no net depends on the items' classes only: it is tested once per class pair.
    # Only rules with a clearance constraint can decide a clearance.
    clr = [i for i, r in enumerate(rb.rules) if any(c.type == "clearance" for c in r.constraints)]
    implicit, both, one, generic = [], [], {}, []
    for i in clr:
        r = rb.rules[i]
        if r.source != "custom":
            implicit.append(i)
            continue
        text = r.text or ""
        names = re.findall(r"[AB]\.NetName\s*==\s*'([^']*)'", text)
        rest = re.sub(r"[AB]\.NetName\s*==\s*'[^']*'|&&|\|\||[()\s]", "", text)
        if not names or rest or any(c in n for n in names for c in "*?"):
            generic.append(i)
        elif "A.NetName" in text and "B.NetName" in text:
            both.append((i, set(names)))
        else:
            for n in set(names):
                one.setdefault(n, []).append(i)
    by_class = not any("netname" in (rb.rules[i].text or "").lower() for i in generic)
    layers_for_pairs = d.layers if any(rb.rules[i].layers is not None for i in clr) else d.layers[:1]
    class_rules, always = {}, {}

    # a pad item matters only when some clearance rule can tell pads from tracks; a second (geometric) pass only
    # when some rule depends on areas or courtyards
    texts = " ".join((rb.rules[i].text or "") for i in clr).lower()
    kinds = 2 if re.search(r"\.type\b|pad_type|isplated|fabrication_property|hole_size|pad_shape", texts) else 1
    geo_passes = (False, True) if any(f in texts for f in R.GEOMETRIC) or rb.unsupported else (False,)

    def combos(a, b):
        return [(ia, ib, layer) for layer in layers_for_pairs
                for ia in items_of(a, layer)[:kinds] for ib in items_of(b, layer)[:kinds]]

    # Memoised condition evaluation. The rule items here differ only in type, net class, layer and net name, so a
    # condition subtree's value depends only on those fields of the sides it reads: long ORs of one-sided tests
    # (A.hasNetclass('X') || ...) are computed once per class, footprint tests (memberOfFootprint) once at all.
    VARY_PROPS = {"type", "netclass", "net", "netname", "layer"}
    VARY_CALLS = {"hasnetclass", "hasexactnetclass", "existsonlayer", "indiffpair", "iscoupleddiffpair", "isplated",
                  "ismicrovia", "isblindvia", "isburiedvia", "isblindburiedvia"}
    NET_CALLS = {"indiffpair", "iscoupleddiffpair"}
    memo, deps, items, sigs = {}, {}, {}, {}

    def dep(node):
        """(sides whose varying fields the subtree reads, whether it reads net names)."""
        v = deps.get(id(node))
        if v is None:
            k = node[0]
            if k == "prop":
                w = str(node[1]).upper()
                attr = str(node[2]).lower().replace(" ", "_")
                v = (frozenset(w) if attr in VARY_PROPS else frozenset(), attr in ("net", "netname"))
            elif k == "call":
                w, fn = str(node[1]).upper(), str(node[2]).lower()
                v = (frozenset(w) & {"A", "B"} if fn in VARY_CALLS else frozenset(), fn in NET_CALLS)
            elif k in ("num", "str", "null"):
                v = (frozenset(), False)
            else:
                kids = [dep(c) for c in node[1:] if isinstance(c, tuple)]
                v = (frozenset().union(*[x[0] for x in kids]) if kids else frozenset(), any(x[1] for x in kids))
            deps[id(node)] = v
        return v

    def items_of(net, layer):
        v = items.get((net, layer))
        if v is None:
            v = items[(net, layer)] = _items(info, net, layer)
            for it in v:
                sigs[id(it)] = ((it["type"], it["netclass"], layer), net)
        return v

    def sig(item, with_net):
        s_ = sigs.get(id(item))
        if s_ is None:
            return tuple(sorted((k, tuple(x) if isinstance(x, list) else x) for k, x in item.items()))
        return s_ if with_net else s_[0]

    def ev(node, ctx):
        k = node[0]
        if k not in ("and", "or", "not"):
            return R.ev(node, ctx)
        sd, with_net = dep(node)
        key = (id(node), sig(ctx.a, with_net) if "A" in sd else None,
               sig(ctx.b, with_net) if "B" in sd and ctx.b is not None else None, ctx.layer, ctx.geometric)
        v = memo.get(key)
        if v is None:
            if k == "not":
                v = 0.0 if R.truth(ev(node[1], ctx)) else 1.0
            elif k == "and":
                v = 1.0 if R.truth(ev(node[1], ctx)) and R.truth(ev(node[2], ctx)) else 0.0
            else:
                v = 1.0 if R.truth(ev(node[1], ctx)) or R.truth(ev(node[2], ctx)) else 0.0
            memo[key] = v
        return v

    def cond(r, ia, ib, layer, geo):
        try:
            return any(R.truth(ev(r.condition, R.Ctx(x, y, layer, "clearance", geo, rb))) for x, y in ((ia, ib), (ib, ia)))
        except KeyError:
            return geo          # a function the port does not model: as rules._cond, only on the strict pass

    def can_match(i, cs):
        r = rb.rules[i]
        return any(R._matches_layer(r, layer) and (r.condition is None or any(
            cond(r, ia, ib, layer, geo) for geo in geo_passes)) for ia, ib, layer in cs)

    def pair_clearance(a, b):
        """Clearance (mm) KiCad requires between copper of nets a and b: the strictest over the copper layers and
        over track/pad items (custom rules may name either), never below the two classes' clearances."""
        key = (a, b) if a <= b else (b, a)
        v = cache.get(key)
        if v is not None:
            return v
        cs = combos(a, b)
        if by_class:
            ca, cb = (info["nets"].get(n, {}).get("netclass", "Default") for n in (a, b))
            ck = (min(ca, cb), max(ca, cb))
            gen = class_rules.get(ck)
            if gen is None:
                gen = class_rules[ck] = [i for i in generic if can_match(i, cs)]
        else:
            gen = generic
        named = set(one.get(a, ())) | set(one.get(b, ())) | {i for i, ns in both if a in ns and b in ns}
        idx = sorted(set(implicit) | set(gen) | named)
        v = fallback(a, b)
        for ia, ib, layer in cs:
            # decide each custom condition with the memoised evaluator; the port then resolves order, severity
            # and floors (strictest) over rules that are known to match (condition dropped) or not
            rules = []
            for i in idx:
                r = rb.rules[i]
                if r.source != "custom" or r.condition is None:
                    rules.append(r)
                    continue
                m0 = cond(r, ia, ib, layer, False)
                m1 = cond(r, ia, ib, layer, True) if len(geo_passes) > 1 else m0
                if m0 and m1:
                    rules.append(always.setdefault(i, dataclasses.replace(r, condition=None)))
                elif m0 or m1:
                    rules.append(r)         # differs between the passes: let the port decide each pass
            sub = copy.copy(rb)
            sub.rules = rules
            v = max(v, R.strictest(sub, "clearance", ia, ib, layer).min or 0.0)
        cache[key] = v
        return v

    d.pair_clearance = pair_clearance
    L = d.layers[0]
    trk = C.net_item(info, "", "track", L)
    via = C.net_item(info, "", "via", L)
    pth = dict(type="Pad", net="", netclass="Default", constituents=["Default"], copper=True, connected=True,
               pad_type="Through-hole", fab_property="None", ref=None, lib=None, drilled=True, plated=True,
               override=None, local=None, layers=list(d.layers))
    npth = dict(pth, pad_type="NPTH, mechanical", plated=False, copper=False)
    m = lambda ct, a, b=None, layer=L: R.strictest(rb, ct, a, b, layer).min or 0.0   # noqa: E731
    d.hole_rules = dict(
        hole_clearance_via=m("hole_clearance", trk, via),         # copper of another net to a via's hole
        hole_clearance_pth=m("hole_clearance", trk, pth),         # ... to a plated pad's hole
        hole_clearance_npth=m("hole_clearance", trk, npth),
        hole_to_hole_via=m("hole_to_hole", via, via, None),
        hole_to_hole_pad=m("hole_to_hole", pth, pth, None),
        annular_via=m("annular_width", via), annular_pth=m("annular_width", pth),
        via_diameter_min=m("via_diameter", via), via_drill_min=m("hole_size", via),
        edge_clearance=m("edge_clearance", trk, dict(R_EDGE)),
    )
    d.hole_clearance = max(d.hole_rules["hole_clearance_via"], d.hole_rules["hole_clearance_pth"])
    if rb.dru_rejected:
        notes.append(f"rules: KiCad drops the .kicad_dru ({rb.dru_rejected}); net-class and board rules only")
    for e in rb.errors:
        notes.append(f"rules: condition not compiled (never matches): {e}")
    geo = sorted(r.name for r in rb.rules if r.source == "custom" and r.text
                 and any(f in r.text.lower() for f in R.GEOMETRIC))
    if geo:
        notes.append(f"rules: {len(geo)} custom rules depend on areas/courtyards, taken as applying everywhere "
                     f"when stricter: {', '.join(geo[:4])}{' ...' if len(geo) > 4 else ''}")
    # conditions the port cannot decide before routing: per-item properties the generic items here lack
    # (a footprint, a sheet, a group) or functions it does not model
    vague = sorted(r.name for r in rb.rules if r.source == "custom" and r.text and re.search(
        r"memberof|fromto|getfield|\.(?:Reference|Parent|Library_Link|Pad_Type|Fabrication_Property)\b", r.text, re.I))
    if vague:
        notes.append(f"rules: {len(vague)} custom rules name footprints, sheets or pads; pair_clearance cannot "
                     f"evaluate them (a part's own pads): {', '.join(vague[:4])}{' ...' if len(vague) > 4 else ''}")
    per = [r for r in rb.rules if r.source == "custom" and any(
        c.type == "clearance" and (c.min or 0) > 0 for c in r.constraints)]
    if per:
        notes.append(f"rules: {len(per)} custom clearance rules resolved by design.pair_clearance")


# ----------------------------------------------------------------------------------------------- ground vias
SLOT_GAP = 0.2           # via ring to pad edge, mm: a mask web so the via does not wick the pad's solder
COURTYARD_EXCESS = 0.25  # keep-clear around the slot's via, as a courtyard has around its pads (IPC-7351 nominal)
SLOT_TURNS = (0, 45, -45, 90, -90, 135, -135, 180)   # candidate directions off the outward one, degrees
SLOT_STEPS = (0.0, 0.25, 0.5, 0.8)   # extra distance from the pad, mm, tried when no direction fits closer
SHARE_REACH = 1.0        # mm: a pin this close to a same-net pin with a slot (or to its via) shares that via
HOT_PART_KINDS = ("decap", "commutation_cell")
CAP_KEYS = ("caps", "hf_caps", "bulk_caps", "input_caps", "output_caps")


def _brief_parts(design):
    """(refs the brief calls ICs, refs of the capacitors of its decoupling and hot-loop structures)."""
    brief = getattr(design, "brief", None) or {}
    ref_of = {u: r for r, u in (design.uuids or {}).items()}
    ics, caps = set(), set()
    for u, p in (brief.get("parts") or {}).items():
        r = ref_of.get(u) or (p or {}).get("ref")
        if r and (p or {}).get("kind") == "ic":
            ics.add(r)
        role = str((p or {}).get("role") or "")
        if r and (p or {}).get("kind") == "capacitor" and ("decoupl" in role or "commutation" in role):
            caps.add(r)
    for st in brief.get("structures") or []:
        if st.get("kind") not in HOT_PART_KINDS:
            continue
        for k in CAP_KEYS:
            for u in st.get(k) or []:
                if isinstance(u, str) and ref_of.get(u):
                    caps.add(ref_of[u])
    return ics, caps


def _slot_in_keepout(body, layers, disc=None, strap=None):
    """Whether a slot's via (`disc`) or strap (on `layers`, local) enters a rule area its own footprint carries."""
    for g, lays, kinds in body.keepouts:
        if disc is not None and "vias" in kinds and g.intersects(disc):
            return True
        if strap is not None and "tracks" in kinds and (ALL in lays or set(lays) & set(layers)) and g.intersects(strap):
            return True
    return False


def _slot_place(design, body, pi, ns, taken):
    """(via centre local, size, drill, strap width) of a legal via slot beside pad `pi`, None when no candidate is
    legal against the part's own pads (other nets: copper clearance and the via hole's clearance), the slots
    already on the part (hole to hole) and the part's own rule areas."""
    hr = getattr(design, "hole_rules", None) or {}
    # the board's smallest class via: a ground net's class may ask for a power via (obd-solar: 1.94 mm) that fits
    # beside no fine-pitch pin, and one pin's return current is far below a small via's rating
    small = min(design.nets.values(), key=lambda n: (n.via_size, n.via_drill), default=ns)
    # both are legal vias (io._legal_vias), so the smaller of each keeps the ring; raised to this net's own minimums
    vmin = ns.via_min or (hr.get("via_diameter_min") or 0.0, hr.get("via_drill_min") or 0.0)
    size = max(min(ns.via_size, small.via_size), vmin[0])
    drill = max(min(ns.via_drill, small.via_drill), vmin[1])
    r = size / 2
    hc = hr.get("hole_clearance_via") or getattr(design, "hole_clearance", 0.0) or 0.0
    h2h = max(hr.get("hole_to_hole_via") or 0.0, hr.get("hole_to_hole_pad") or 0.0)
    pad = body.pads[pi]
    rr = np.asarray(pad.shape.minimum_rotated_rectangle.exterior.coords)[:3, :2]
    narrow = float(min(np.hypot(*(rr[1] - rr[0])), np.hypot(*(rr[2] - rr[1]))))
    # no wider than the pad: a strap wider than a fine-pitch pin reaches its neighbours
    sw = max(design.min_width, min(ns.width, size, narrow))
    pc = pad.shape.centroid
    c = np.array([pc.x, pc.y])
    others = [q for k, q in enumerate(body.pads) if k != pi]
    centre = body.outline.centroid if body.outline is not None else unary_union([q.shape for q in body.pads]).centroid
    out = c - np.array([centre.x, centre.y])
    if np.hypot(*out) < 1e-6:          # pad at the body centre (an exposed pad): leave along its longer side
        x0, y0, x1, y1 = pad.shape.bounds
        out = np.array([1.0, 0.0]) if (x1 - x0) >= (y1 - y0) else np.array([0.0, 1.0])
    a0 = math.atan2(out[1], out[0])
    ring = np.asarray(pad.shape.exterior.coords)[:, :2] - c
    pc_fn = getattr(design, "pair_clearance", None)
    best = None
    # a pad large enough to hold the via with its mask web (an exposed / thermal pad) takes it inside: the usual
    # thermal via, no strap
    policy = getattr(design, "power_policy", None) or {}
    # Keep priced in-pad options for the costed search, where they compete with off-pad alternatives. An exposed pad
    # (one large enough to get here) takes its thermal via by default; only an explicit via_in_pad false refuses it
    # (filled via-in-pad on small lands stays opt-in in the router's policy).
    allow_inside = ((ns.power_limits or {}).get("via_in_pad", policy.get("via_in_pad", True))
                    and not policy.get("price_per_via_in_pad"))
    allow_inside = allow_inside and not _slot_in_keepout(body, pad.layers, disc=pc.buffer(r))
    if allow_inside and pad.shape.area > 4 * math.pi * r * r and pad.shape.buffer(-(r + SLOT_GAP)).contains(pc) and all(
            float(np.hypot(*(c - t))) >= max(size, drill + h2h) for t in taken):
        return (float(c[0]), float(c[1])), size, drill, 0.0
    for k, (turn, step) in enumerate((t, s) for s in SLOT_STEPS for t in SLOT_TURNS):
        a = a0 + math.radians(turn)
        u = np.array([math.cos(a), math.sin(a)])
        ext = float((ring @ u).max())
        v = c + u * (ext + SLOT_GAP + r + step)
        vp = Point(*v)
        strap = LineString([tuple(c), tuple(v)]).buffer(sw / 2, cap_style="flat").difference(pad.shape)
        if _slot_in_keepout(body, pad.layers, vp.buffer(r), strap):
            continue
        margin = math.inf
        for q in others:
            if q.net == ns.name:
                if not q.through:
                    margin = min(margin, q.shape.distance(vp) - r - SLOT_GAP)
                continue
            clr = pc_fn(ns.name, q.net) if (pc_fn and q.net) else max(ns.clearance, design.min_clearance)
            need_cu = r + clr
            need_hole = drill / 2 + max(hc, (q.drill / 2 + h2h) if q.drill else 0.0)
            dv = q.shape.distance(vp)
            m = min(dv - need_cu, dv - need_hole)
            if not strap.is_empty:
                m = min(m, q.shape.distance(strap) - clr)
            margin = min(margin, m)
        for t in taken:
            margin = min(margin, float(np.hypot(*(v - t))) - max(size, drill + h2h))
        if margin < -1e-9:
            continue
        score = min(margin, 1.0) + float(u @ (out / np.hypot(*out))) - step
        if best is None or score > best[0] + 1e-9:
            best = (score, v)
    if best is None:
        # a pad large enough to hold the via (an exposed pad) takes it inside: the usual thermal via
        if allow_inside and pad.shape.buffer(-(r + SLOT_GAP)).contains(pc) and all(
                float(np.hypot(*(c - t))) >= max(size, drill + h2h) for t in taken):
            return (float(c[0]), float(c[1])), size, drill, 0.0
        return None
    return (float(best[1][0]), float(best[1][1])), size, drill, sw


def add_ground_slots(design, mode="auto", skip_layers=()):
    """Give each surface-mount pad of a poured net that needs one a via slot on its body (module docstring).
    Plain parts only: a module brings its own copper. `mode` 'auto' | 'all' | 'plane' (every such pad not on
    `skip_layers`, the plane layer that a pad on it reaches without a via). A pad within SHARE_REACH of a same-net
    pin's via shares it through a strap when the strap is legal (listed in the slot's `shares`); else it gets its
    own. Fills design.ground_slots; returns it."""
    from .model import Copper
    notes = design.notes if hasattr(design, "notes") else []
    pours = getattr(design, "pours", None) or []
    area = max(design.outline.area, 1e-9)
    share = {}
    for n, L, g in pours:
        share[(n, L)] = share.get((n, L), 0.0) + g.area / area
    ics, caps = _brief_parts(design) if mode == "auto" else (set(), set())
    slots = getattr(design, "ground_slots", None)
    if slots is None:
        slots = design.ground_slots = []
    skipped = []
    n_shared = 0
    for bi, b in enumerate(design.bodies):
        if len(b.refs) > 1 or getattr(b, "module_vias", None) is not None or getattr(b, "ghost", False):
            continue
        taken = [np.array(s["via"]) for s in getattr(b, "ground_slots", [])]
        for pi, p in enumerate(b.pads):
            ns = design.nets.get(p.net)
            if ns is None or not ns.plane or p.through or not p.layers or p.shape.is_empty:
                continue
            if skip_layers and set(design.pad_layers(b, p)) & set(skip_layers):
                continue        # on the plane layer: the pour reaches it without a via
            own = max((share.get((p.net, L), 0.0) for L in p.layers), default=0.0)
            # a pad on a layer its net pours only partly may land off the pour: it needs its own way down
            off_pour = own < PLANE_SHARE
            if mode == "auto" and not (off_pour or b.name in ics or b.name in caps):
                continue
            mine = [s for s in getattr(b, "ground_slots", []) if s["net"] == p.net]
            near = [s for s in mine if p.shape.distance(Point(*s["via"])) <= SHARE_REACH + s["size"] / 2
                    or p.shape.distance(b.pads[s["pad"]].shape) <= SHARE_REACH]
            if near and _share_strap(design, b, pi, near, notes):
                n_shared += 1
                continue        # a same-net neighbour pin's via serves this one: a via per pin would wall in the row
            got = _slot_place(design, b, pi, ns, taken)
            if got is None:
                skipped.append(f"{b.name}.{p.number}")
                continue
            (vx, vy), size, drill, sw = got
            disc = Point(vx, vy).buffer(size / 2, quad_segs=16)
            c = p.shape.centroid
            b.copper.append(Copper(p.net, disc, (ALL,)))
            idx = [len(b.copper) - 1]
            parts = [b.outline, Point(vx, vy).buffer(size / 2 + COURTYARD_EXCESS, quad_segs=8)]
            if sw > 0:
                strap = LineString([(c.x, c.y), (vx, vy)]).buffer(sw / 2, cap_style="flat")
                b.copper.append(Copper(p.net, strap, tuple(p.layers)))
                idx.append(len(b.copper) - 1)
                parts.append(strap)
            ol = unary_union([g for g in parts if g is not None])
            b.outline = ol if isinstance(ol, Polygon) else ol.convex_hull
            s = dict(body=bi, pad=pi, ref=b.name, number=p.number, net=p.net, via=(vx, vy), size=size,
                     drill=drill, strap_width=sw, copper=tuple(idx), shares=[])
            if not hasattr(b, "ground_slots"):
                b.ground_slots = []
            b.ground_slots.append(s)
            slots.append(s)
            taken.append(np.array((vx, vy)))
    if skipped:
        notes.append(f"ground vias: no legal slot beside {len(skipped)} pads: {', '.join(skipped[:6])}"
                     f"{' ...' if len(skipped) > 6 else ''}")
    if slots:
        notes.append(f"ground vias: {len(slots)} part-attached via slots ({mode}), {n_shared} pads share one")
    return slots


def _share_strap(design, body, pi, near, notes):
    """Join pad `pi` to the nearest of the slots `near` (same net, same body) by a strap of its own, when the strap
    keeps its clearance to the part's other-net pads. True when joined (the slot's `shares` lists the pad)."""
    from .model import Copper
    pad = body.pads[pi]
    c = pad.shape.centroid
    pc_fn = getattr(design, "pair_clearance", None)
    ns = design.nets[pad.net]
    for s in sorted(near, key=lambda s: pad.shape.distance(Point(*s["via"]))):
        rr = np.asarray(pad.shape.minimum_rotated_rectangle.exterior.coords)[:3, :2]
        narrow = float(min(np.hypot(*(rr[1] - rr[0])), np.hypot(*(rr[2] - rr[1]))))
        sw = max(design.min_width, min(ns.width, s["size"], narrow))
        strap = LineString([(c.x, c.y), s["via"]]).buffer(sw / 2, cap_style="flat")
        ok = not _slot_in_keepout(body, pad.layers, strap=strap.difference(pad.shape))
        for k, q in enumerate(body.pads):
            if q.net == pad.net:
                continue
            clr = pc_fn(ns.name, q.net) if (pc_fn and q.net) else max(ns.clearance, design.min_clearance)
            if q.shape.distance(strap) < clr - 1e-9:
                ok = False
                break
        if not ok:
            continue
        body.copper.append(Copper(pad.net, strap, tuple(pad.layers)))
        s["copper"] = tuple(s["copper"]) + (len(body.copper) - 1,)
        s.setdefault("shares", []).append((pi, sw))
        ol = unary_union([body.outline, strap])
        body.outline = ol if isinstance(ol, Polygon) else ol.convex_hull
        return True
    return False


def _slot_copper(body):
    """Indices into body.copper that are ground-via slots (written as a via and a track, not as module copper)."""
    return {k for s in getattr(body, "ground_slots", None) or [] for k in s["copper"]}


def slot_items(design, body):
    """Board-frame ([ViaSite], [track dict]) of a body's ground-via slots at its current pose."""
    vias, tracks = [], []
    for s in getattr(body, "ground_slots", None) or []:
        (x, y), = body.to_board([s["via"]])
        vias.append(ViaSite(s["net"], float(x), float(y), s["size"], s["drill"]))
        # the slot's own strap (none for a via inside its pad), and the straps of pads sharing the via
        for pi, w in [(s["pad"], s["strap_width"])] + list(s.get("shares") or []):
            if w <= 0:
                continue
            pad = body.pads[pi]
            c = pad.shape.centroid
            (px, py), = body.to_board([(c.x, c.y)])
            for layer in design.pad_layers(body, pad):
                tracks.append({"net": s["net"], "layer": layer, "a": [float(px), float(py)],
                               "b": [float(x), float(y)], "width": w})
    return vias, tracks


# ----------------------------------------------------------------------------------------------- writing
def _module_vias(design, body):
    """[ViaSite] of a module's vias in board coordinates."""
    vs = getattr(body, "module_vias", None)
    if vs is None:     # a copy lost the attribute: vias are the ALL-layer copper, drill from the net's class
        vs = []
        skip = _slot_copper(body)
        for k, c in enumerate(body.copper):
            if ALL in c.layers and k not in skip:
                cc = c.shape.centroid
                r = math.sqrt(c.shape.area / math.pi)
                ns = design.nets.get(c.net)
                vs.append(ViaSite(c.net, cc.x, cc.y, 2 * r, ns.via_drill if ns else 0.3))
    out = []
    for v in vs:
        (x, y), = body.to_board([(v.x, v.y)])
        out.append(ViaSite(v.net, float(x), float(y), v.size, v.drill))
    return out


def body_vias(design, body):
    """[ViaSite] of every via a body carries (module copper, ground-via slots), in board coordinates."""
    if not body.copper:
        return []
    return _module_vias(design, body) + slot_items(design, body)[0]


def _copy_project(src, dst):
    for ext in PROJECT_EXT:
        s, t = Path(src).with_suffix(ext), Path(dst).with_suffix(ext)
        if s.exists() and s.resolve() != t.resolve():
            shutil.copy2(s, t)


def write(design, drawn, dst, src=None) -> dict:
    """_write inside a seeded uuid scope (route.critical_write.seeded_uuids): the uuids of the items it adds are drawn
    from the written content (the source file, every body's pose, the drawn tracks and vias), so the same run writes
    the same board byte for byte (KiCad orders saved items by uuid; random ones made two equal runs' files differ)."""
    import hashlib
    from haslam.route import critical_write as W
    srcp = str(src or design.source)
    key = W.uuid_seed(hashlib.sha256(Path(srcp).read_bytes()).hexdigest(),
                      [(round(b.x, 6), round(b.y, 6), round(b.theta, 6), b.side) for b in design.bodies],
                      [(t["net"], t["layer"], round(float(t["width"]), 6), [round(float(x), 6) for x in t["a"]],
                        [round(float(x), 6) for x in t["b"]]) for t in drawn.tracks],
                      [(v.net, round(float(v.x), 6), round(float(v.y), 6), float(v.size), float(v.drill))
                       for v in drawn.vias])
    with W.seeded_uuids(key):
        return _write(design, drawn, dst, src)


def _write(design, drawn, dst, src=None) -> dict:
    """Copy `src` (default design.source) to `dst` with every body's footprints at their poses, plus
    drawn.tracks, drawn.vias, the modules' copper (zones of their nets) and vias, and the ground-via slots (a via
    and a strap track each). Nothing is removed. Returns {moved, tracks, vias, zones, ground_vias, straps, writer,
    hazards, skipped} (tracks and vias without the slots')."""
    from haslam.place import writer as PW
    from haslam.route import critical_write as W
    src = str(src or design.source)
    dst = str(dst)
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    board = load_board(src, rules=False)
    by_uuid = {f.uuid: f for f in board.footprints}
    hazards, skipped = [], []
    poses = {}
    for b in design.bodies:
        for ref in b.refs:
            u = design.uuids.get(ref)
            fp = by_uuid.get(u)
            if fp is None:
                skipped.append(f"{ref}: no footprint with uuid {u}")
                continue
            x, y, rot, side = b.part_pose(ref)
            same = (abs(x - fp.x) < POSE_TOL and abs(y - fp.y) < POSE_TOL and side == fp.side
                    and abs((rot - fp.rot + 180) % 360 - 180) < POSE_TOL)
            if same:
                continue                  # a fixed part stays (and a locked one may not be moved by pcbnew)
            if anchored(fp):
                # never written elsewhere: the file's pose is the designer's (io.load fixes these bodies, so this
                # is an engine bug); the copper drawn for the moved pose is reported, not the part moved
                hazards.append(dict(code="anchored_kept", message=f"{ref} is anchored (locked or carries Edge.Cuts) "
                                    f"and the engine moved it; written at its file pose"))
                continue
            poses[u] = (float(x), float(y), float(rot), side)
    tmp = Path(dst).with_name(Path(dst).stem + ".poses.kicad_pcb")
    rep = PW.write(src, str(tmp), poses) if poses else {"moved": 0, "writer": "copy"}
    if not poses:
        shutil.copy2(src, tmp)
    hazards += list(rep.get("hazards") or [])

    copper = set(design.layers)
    known = set(board.nets)
    tracks, vias, zones = [], [], []
    for t in drawn.tracks if drawn is not None else []:
        if t["net"] not in known or t["layer"] not in copper:
            skipped.append(f"track on net {t['net']!r} layer {t['layer']!r}: not on the board")
            continue
        tracks.append((t["net"], t["layer"], float(t["width"]), tuple(t["a"]), tuple(t["b"]), W.new_uuid(), False))
    all_vias = list(drawn.vias if drawn is not None else [])
    n_slot_vias = n_straps = 0
    for b in design.bodies:
        sv, st = slot_items(design, b)
        for v in sv:
            if v.net in known:
                vias.append((v.net, float(v.x), float(v.y), float(v.size), float(v.drill), W.new_uuid(), False))
                n_slot_vias += 1
        for t in st:
            if t["net"] in known and t["layer"] in copper:
                tracks.append((t["net"], t["layer"], float(t["width"]), tuple(t["a"]), tuple(t["b"]), W.new_uuid(),
                               False))
                n_straps += 1
        skip = _slot_copper(b) | {k for k, c in enumerate(b.copper) if c.track}
        for net, layer, w, a, bb in getattr(b, "module_tracks", None) or ():    # a stage's escapes
            (ax, ay), (bx, by) = b.to_board([a, bb])
            L = design.flip_layer(layer) if b.side == "B" else layer
            if net in known and L in copper:
                tracks.append((net, L, float(w), (float(ax), float(ay)), (float(bx), float(by)), W.new_uuid(), False))
        if len(b.copper) > len(skip):
            all_vias += _module_vias(design, b)
            for k, c in enumerate(b.copper):
                if ALL in c.layers or k in skip:
                    continue
                g = b.place(c.shape)
                for layer in design.pad_layers(b, c):
                    if c.net not in known:
                        skipped.append(f"module {b.name} copper on net {c.net!r}: not on the board")
                        continue
                    rings = [list(g.exterior.coords)[:-1]]
                    if c.priority is not None:       # a stage's zone: its holes and its own order among its zones
                        rings += [list(h.coords)[:-1] for h in g.interiors]
                        zones.append((c.net, layer, rings, f"elastic:{b.name}:{k}", MODULE_ZONE_PRIORITY + c.priority,
                                      min(0.1, design.min_width), {"connect": "solid"}))
                        continue
                    zones.append((c.net, layer, rings, f"elastic:{b.name}:{k}", MODULE_ZONE_PRIORITY,
                                  min(0.1, design.min_width), {"connect": "solid"}))
                    if len(g.interiors):
                        hazards.append(dict(code="zone_holes_dropped",
                                            message=f"module {b.name} copper {k} has holes; written without them"))
    zones += [z for z in (getattr(design, "ground_zones", None) or []) if z[0] in known]   # ground hook
    for v in all_vias:
        if v.net not in known:
            skipped.append(f"via on net {v.net!r}: not on the board")
            continue
        vias.append((v.net, float(v.x), float(v.y), float(v.size), float(v.drill), W.new_uuid(), False))
    try:
        W.append_items(str(tmp), dst, tracks=tracks, vias=vias, zones=zones)
    except W.KiCadVersionError:
        # an older file: let KiCad 10 save it in its own format first, then add the items as text
        from haslam.board import pcbnew_io
        pcbnew_io.resave(str(tmp), str(tmp))
        hazards.append(dict(code="kicad_format_upgraded", message="the source was older than KiCad 10; re-saved"))
        W.append_items(str(tmp), dst, tracks=tracks, vias=vias, zones=zones)
    tmp.unlink(missing_ok=True)
    post = getattr(design, "ground_post_write", None)      # ground hook: zone connection, dropped pours
    if post is not None:
        hazards.append(dict(code="ground_post_write", message=f"{post(dst)} zones edited"))
    _copy_project(src, dst)
    return dict(moved=int(rep.get("moved", len(poses))), tracks=len(tracks) - n_straps, vias=len(vias) - n_slot_vias,
                zones=len(zones), ground_vias=n_slot_vias, straps=n_straps, writer=rep.get("writer", ""),
                hazards=hazards, skipped=skipped)


# ----------------------------------------------------------------------------------------------- integrity
_SX_TOK = re.compile(r'\(|\)|"(?:\\.|[^"\\])*"|[^\s()"]+')
_FILL_HEADS = ("filled_polygon", "fill_segments")
SAME_TOL = 1e-4      # mm: numbers within this are the same (KiCad writes nm; a pcbnew re-save rounds)


def _tokens(blk):
    """A block's tokens without its fill (filled_polygon / fill_segments subtrees: DRC refills every zone)."""
    toks = _SX_TOK.findall(blk)
    out, skip = [], 0
    for i, t in enumerate(toks):
        if skip:
            skip += 1 if t == "(" else -1 if t == ")" else 0
            continue
        if t == "(" and i + 1 < len(toks) and toks[i + 1] in _FILL_HEADS:
            skip = 1
            continue
        out.append(t)
    return out


def _same(a, b):
    if len(a) != len(b):
        return False
    for x, y in zip(a, b):
        if x != y:
            try:
                if abs(float(x) - float(y)) > SAME_TOL:
                    return False
            except ValueError:
                return False
    return True


def _kept_blocks(text):
    """{(head, uuid): tokens} of the top-level objects a method may not change: zones (the board's own pours,
    keep-outs and rule areas) and the board outline (Edge.Cuts graphics)."""
    from haslam.place.writer import _top_blocks
    out = {}
    for head, a, b in _top_blocks(text):
        if head != "zone" and not (head.startswith("gr_") and '"Edge.Cuts"' in text[a:b]):
            continue
        toks = _tokens(text[a:b])
        u = next((toks[i + 2] for i in range(len(toks) - 2) if toks[i] == "(" and toks[i + 1] in ("uuid", "tstamp")),
                 f"#{a}")
        out[(head, u.strip('"'))] = toks
    return out


def integrity(src, dst) -> list:
    """What makes `dst`, written from `src`, an invalid answer to a placement or routing task, as haslambench's
    scorer judges it (score.py: place / route / joint integrity): [{code, item, message}], empty when valid.
      zone_changed / zone_removed   a zone of the source edited or deleted (the engine's own zones are new uuids;
                                     a pad's own zone connection is the method's and is not checked here)
      outline_changed               an Edge.Cuts graphic of the source edited or deleted
      anchored_moved                a locked footprint or one carrying Edge.Cuts not at its source pose
      footprint_missing / _added    the footprint set (by uuid) differs
      pad_nets                      a pad's net differs
    Numbers within SAME_TOL mm are equal; fills are ignored."""
    src_text = Path(src).read_text(encoding="utf-8", errors="replace")
    dst_text = Path(dst).read_text(encoding="utf-8", errors="replace")
    out = []
    a, b = _kept_blocks(src_text), _kept_blocks(dst_text)
    for k, toks in a.items():
        what = "zone" if k[0] == "zone" else "outline"
        if k not in b:
            out.append(dict(code=f"{what}_removed" if what == "zone" else "outline_changed", item=k[1],
                            message=f"{k[0]} {k[1]} of the source is missing"))
        elif not _same(toks, b[k]):
            out.append(dict(code=f"{what}_changed", item=k[1], message=f"{k[0]} {k[1]} of the source was edited"))
    sb, db = load_board(str(src), rules=False), load_board(str(dst), rules=False)
    sf, df = {f.uuid: f for f in sb.footprints}, {f.uuid: f for f in db.footprints}
    for u, f in sf.items():
        g = df.get(u)
        if g is None:
            out.append(dict(code="footprint_missing", item=f.ref, message=f"{f.ref} ({u}) is missing"))
            continue
        if anchored(f) and not (abs(f.x - g.x) <= SAME_TOL and abs(f.y - g.y) <= SAME_TOL and f.side == g.side
                                and abs((f.rot - g.rot + 180.0) % 360.0 - 180.0) <= SAME_TOL):
            out.append(dict(code="anchored_moved", item=f.ref, message=f"{f.ref} is locked or carries Edge.Cuts and "
                            f"moved from ({f.x:g}, {f.y:g}, {f.rot:g}, {f.side})"))
        if sorted((p.number, p.net) for p in f.pads) != sorted((p.number, p.net) for p in g.pads):
            out.append(dict(code="pad_nets", item=f.ref, message=f"{f.ref}: pad nets differ"))
    out += [dict(code="footprint_added", item=g.ref, message=f"{g.ref} ({u}) is not in the source")
            for u, g in df.items() if u not in sf]
    return out


# ----------------------------------------------------------------------------------------------- judging
_ON = re.compile(r" on ([^\s\[]+\.Cu)\b")
_SHORT = re.compile(r"([-\d.]+)\s*mm\s*;\s*actual\s*([-\d.]+)\s*mm")


def shortfall(description):
    """KiCad's required minus actual distance from a violation's text ('...clearance 0.2000 mm; actual 0.1500
    mm)'), None when it states none."""
    m = _SHORT.search(description or "")
    if not m:
        return None
    try:
        return max(0.0, float(m.group(1)) - float(m.group(2)))
    except ValueError:
        return None


def _pos(it):
    p = (it or {}).get("pos") or {}
    return (float(p.get("x", 0.0)), float(p.get("y", 0.0)))


CLEARANCE_KINDS = ("clearance", "hole_clearance", "hole_to_hole", "copper_edge_clearance", "shorting_items")
_PADNUM = re.compile(r"^(?:PTH |NPTH |SMD )?[Pp]ad (\S+) \[")


def _plane_nets(design=None, path=None):
    """Nets with a pour: the design's plane nets, else the board's zone nets."""
    if design is not None:
        return {n for n, s in design.nets.items() if s.plane} | set(design.plane_layers.values())
    if path is not None:
        try:
            return {z.net for z in load_board(str(path), rules=False).zones if z.net}
        except Exception:       # noqa: BLE001 - a summary without the split
            return set()
    return set()


def parse_report(rep, design=None, plane_nets=None):
    """A KiCad DRC JSON report -> {'report' (itself), 'unconnected', 'errors', 'counts', 'pushes', 'summary', 'starved'} (see judge)."""
    from haslam.drc_items import PLACER_TYPES, board_nets, errors, item_kind, item_nets, item_ref
    planes = set(plane_nets) if plane_nets is not None else _plane_nets(design)
    known = set(design.nets) if design is not None else planes
    body_of = {}
    if design is not None:
        for bi, b in enumerate(design.bodies):
            for r in b.refs:
                body_of[r] = bi

    def nets_of(desc):
        return board_nets(item_nets(desc), known)
    unconnected = []
    for v in rep.get("unconnected_items") or []:
        its = v.get("items") or []
        nets = [n for it in its for n in nets_of(it.get("description", ""))]
        net = nets[0] if nets else ""
        unconnected.append(dict(net=net, plane=net in planes, a=_pos(its[0]) if its else (0.0, 0.0),
                                b=_pos(its[1]) if len(its) > 1 else _pos(its[0]) if its else (0.0, 0.0),
                                refs=[r for r in (item_ref(it.get("description", "")) for it in its) if r]))
    errs, counts, pushes, starved = [], Counter(), [], []
    for v in errors(rep):
        its = v.get("items") or []
        descs = [it.get("description", "") for it in its]
        refs = [item_ref(d) for d in descs]
        nets = sorted({n for d in descs for n in nets_of(d)})
        e = dict(type=v.get("type"), pos=_pos(its[0]) if its else (0.0, 0.0), items=descs, nets=nets,
                 refs=[r for r in refs if r], description=v.get("description", ""))
        errs.append(e)
        counts[e["type"]] += 1
        if e["type"] == "starved_thermal":
            # what the starved relief belongs to: a pad of a part, or a via the engine placed
            for it, d in zip(its, descs):
                k = item_kind(d)
                if k in ("pad", "via"):
                    m = _PADNUM.match(d)
                    lay = _ON.search(d)
                    zone = next((z for z in descs if item_kind(z) == "zone"), "")
                    starved.append(dict(kind=k, ref=item_ref(d) or "", pad=m.group(1) if m else "",
                                        net=(nets_of(d) or [""])[0], layer=lay.group(1) if lay else "",
                                        zone=zone, pos=_pos(it), description=v.get("description", "")))
        if design is None or e["type"] not in PLACER_TYPES:
            continue
        ends = [body_of.get(r, -1) if r else -1 for r in refs] + [-1, -1]
        a, b = ends[0], ends[1]
        if a == b:
            continue                    # both on one body (or both walls): moving bodies cannot fix it
        mm = shortfall(v.get("description", ""))
        if not mm and e["type"] == "shorting_items":
            # overlapping copper: the gap must open by at least the pair's clearance
            pc = getattr(design, "pair_clearance", None)
            mm = pc(nets[0], nets[1]) if pc and len(nets) == 2 else \
                max([design.nets[n].clearance for n in nets if n in design.nets] or [design.min_clearance])
        pa = _pos(its[0]) if its else (0.0, 0.0)
        pb = _pos(its[1]) if len(its) > 1 else pa
        lay = next((m.group(1) for d in descs for m in [_ON.search(d)] if m), "")
        pushes.append(Push(a, b, pa, pb, mm if mm else 0.1, layer=lay, source="drc"))
    n_plane = sum(1 for u in unconnected if u["plane"])
    n_clear = sum(n for t, n in counts.items() if t in CLEARANCE_KINDS)
    summary = dict(signal_unconnected=len(unconnected) - n_plane, plane_unconnected=n_plane, clearance=n_clear,
                   other=sum(counts.values()) - n_clear)
    return dict(report=rep, unconnected=unconnected, errors=errs, counts=dict(counts), pushes=pushes, summary=summary,
                starved=starved, unconnected_count=rep.get("unconnected_count", len(unconnected)))


def judge(path, design=None, refill=True, src=None) -> dict:
    """KiCad DRC on a written board (project files beside it): {'unconnected': [{net, plane, a, b, refs}],
    'errors': [{type, pos, items, nets, refs, description}], 'counts': {type: n}, 'pushes': [Push] (need
    `design`), 'summary': {signal_unconnected, plane_unconnected, clearance, other} (clearance = the
    CLEARANCE_KINDS errors), 'starved': [{kind pad|via, ref, pad, net, layer, zone, pos}] (starved_thermal)}.
    Plane nets: the design's, else the board's zone nets. The unconnected count past kicad-cli's cap is
    'unconnected_count'. 'invalid': `integrity` against `src` (default design.source), what the benchmark's
    scorer would reject the board for, when there is a source other than `path` to compare with."""
    from haslam.route import drc
    with tempfile.TemporaryDirectory(prefix="elastic-drc-", dir=str(Path(path).resolve().parent)) as d:
        out = Path(d) / "drc.json"
        if refill:
            rep = drc.run(path, out)
        else:
            from haslam import proc
            cmd = [*drc.kicad_cli(), "pcb", "drc", "--format", "json", "--severity-all", "--units", "mm",
                   "-o", str(out), str(Path(path).resolve())]
            try:
                proc.run(None, cmd, capture_output=True, text=True, cwd=str(Path(path).resolve().parent))
            finally:
                from haslam import budget          # counted work, as route.drc charges its own runs
                budget.charge("drc_run", 1)
                budget.charge("drc_mb", Path(path).stat().st_size / 1e6)
            if not out.exists():
                raise drc.DrcError("kicad-cli drc wrote no report")
            rep = json.loads(out.read_text())
    out = parse_report(rep, design, None if design is not None else _plane_nets(path=path))
    src = src if src is not None else getattr(design, "source", None)
    if src is not None and Path(src).resolve() != Path(path).resolve():
        out["invalid"] = integrity(src, path)
    return out


# ----------------------------------------------------------------------------------------------- info
def summary(design) -> str:
    """One screen about a Design."""
    b = design.bodies
    fixed = [x for x in b if x.fixed]
    mods = [x for x in b if len(x.refs) > 1 or len(x.copper) > len(_slot_copper(x))]
    npads = sum(len(x.pads) for x in b)
    nets = design.nets
    widths = Counter(round(n.width, 3) for n in nets.values())
    tens = Counter(n.tension for n in nets.values())
    area = design.outline.area
    fill = sum(x.outline.area for x in b if x.outline is not None) / max(area, 1e-9)
    minx, miny, maxx, maxy = design.outline.bounds
    lines = [
        f"source   {design.source}",
        f"bodies   {len(b)} ({len(b) - len(fixed)} movable, {len(fixed)} fixed, {len(mods)} modules, "
        f"{sum(1 for x in b if x.both_sides)} through-hole), parts {sum(len(x.refs) for x in b)}",
        f"pads     {npads} ({sum(1 for x in b for p in x.pads if p.through)} through, "
        f"{sum(1 for x in b for p in x.pads if not p.net)} without net)",
        f"nets     {len(nets)} ({sum(1 for n in nets.values() if n.plane)} with a zone, "
        f"{sum(1 for n in nets.values() if n.current > 0)} with a current, "
        f"{sum(1 for n in nets.values() if len(n.pins) < 2)} single-pad)",
        "widths   " + ", ".join(f"{w:g} mm x{c}" for w, c in sorted(widths.items())),
        "tension  " + ", ".join(f"{t:g} x{c}" for t, c in sorted(tens.items())),
        f"layers   {', '.join(design.layers)}; planes {design.plane_layers or '-'}",
        f"board    {maxx - minx:.1f} x {maxy - miny:.1f} mm, area {area:.0f} mm2, "
        f"{len(design.outline.interiors)} cut-outs, {len(design.rule_areas())} keep-outs; fill {fill:.0%}",
        f"rules    clearance {design.min_clearance:g}, width {design.min_width:g}, edge {design.edge_clearance:g} mm",
    ]
    pours = getattr(design, "pours", [])
    if pours:
        lines.append("pours    " + ", ".join(f"{n}@{l} {g.area / max(area, 1e-9):.0%}" for n, l, g in pours))
    gs = getattr(design, "ground_slots", None)
    if gs:
        lines.append(f"gnd vias {len(gs)} part-attached slots on {len({s['body'] for s in gs})} parts")
    hr = getattr(design, "hole_rules", None)
    if hr:
        lines.append("holes    " + ", ".join(f"{k} {v:g}" for k, v in hr.items()))
    notes = getattr(design, "notes", [])
    if notes:
        lines.append(f"notes    {len(notes)}")
        lines += [f"  - {n}" for n in notes[:12]]
        if len(notes) > 12:
            lines.append(f"  ... {len(notes) - 12} more")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m haslam.elastic.io")
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("info", help="summary of the Design of an unplaced board")
    i.add_argument("board")
    i.add_argument("--modules")
    i.add_argument("--intent")
    a = ap.parse_args(argv)
    if a.cmd == "info":
        print(summary(load(a.board, modules=a.modules, intent=a.intent)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
