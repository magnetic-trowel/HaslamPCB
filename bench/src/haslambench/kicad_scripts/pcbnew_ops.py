# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Board operations that need KiCad's pcbnew module.

Runs under KiCad's own Python interpreter (only stdlib + pcbnew), as a separate
process from the harness. Every operation prints one JSON object on stdout.

    python pcbnew_ops.py stats BOARD
    python pcbnew_ops.py convert IN OUT
    python pcbnew_ops.py strip-routing IN OUT [--keep-locked]
    python pcbnew_ops.py strip-placement IN OUT
    python pcbnew_ops.py given-copper BOARD
    python pcbnew_ops.py classify-mech BOARD
    python pcbnew_ops.py lock-footprints IN OUT UUIDS_JSON
    python pcbnew_ops.py export-dsn IN DSN
    python pcbnew_ops.py import-ses IN SES OUT
    python pcbnew_ops.py unconnected BOARD
    python pcbnew_ops.py transplant-routing OUTPUT INPUT DEST [REFERENCE] [--zones]
    python pcbnew_ops.py transplant-placement OUTPUT INPUT DEST [REFERENCE] [--zones]
    python pcbnew_ops.py covered-micro-arcs BOARD [MAX_MM]
    python pcbnew_ops.py layer-use BOARD
    python pcbnew_ops.py restrict-layers IN OUT PLAN_JSON
"""
import hashlib
import json
import math
import os
import re
import shutil
import sys
import tempfile
import uuid

# pcbnew prints wx asserts on import and SWIG prints leak warnings at exit, both
# on stdout. Keep a private handle to the real stdout for JSON and send fd 1 to
# stderr for the rest of the process.
_JSON_OUT = os.fdopen(os.dup(1), "w")
os.dup2(2, 1)
import pcbnew  # noqa: E402

try:  # A wx debug assert (e.g. GetRectangleWidth on a polygon) can SIGTRAP the process when it
    import wx  # fires off the main thread; with asserts off KiCad takes its normal release path.

    wx.DisableAsserts()
except Exception:  # noqa: BLE001 - KiCad builds without wxPython
    pass

NM = 1e6  # internal units per mm


def _mm(v):
    return v / NM


def _out(obj):
    _JSON_OUT.write(json.dumps(obj) + "\n")
    _JSON_OUT.flush()


def _seed_uuids(path):
    """Seed KiCad's uuid generator from the sha256 of the file about to be loaded.

    KiCad gives every object a file stores no uuid for (KiCad 5/6 boards, partial or missing
    tstamps, pads before KiCad 9) a random uuid on load, and saves objects ordered by uuid. So
    the same source board gave different uuids, and a different file order, each time it was
    prepared, and a stored output re-scored against a new preparation showed those objects as
    removed and added. Seeded, the same bytes always load to the same uuids; the uuids a file
    does store are kept as they are."""
    with open(path, "rb") as f:
        digest = hashlib.sha256(f.read()).digest()
    pcbnew.KIID.SeedGenerator(int.from_bytes(digest[:4], "big"))


def _load(path, seed=False):
    """seed: make the uuids KiCad invents on load depend only on the file (task preparation)."""
    if seed:
        _seed_uuids(path)
    board = pcbnew.LoadBoard(path)
    if board is None:
        raise RuntimeError(f"could not load {path}")
    return board


def _save(board, path):
    if not pcbnew.SaveBoard(path, board):
        raise RuntimeError(f"could not save {path}")


def _is_routing(item):
    return item.GetClass() in ("PCB_TRACK", "PCB_ARC", "PCB_VIA")


def _track_length(t):
    if t.GetClass() == "PCB_ARC":
        return _mm(t.GetLength())
    s, e = t.GetStart(), t.GetEnd()
    return _mm(math.hypot(e.x - s.x, e.y - s.y))


def _anchored(fp):
    """A footprint that may not move in a place task: locked by the designer, or carrying
    Edge.Cuts graphics (switch cut-outs, slots, card edges), which are part of the board
    outline itself."""
    return fp.IsLocked() or any(g.GetLayer() == pcbnew.Edge_Cuts for g in fp.GraphicalItems())


def _is_artwork(fp):
    """A footprint that is only silkscreen (a logo, a label, a certification mark): no pad, rule area or zone, and no
    graphic on another layer, so no circuit or rule says anything about where it goes. By contents, never by name; the
    same reading as haslam.board.drawings.is_drawing. One that draws a body on a fab or user layer (a lid, the outline
    of a module that plugs into sockets) is a part."""
    if fp.Pads() or fp.Zones():
        return False
    silk = (pcbnew.F_SilkS, pcbnew.B_SilkS)
    drawn = list(fp.GraphicalItems())
    texts = [g for g in drawn if g.GetClass() == "PCB_TEXT"]
    shapes = [g for g in drawn if g.GetClass() != "PCB_TEXT"]
    if any(g.GetLayer() not in silk for g in shapes) or any(
            pcbnew.IsCopperLayer(g.GetLayer()) or g.GetLayer() in (pcbnew.F_Mask, pcbnew.B_Mask) for g in texts):
        return False
    texts += list(fp.GetFields())
    return bool(shapes) or any(
        t.GetLayer() in silk and t.IsVisible() and t.GetShownText(False) for t in texts)


def _placement(board):
    # "inside" = every pad centre lies within the board outline; "pads_outside" counts the
    # pad centres that do not (edge connectors may overhang).
    outline = pcbnew.SHAPE_POLY_SET()
    has_outline = board.GetBoardPolygonOutlines(outline, False) and outline.OutlineCount() > 0
    rows = []
    for fp in board.GetFootprints():
        p = fp.GetPosition()
        out = sum(1 for pad in fp.Pads() if not outline.Contains(pad.GetCenter())) if has_outline else None
        rows.append(dict(ref=fp.GetReference(), uuid=fp.m_Uuid.AsString(),
                         x=round(_mm(p.x), 4), y=round(_mm(p.y), 4),
                         rot=round(fp.GetOrientationDegrees() % 360.0, 3),
                         back=bool(fp.IsFlipped()), locked=bool(fp.IsLocked()),
                         anchored=bool(_anchored(fp)),
                         inside=None if out is None else out == 0, pads_outside=out))
    rows.sort(key=lambda r: r["uuid"])
    return rows


def _pad_nets(board):
    rows = []
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            rows.append(f"{fp.m_Uuid.AsString()}:{pad.GetNumber()}:{pad.GetNetname()}")
    rows.sort()
    return rows


def _hash(rows):
    return hashlib.sha256("\n".join(map(str, rows)).encode()).hexdigest()


def stats(path):
    board = _load(path)
    tracks = arcs = vias = 0
    length = 0.0
    locked_routing = 0
    for t in board.GetTracks():
        cls = t.GetClass()
        if cls == "PCB_VIA":
            vias += 1
        else:
            if cls == "PCB_ARC":
                arcs += 1
            else:
                tracks += 1
            length += _track_length(t)
        if t.IsLocked():
            locked_routing += 1
    # pads per net -> HPWL over pad centres, connections = pads - 1 per net
    net_pads = {}
    n_pads = 0
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            n_pads += 1
            code = pad.GetNetCode()
            if code <= 0:
                continue
            c = pad.GetCenter()
            net_pads.setdefault(code, []).append((c.x, c.y))
    hpwl = 0.0
    connections = 0
    for pts in net_pads.values():
        if len(pts) < 2:
            continue
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        hpwl += _mm(max(xs) - min(xs) + max(ys) - min(ys))
        connections += len(pts) - 1
    bb = board.GetBoardEdgesBoundingBox()
    ds = board.GetDesignSettings()
    rules = dict(edge_clearance_mm=_mm(ds.m_CopperEdgeClearance), min_track_width_mm=_mm(ds.m_TrackMinWidth),
                 min_clearance_mm=_mm(ds.m_MinClearance), hole_clearance_mm=_mm(ds.m_HoleClearance),
                 min_via_diameter_mm=_mm(ds.m_ViasMinSize), min_through_drill_mm=_mm(ds.m_MinThroughDrill))
    placement = _placement(board)
    pad_nets = _pad_nets(board)
    _out(dict(
        ok=True, path=path, kicad_version=pcbnew.Version(),
        copper_layers=board.GetCopperLayerCount(),
        footprints=len(placement), locked_footprints=sum(r["locked"] for r in placement),
        pads=n_pads, nets=len([1 for p in net_pads.values() if len(p) >= 2]),
        connections=connections, tracks=tracks, arcs=arcs, vias=vias,
        locked_routing=locked_routing, track_length_mm=round(length, 3),
        zones=board.GetAreaCount(), hpwl_mm=round(hpwl, 3), rules=rules,
        board_mm=[round(_mm(bb.GetWidth()), 3), round(_mm(bb.GetHeight()), 3)],
        board_origin_mm=[round(_mm(bb.GetX()), 3), round(_mm(bb.GetY()), 3)],
        placement_hash=_hash([(r["uuid"], r["x"], r["y"], r["rot"], r["back"]) for r in placement]),
        padnet_hash=_hash(pad_nets),
        placement=placement,
    ))


def unconnected(path):
    """Unrouted connections counted by pcbnew's connectivity after filling zones, as DRC does
    but without DRC's report cap of 499 unconnected items."""
    board = _load(path)
    zones = pcbnew.ZONES()
    for i in range(board.GetAreaCount()):
        zones.append(pcbnew.Cast_to_ZONE(board.GetArea(i)))
    if len(zones):
        pcbnew.ZONE_FILLER(board).Fill(zones)
    board.BuildConnectivity()
    _out(dict(ok=True, path=path, unconnected=board.GetConnectivity().GetUnconnectedCount(False)))


def convert(src, dst):
    board = _load(src, seed=True)
    _save(board, dst)
    n = _dedupe_uuids(dst)
    _out(dict(ok=True, path=dst, footprint_uuids_reassigned=n["footprint"],
              zone_uuids_reassigned=n["zone"]))


_OWN_UUID = re.compile(r'^\t\t\(uuid "([^"]+)"\)', re.M)


def _dedupe_uuids(path):
    """Give footprints, and zones, that share a uuid unique ones. Returns the number
    reassigned per kind. The new uuids are derived from the old, so every task built from
    the same board gets the same ones.

    Footprints: old libraries left placeholders such as all-zero uuids on logos and mounting
    holes, and everything that matches an output to its task input goes by footprint uuid.

    Zones: boards from KiCad 4 and older store `(tstamp 0)` on zones, which loads as the
    all-zero uuid. KiCad 10.0.7's zone filler breaks priority ties by uuid
    (ZONE::HigherPriority), so two overlapping zones on different nets with equal priority
    and equal uuid each wait for the other to be filled first. The dependency cycle is never
    dispatched and ZONE_FILLER::Fill polls forever at ~0% CPU: `kicad-cli pcb drc
    --refill-zones` and pcbnew's ZONE_FILLER hang instead of failing."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    seen = {"footprint": set(), "zone": set()}
    n = {"footprint": 0, "zone": 0}
    parts, last = [], 0
    for head, a, b in _top_spans(text):
        if head not in seen:
            continue
        m = _OWN_UUID.search(text, a, b)
        if not m:
            continue
        u = m.group(1)
        if u in seen[head]:
            n[head] += 1
            # footprints keep the derivation earlier task specs used
            key = f"haslambench:{u}:{n[head]}" if head == "footprint" else f"haslambench:{head}:{u}:{n[head]}"
            new = str(uuid.uuid5(uuid.NAMESPACE_URL, key))
            parts += [text[last:m.start(1)], new]
            last = m.end(1)
        seen[head].add(u)
    if any(n.values()):
        with open(path, "w", encoding="utf-8") as f:
            f.write("".join(parts) + text[last:])
    return n


def _antenna_rules():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import antenna_rules
    import mech_rules
    return antenna_rules, mech_rules


def _copper_shapes(board):
    """Board-level graphic shapes on copper layers (not text, not footprint graphics)."""
    out = []
    for d in board.GetDrawings():
        if d.GetClass() == "PCB_SHAPE" and pcbnew.IsCopperLayer(d.GetLayer()):
            out.append(d.Cast())
    return out


def _item_poly(item, layer, err):
    poly = pcbnew.SHAPE_POLY_SET()
    if item.GetClass() == "ZONE":
        return pcbnew.SHAPE_POLY_SET(item.Outline())
    item.TransformShapeToPolygon(poly, layer, 0, err, pcbnew.ERROR_INSIDE)
    return poly


def _pads_joined(item, pads, err):
    """Pads of the item's net that its copper (a zone's outline, a shape's area) touches on a layer they share.
    err: the board's arc approximation error (its design settings' max error)."""
    layers = _zone_layers(item) if item.GetClass() == "ZONE" else [item.GetLayer()]
    n = 0
    for p in pads:
        if p.GetNetCode() != item.GetNetCode():
            continue
        for l in layers:
            if not p.IsOnLayer(l):
                continue
            pp = pcbnew.SHAPE_POLY_SET()
            p.TransformShapeToPolygon(pp, l, 0, err, pcbnew.ERROR_OUTSIDE)
            pp.BooleanIntersection(_item_poly(item, l, err))
            if pp.OutlineCount():
                n += 1
                break
    return n


def _given_copper(board, keep_locked=False):
    """Split the board-level copper that is not routing into what a task gives and what it strips (task
    spec 12). Returns (items to remove, report).

    Stripped: copper zones on a circuit net (pours, planes) and copper graphics on one (polygons and lines
    drawn as power copper), unless they are an antenna's radiator (antenna_rules.radiator: tuned geometry,
    given) or, with keep_locked, locked. A circuit net is one that some pad carries. Given and kept: rule areas
    and keepouts, copper zones and graphics without a net or on a net no pad carries (logos, copper text,
    floating marks; importers name such copper's net after the source's: '-1' from a PADS board, Net_215), and
    everything inside footprints. Copper on a pad-less net connects nothing, so no method could rebuild it
    from the circuit, and the scorer could not take it back as routing (no task net). Teardrops go with the routing
    (_strip_routing)."""
    ar, mr = _antenna_rules()
    ant_refs, ant_nets = set(), set()
    for fp in board.GetFootprints():
        row = _mech_row(fp)
        if ar.antenna_part(row, connector=mr.classify(row)[0] == "connector"):
            ant_refs.add(row["ref"])
            ant_nets.update(row["nets"])
    pads = [p for fp in board.GetFootprints() for p in fp.Pads()]
    pad_nets = {p.GetNetCode() for p in pads}
    err = board.GetDesignSettings().m_MaxError
    zones = [z for z in _zones(board) if not z.GetIsRuleArea() and not z.IsTeardropArea()]
    remove, kept, counts = [], [], dict(zones=0, graphics=0)
    for kind, items in (("zones", zones), ("graphics", _copper_shapes(board))):
        for it in items:
            if it.GetNetCode() <= 0 or it.GetNetCode() not in pad_nets or (keep_locked and it.IsLocked()):
                continue
            net = it.GetNetname()
            why = ar.rf_net(net, ant_refs, ant_nets) and ar.radiator(net, _pads_joined(it, pads, err), ant_refs, ant_nets)
            if why:
                kept.append(dict(kind=kind[:-1], uuid=it.m_Uuid.AsString(), net=net, why=why))
                continue
            remove.append(it)
            counts[kind] += 1
    return remove, dict(zones_removed=counts["zones"], graphics_removed=counts["graphics"], radiators_kept=kept)


def _strip_routing(board, keep_locked, given=None):
    """Remove tracks, arcs and vias, the teardrops KiCad generated at their ends, and the copper pours and
    copper graphics on a net that a task does not give (_given_copper, task spec 12). Returns (items removed,
    _given_copper's report).

    Teardrops are zones that belong to the routing: left behind, they are stray copper at
    old track ends and, in a place task, they mark the human pad positions.
    given: _given_copper's result when the caller judged the copper before changing the board (a place
    input judges it on the human placement, before the parts move away from it).
    """
    # Stale fills would hide unrouted connections; DRC refills zones before checking.
    # Unfill before removing anything: after Remove() SWIG returns untyped zone objects.
    zones = [pcbnew.Cast_to_ZONE(board.GetArea(i)) for i in range(board.GetAreaCount())]
    for z in zones:
        z.UnFill()
    teardrops = [z for z in zones if z.IsTeardropArea()]
    copper, report = given or _given_copper(board, keep_locked)
    removed = 0
    for t in list(board.GetTracks()):
        if keep_locked and t.IsLocked():
            continue
        board.Remove(t)
        removed += 1
    for z in teardrops + copper:
        board.Remove(z)
    return removed + len(teardrops) + len(copper), report


def strip_routing(src, dst, keep_locked):
    board = _load(src, seed=True)
    removed, given = _strip_routing(board, keep_locked)
    _save(board, dst)
    _out(dict(ok=True, path=dst, removed=removed, given_copper=given))


def given_copper(path):
    """What strip-routing would strip and keep of the board's pours and copper graphics (nothing is saved)."""
    board = _load(path)
    remove, report = _given_copper(board)
    _out(dict(ok=True, path=path, **report))


def strip_placement(src, dst):
    """Strip all routing and move every footprint that is not anchored to a staging grid right
    of the board, except artwork (_is_artwork): it stays where the designer drew it, as the same drawing made of
    board-level silkscreen does, and is not locked, so a method may move it out of the way.

    Anchored footprints stay where the designer put them, and the scorer requires them
    unmoved: locked ones are part of the task (mounting holes, connectors), and ones carrying
    Edge.Cuts are part of the board outline (staged off-board they would leave holes or open
    edges in the outline and add outline polygons in the staging area).
    """
    board = _load(src, seed=True)
    given = _given_copper(board)   # on the human placement: which copper joins which pads
    # Move footprints before removing tracks: after Remove() SWIG returns untyped objects.
    bb = board.GetBoardEdgesBoundingBox()
    x0 = bb.GetRight() + int(10 * NM)
    y0 = bb.GetTop()
    col_h = max(bb.GetHeight(), int(50 * NM))
    x, y, col_w = x0, y0, 0
    moved = 0
    free = [fp for fp in board.GetFootprints() if not _anchored(fp)]
    fps = [fp for fp in free if not _is_artwork(fp)]
    artwork = len(free) - len(fps)
    fps.sort(key=lambda f: f.GetReference())
    for fp in fps:
        fp.SetOrientationDegrees(0)
        fbb = fp.GetBoundingBox(False)
        w, h = fbb.GetWidth() + int(1 * NM), fbb.GetHeight() + int(1 * NM)
        if y + h > y0 + col_h:
            x, y, col_w = x + col_w, y0, 0
        # place footprint so its bounding box starts at (x, y)
        off_x = fp.GetPosition().x - fbb.GetX()
        off_y = fp.GetPosition().y - fbb.GetY()
        fp.SetPosition(pcbnew.VECTOR2I(x + off_x, y + off_y))
        y += h
        col_w = max(col_w, w)
        moved += 1
    removed, given = _strip_routing(board, False, given)
    _save(board, dst)
    _out(dict(ok=True, path=dst, removed=removed, moved=moved, artwork=artwork, given_copper=given))


def _mech_row(fp):
    pads = list(fp.Pads())
    attrs = [p.GetAttribute() for p in pads]
    fpid = fp.GetFPID()
    return dict(uuid=fp.m_Uuid.AsString(), ref=fp.GetReference(), lib=str(fpid.GetLibNickname()),
                name=str(fpid.GetLibItemName()), value=fp.GetValue(), desc=fp.GetLibDescription(),
                nets=sorted({p.GetNetname() for p in pads} - {""}), pads=len(pads),
                pth=sum(a == pcbnew.PAD_ATTRIB_PTH for a in attrs),
                npth=sum(a == pcbnew.PAD_ATTRIB_NPTH for a in attrs),
                smd=sum(a in (pcbnew.PAD_ATTRIB_SMD, pcbnew.PAD_ATTRIB_CONN) for a in attrs),
                locked=bool(fp.IsLocked()), anchored=bool(_anchored(fp)))


def classify_mech(path):
    """The board's mechanical interface (connectors, mounting, user controls), by the rules in
    mech_rules.py. One row per footprint: uuid, ref, fpid, value, class (None if not
    mechanical) and the rule that decided (evidence)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import mech_rules

    rows = []
    for fp in _load(path).GetFootprints():
        r = _mech_row(fp)
        r["class"], r["evidence"] = mech_rules.classify(r)
        r["fpid"] = f"{r['lib']}:{r['name']}" if r["lib"] else r["name"]
        del r["nets"]  # used by the rules; too bulky for the record
        rows.append(r)
    rows.sort(key=lambda r: r["uuid"])
    _out(dict(ok=True, path=path, rules_version=mech_rules.RULES_VERSION, footprints=rows))


def _cu_stack(board):
    """The enabled copper layers, top to bottom (id, name)."""
    return [(l, board.GetStandardLayerName(l)) for l in board.GetEnabledLayers().CuStack()]


def layer_use(path):
    """Copper use per inner layer (layer_plan.py says what counts) and the facts plan() needs."""
    board = _load(path)
    stack = _cu_stack(board)
    inner = {l: n for l, n in stack[1:-1]}
    used, routing = {}, 0

    def mark(layer, kind):
        if layer in inner:
            used.setdefault(inner[layer], {}).setdefault(kind, 0)
            used[inner[layer]][kind] += 1

    for t in board.GetTracks():
        routing += 1
        if t.GetClass() == "PCB_VIA":  # only the ends of a blind or buried via are its own
            mark(t.TopLayer(), "via_end")
            mark(t.BottomLayer(), "via_end")
        else:
            mark(t.GetLayer(), "track")
    copper_zones = 0
    zones = list(_zones(board)) + [z for fp in board.GetFootprints() for z in fp.Zones()]
    for z in zones:
        if z.GetIsRuleArea():
            continue
        copper_zones += 1
        for l in inner:
            if z.IsOnLayer(l):
                mark(l, "zone")
    for d in board.GetDrawings():
        mark(d.GetLayer(), "graphic")
    for fp in board.GetFootprints():
        for d in fp.GraphicalItems():
            mark(d.GetLayer(), "graphic")
        for p in fp.Pads():
            if p.GetAttribute() in (pcbnew.PAD_ATTRIB_SMD, pcbnew.PAD_ATTRIB_CONN):
                for l in inner:
                    if p.IsOnLayer(l):
                        mark(l, "pad")
    with open(path, encoding="utf-8") as f:
        text = f.read()
    named = [n for l, n in stack[1:-1] if board.GetLayerName(l) != n]
    _out(dict(ok=True, copper_layers=len(stack), inner_used=sorted(used), used_by=used, routing_items=routing,
              copper_zones=copper_zones, has_stackup="(stackup" in text, named_inner=named))


def restrict_layers(src, dst, plan_json):
    """Apply a layer_plan.plan: cut the copper stack, forbid unused layers with a board-wide rule
    area, and make the stackup block agree (total thickness kept)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import layer_plan

    with open(plan_json, encoding="utf-8") as f:
        plan = json.load(f)
    board = _load(src, seed=True)
    bbox = board.GetBoundingBox()
    if plan["copper_layers"] < board.GetCopperLayerCount():
        kept = pcbnew.LSET()
        board.SetCopperLayerCount(plan["copper_layers"])
        board.SetEnabledLayers(board.GetEnabledLayers())
        for l, _ in _cu_stack(board):
            kept.AddLayer(l)
        def trim(z):  # a keepout's layers that are gone; returns whether any stay
            ls = pcbnew.LSET()
            for l in z.GetLayerSet().Seq():
                if not pcbnew.IsCopperLayer(l) or kept.Contains(l):
                    ls.AddLayer(l)
            if len(list(ls.Seq())) == 0:
                return False
            z.SetLayerSet(ls)
            return True
        for z in _zones(board):
            if z.GetIsRuleArea() and not trim(z):
                board.Remove(z)
        for fp in board.GetFootprints():
            for z in fp.Zones():
                if z.GetIsRuleArea():
                    trim(z)
    if plan["forbidden"]:
        ids = {n: l for l, n in _cu_stack(board)}
        layers = pcbnew.LSET()
        for name in plan["forbidden"]:
            layers.AddLayer(ids[name])
        z = pcbnew.ZONE(board)
        z.SetIsRuleArea(True)
        z.SetZoneName(layer_plan.ZONE_NAME)
        z.SetDoNotAllowTracks(True)
        z.SetDoNotAllowZoneFills(True)
        z.SetDoNotAllowVias(False)
        z.SetDoNotAllowPads(False)
        z.SetDoNotAllowFootprints(False)
        z.SetLayerSet(layers)
        margin = pcbnew.FromMM(5)
        x0, y0, x1, y1 = bbox.GetLeft() - margin, bbox.GetTop() - margin, bbox.GetRight() + margin, bbox.GetBottom() + margin
        o = z.Outline()
        o.NewOutline()
        for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
            o.Append(x, y)
        board.Add(z)
    _save(board, dst)
    with open(dst, encoding="utf-8") as f:
        text = f.read()
    new = layer_plan.merge_stackup(text, plan["copper_layers"])
    if new != text:
        with open(dst, "w", encoding="utf-8") as f:
            f.write(new)
    _out(dict(ok=True, path=dst))


def lock_footprints(src, dst, uuids_json):
    """Lock the footprints whose uuids are listed (a JSON list in a file); nothing else changes."""
    with open(uuids_json) as f:
        want = set(json.load(f))
    board = _load(src, seed=True)
    locked = 0
    for fp in board.GetFootprints():
        if fp.m_Uuid.AsString() in want and not fp.IsLocked():
            fp.SetLocked(True)
            locked += 1
    _save(board, dst)
    _out(dict(ok=True, path=dst, locked=locked))


def set_pins(src, dst, pins_json):
    """Write the schematic's pin type and name on the pads that carry neither (a KiCad 5, Eagle or other import never
    received them): pins_json holds {reference: {pad number: {"type", "name"}}} (tools/haslamres/pintypes.py). A pad
    the board's own file annotates is left alone: the rule of the physics evaluator (tools/haslamres/physics_board.py,
    apply_pins), so a method reads the circuit it is judged by. DST is written only if a pad changed. Footprints without
    a pad for a number listed are reported (`unmatched`: the schematic may be of another revision)."""
    with open(pins_json) as f:
        refs = json.load(f)
    refs = refs.get("refs") or {}
    board = _load(src, seed=True)
    n, other = 0, []
    for fp in board.GetFootprints():
        want = refs.get(fp.GetReference())
        if not want:
            continue
        pads = [p for p in fp.Pads() if p.GetNumber()]
        if not set(want) <= {p.GetNumber() for p in pads}:
            other.append(fp.GetReference())
        for p in pads:
            pin = want.get(p.GetNumber())
            if pin and (pin.get("type") or pin.get("name")) and not p.GetPinType() and not p.GetPinFunction():
                p.SetPinType(pin.get("type") or "")
                p.SetPinFunction(pin.get("name") or "")
                n += 1
    if n:
        _save(board, dst)
    _out(dict(ok=True, path=dst, pads=n, unmatched=sorted(other)))


def export_dsn(src, dsn):
    board = _load(src)
    ok = pcbnew.ExportSpecctraDSN(board, dsn)
    if ok is not True:
        raise RuntimeError("ExportSpecctraDSN failed")
    _out(dict(ok=True, path=dsn))


def import_ses(src, ses, dst):
    board = _load(src)
    ok = pcbnew.ImportSpecctraSES(board, ses)
    if ok is not True:
        raise RuntimeError("ImportSpecctraSES failed")
    _save(board, dst)
    _out(dict(ok=True, path=dst))


# --- Scoring a method's output: transplant the allowed changes, report everything else ---
#
# The scorer never judges the file a method wrote. It rebuilds the board from the task
# input plus only what the task lets a method change (tracks and vias for routing,
# footprint poses for placement), so edits to rules, outline, keepouts, pads or layers
# cannot affect the score. Those edits are still reported, as `foreign` changes, by
# comparing canonical re-saves of the output and the input with the allowed changes
# normalized away.

_TOK = re.compile(r'"(?:[^"\\]|\\.)*"|\(|\)|[^\s()"]+')
COORD_TOL = 5e-4  # mm (and degrees) when comparing canonical re-saves
POSE_TOL_NM = 1000
ROUTING_HEADS = ("segment", "arc", "via")
# Never transplanted and without effect on DRC: groups, and the tuning patterns
# ("generated") that wrap meandered tracks. Stripping routing drops the ones that held only
# tracks, so they would otherwise show up as changes of every human layout. Teardrop zones
# are skipped the same way (see _keyed): they are part of the routing and are not scored.
UNSCORED_HEADS = ("group", "generated")


def _try_load(path):
    try:
        return _load(path), None
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"


def _unfill(board):
    for i in range(board.GetAreaCount()):
        pcbnew.Cast_to_ZONE(board.GetArea(i)).UnFill()


def _canonical(board):
    """The board as KiCad itself saves it (fixed formatting and order)."""
    d = tempfile.mkdtemp(prefix="haslam-canon-")
    try:
        p = os.path.join(d, "canon.kicad_pcb")
        _save(board, p)
        with open(p, encoding="utf-8", errors="replace") as f:
            return f.read()
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _top_spans(text):
    """(head, start, end) of each top-level child of (kicad_pcb ...), as text offsets."""
    spans, depth, start, i, n = [], 0, None, 0, len(text)
    while i < n:
        c = text[i]
        if c == '"':
            i += 1
            while i < n and text[i] != '"':
                i += 2 if text[i] == "\\" else 1
        elif c == "(":
            depth += 1
            if depth == 2:
                start = i
        elif c == ")":
            if depth == 2:
                head = _TOK.findall(text[start:start + 64])[1]
                spans.append((head, start, i + 1))
            depth -= 1
        i += 1
    return spans


def _block_uuid(blk):
    depth = 0
    for i, t in enumerate(blk):
        if t == "(":
            depth += 1
            if depth == 2 and i + 2 < len(blk) and blk[i + 1] == "uuid":
                return blk[i + 2].strip('"')
        elif t == ")":
            depth -= 1
    return None


def _is_teardrop(blk):
    return any(t == "teardrop" and blk[i - 1] == "(" for i, t in enumerate(blk) if i)


def _keyed(text, ignore_heads=(), dups=None):
    """Top-level objects keyed by (kind, uuid), or (kind, name) for named objects without a
    uuid such as board properties, or (kind, ordinal); as comparable token lists.
    Teardrops (saved without uuid, in no fixed order) are skipped like ignore_heads."""
    out, seen = {}, {}
    for head, a, b in _top_spans(text):
        if head in ignore_heads:
            continue
        blk = _TOK.findall(text[a:b])
        if head == "zone" and _is_teardrop(blk):
            continue
        u = _block_uuid(blk)
        if u is None:
            name = blk[2] if len(blk) > 2 and blk[2].startswith('"') else ""
            seen[(head, name)] = seen.get((head, name), 0) + 1
            u = f"{name.strip(chr(34))}#{seen[(head, name)]}"
        # nested uuids carry no electrical meaning, and KiCad invents fresh ones on load
        # for some implicit fields; compare without them
        toks = _drop_zero_angles([("~" if i > 1 and blk[i - 1] == "uuid" and blk[i - 2] == "(" else t)
                                  for i, t in enumerate(blk)])
        if head.startswith("gr_"):
            toks = _drop_net(toks)
        if (head, u) in out and dups is not None:
            dups.setdefault((head, u), []).append(toks)   # a repeated key: judged in _foreign
            continue
        out[(head, u)] = toks
    return out


def _drop_net(toks):
    """Drop (net X) from a board graphic: KiCad gives copper graphics the net of the tracks
    that touch them when routing is imported, so the net is derived, not set by a method
    (the rebuilt board keeps the input's)."""
    out, i, n = [], 0, len(toks)
    while i < n:
        if toks[i] == "(" and i + 3 < n and toks[i + 1] == "net" and toks[i + 3] == ")":
            i += 4
            continue
        out.append(toks[i])
        i += 1
    return out


def _drop_zero_angles(toks):
    """(at x y A) with A = 0 mod 360 -> (at x y): KiCad writes a zero angle as 360 or leaves
    it out depending on how the object was rotated."""
    out, i, n = [], 0, len(toks)
    while i < n:
        if toks[i] == "at" and i and toks[i - 1] == "(" and i + 4 < n and toks[i + 4] == ")":
            try:
                a = float(toks[i + 3]) % 360.0
            except ValueError:
                a = None
            if a is not None and min(a, 360.0 - a) <= COORD_TOL:
                out += toks[i:i + 3]
                i += 4
                continue
        out.append(toks[i])
        i += 1
    return out


def _same_tokens(a, b):
    if len(a) != len(b):
        return False
    for x, y in zip(a, b):
        if x == y:
            continue
        try:
            fx, fy = float(x), float(y)
        except ValueError:
            return False
        d = abs(fx - fy)
        if d > COORD_TOL and abs(d - 360.0) > COORD_TOL:
            return False
    return True


def _split_children(toks):
    """(own tokens, [child token lists]) of one object: its direct sub-expressions apart, the rest in order."""
    own, kids, depth, start = [], [], 0, None
    for i, t in enumerate(toks):
        if t == "(":
            depth += 1
            if depth == 2:
                start = i
        if depth < 2:
            own.append(t)
        if t == ")":
            if depth == 2:
                kids.append(toks[start:i + 1])
            depth -= 1
    return own, kids


def _same_object(a, b):
    """Equal within COORD_TOL, the object's direct children compared as a multiset: KiCad saves a
    footprint's graphics sorted by their geometry, so a coordinate that moves by a nanometre (a
    rotation there and back) can reorder them. Each child must still match one of the other side's
    exactly once, so a moved, added, removed or altered child is a change."""
    if len(a) != len(b):
        return False
    if _same_tokens(a, b):
        return True
    own_a, kids_a = _split_children(a)
    own_b, kids_b = _split_children(b)
    if len(kids_a) != len(kids_b) or not _same_tokens(own_a, own_b):
        return False
    left = list(kids_b)
    for k in kids_a:
        j = next((i for i, u in enumerate(left) if _same_tokens(k, u)), None)
        if j is None:
            return False
        left.pop(j)
    return True


def _foreign(out_text, in_text, limit=50, skip=(), skip_dup_kinds=()):
    """Top-level objects added, removed or changed, routing, zone fills, groups and tuning
    patterns excepted, and the (kind, uuid) keys in skip (judged elsewhere). An object's direct
    children are compared in any order (_same_object).

    Boards can repeat a uuid (copy-paste in older KiCad versions), so the copies under one key are
    matched by content on both sides, never by file order: a copy equal to one on the other side
    is unchanged, the rest pair up as changed, and what is left over is added (output) or removed
    (input). Extra output copies of kinds in skip_dup_kinds are judged elsewhere (a joint task's
    zones)."""
    ignore = ROUTING_HEADS + UNSCORED_HEADS
    adup, bdup = {}, {}
    a, b = _keyed(out_text, ignore, dups=adup), _keyed(in_text, ignore, dups=bdup)
    diffs = []
    skip = set(skip)
    for k in sorted((set(a) | set(b)) - skip):
        ca = ([a[k]] if k in a else []) + adup.get(k, [])
        cb = ([b[k]] if k in b else []) + bdup.get(k, [])
        left = []
        for t in ca:
            j = next((i for i, u in enumerate(cb) if _same_object(t, u)), None)
            if j is None:
                left.append(t)
            else:
                cb.pop(j)
        n_changed = min(len(left), len(cb))
        diffs += [dict(kind=k[0], id=k[1], change="changed") for _ in range(n_changed)]
        diffs += [dict(kind=k[0], id=k[1], change="removed") for _ in range(len(cb) - n_changed)]
        extra = len(left) - n_changed
        if extra and not (k in b and k[0] in skip_dup_kinds):
            diffs += [dict(kind=k[0], id=k[1], change="added" if k not in b else "added (duplicate key)")
                      for _ in range(extra)]
    counts = {}
    for d in diffs:
        counts[d["kind"]] = counts.get(d["kind"], 0) + 1
    return dict(count=len(diffs), by_kind=counts, items=diffs[:limit])


def _um(v):
    return int(round(v / 1000.0))


def _route_key(t):
    cls = t.GetClass()
    if cls == "PCB_VIA":
        p = t.GetPosition()
        return ("via", _um(p.x), _um(p.y), t.TopLayer(), t.BottomLayer())
    s, e = t.GetStart(), t.GetEnd()
    ends = tuple(sorted([(_um(s.x), _um(s.y)), (_um(e.x), _um(e.y))]))
    if cls == "PCB_ARC":
        m = t.GetMid()
        return ("arc", t.GetLayer(), ends, _um(m.x), _um(m.y), _um(t.GetWidth()))
    return ("seg", t.GetLayer(), ends, _um(t.GetWidth()))


def _copy_stats(matched, total, min_items, min_frac):
    frac = round(matched / total, 4) if total else 0.0
    return dict(matched=matched, total=total, frac=frac,
                suspect=matched >= min_items and frac >= min_frac)


def _identity(board):
    placement = _placement(board)
    return dict(
        placement_hash=_hash([(r["uuid"], r["x"], r["y"], r["rot"], r["back"]) for r in placement]),
        padnet_hash=_hash(_pad_nets(board)),
        copper_layers=board.GetCopperLayerCount(),
    )


def _net_names(board):
    names = {""}
    for fp in board.GetFootprints():
        names.update(p.GetNetname() for p in fp.Pads())
    for i in range(board.GetAreaCount()):
        names.add(board.GetArea(i).GetNetname())
    names.update(t.GetNetname() for t in board.GetTracks())
    return names


# --- Zones a route method adds (transplant-routing --zones; score v10) ---
ZONE_COPY_IOU = 0.8  # an added zone this close to a human zone (same net and layer) is a copy


def _zones(board):
    return [pcbnew.Cast_to_ZONE(board.GetArea(i)) for i in range(board.GetAreaCount())]


def _zone_layers(z):
    return list(z.GetLayerSet().Seq())


def _poly(z):
    return pcbnew.SHAPE_POLY_SET(z.Outline())


def _iou(a, b):
    return _poly_iou(_poly(a), _poly(b))


def _poly_iou(p, q):
    inter, u = pcbnew.SHAPE_POLY_SET(p), pcbnew.SHAPE_POLY_SET(p)
    inter.BooleanIntersection(q)
    u.BooleanAdd(q)
    return inter.Area() / u.Area() if u.Area() > 0 else 0.0


def _share_layer(a, b):
    return any(b.IsOnLayer(l) for l in _zone_layers(a))


def _added_zones(out, board, ref, nets):
    """Judge the zones OUTPUT adds to INPUT (score v10, v17). Returns (accepted uuids, problems, copy).

    Added = not a teardrop and a uuid no input zone has. Each must be a copper zone (no rule
    area) on the board's enabled copper layers, on a net the task has (named; no net-less
    zones), with a uuid of its own. Input zones that are missing or changed are reported by
    _foreign.

    Judged by the copper the zone fills, not by its outline (score v17): KiCad's filler clips
    the fill to the board outline (less the edge clearance), knocks out every rule area that
    forbids pours, and where zones of different nets overlap it fills the higher priority first
    and knocks it out of the other (clearance included); at equal priority the zone uuid breaks
    the tie, the same way on every fill. DRC checks the refilled copper (copper_edge_clearance,
    items_not_allowed, clearance, unconnected), so an outline drawn past the board edge, across a
    keepout or over another net's zone makes the copper it fills and is judged by that. So does a
    board whose Edge.Cuts do not chain into a closed outline (a 25 um gap at a corner): KiCad
    fills and checks against the outline it infers (the bounding box of the edges), as it did for
    the human layout that qualified the board (v10 to v15 refused every added zone there, "board
    has no outline"). Human pours are drawn all these ways (task spec 12 hands them to the scorer
    as added zones).

    Unique uuids are what keeps the fill well defined: KiCad 10.0.7's filler waits for the
    higher-priority zone of an overlapping pair to be filled first, and two zones of different
    nets that tie on priority and on uuid each wait for the other, so ZONE_FILLER::Fill (and
    kicad-cli DRC --refill-zones) polls forever. A zone that repeats a uuid is refused here and
    never reaches the rebuilt board.

    copy: added zones whose outline matches a human zone on the same net and a shared layer
    (IoU >= ZONE_COPY_IOU), less those that cover the board's outline (`whole_board`, the same IoU): the task gives the
    outline, so a whole-board pour that equals the human's says nothing about where it came from."""
    in_ids = {z.m_Uuid.AsString() for z in _zones(board) if not z.IsTeardropArea()}
    out_zones = [z for z in _zones(out) if not z.IsTeardropArea()]
    ids = [z.m_Uuid.AsString() for z in out_zones]
    added = [z for z in out_zones if z.m_Uuid.AsString() not in in_ids]
    # a second zone under an input zone's uuid would hide behind it in _foreign's keyed compare
    problems = [dict(uuid=u, net="", reasons=["duplicate uuid of a task zone"], given=True)
                for u in sorted({u for u in ids if u in in_ids and ids.count(u) > 1})]
    if not added:
        return [], problems, None
    enabled = board.GetEnabledLayers()
    accepted = []
    for z in added:
        u = z.m_Uuid.AsString()
        why = []
        if ids.count(u) > 1:
            why.append("duplicate uuid")
        if z.GetIsRuleArea():
            why.append("rule area")
        layers = _zone_layers(z)
        if not layers or any(not pcbnew.IsCopperLayer(l) or not enabled.Contains(l) for l in layers):
            why.append("not on the board's copper layers")
        name = z.GetNetname()
        if not name:
            why.append("no net")
        elif name not in nets:
            why.append(f"net {name!r} not in the task")
        if why:
            problems.append(dict(uuid=u, net=name, reasons=why))
        else:
            accepted.append(u)
    copy = None
    if ref is not None:
        human = [h for h in _zones(ref) if not h.IsTeardropArea() and not h.GetIsRuleArea()]
        pours = [z for z in added if any(
            h.GetNetname() == z.GetNetname() and _share_layer(z, h) and _iou(z, h) >= ZONE_COPY_IOU for h in human)]
        edge = pcbnew.SHAPE_POLY_SET()
        whole = 0
        if pours and board.GetBoardPolygonOutlines(edge, False) and edge.OutlineCount():
            whole = sum(1 for z in pours if _poly_iou(_poly(z), edge) >= ZONE_COPY_IOU)
        copy = dict(matched=len(pours) - whole, total=len(added), suspect=len(pours) > whole, whole_board=whole)
    return accepted, problems, copy


def _added_graphics(out, board, nets):
    """Copper graphics OUTPUT adds to INPUT that are routing (task spec 12, score v17): board-level shapes on an
    enabled copper layer, on a net the task has (by name), with a uuid no input graphic has. The human layout's
    power copper drawn as polygons is of this kind, and prepare strips it from every task input
    (_given_copper). Returns their uuids. Copper graphics without a net connect nothing and stay foreign."""
    in_ids = {d.m_Uuid.AsString() for d in board.GetDrawings()}
    enabled = board.GetEnabledLayers()
    return {s.m_Uuid.AsString() for s in _copper_shapes(out)
            if s.m_Uuid.AsString() not in in_ids and enabled.Contains(s.GetLayer()) and s.GetNetname() in nets}


def _blocks_of(text, uuids, heads=None):
    """{(head, uuid): block text} of the top-level objects of text whose uuid is in uuids (heads: those kinds
    only; a callable on the head)."""
    out = {}
    for head, a, b in _top_spans(text):
        if heads and not heads(head):
            continue
        u = _block_uuid(_TOK.findall(text[a:b]))
        if u in uuids:
            out[(head, u)] = text[a:b]
    return out


def _pad_zone_connections(out, board):
    """Pads whose own zone connection (zone_connect: inherited, solid, thermal, none) OUTPUT
    changed: {pad key: (output pad, input pad)}. The only footprint edit a route method may make."""
    in_pads = _pads_by_key(board)
    changed = {}
    for k, p in _pads_by_key(out).items():
        q = in_pads.get(k)
        if q is not None and p.GetLocalZoneConnection() != q.GetLocalZoneConnection():
            changed[k] = (p, q)
    return changed


def _pads_by_key(board):
    """Pads keyed by (footprint uuid, index, number): pad uuids are invented afresh on load when a
    file has none, the order of a footprint's pads is kept."""
    return {(fp.m_Uuid.AsString(), i, p.GetNumber()): p for fp in board.GetFootprints() for i, p in enumerate(fp.Pads())}


def transplant_routing(out_path, inp_path, dst, ref_path=None, zones=False):
    """DEST = INPUT + the tracks, arcs and vias of OUTPUT. Report OUTPUT's other changes.

    With zones (route tasks, score v10), also the copper zones OUTPUT adds (unfilled; DRC
    refills every zone) when they pass _added_zones, the copper graphics it adds on a task net
    (_added_graphics, score v17), and pads' own zone connection (zone_connect) as OUTPUT sets it;
    all are then left out of the foreign changes.

    Works on KiCad's own re-save of OUTPUT: accepted routing objects and zones are copied as
    text into INPUT (nets are referenced by name in KiCad 10 files). pcbnew objects are never
    moved between boards or removed, which upsets SWIG's type tracking.
    """
    out, err = _try_load(out_path)
    if out is None:
        _out(dict(ok=True, loadable=False, error=err))
        return
    board = _load(inp_path)
    ref = _load(ref_path) if ref_path else None
    enabled = board.GetEnabledLayers()
    nets = _net_names(board)
    given = {_route_key(t) for t in board.GetTracks()}
    out_keys, accepted = [], set()
    bad_layer = new_net = 0
    for t in out.GetTracks():
        key = _route_key(t)
        out_keys.append(key)
        layers = [t.TopLayer(), t.BottomLayer()] if t.GetClass() == "PCB_VIA" else [t.GetLayer()]
        if any(not pcbnew.IsCopperLayer(l) or not enabled.Contains(l) for l in layers):
            bad_layer += 1
            continue
        # A net no pad, zone or given copper uses (e.g. stray copper on a pad-less net in an
        # imported design) becomes a new net: it cannot connect anything, only add errors.
        if t.GetNetname() not in nets:
            new_net += 1
        if key not in given:
            accepted.add(t.m_Uuid.AsString())
    copy = None
    if ref is not None:
        # Straight pad-to-pad segments are what any router draws, so they are not evidence
        # of copying (a breadboard is nothing else).
        pads = {(_um(p.GetCenter().x), _um(p.GetCenter().y)) for fp in board.GetFootprints() for p in fp.Pads()}
        ref_keys = {_route_key(t) for t in ref.GetTracks()}
        mine = [k for k in out_keys if k not in given and not (k[0] == "seg" and all(e in pads for e in k[2]))]
        copy = _copy_stats(sum(1 for k in mine if k in ref_keys), len(mine), 20, 0.6)
    ident = _identity(out)
    missing_given = len(given - set(out_keys))

    out_text = _canonical(out)
    blocks = []
    for head, a, b in _top_spans(out_text):
        if head in ROUTING_HEADS and _block_uuid(_TOK.findall(out_text[a:b])) in accepted:
            blocks.append(out_text[a:b])
    zone_ok, zone_problems, zone_copy, pad_conn = [], [], None, {}
    zone_blocks, gr_blocks = [], {}
    if zones:
        gr_blocks = _blocks_of(out_text, _added_graphics(out, board, nets - {""}), lambda h: h.startswith("gr_"))
        zone_ok, zone_problems, zone_copy = _added_zones(out, board, ref, nets - {""})
        pad_conn = _pad_zone_connections(out, board)
        if zone_ok:
            _unfill(out)  # the method's fill is never used: DRC refills every zone
            ztext = _canonical(out)
            for head, a, b in _top_spans(ztext):
                if head == "zone" and _block_uuid(_TOK.findall(ztext[a:b])) in zone_ok:
                    zone_blocks.append(ztext[a:b])
    with open(inp_path, encoding="utf-8") as f:
        in_text = f.read()
    end = in_text.rstrip().rfind(")")
    with open(dst, "w", encoding="utf-8") as f:
        f.write(in_text[:end] + "".join("\t" + blk + "\n" for blk in blocks + zone_blocks + list(gr_blocks.values()))
                + in_text[end:])
    if pad_conn:
        staged = _load(dst)
        pads = _pads_by_key(staged)
        for k, (p, _) in pad_conn.items():
            pads[k].SetLocalZoneConnection(p.GetLocalZoneConnection())
        _save(staged, dst)
    check = _load(dst)
    n_routing = len(list(check.GetTracks()))
    if n_routing != len(given) + len(blocks):
        raise RuntimeError(f"transplant produced {n_routing} routing items, expected "
                           f"{len(given)} + {len(blocks)}")
    if check.GetAreaCount() != board.GetAreaCount() + len(zone_blocks):
        raise RuntimeError(f"transplant produced {check.GetAreaCount()} zones, expected "
                           f"{board.GetAreaCount()} + {len(zone_blocks)}")
    if len(check.GetDrawings()) != len(board.GetDrawings()) + len(gr_blocks):
        raise RuntimeError(f"transplant produced {len(check.GetDrawings())} graphics, expected "
                           f"{len(board.GetDrawings())} + {len(gr_blocks)}")

    # Placement unchanged within the tolerance the place side allows anchored parts (_same_pose):
    # a joint output that rounds a locked part's pose by under 1 um passed transplant-placement
    # but failed an exact hash here. Parts within it are put back at the input pose, so their
    # re-save does not count as a foreign change either.
    in_fps = {fp.m_Uuid.AsString(): fp for fp in board.GetFootprints()}
    out_fps = {fp.m_Uuid.AsString(): fp for fp in out.GetFootprints()}
    moved = sorted(set(in_fps) ^ set(out_fps))
    for u, o in out_fps.items():
        f = in_fps.get(u)
        if f is None:
            continue
        if _same_pose(f, o):
            _set_pose(o, f.GetPosition(), f.GetOrientation(), f.IsFlipped())
        else:
            moved.append(f.GetReference())
    for p, q in pad_conn.values():  # an allowed edit: compare the rest of the pad
        p.SetLocalZoneConnection(q.GetLocalZoneConnection())
    _unfill(out)
    _unfill(board)
    skip = [("zone", z["uuid"]) for z in zone_problems if not z.get("given")] + [("zone", u) for u in zone_ok]
    skip += list(gr_blocks)
    foreign = _foreign(_canonical(out), _canonical(board), skip=skip)
    res = dict(ok=True, loadable=True, added=len(blocks), bad_layer=bad_layer, new_net_items=new_net,
               missing_given=missing_given, output=ident, placement_moved=moved[:50], n_placement_moved=len(moved),
               foreign=foreign, copy=copy)
    if zones:
        if zone_copy is not None:
            copy = dict(copy or {}, zones=zone_copy)
            copy["suspect"] = bool(copy.get("suspect")) or zone_copy["suspect"]
            res["copy"] = copy
        if ref is not None and gr_blocks:
            # an added copper graphic identical to a human one (all but its uuid) is a copy
            human = set(map(tuple, _keyed(_canonical(ref)).values()))
            mine = _keyed("(kicad_pcb\n" + "".join("\t" + b + "\n" for b in gr_blocks.values()) + ")\n")
            gcopy = dict(matched=sum(1 for t in mine.values() if tuple(t) in human), total=len(gr_blocks))
            gcopy["suspect"] = gcopy["matched"] > 0
            copy = dict(copy or {}, graphics=gcopy)
            copy["suspect"] = bool(copy.get("suspect")) or gcopy["suspect"]
            res["copy"] = copy
        res.update(zones_added=len(zone_ok) + sum(1 for z in zone_problems if not z.get("given")), zones_transplanted=len(zone_blocks),
                   zone_problems=zone_problems[:50], n_zone_problems=len(zone_problems),
                   pad_zone_connections=len(pad_conn), graphics_added=len(gr_blocks))
    _out(res)


def _same_pose(a, b):
    pa, pb = a.GetPosition(), b.GetPosition()
    da = (a.GetOrientationDegrees() - b.GetOrientationDegrees()) % 360.0
    return (abs(pa.x - pb.x) <= POSE_TOL_NM and abs(pa.y - pb.y) <= POSE_TOL_NM
            and min(da, 360.0 - da) <= 0.01 and a.IsFlipped() == b.IsFlipped())


def _set_pose(fp, pos, orientation, flipped):
    if fp.IsFlipped() != flipped:
        fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    fp.SetOrientation(orientation)
    fp.SetPosition(pos)


def _moved_labels(out, inp_fps, out_fps):
    """[(input footprint uuid, field name)] of the Reference and Value fields a placement method may move (score v18):
    visible, on silkscreen in both files, on a part that is not anchored, and still inside the box of the board's
    edge in OUT (a label carried off the board is not a label any more: it stays a foreign change)."""
    edge = out.GetBoardEdgesBoundingBox()
    silk = (pcbnew.F_SilkS, pcbnew.B_SilkS)
    res = []
    for u, fp in inp_fps.items():
        o = out_fps.get(u)
        if o is None or _anchored(fp):
            continue
        for name, a, b in (("Reference", fp.Reference(), o.Reference()), ("Value", fp.Value(), o.Value())):
            if (a.IsVisible() and b.IsVisible() and a.GetLayer() in silk and b.GetLayer() in silk
                    and edge.Contains(b.GetBoundingBox())):
                res.append((u, name))
    return res


def _put_label(dst_fp, src_fp, name):
    """Give a footprint's Reference or Value field the place and angle it has in another copy of the footprint."""
    a, b = getattr(dst_fp, name)(), getattr(src_fp, name)()
    a.SetTextAngle(b.GetTextAngle())
    a.SetPosition(b.GetPosition())


def transplant_placement(out_path, inp_path, dst, ref_path=None, zones=False):
    """DEST = INPUT with each footprint that is not anchored (_anchored) moved to its pose in
    OUTPUT (position, orientation, side). Report OUTPUT's other changes, moved anchored parts
    (as locked_moved), and footprints
    missing from or added to OUTPUT. The visible Reference and Value labels of those parts take their place and
    angle from OUTPUT too (_moved_labels), so silkscreen checks judge them where the method put them. Place inputs carry no copper, so neither does DEST.

    With zones (joint tasks, score v10): the zones and net copper graphics OUTPUT adds and pads' own
    zone connection are the routing half's to judge and transplant (transplant-routing --zones), so they are left out
    of the foreign changes here, and never put into DEST: placement legality is judged on the
    placement alone."""
    out, err = _try_load(out_path)
    if out is None:
        _out(dict(ok=True, loadable=False, error=err))
        return
    board, fresh = _load(inp_path), _load(inp_path)
    ref = _load(ref_path) if ref_path else None
    in_fps = {fp.m_Uuid.AsString(): fp for fp in board.GetFootprints()}
    if len(in_fps) != len(board.GetFootprints()):
        raise RuntimeError("task input has duplicate footprint uuids; re-run prepare")
    out_list = list(out.GetFootprints())
    out_fps = {fp.m_Uuid.AsString(): fp for fp in out_list}
    missing = sorted(u for u in in_fps if u not in out_fps)
    # a footprint repeated under an existing uuid counts as added
    extra = sorted(u for u in out_fps if u not in in_fps) + ["(duplicate uuid)"] * (len(out_list) - len(out_fps))
    copy = None
    if ref is not None:
        ref_fps = {fp.m_Uuid.AsString(): fp for fp in ref.GetFootprints()}
        free = [u for u, fp in in_fps.items() if not _anchored(fp) and u in out_fps and u in ref_fps]
        copy = _copy_stats(sum(1 for u in free if _same_pose(out_fps[u], ref_fps[u])), len(free), 5, 0.5)
    ident = _identity(out)
    routing_added = len(list(out.GetTracks()))
    locked_moved = []
    for u, fp in in_fps.items():
        o = out_fps.get(u)
        if o is None:
            continue
        if _anchored(fp):
            if not _same_pose(fp, o):
                locked_moved.append(fp.GetReference())
            continue
        _set_pose(fp, o.GetPosition(), o.GetOrientation(), o.IsFlipped())
    labels = _moved_labels(out, in_fps, out_fps)
    for u, name in labels:
        _put_label(in_fps[u], out_fps[u], name)
    _save(board, dst)

    # Normalize the allowed change away: put every output footprint back at its input pose.
    # The input copy makes the same round trip first (to the output's pose and back): KiCad
    # rewrites some footprint graphics when it rotates them (an fp_rect at a non-right angle
    # becomes an fp_poly, and stays one when rotated back), so a placed footprint compared
    # with an input that never moved would always look changed.
    fresh_fps = {fp.m_Uuid.AsString(): fp for fp in fresh.GetFootprints()}
    for u, o in out_fps.items():
        f = fresh_fps.get(u)
        if f is not None:
            pose = f.GetPosition(), f.GetOrientation(), f.IsFlipped()
            _set_pose(f, o.GetPosition(), o.GetOrientation(), o.IsFlipped())
            _set_pose(f, *pose)
            _set_pose(o, *pose)
    for u, name in labels:
        _put_label(out_fps[u], fresh_fps[u], name)
    skip = []
    if zones:
        for p, q in _pad_zone_connections(out, fresh).values():
            p.SetLocalZoneConnection(q.GetLocalZoneConnection())
        in_ids = {z.m_Uuid.AsString() for z in _zones(fresh)}
        skip = [("zone", u) for u in {z.m_Uuid.AsString() for z in _zones(out) if not z.IsTeardropArea()} - in_ids]
        # copper graphics on a net are routing too (_added_graphics): the routing half judges them
        skip += list(_blocks_of(_canonical(out), _added_graphics(out, fresh, _net_names(fresh) - {""}),
                                lambda h: h.startswith("gr_")))
    _unfill(out)
    _unfill(fresh)
    foreign = _foreign(_canonical(out), _canonical(fresh), skip=skip, skip_dup_kinds=("zone",) if zones else ())
    _out(dict(ok=True, loadable=True, missing=missing[:50], n_missing=len(missing), extra=extra[:50],
              n_extra=len(extra), locked_moved=locked_moved[:50], n_locked_moved=len(locked_moved),
              routing_added=routing_added, output=ident, foreign=foreign, copy=copy))
def covered_micro_arcs(path, max_mm=0.001):
    """List track arcs whose start, mid and end lie within max_mm of each other and whose
    copper lies wholly inside the other tracks, vias and pads of the same net and layer.

    Removing them leaves the copper (and so connectivity) unchanged. Zone fills are not
    counted as cover, since they can be refilled. Polygons use a 0.1 um error, the arc
    rounded inward and its cover outward.
    """
    board = _load(path)
    lim, err = max_mm * NM, 100

    def tiny(t):
        if t.GetClass() != "PCB_ARC":
            return False
        p = [t.GetStart(), t.GetMid(), t.GetEnd()]
        return max(math.hypot(a.x - b.x, a.y - b.y) for a, b in ((p[0], p[1]), (p[0], p[2]), (p[1], p[2]))) < lim

    tracks = list(board.GetTracks())
    groups = {}
    for t in tracks:
        if tiny(t):
            groups.setdefault((t.GetNetCode(), t.GetLayer()), []).append(t)
    pads = [p for fp in board.GetFootprints() for p in fp.Pads()]
    covered, n = [], 0
    for (net, layer), arcs in groups.items():
        n += len(arcs)
        cover = pcbnew.SHAPE_POLY_SET()
        for t in tracks:
            if t.GetNetCode() == net and t.IsOnLayer(layer) and not tiny(t):
                t.TransformShapeToPolygon(cover, layer, 0, err, pcbnew.ERROR_OUTSIDE)
        for p in pads:
            if p.GetNetCode() == net and p.IsOnLayer(layer):
                p.TransformShapeToPolygon(cover, layer, 0, err, pcbnew.ERROR_OUTSIDE)
        if cover.OutlineCount() == 0:
            continue
        cover.Simplify()
        for a in arcs:
            own = pcbnew.SHAPE_POLY_SET()
            a.TransformShapeToPolygon(own, layer, 0, err, pcbnew.ERROR_INSIDE)
            own.BooleanSubtract(cover)
            if own.Area() < 0.25e6:  # below 0.25 um^2 (internal units are nm)
                covered.append(a.m_Uuid.AsString())
    _out(dict(ok=True, candidates=n, covered=covered))


def main(argv):
    if len(argv) < 2:
        raise SystemExit(__doc__)
    op, args = argv[1], argv[2:]
    keep_locked = "--keep-locked" in args
    args = [a for a in args if not a.startswith("--")]
    try:
        if op == "stats":
            stats(args[0])
        elif op == "convert":
            convert(args[0], args[1])
        elif op == "strip-routing":
            strip_routing(args[0], args[1], keep_locked)
        elif op == "given-copper":
            given_copper(args[0])
        elif op == "strip-placement":
            strip_placement(args[0], args[1])
        elif op == "classify-mech":
            classify_mech(args[0])
        elif op == "lock-footprints":
            lock_footprints(args[0], args[1], args[2])
        elif op == "set-pins":
            set_pins(args[0], args[1], args[2])
        elif op == "export-dsn":
            export_dsn(args[0], args[1])
        elif op == "import-ses":
            import_ses(args[0], args[1], args[2])
        elif op == "unconnected":
            unconnected(args[0])
        elif op == "transplant-routing":
            transplant_routing(*args[:4], zones="--zones" in argv)
        elif op == "transplant-placement":
            transplant_placement(*args[:4], zones="--zones" in argv)
        elif op == "layer-use":
            layer_use(args[0])
        elif op == "restrict-layers":
            restrict_layers(args[0], args[1], args[2])
        elif op == "covered-micro-arcs":
            covered_micro_arcs(args[0], *(float(a) for a in args[1:2]))
        else:
            raise SystemExit(f"unknown op {op}")
    except Exception as e:  # report failures as JSON so the harness can record them
        _out(dict(ok=False, op=op, error=f"{type(e).__name__}: {e}"))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
