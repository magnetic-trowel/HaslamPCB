# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Copper-only stage synthesis (PST3, phase P2 of docs/topics/architecture/power-stage-synthesis.md).

Given a board and one commutation cell (haslam.circuit.structures), keep every part where it is and re-draw the
stage's own copper on the parts' layer:

1. Region: the convex hull of the stage members' courtyards (loop parts, inductor, input and output caps,
   bootstrap cap), grown by `margin`, inside the board outline less the edge clearance.
2. Cut: on that layer, the stage nets' tracks lying wholly inside the region, the stage nets' single-layer zones
   whose outline lies mostly inside it, and the ground net's vias inside it. Stage-net copper that crosses the
   region's edge, other layers and every other net stay: they are the stage's ports and obstacles.
3. Pour: the free region is split among the stage nets by a weighted nearest-copper rule (a power diagram over
   each net's pads and kept copper, on a `grid` mm raster: d_n(x) - w_n). The switch node gets only a corridor
   `sw_width` wide along the shortest tree of its pads, so its copper is short and narrow (charge loss
   C_sw V^2 f and its electric field), while the input rail and ground take the rest. The pieces are written
   as solid-connect zones above every zone on the layer; KiCad's fill keeps the clearances and drops islands.
4. Vias: up to `n_vias` ground vias in the ground pour, nearest first to the loop's ground terminals (input-cap
   ground pads and the switch's ground pins), spaced by size + clearance, clear of other nets' copper.

Legality (PST13, haslam.stage.legal): stage-net tracks that stay but crowd another net's pad (left over from a moved
part) are trimmed to their clear stubs outside the region; stale satellite nets (bootstrap, feedback tap, enable:
non-stage nets whose tracks in the region dangle or crowd a moved pad) are re-routed as narrow tracks before the
pours (satellite_plan); a piece no route order reaches on the layer gets a jumper (via, track on the other outer
layer, via), after staying stage-net pours first give up their space inside the region; `keepouts` keep given nets'
stage copper out of given areas; and with repair=True the written board is checked on KiCad's own fill and DRC
against a reference report and repaired (route order, neck width, via to a plane, the net's existing copper, room
around a pad KiCad names, banned via spots) before it is returned.

`synthesize` writes one candidate board; the caller scores it with the evaluator (haslam.excite.evaluate), which
is the only judge of which candidate is kept (PST principle 2). Opt-in research code: nothing in haslam calls it.
"""
from __future__ import annotations

from haslam.stage import stage_anchor
import math
import os
from pathlib import Path

import numpy as np

from haslam.board import transform

STAGE_ZONE_PREFIX = "haslam-pst:"
NEGOTIATION_ROUNDS = 12   # compute bound: rounds of negotiated routing (prices 0.5, 1, 2, ... per overlap, history +1)
STAGE_ZONE_MIN_THICKNESS = 0.15        # mm: the stage zones' fill minimum thickness (KiCad zone setting)


def _layer_of(fp, n_copper):
    return "F.Cu" if fp.side == "F" else "B.Cu"


def stage_info(board, cell):
    """Members, nets and loop terminals of `cell` on `board`: dict(fps, layer, nets, gnd, sw, vin, vout, terms)."""
    by = {fp.uuid: fp for fp in board.footprints}
    members = []
    for u, _pin in cell.get("loop") or []:
        members.append(u)
    for k in ("inductor", "controller", "bootstrap_cap"):
        if cell.get(k):
            members.append(cell[k])
    members += list(cell.get("caps") or []) + list(cell.get("output_caps") or []) + list(cell.get("input_caps") or [])
    sw = cell.get("switches") or {}
    members += [v for v in sw.values() if v]
    fps = []
    for u in members:
        if u in by and by[u] not in fps:
            fps.append(by[u])
    anchor = by.get(stage_anchor(cell)) or fps[0]
    layer = _layer_of(anchor, len(board.stackup.copper) if board.stackup else 2)
    nets = [n for n in (cell.get("vin") or cell.get("rail"), cell.get("sw"), cell.get("gnd"), cell.get("vout")) if n]
    terms, loop = [], []
    for u, pins in cell.get("loop") or []:
        fp = by.get(u)
        if fp is None:
            continue
        pins = [pins] if isinstance(pins, str) else list(pins)
        loop.append((fp, [p for p in fp.pads if p.number in pins]))      # the loop's terminals, in the loop's order
        for p in fp.pads:
            if p.number in pins:
                terms.append((fp, p))
    return dict(fps=fps, layer=layer, nets=list(dict.fromkeys(nets)), gnd=cell.get("gnd"), sw=cell.get("sw"),
                vin=cell.get("vin") or cell.get("rail"), vout=cell.get("vout"), terms=terms, loop=loop,
                cell_id=cell.get("id"), inductor=cell.get("inductor"))


def region_of(board, info, margin):
    from shapely.ops import unary_union
    polys = []
    for fp in info["fps"]:
        c = transform.courtyard(fp, which="extent")
        polys += list(c) if c else []
        if not c:
            from haslam.route.critical_recheck import pad_poly
            polys += [pad_poly(fp, p) for p in fp.pads]
    R = unary_union(polys).convex_hull.buffer(margin, join_style=2)
    if board.outline:
        edge = float(getattr(board.rules, "edge_clearance", 0.0) or 0.0) if board.rules else 0.0
        R = R.intersection(unary_union(board.outline).buffer(-edge))     # KiCad's copper-to-edge clearance
    return R


def _track_geom(t):
    from shapely.geometry import LineString
    return LineString([t.start, t.end]).buffer(t.width / 2, cap_style=1)


def net_clearance(board, net, local=0.0):
    """KiCad's clearance of an item of `net`: its local override (a pad's or footprint's clearance, when set) else its
    net class's clearance (Default for no net), never below the board's minimum clearance. Custom .kicad_dru rules
    are not evaluated here (KiCad's DRC judges them)."""
    r = board.rules
    if r is None:
        return float(local or 0.0)
    if local:
        c = float(local)
    else:
        nc = None
        if net and board.nets.get(net) is not None:
            nc = (r.netclasses or {}).get(board.nets[net].netclass)
        nc = nc or (r.netclasses or {}).get("Default")
        c = float(nc.clearance) if nc is not None and nc.clearance is not None else 0.0
    return max(c, float(r.clearance or 0.0))


class PadIndex:
    """Pads on one copper layer, for "does this copper of net n touch or crowd another net's pad" queries."""

    def __init__(self, board, layer):
        from shapely.strtree import STRtree
        from haslam.route.critical_recheck import pad_poly
        self.board = board
        self.items = []
        for fp in board.footprints:
            for p in fp.pads:
                if layer in (p.layers or []) or any("*" in x for x in p.layers or []):
                    self.items.append((p.net or "", pad_poly(fp, p, layer), fp, p))
        self.tree = STRtree([g for _n, g, _f, _p in self.items]) if self.items else None
        self._clr = {}

    def clearance(self, net, pad):
        """KiCad's clearance between copper of `net` (no local override) and `pad`: the larger of the two items'."""
        key = (net, pad.net or "", float(getattr(pad, "clearance", 0.0) or 0.0))
        if key not in self._clr:
            self._clr[key] = max(net_clearance(self.board, net), net_clearance(self.board, pad.net, key[2]))
        return self._clr[key]

    def crowds(self, geom, net, gap=0.0):
        """True when `geom` (copper of `net`) comes within KiCad's clearance (at least `gap`) of a pad of another net
        (or a no-net pad)."""
        if self.tree is None:
            return False
        for k in self.tree.query(geom.buffer(self._reach(gap))):
            n, g, _f, p = self.items[int(k)]
            if (n != net or not n) and g.distance(geom) < max(gap, self.clearance(net, p)) - 1e-9:
                return True
        return False

    def _reach(self, gap):
        if not hasattr(self, "_maxclr"):
            self._maxclr = max([net_clearance(self.board, p.net, getattr(p, "clearance", 0.0) or 0.0)
                                for _n, _g, _f, p in self.items] + [net_clearance(self.board, n)
                                                                    for n in (self.board.nets or {})] + [0.0])
        return max(gap, self._maxclr)


def _stubs(t, R):
    """The pieces of straight track `t` outside R, each from its outer end to R's edge: [(a, b)]."""
    from shapely.geometry import LineString
    out = LineString([t.start, t.end]).difference(R)
    segs = []
    for piece in getattr(out, "geoms", [out]):
        if piece.is_empty or piece.geom_type != "LineString" or piece.length < 1e-3:
            continue
        c = list(piece.coords)
        segs.append((tuple(c[0]), tuple(c[-1])))
    return segs


def trim_stale(board, t, R, pads, gap, stale=()):
    """A track left over from the parts' old poses: it crowds another net's pad (a moved part now sits on or beside
    it), or its uuid is in `stale` (KiCad named it in a new error). Returns None when the track is fine, else the
    stubs to keep in its place (its pieces outside R that do not crowd any pad; [] = delete it whole)."""
    from shapely.geometry import LineString
    g = _track_geom(t)
    if t.uuid not in stale and not pads.crowds(g, t.net, gap):
        return None
    if t.mid is not None:
        return []
    keep = []
    for a, b in _stubs(t, R):
        if math.dist(a, b) > 1e-3 and not pads.crowds(LineString([a, b]).buffer(t.width / 2), t.net, gap):
            keep.append((a, b))
    return keep


def cut_plan(board, info, R, fills=None, keep_nets=(), trims=None, pads=None, gap=0.1, soft=0.0, stale=(),
             drop_vias=(), held_zones=None):
    """uuids of tracks / vias / zones to remove, and the kept stage-net copper inside R per net (seeds).

    With `trims` (a dict, filled here) and `pads` (PadIndex of the layer): a stage-net track that would stay (a port
    crossing R's edge, a track ending on an outer pad, a kept net's track) but crowds another net's pad within `gap`
    (stale copper from a moved part) is removed; its pieces outside R that are clear stay as stubs
    (trims[uuid] = (net, layer, width, [(a, b)])) and the stub's end inside R is a seed for the pour.

    soft > 0: a staying stage-net pour (one that also feeds pads outside the stage) is lower-priority copper: a seed
    only where it crosses R's edge (the strip `soft` wide inside it: the synthesis passes one raster pixel), where
    the stage pour of its net must join it; inside, its space is free for the stage pours, which outrank it and
    which it refills around (used when its full fill walls a piece of another net in).

    held_zones (a list, filled here): another cell's stage zones (STAGE_ZONE_PREFIX, another cell id) of a stage net
    reaching into R: listed with the removed zones for planning, and here too: the caller keeps them in the file."""
    from shapely.geometry import LineString, Point
    L = info["layer"]
    nets = set(info["nets"])
    rm_t, rm_v, rm_z, kept = [], [], [], {n: [] for n in nets}
    from haslam.route.critical_recheck import pad_poly
    # pads outside the region (or on parts the stage does not own) that a stage track may end on: such a track is a
    # port, never cut (its pad would be left open)
    outer = {}
    for fp in board.footprints:
        for p in fp.pads:
            if p.net in nets and (L in (p.layers or []) or any("*" in x for x in p.layers or [])):
                pp = pad_poly(fp, p, L)
                if not R.buffer(-0.01).contains(pp.centroid):
                    outer.setdefault(p.net, []).append(pp)
    # a via that carries tracks on another layer (not a plane stitch) is a port, never cut
    other_ends = {}
    for t in board.tracks:
        if t.layer != L:
            for e in (t.start, t.end):
                other_ends.setdefault(t.net, []).append(e)
    keep_nets = set(keep_nets or ())

    def keep(t, g):
        """t stays unless it is stale (trimmed to its clear stubs outside R)."""
        st = trim_stale(board, t, R, pads, gap, stale) if pads is not None and trims is not None else None
        if st is None:
            kept[t.net].append(g.intersection(R))
            return
        rm_t.append(t.uuid)
        trims[t.uuid] = (t.net, t.layer, t.width, st)
        for a, b in st:
            sg = LineString([a, b]).buffer(t.width / 2)
            if sg.intersects(R):
                kept[t.net].append(sg.intersection(R))

    for t in board.tracks:
        if t.net not in nets or t.layer != L:
            continue
        g = _track_geom(t)
        if t.net in keep_nets:                # this net's human copper stays (connectivity fallback)
            if R.intersects(g):
                keep(t, g)
            continue
        ends_out = any(pp.distance(Point(e)) < 1e-6 for e in (t.start, t.end) for pp in outer.get(t.net, ()))
        if R.contains(g) and not ends_out:
            rm_t.append(t.uuid)
        elif R.intersects(g):
            keep(t, g)
    drop = set(drop_vias or ())
    no_via = [k.outline for k in board.keepouts if k.vias and k.outline is not None and k.outline.intersects(R)]
    for v in board.vias:
        if v.net not in nets:
            continue
        p = Point(v.x, v.y)
        if not R.contains(p):
            continue
        anchors = any(math.dist(e, (v.x, v.y)) <= v.size / 2 + 1e-6 for e in other_ends.get(v.net, ()))
        # a via a moved part's pad now crowds (KiCad clearance; the placement Scene ignored the stage nets' copper
        # of the human stage) goes, as a via KiCad rejects does
        crowded = pads is not None and trims is not None and pads.crowds(p.buffer(v.size / 2), v.net)
        if v.uuid in drop or crowded or (not anchors and any(k.contains(p) for k in no_via)):
            rm_v.append(v.uuid)            # a moved part's rule area now covers it (or KiCad rejected it)
        elif v.net == info["gnd"] and not anchors and v.net not in keep_nets:
            rm_v.append(v.uuid)
        else:
            kept[v.net].append(p.buffer(v.size / 2))
    own_tag = f"{STAGE_ZONE_PREFIX}{info.get('cell_id')}:" if info.get("cell_id") else None
    for z in board.zones:
        if z.net not in nets or list(z.layers) != [L] or z.outline is None or z.outline.area <= 0:
            continue
        # another cell's stage copper (a buck-boost's first cell, synthesized before this one): planned around as a
        # removed zone (this stage draws its net's copper in the region itself; the zone's fill there is not to be
        # counted on), but kept in the file (held_zones): below this stage's pours it fills around them and merges
        # with its own net's
        if held_zones is not None and own_tag is not None and (z.name or "").startswith(STAGE_ZONE_PREFIX) and \
                not z.name.startswith(own_tag) and z.outline.intersects(R):
            rm_z.append(z.uuid)
            held_zones.append(z.uuid)
            continue
        serves_outside = any(pp.intersects(z.outline) for pp in outer.get(z.net, ()))
        if z.outline.intersection(R).area / z.outline.area > 0.5 and not serves_outside and z.net not in keep_nets:
            rm_z.append(z.uuid)
        elif serves_outside and z.outline.intersects(R):
            # a stage-net pour that also feeds pads outside the stage stays, and its copper is that net's own
            # (its KiCad fill when known): the stage pours connect to it instead of cutting it off
            fill = [g for g in ((fills or {}).get(z.net) or {}).get(L) or [] if g.intersects(z.outline)]
            band = R.difference(R.buffer(-soft)) if soft > 0 else R
            for g in (fill or [z.outline]):
                if g.intersects(band):
                    kept[z.net].append(g.intersection(band))
    # stage-net board-level copper shapes on the layer conduct and stay: they are that net's copper (seeds). Stage-net
    # zones that stay (mostly outside the region, e.g. a board-wide ground pour) are not: they fill around the stage
    # pours, and same-net pours merge
    for n in nets:
        for g in ((board.copper or {}).get(n) or {}).get(L) or []:
            if g.intersects(R):
                kept[n].append(g.intersection(R))
    return rm_t, rm_v, rm_z, kept


_MARGIN = {}


def joined_copper(board, info, R, fills, removed=(), removed_zones=(), grid=0.05):
    """{net: [geometry]}: for each stage net, its copper that stays (tracks, vias, pads and zone fills on every layer,
    less what the cut removes), grouped into the pieces KiCad connects (touching on a shared layer; vias and
    through-hole pads span the layers), each given by its part on the stage layer inside R. Pieces of the net in R
    that touch one of them are joined already, through copper the stage does not draw. Zone fills on the stage
    layer join only outside R (the stage pours knock them out inside); a piece within one raster pixel (`grid`) of
    such a fill's edge at R's boundary touches it."""
    from shapely.geometry import LineString, Point
    from shapely.ops import unary_union
    from shapely.strtree import STRtree
    from haslam.route.critical_recheck import pad_poly
    L = info["layer"]
    cu_layers = list(board.stackup.copper) if board.stackup else ["F.Cu", "B.Cu"]
    gone = set(removed or ())
    rz = [z.outline for z in board.zones if z.uuid in set(removed_zones or ()) and z.outline is not None]
    out = {}
    for n in info["nets"]:
        items = []                                   # (geometry, layers)
        for t in board.tracks:
            if t.net == n and t.uuid not in gone:
                items.append((_track_geom(t), {t.layer}))
        for v in board.vias:
            if v.net == n and v.uuid not in gone:
                items.append((Point(v.x, v.y).buffer(v.size / 2), set(v.layers or cu_layers)))
        for fp in board.footprints:
            for p in fp.pads:
                if p.net != n:
                    continue
                lays = [l for l in cu_layers if l in (p.layers or []) or any("*" in x for x in p.layers or [])]
                for l in lays:
                    items.append((pad_poly(fp, p, l), set(lays) if p.drill else {l}))
        for l, gs in ((fills or {}).get(n) or {}).items():
            for g in gs:
                if l == L:
                    if any(z.contains(g.representative_point()) for z in rz):
                        continue                     # a zone the cut removes
                    # (outside R only; the parts it falls into there are separate copper)
                    for part in getattr(g.difference(R), "geoms", [g.difference(R)]):
                        if not part.is_empty and part.area > 0:
                            items.append((part, {l}, "fill"))
                else:
                    items.append((g, {l}))
        for l, gs in ((board.copper or {}).get(n) or {}).items():
            items += [(g, {l}) for g in gs]
        if not items:
            continue
        parent = list(range(len(items)))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i
        items = [it if len(it) == 3 else (it[0], it[1], "") for it in items]
        tree = STRtree([g for g, _l, _k in items])
        for i, (g, ls, _k) in enumerate(items):
            for j in tree.query(g.buffer(grid) if _k == "fill" else g):
                j = int(j)
                touch = g.buffer(grid) if _k == "fill" or items[j][2] == "fill" else g
                if j > i and ls & items[j][1] and touch.intersects(items[j][0]):
                    a, b = find(i), find(j)
                    if a != b:
                        parent[a] = b
        comps = {}
        for i, (g, ls, k) in enumerate(items):
            if L in ls:
                comps.setdefault(find(i), []).append(g.buffer(grid) if k == "fill" else g)
        for gs in comps.values():
            gr = unary_union(gs).intersection(R)
            if not gr.is_empty:
                out.setdefault(n, []).append(gr)
    return out


def footprint_copper(board, layer):
    """Copper graphics of the footprints (net-tie bridges, logos, copper shapes) on a board copper layer, in board
    coordinates: [Polygon]. KiCad gives them no net: every net keeps its clearance from them."""
    from haslam.board import transform
    out = []
    for fp in board.footprints:
        for lib_layer, polys in (fp.graphics or {}).items():
            if not lib_layer.endswith(".Cu"):
                continue
            on = lib_layer if fp.side == "F" else {"F.Cu": "B.Cu", "B.Cu": "F.Cu"}.get(lib_layer, lib_layer)
            if on == layer:
                out += [transform.place_geom(g, fp.x, fp.y, fp.rot, fp.side) for g in polys]
    return out


def margin_edges(board, clearance=None):
    """KiCad's Margin-layer shapes (DRC treats them as board edges for the copper edge clearance), as one geometry
    grown by the board's edge clearance, or None. Read from the board file (the loader keeps only copper and mask
    graphics); cached per file."""
    from shapely.geometry import LineString, Polygon
    from shapely.ops import unary_union
    path = getattr(board, "path", None)
    if not path:
        return None
    if path not in _MARGIN:
        from haslam.board.kicad_file import GR_SHAPES, _shape_layers, parse_board, shape_pieces
        geoms = []
        try:
            tree = parse_board(Path(path).read_text(encoding="utf-8"))
            for g in tree:
                if type(g) is list and g and g[0] in GR_SHAPES and "Margin" in _shape_layers(g):
                    opens, rings = shape_pieces(g)
                    geoms += [LineString(list(o)) for o in opens if len(list(o)) >= 2]
                    geoms += [Polygon(r).exterior for r in rings if len(r) >= 3]
        except Exception:  # noqa: BLE001 (an unreadable board has no margin edges we can honour)
            geoms = []
        _MARGIN[path] = unary_union(geoms) if geoms else None
    g = _MARGIN[path]
    if g is None:
        return None
    if clearance is None:
        clearance = float(getattr(board.rules, "edge_clearance", 0.0) or 0.0) if board.rules else 0.0
    return g.buffer(max(clearance, 0.01))


def pour_keepouts(board, layer, R):
    """Rule areas on `layer` that keep out copper pours but allow tracks (inside R): [Polygon]."""
    return [k.outline for k in board.keepouts if k.copperpour and not k.tracks and k.outline is not None
            and (not k.layers or layer in k.layers or any("*" in x for x in k.layers)) and k.outline.intersects(R)]


def _foes(board, info, R, fills=None, removed=(), extra=(), exclude=(), pour_keepouts=True):
    """Other nets' copper on the layer inside R (pads, tracks, vias), and no-net pads. Other nets' zones count by
    their KiCad fill (`fills`: {net: {layer: [Polygon]}}, haslam.route.critical_recheck.fills_of) when given,
    else by their outline (an outline overstates a zone that higher-priority zones cut). Tracks in `removed` (uuids)
    do not count; `extra` geometries (copper added on the layer: satellite routes, stubs) do."""
    from shapely.ops import unary_union
    from haslam.route.critical_recheck import pad_poly
    L = info["layer"]
    nets = set(info["nets"]) | set(exclude or ())
    removed = set(removed or ())
    g = [x for x in (extra or ()) if x.intersects(R)]
    for fp in board.footprints:
        for p in fp.pads:
            if (p.net in nets) or (L not in (p.layers or []) and not any("*" in x for x in p.layers or [])):
                continue
            pp = pad_poly(fp, p, L)
            if pp.intersects(R):
                g.append(pp)
    for t in board.tracks:
        if t.layer == L and t.net not in nets and t.uuid not in removed:
            tg = _track_geom(t)
            if tg.intersects(R):
                g.append(tg)
    from shapely.geometry import Point
    for v in board.vias:
        if v.net not in nets and R.intersects(Point(v.x, v.y).buffer(v.size / 2)):
            g.append(Point(v.x, v.y).buffer(v.size / 2))
    # rule areas on the layer that keep out tracks or pours: no stage copper there (pour_keepouts=False: areas that
    # keep out pours only are left to the caller, which may cross them with tracks)
    for k in board.keepouts:
        if (k.tracks or (k.copperpour and pour_keepouts)) and k.outline is not None and \
                (not k.layers or L in k.layers or any("*" in x for x in k.layers)) and k.outline.intersects(R):
            g.append(k.outline)
    # other nets' zones on the layer (their fill must keep reaching its pads: a stage pour never takes their space)
    # and board-level copper shapes of other nets (solid copper)
    if fills is not None:
        for n, by_layer in fills.items():
            if n not in nets:
                g += [x for x in (by_layer or {}).get(L) or [] if x.intersects(R)]
    else:
        for z in board.zones:
            if z.net not in nets and not getattr(z, "keepout", False) and z.outline is not None and \
                    L in (z.layers or []) and z.outline.intersects(R):
                g.append(z.outline)
    for n, by_layer in (board.copper or {}).items():
        if n not in nets:
            for gg in (by_layer or {}).get(L) or []:
                if gg.intersects(R):
                    g.append(gg)
    me = margin_edges(board)                  # Margin-layer lines: board edges for KiCad's edge clearance
    if me is not None and me.intersects(R):
        g.append(me)
    g += [x for x in footprint_copper(board, L) if x.intersects(R)]       # no-net footprint copper
    return unary_union(g) if g else None


def _net_pads(board, info, net, R):
    from haslam.route.critical_recheck import pad_poly
    L = info["layer"]
    out = []
    for fp in board.footprints:
        for p in fp.pads:
            if p.net == net and (L in (p.layers or []) or any("*" in x for x in p.layers or [])):
                pp = pad_poly(fp, p, L)
                if pp.intersects(R.buffer(0.01)):
                    out.append((fp, p, pp))
    return out


def _rasterize(geom, x0, y0, nx, ny, h):
    """Boolean mask of `geom` over pixel centres."""
    from shapely import contains_xy
    xs = x0 + (np.arange(nx) + 0.5) * h
    ys = y0 + (np.arange(ny) + 0.5) * h
    X, Y = np.meshgrid(xs, ys)
    return contains_xy(geom, X.ravel(), Y.ravel()).reshape(ny, nx)


def _mask_polys(mask, x0, y0, h):
    """Union of a mask's pixels as polygons (row runs merged first)."""
    from shapely.geometry import box
    from shapely.ops import unary_union
    rects = []
    for j in range(mask.shape[0]):
        row = mask[j]
        if not row.any():
            continue
        d = np.diff(np.concatenate(([0], row.astype(np.int8), [0])))
        starts, ends = np.where(d == 1)[0], np.where(d == -1)[0]
        for a, b in zip(starts, ends):
            rects.append(box(x0 + a * h, y0 + j * h, x0 + b * h, y0 + (j + 1) * h))
    return unary_union(rects) if rects else None


def _disk(r_px):
    r = max(0, int(math.ceil(r_px)))
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    return (xx * xx + yy * yy) <= r_px * r_px + 1e-9


def _dilate(mask, r_px):
    """Pixels whose centre lies within r_px of a set pixel's centre: binary dilation by the disk _disk(r_px), by
    the exact Euclidean distance transform (its cost does not grow with the radius)."""
    from scipy.ndimage import binary_dilation, distance_transform_edt
    if r_px <= 0 or not mask.any():
        return mask.copy()
    if r_px < 3:
        return binary_dilation(mask, structure=_disk(r_px))
    return distance_transform_edt(~mask) ** 2 <= r_px * r_px + 1e-9


def _graph(allowed, cost=None):
    """8-connected grid graph over the allowed pixels: (csr matrix, flat index of each node, node of each pixel). With
    `cost` (an array over the pixels), an edge weighs its length times the mean cost of its two pixels."""
    from scipy.sparse import csr_matrix
    flat = np.flatnonzero(allowed)
    idx = np.full(allowed.shape, -1, dtype=np.int64)
    idx.ravel()[flat] = np.arange(len(flat))
    n = len(flat)
    # Small grids do not justify loading the compiler. A CSR pointer has
    # to hold the number of directed edges, not just the number of nodes.
    # Opt-in (HASLAM_STAGE_NUMBA=1): the same graph, but stage synthesis time is charged to the counted clock, so
    # a host with numba (and a warm JIT cache) would get a different loop budget from one without.
    if (os.environ.get("HASLAM_STAGE_NUMBA") == "1" and not os.environ.get("HASLAM_NO_NUMBA")
            and 16384 <= n <= np.iinfo(np.int32).max // 8 and (cost is None or cost.dtype == np.float64)):
        try:
            from .grid_csr import build
            return csr_matrix(build(idx, flat, cost), shape=(n, n)), flat, idx
        except Exception:   # numba missing or failing (no cache locator, typing): the plain build
            pass
    return _graph_coo(idx, cost, n), flat, idx


def _graph_coo(idx, cost, n):
    from scipy.sparse import coo_matrix
    ny, nx = idx.shape
    rows, cols, w = [], [], []
    for dy, dx, c in ((0, 1, 1.0), (1, 0, 1.0), (1, 1, math.sqrt(2)), (1, -1, math.sqrt(2))):
        a = idx[0:ny - dy, max(0, -dx):nx - max(0, dx)]
        b = idx[dy:ny, max(0, dx):nx + min(0, dx)]
        ok = (a >= 0) & (b >= 0)
        rows.append(a[ok])
        cols.append(b[ok])
        if cost is None:
            w.append(np.full(int(ok.sum()), c))
        else:
            ca = cost[0:ny - dy, max(0, -dx):nx - max(0, dx)][ok]
            cb = cost[dy:ny, max(0, dx):nx + min(0, dx)][ok]
            w.append(c * 0.5 * (ca + cb))
    r, cc, ww = np.concatenate(rows), np.concatenate(cols), np.concatenate(w)
    # Store both directions. Dijkstra can then use directed=True to skip
    # building and traversing a redundant transpose for every candidate.
    G = coo_matrix((np.concatenate([ww, ww]), (np.concatenate([r, cc]), np.concatenate([cc, r]))), shape=(n, n)).tocsr()
    return G


def _geodesic(allowed, sources):
    """Geodesic distance (pixels) from the source pixels through the allowed pixels; inf elsewhere."""
    from scipy.sparse.csgraph import dijkstra
    d = np.full(allowed.shape, np.inf)
    al = allowed | sources
    G, flat, idx = _graph(al)
    src = idx[sources]
    src = src[src >= 0]
    if len(src) == 0:
        return d
    dist = dijkstra(G, directed=True, indices=src, min_only=True)
    d.ravel()[flat] = dist
    return d


def _route(allowed, tree, target):
    """Shortest 8-connected pixel path from `tree` to `target` through allowed pixels (mask), or None."""
    from scipy.sparse.csgraph import dijkstra
    al = allowed | tree | target
    G, flat, idx = _graph(al)
    src = idx[tree]
    src = src[src >= 0]
    if len(src) == 0:
        return None
    dist, pred, _srcs = dijkstra(G, directed=True, indices=src, min_only=True, return_predecessors=True)
    tg = idx[target]
    tg = tg[tg >= 0]
    if len(tg) == 0 or not np.isfinite(dist[tg]).any():
        return None
    k = tg[np.argmin(dist[tg])]
    path = np.zeros(allowed.shape, dtype=bool)
    while k >= 0:
        path.ravel()[flat[k]] = True
        k = pred[k]
    return path


def _route_many(allowed, tree, targets):
    """_route(allowed, tree, t) for every t in `targets`, from one shortest-path search over allowed | tree | all
    targets; a path that crosses another target's pixels outside `allowed` (which _route would not use) is searched
    again alone. Returns [path or None] in the order of `targets`."""
    from scipy.sparse.csgraph import dijkstra
    if not targets:
        return []
    anyt = np.zeros(allowed.shape, dtype=bool)
    for t in targets:
        anyt |= t
    al = allowed | tree | anyt
    G, flat, idx = _graph(al)
    src = idx[tree]
    src = src[src >= 0]
    if len(src) == 0:
        return [None] * len(targets)
    dist, pred, _srcs = dijkstra(G, directed=True, indices=src, min_only=True, return_predecessors=True)
    out = []
    for t in targets:
        tg = idx[t]
        tg = tg[tg >= 0]
        if len(tg) == 0 or not np.isfinite(dist[tg]).any():
            out.append(None)                         # (the search's graph holds _route's: none there either)
            continue
        k = tg[np.argmin(dist[tg])]
        path = np.zeros(allowed.shape, dtype=bool)
        while k >= 0:
            path.ravel()[flat[k]] = True
            k = pred[k]
        if (path & anyt & ~t & ~allowed & ~tree).any():
            path = _route(allowed, tree, t)          # it used another target's pixels: as _route alone
        out.append(path)
    return out


def _route_cost(allowed, tree, targets, cost, *, nearest=False):
    """For each target return (path, cost) through allowed | tree | that target, or None.
    With nearest=True only the cheapest candidates are required, preserving ties."""
    from scipy.sparse.csgraph import dijkstra
    if not targets or not tree.any():
        return [None] * len(targets)
    anyt = np.zeros(allowed.shape, dtype=bool)
    for t in targets:
        anyt |= t
    al = allowed | tree | anyt
    G, flat, idx = _graph(al, cost)
    src = idx[tree]
    src = src[src >= 0]
    if len(src) == 0:
        return [None] * len(targets)
    dist, pred, _srcs = dijkstra(G, directed=True, indices=src, min_only=True, return_predecessors=True)
    out = [None] * len(targets)
    hits = []
    for i, t in enumerate(targets):
        tg = idx[t]
        if tg.size:
            k = tg[np.argmin(dist[tg])]
            if np.isfinite(dist[k]):
                hits.append((float(dist[k]), i, k))
    # The negotiation loop needs only the cheapest target. With nonnegative
    # costs an illegal shortcut through a different target reaches that target
    # at an equal or lower cost. Keep checking in order for zero-cost ties.
    best = math.inf
    for d, i, k in sorted(hits):
        if nearest and d > best:
            break
        path = np.zeros(allowed.shape, dtype=bool)
        while k >= 0:
            path.ravel()[flat[k]] = True
            k = pred[k]
        t = targets[i]
        if len(targets) > 1 and (path & anyt & ~t & ~allowed & ~tree).any():
            out[i] = _route_cost(allowed, tree, [t], cost)[0]
        else:
            out[i] = (path, d)
        if out[i] is not None:
            best = min(best, out[i][1])
    return out


def _components(mask):
    from scipy.ndimage import label
    lab, n = label(mask, structure=np.ones((3, 3)))
    comps = [lab == i for i in range(1, n + 1)]
    return sorted(comps, key=lambda m: -int(m.sum()))


def partition(board, info, R, kept, sw_width, weights, grid, clearance=0.2, plane_nets=(), via_r=0.4,
              widths=None, via_check=None, fills=None, route_first=(), max_orders=8, slack=0.0, keepouts=None,
              removed=(), extra_foes=(), jumper=None, via_pitch=0.0, plane_joins=None, zone_joins=None):
    """Route, then pour, the stage nets inside R on the raster `grid` mm.

    1. Terminals: each stage net's pads and kept copper inside R, rasterized, grouped into connected pieces.
    2. Route (switch node, input rail, ground, output, in that order): the pieces of a net are joined into one tree
       by shortest paths whose centre line keeps clearance + width/2 from every other net's copper (other stage
       nets' pads and trees, foreign copper), each path `widths[net]` wide (switch node: sw_width). A piece of a net
       in `plane_nets` (a plane of that net on another layer) that cannot be reached gets a via beside it instead
       (via_r = via radius + clearance). Other unreachable pieces are reported, not hidden.
    3. Pour: every remaining free pixel goes to the stage net (not the switch node) whose tree is geodesically
       nearest (minus its weight), keeping a band of `clearance` between different nets; the switch node keeps
       only its corridor. Returns ({net: geometry}, notes with unreached pieces and the forced vias).

    Route orders: the given one and alternatives (plane nets last; a net left with unreached pieces moved earlier,
    up to `max_orders`; `route_first` nets lead). `slack` widens the clearance band (so KiCad's fill keeps the necks
    the raster keeps); `keepouts` {net or "*": {layer: [Polygon]}} are areas a net's copper avoids; `removed` tracks
    and `extra_foes` geometries adjust the foreign copper; `jumper` (dict(layer, check, width, clearance, foes,
    pitch)) lets a piece still unreached on the best order join through the other layer (notes["jumpers"]); a via
    beside a piece is joined to it by a track. A piece still sealed off (by the net's keepouts) after a via to the
    net's plane and a jumper is joined by a track through the keepouts (notes["through_keepout"]), and not at
    all when it holds one of `plane_joins` ({net: [geometry]}: the net's through vias and through-hole pads, which
    join it to its plane). New vias keep `via_pitch` apart."""
    from shapely.geometry import LineString, Point
    from shapely.ops import unary_union
    foes = _foes(board, info, R, fills, removed, extra_foes, pour_keepouts=False)
    x0, y0, x1, y1 = R.bounds
    h = grid
    nx, ny = max(1, int(math.ceil((x1 - x0) / h))), max(1, int(math.ceil((y1 - y0) / h)))
    inR = _rasterize(R, x0, y0, nx, ny, h)
    foe = _rasterize(foes, x0, y0, nx, ny, h) if foes is not None else np.zeros((ny, nx), bool)
    # pour-only keepouts: routes may cross them (written as tracks there), pours may not
    pk = pour_keepouts(board, info["layer"], R)
    pko = _rasterize(unary_union(pk), x0, y0, nx, ny, h) if pk else np.zeros((ny, nx), bool)
    seeds = {}
    for n in info["nets"]:
        geoms = [pp for _fp, _p, pp in _net_pads(board, info, n, R)] + list(kept.get(n) or [])
        if geoms:
            sm = _rasterize(unary_union(geoms), x0, y0, nx, ny, h)
            if not sm.any():                 # a pad only grazing the region: its nearest in-region pixel is its seed
                c = unary_union(geoms).centroid
                ix = min(max(int((c.x - x0) / h), 0), nx - 1)
                iy = min(max(int((c.y - y0) / h), 0), ny - 1)
                sm[iy, ix] = True
            inR |= sm                        # a seed's pixels are always part of the region
            seeds[n] = sm
    order = [n for n in (info["sw"], info["vin"], info["gnd"], info["vout"]) if n in seeds]
    order += [n for n in seeds if n not in order]
    widths = dict(widths or {})
    widths.setdefault(info["sw"], sw_width)
    c_px = (clearance + slack) / h
    # keepouts: {net or "*": {layer: [Polygon]}}: no copper of that net (any stage net for "*") there; the net's own
    # pads stay where they are (seeds are never cut)
    ko = {}
    for n in seeds:
        gs = [g for key in (n, "*") for g in (((keepouts or {}).get(key) or {}).get(info["layer"]) or [])]
        if gs:
            ko[n] = _rasterize(unary_union(gs), x0, y0, nx, ny, h) & ~seeds[n]
    nok = {n: ~ko[n] if n in ko else np.ones((ny, nx), bool) for n in seeds}
    # the narrowest route: it becomes zone copper, which KiCad's fill keeps only where it is at least the zone's
    # minimum thickness wide (the raster can lose one pixel of it), and never below the board's minimum track width
    min_w = max(float(getattr(board.rules, "track_min", 0.0) or 0.0) if board.rules else 0.0,
                STAGE_ZONE_MIN_THICKNESS + h)

    def _link(q, piece, fill_ok):
        """Pixels joining a via at pixel q to `piece` (its copper on this layer): its pad if that already overlaps
        the piece, else a track of the board's minimum width along the shortest legal path; None when none fits."""
        disk = np.zeros((ny, nx), bool)
        disk[q] = True
        disk = _dilate(disk, (via_r - clearance) / h)
        if (disk & piece).any():
            return disk
        centre = (fill_ok | piece) & ~_dilate(~(fill_ok | piece), min_w / 2 / h)
        path = _route(centre, disk & centre if (disk & centre).any() else disk, piece)
        if path is None:
            return None
        return disk | (_dilate(path, min_w / 2 / h) & (fill_ok | piece))

    def _jumper(n, comp, tree, fill_ok, notes):
        """A piece of net n the layer cannot reach: a via beside it, a track on the other layer, a via beside the
        net's tree (jumper: dict(net, layer, width, vias, segs) and the via disks' mask on this layer), or None."""
        from shapely.geometry import LineString
        L2, chk, w2, clr2 = jumper["layer"], jumper["check"](n), jumper["width"](n), jumper["clearance"]
        if chk is None:
            return None
        if "obst" not in jumper.setdefault("_cache", {}).setdefault(n, {}):
            g2 = jumper["foes"](n)
            jumper["_cache"][n]["obst"] = _rasterize(g2, x0, y0, nx, ny, h) if g2 is not None else \
                np.zeros((ny, nx), bool)
        # copper this synthesis already put on the other layer for other nets: their jumpers' tracks and vias, and
        # forced vias (a via's pad is on every layer)
        from shapely.geometry import Point
        from shapely.ops import unary_union
        vrad = via_r - clr2                                   # the via's pad radius
        mine = [Point(fx, fy).buffer(vrad) for m, fx, fy in notes["forced_vias"] if m != n]
        mine += [LineString([a, b]).buffer(j["width"] / 2) for j in notes.get("jumpers") or [] if j["net"] != n
                 for a, b in j["segs"]]
        mine = unary_union(mine) if mine else None
        obst = jumper["_cache"][n]["obst"]
        if mine is not None:
            obst = obst | _rasterize(mine, x0, y0, nx, ny, h)
        ok2 = inR & ~_dilate(obst, (clr2 + w2 / 2) / h + 1.0)
        room = fill_ok & ~_dilate(~fill_ok, via_r / h)
        pitch = max(2 * via_r, float(jumper.get("pitch") or 0.0))

        def sites(mask, limit):
            ys, xs = np.nonzero(mask)
            out = []
            for qq in range(0, len(xs), 2):
                vx, vy = x0 + (xs[qq] + 0.5) * h, y0 + (ys[qq] + 0.5) * h
                if chk.ok(vx, vy) and all(math.dist((vx, vy), (fx, fy)) >= pitch
                                          for _n, fx, fy in notes["forced_vias"]) and \
                        (mine is None or mine.distance(Point(vx, vy)) >= via_r):
                    out.append((ys[qq], xs[qq]))
                    if len(out) >= limit:
                        break
            return out
        # beside the piece, or inside it (a via in its own pad or pour, clear of its edge); "beside" searches 0.3 mm
        # past the via's clearance disk (a compute bound: _link joins a via at any distance)
        near1 = (_dilate(comp, (via_r + 0.3) / h) & room) | (comp & ~_dilate(~comp, (via_r - jumper["clearance"]) / h))
        cy, cx = np.mean(np.nonzero(comp)[0]), np.mean(np.nonzero(comp)[1])
        s1 = sorted(sites(near1, 400), key=lambda q: (q[0] - cy) ** 2 + (q[1] - cx) ** 2)[:12]
        if not s1:
            # none beside it: anywhere the piece reaches on this layer (_link joins it), nearest by path first
            s1 = _reach_sites(comp, fill_ok, room, sites)[:12]
        s2 = sites(_dilate(tree, (via_r + 0.3) / h) & room, 4000)
        if not s2:
            s2 = _reach_sites(tree, fill_ok, room, sites, limit=4000)
        if not s1 or not s2:
            return None
        tgt = np.zeros((ny, nx), bool)
        for q in s2:
            tgt[q] = True
        for q1 in s1:
            src1 = np.zeros((ny, nx), bool)
            src1[q1] = True
            far = tgt & ~_dilate(src1, pitch / h)          # the far via keeps the via pitch from this one
            if not far.any():
                continue
            pts = _route_pts(ok2 | src1, src1, far)
            if pts is None:
                continue
            q2 = pts[0]
            xy = [(x0 + (ix + 0.5) * h, y0 + (iy + 0.5) * h) for iy, ix in pts]
            if len(xy) < 2:
                continue
            line = LineString(xy).simplify(h * 0.5)
            cs = list(line.coords)
            v1 = (x0 + (q1[1] + 0.5) * h, y0 + (q1[0] + 0.5) * h)
            v2 = (x0 + (q2[1] + 0.5) * h, y0 + (q2[0] + 0.5) * h)
            if math.dist(v1, v2) < pitch:          # the jumper's own two vias keep the via pitch too
                continue
            # each via joined to its side on this layer (a via beside a piece is not yet part of it)
            l1, l2 = _link(q1, comp, fill_ok), _link(q2, tree, fill_ok)
            if l1 is None or l2 is None:
                continue
            disks = (l1 | l2) & (fill_ok | comp | tree)
            notes["forced_vias"] += [(n, v1[0], v1[1]), (n, v2[0], v2[1])]
            return dict(net=n, layer=L2, width=w2, vias=[v1, v2],
                        segs=[(tuple(a), tuple(b)) for a, b in zip(cs[:-1], cs[1:]) if math.dist(a, b) > 1e-4]), disks
        return None

    joins = {n: _rasterize(unary_union(gs), x0, y0, nx, ny, h) for n, gs in (plane_joins or {}).items() if gs}
    # each plane net's fill polygons on the other layers (KiCad's fill; zone outlines without fills), as the pixels
    # where a via's pad lies wholly inside them: a via joins the polygon it lands in, and only that one
    vpad = max(via_r - clearance, 0.0)
    plane_masks = {}
    for n in plane_nets:
        polys = [g for l, gs in ((fills or {}).get(n) or {}).items() if l != info["layer"] for g in gs] \
            if fills is not None else [z.outline for z in board.zones if z.net == n and z.outline is not None
                                       and any(l != info["layer"] for l in (z.layers or []))]
        ms = [m for m in (_rasterize(g.buffer(-vpad), x0, y0, nx, ny, h) for g in polys
                          if g.intersects(R) and not g.buffer(-vpad).is_empty) if m.any()]
        plane_masks[n] = ms
    # groups of a stage net's copper joined outside the stage (joined_copper): the pieces in R each touches are one
    zgroups = {n: [m for m in (_rasterize(g.intersection(R), x0, y0, nx, ny, h) for g in gs if g.intersects(R))
                   if m.any()] for n, gs in (zone_joins or {}).items()}

    def _overlaps(trees):
        """Pixels where one net's route comes within the clearance of another net's tree (a short)."""
        bad = np.zeros((ny, nx), bool)
        nets = list(trees)
        for i, a in enumerate(nets):
            ra = _dilate(trees[a] & ~seeds[a], c_px)
            for b_ in nets:
                if b_ != a:
                    bad |= ra & trees[b_]
        return bad

    def _negotiate(route_all, order, trees0, k0, rounds=NEGOTIATION_ROUNDS):
        """Negotiated routing from the sequential trees `trees0` (cost k0): (trees, notes) with fewer unreached
        pieces and no overlap, or None."""
        hist = np.zeros((ny, nx))
        prev, pfac = trees0, 0.5
        for _r in range(rounds):
            t2, n2 = route_all(order, nego=dict(hist=hist, pfac=pfac, prev=prev))
            bad = _overlaps(t2)
            if not bad.any():
                k = (sum(n2["unreached"].values()), sum((n2.get("through_keepout") or {}).values()))
                if k < k0:
                    n2["_nego"] = dict(hist=hist, pfac=pfac, prev=t2)
                    n2["negotiated"] = _r + 1
                    return t2, n2
                return None
            hist = hist + _dilate(bad, c_px)
            prev, pfac = t2, pfac * 2
        return None

    def _widest(w0, probe):
        """(width, probe(width)) for the widest width in [min_w, w0] whose probe finds a route (a route of width w
        fits wherever a wider one does), to the raster resolution h; (None, None) when even min_w finds none."""
        r = probe(w0)
        if r is not None or w0 <= min_w:
            return (w0, r) if r is not None else (None, None)
        lo_r = probe(min_w)
        if lo_r is None:
            return None, None
        lo, hi = min_w, w0
        while hi - lo > h:
            mid = (lo + hi) / 2
            r = probe(mid)
            if r is not None:
                lo, lo_r = mid, r
            else:
                hi = mid
        return lo, lo_r

    def _through(n, others, tree, comp):
        """A route of net n from `tree` to `comp` through n's keepouts (other copper keeps its clearance), as the
        pixels it adds, or None."""
        w0 = float(widths.get(n, max(0.3, sw_width)))
        w, path = _widest(w0, lambda w: _route(inR & ~_dilate(others, c_px + w / 2 / h), tree, comp))
        if path is None:
            return None
        return _dilate(path, w / 2 / h) & ((inR & ~_dilate(others, c_px)) | seeds[n])

    def _reach_sites(piece, fill_ok, room, accept, limit=400):
        """Via sites in `room` that `piece` reaches through fill_ok on this layer, nearest by path first, passing
        `accept(mask, limit)` (a site filter returning pixels)."""
        d = _geodesic(fill_ok | piece, piece)
        cand = room & np.isfinite(d) & ~piece
        if not cand.any():
            return []
        got = accept(cand, limit)
        return sorted(got, key=lambda q: d[q])

    def _plane_via(n, piece, fill_ok, notes, where=None):
        """A via of net n to its plane beside `piece`: the nearest pixel where a via disk fits in free space, clear of
        the vias and jumper tracks laid so far, joined to the piece (_link), inside the plane polygon mask `where`:
        (x, y, pixels) or None."""
        room = fill_ok & ~_dilate(~fill_ok, via_r / h)
        if where is not None:
            room &= where
        near = _dilate(piece, (via_r + 0.3) / h) & room
        jt = [LineString([a, b_]).buffer(j["width"] / 2) for j in notes.get("jumpers") or []
              if j["net"] != n for a, b_ in j["segs"]]
        jtracks = unary_union(jt) if jt else None
        ys, xs = np.nonzero(near)
        if not len(xs):
            # none beside it: anywhere the piece reaches on this layer (_link joins it), nearest by path first
            d = _geodesic(fill_ok | piece, piece)
            far = room & np.isfinite(d) & ~piece
            ys, xs = np.nonzero(far)
            if not len(xs):
                return None
            order = np.argsort(d[ys, xs])
        else:
            cy, cx = np.mean(np.nonzero(piece)[0]), np.mean(np.nonzero(piece)[1])
            order = np.argsort((ys - cy) ** 2 + (xs - cx) ** 2)
        for qq in order:
            vx, vy = x0 + (xs[qq] + 0.5) * h, y0 + (ys[qq] + 0.5) * h
            if (via_check is None or via_check.get(n) is None or via_check[n].ok(vx, vy)) and \
                    all(math.dist((vx, vy), (fx, fy)) >= max(2 * via_r, via_pitch)
                        for _n, fx, fy in notes["forced_vias"]) and \
                    (jtracks is None or jtracks.distance(Point(vx, vy)) >= via_r):
                lk = _link((ys[qq], xs[qq]), piece, fill_ok)
                if lk is not None:
                    return vx, vy, lk
                return None
        return None

    use_groups = [False]          # joined_copper groups count as joined: only when routing on the layer leaves pieces open

    def route_all(order, allow_jumper=False, nego=None, reserve=None):
        """Route the nets in `order` (one tree each). nego (negotiated routing: dict(hist, pfac, prev)): other nets'
        routes are passable at a price instead of walls: a pixel costs 1 + hist + pfac x (other routes that need it,
        this pass's or the previous pass's `prev`); pads, kept copper and foreign copper stay walls. reserve: {net:
        mask} corridors kept for one net: every other net's copper stays out of them."""
        trees, notes = {}, dict(unreached={}, forced_vias=[], order=list(order), narrowed=0)
        forced = notes["_forced"] = {}
        for n in order:
            nok_r = dict(nok)
            for m, rm in (reserve or {}).items():
                if m != n:
                    nok_r[n] = nok_r[n] & ~rm
            others = foe.copy()
            for m in seeds:
                if m != n:
                    others |= seeds[m]
            w0 = float(widths.get(n, max(0.3, sw_width)))
            cost = None
            if nego is None:
                for m, t in trees.items():
                    others |= t
            else:
                occ = np.zeros((ny, nx))
                for m in order:
                    if m == n:
                        continue
                    t = trees.get(m, (nego["prev"] or {}).get(m))
                    if t is not None:
                        occ += _dilate(t & ~seeds[m], c_px + w0 / 2 / h)
                cost = 1.0 + nego["hist"] + nego["pfac"] * occ
            fill_ok = inR & ~_dilate(others, c_px) & nok_r[n]
            comps = _components(seeds[n])
            tree = comps[0].copy() if comps else np.zeros((ny, nx), bool)
            left = comps[1:]
            # pieces joined off this layer are one piece: those touching one group of the net's copper that stays
            # (joined_copper: through vias, other layers' tracks and fills); the largest is the tree, the rest still
            # need a route or a via
            groups = list(zgroups.get(n) or []) if use_groups[0] else []
            if groups and len(comps) > 1:
                merged = []
                for c in comps:
                    hit = [i for i, gm in enumerate(merged) if any((c & g).any() and (gm & g).any() for g in groups)]
                    if hit:
                        merged[hit[0]] |= c
                        for i in sorted(hit[1:], reverse=True):
                            merged[hit[0]] |= merged.pop(i)
                    else:
                        merged.append(c.copy())
                merged.sort(key=lambda m: -int(m.sum()))
                tree, left = merged[0], merged[1:]
            # plane polygons the tree reaches already (through a via or through-hole pad of the net in it)
            on_plane = {i for i, pm in enumerate(plane_masks.get(n) or [])
                        if n in joins and (tree & joins[n] & _dilate(pm, vpad / h)).any()}
            centre = {}

            def connect():
                """Route the pieces in `left` that the tree can reach on this layer, nearest first."""
                nonlocal tree
                while left:
                    best = None
                    # the net's width; where it does not fit, the widest that does, down to the board's minimum track
                    def probe(w):
                        if w not in centre:                         # `others` is fixed while this net routes
                            centre[w] = inR & ~_dilate(others, c_px + w / 2 / h) & ~_dilate(~nok_r[n], w / 2 / h)
                        got = None
                        if cost is None:
                            for k, path in enumerate(_route_many(centre[w], tree, left)):
                                if path is not None and (got is None or path.sum() < got[1].sum()):
                                    got = (k, path)
                            return got
                        for k, pc in enumerate(_route_cost(centre[w], tree, left, cost, nearest=True)):
                            if pc is not None and (got is None or pc[1] < got[2]):
                                got = (k, pc[0], pc[1])
                        return got[:2] if got is not None else None
                    w, best = _widest(w0, probe)
                    if best is None:
                        break
                    k, path = best
                    notes["narrowed"] += int(w < w0)
                    if (path & pko).any():
                        # it crosses a rule area that keeps pours out: there it is a track of its width
                        pts = _route_pts(centre[w], tree, left[k]) or []
                        if len(pts) >= 2:
                            pm = np.zeros((ny, nx), bool)
                            for iy, ix in pts:
                                pm[iy, ix] = True
                            path = path | pm
                            xy = [(x0 + (ix + 0.5) * h, y0 + (iy + 0.5) * h) for iy, ix in pts]
                            cs = list(LineString(xy).simplify(h * 0.5).coords)
                            notes.setdefault("ko_tracks", []).extend(
                                (n, info["layer"], w, tuple(a), tuple(b_)) for a, b_ in zip(cs[:-1], cs[1:])
                                if math.dist(a, b_) > 1e-4)
                    tree |= (_dilate(path, w / 2 / h) & (fill_ok | seeds[n])) | left[k]
                    left.pop(k)
            connect()
            if left and nego is not None:
                # vias and jumpers for what is left keep clear of the other nets' routes as they stand
                for m in order:
                    t = trees.get(m, (nego["prev"] or {}).get(m)) if m != n else None
                    if t is not None:
                        others |= t
                fill_ok = inR & ~_dilate(others, c_px) & nok_r[n]
                centre.clear()
            held = []
            while left:
                connect()            # pieces a via, jumper or crossing below made reachable on this layer
                if not left:
                    break
                comp = left.pop(0)
                if n in plane_nets:
                    # a via to the net's plane beside the piece; it joins the piece to the tree only through a plane
                    # polygon the tree reaches too (a plane join of its own in it, or a via placed for it here)
                    done = False
                    for i, pm in sorted(enumerate(plane_masks.get(n) or []), key=lambda t: t[0] not in on_plane):
                        pv = _plane_via(n, comp, fill_ok, notes, where=pm)
                        if pv is None:
                            continue
                        if i not in on_plane:
                            notes["forced_vias"].append((n, pv[0], pv[1]))     # (the tree's via keeps clear of it)
                            tv = _plane_via(n, tree, fill_ok, notes, where=pm)
                            notes["forced_vias"].pop()
                            if tv is None:
                                continue
                            notes["forced_vias"].append((n, tv[0], tv[1]))
                            tree |= tv[2] & (fill_ok | tree)
                            on_plane.add(i)
                        notes["forced_vias"].append((n, pv[0], pv[1]))
                        tree |= comp | (pv[2] & (fill_ok | comp))
                        done = True
                        break
                    if done:
                        continue
                if allow_jumper and jumper is not None:
                    j = _jumper(n, comp, tree, fill_ok, notes)
                    if j is not None:
                        notes.setdefault("jumpers", []).append(j[0])
                        tree |= comp | j[1]
                        continue
                # last resort, for a piece the net's keepouts seal off (a rule area around a neighbouring pin): a track
                # through them; a keepout keeps the net's pour out, it cannot make the net's own pad open (a piece that
                # holds a through via or through-hole pad of a plane net is joined through the plane already)
                if allow_jumper and n in ko and not (comp & joins.get(n, np.zeros((ny, nx), bool))).any():
                    through = _through(n, others, tree, comp)
                    if through is not None:
                        forced[n] = forced.get(n, np.zeros((ny, nx), bool)) | through
                        notes.setdefault("through_keepout", {})[n] = notes.get("through_keepout", {}).get(n, 0) + 1
                        tree |= through | comp
                        continue
                notes["unreached"][n] = notes["unreached"].get(n, 0) + 1
                ys, xs = np.nonzero(comp)
                notes.setdefault("unreached_at", []).append((n, round(x0 + (xs.mean() + 0.5) * h, 3),
                                                             round(y0 + (ys.mean() + 0.5) * h, 3)))
                held.append(comp)    # open: part of the net's copper, not of its joined tree
                notes.setdefault("_held", []).append((n, comp))
            for comp in held:
                tree |= comp
            trees[n] = tree
        return trees, notes

    # route orders: the switch node always first (shortest, narrowest); nets that can fall back to a via to their
    # plane go after those that cannot; the first order that connects every net is kept, else the one leaving the
    # fewest pieces unreached
    base = [n for n in order if n != info["sw"]]
    late = [n for n in base if n in plane_nets]
    alt = [info["sw"]] + [n for n in base if n not in plane_nets] + late if info["sw"] in seeds else \
        [n for n in base if n not in plane_nets] + late
    # a net left with unreached pieces is routed earlier next (right after the switch node, then first of all):
    # nets routed before it can seal its pieces off (PST13 repair "lower that net's route order")
    head = [n for n in (route_first or ()) if n in seeds]
    queue = [head + [n for n in order if n not in head]] if head else []
    queue += [order, alt]
    tried, best, log = [], None, []
    while queue and len(tried) < max_orders:
        o = queue.pop(0)
        if o in tried:
            continue
        tried.append(o)
        trees, notes = route_all(o)
        # unreached pieces first, then routes laid through keepouts (an order that needs none is better)
        k = (sum(notes["unreached"].values()), sum((notes.get("through_keepout") or {}).values()))
        log.append((o, dict(notes["unreached"])))
        if best is None or k < best[0]:
            best = (k, trees, notes, o)
        if k == (0, 0):
            break
        for n in list(notes["unreached"]) + [m for m in notes.get("through_keepout") or {}
                                             if m not in notes["unreached"]]:
            rest = [m for m in o if m != n]
            if n != info["sw"] and info["sw"] in seeds:
                queue.append([info["sw"], n] + [m for m in rest if m != info["sw"]])
            queue.append([n] + rest)
    _k, trees, notes, order = best
    if best[0][0] and zgroups:
        # pieces left open: those joined off this layer by copper that stays (joined_copper) need no route here, which
        # frees the layer for the others (a stage-layer connection is preferred while every piece can have one)
        use_groups[0] = True
        t1, n1 = route_all(order)
        k1 = (sum(n1["unreached"].values()), sum((n1.get("through_keepout") or {}).values()))
        if k1 < best[0]:
            trees, notes, best = t1, n1, (k1, t1, n1, order)
        else:
            use_groups[0] = False
    if best[0][0]:
        # pieces walled off by other nets' routes: negotiate (PathFinder): every net takes its cheapest route, a
        # route through another net's costs more each round they overlap, until none overlaps; a net with another
        # way gives way to one without. Connections come before pour area (the pour takes what is left).
        ng = _negotiate(route_all, order, trees, best[0])
        if ng is not None:
            trees, notes = ng
    if sum(notes["unreached"].values()) and (jumper is not None or ko):
        # pieces no order reaches on this layer: jumpers through the other layer (PST13 repair "add a via")
        if notes.get("_nego") is not None:
            t2, n2 = route_all(order, allow_jumper=True, nego=notes["_nego"])
            if not _overlaps(t2).any():
                trees, notes = t2, dict(n2, _nego=notes["_nego"])
        else:
            trees, notes = route_all(order, allow_jumper=True)
    if sum(notes["unreached"].values()):
        # a piece still open: reserve for its net the corridor it would take were the other nets' routes not there
        # (pads and foreign copper stay walls), so a net that crossed it routes around or jumps the other layer;
        # kept when fewer pieces stay open than with the jumpers above
        reserve = {}
        for n, comp in notes.get("_held") or []:
            w = min_w
            hard = foe.copy()
            for m in seeds:
                if m != n:
                    hard |= seeds[m]
            mine = trees[n] & ~comp
            for m2, c2 in notes.get("_held") or []:
                if m2 == n:
                    mine &= ~c2
            centre_n = inR & ~_dilate(hard, c_px + w / 2 / h) & ~_dilate(~nok[n], w / 2 / h)
            path = _route(centre_n, mine, comp) if mine.any() else None
            if path is not None:
                reserve[n] = reserve.get(n, np.zeros((ny, nx), bool)) | _dilate(path, c_px + w / 2 / h)
        if reserve:
            t3, n3 = route_all(order, allow_jumper=jumper is not None, reserve=reserve)
            if sum(n3["unreached"].values()) < sum(notes["unreached"].values()) and not _overlaps(t3).any():
                trees, notes = t3, dict(n3, reserved=sorted(reserve))
    notes["orders_tried"] = log
    notes["_raster"] = dict(trees=trees, seeds=seeds, foe=foe, inR=inR, x0=x0, y0=y0, h=h, c_px=c_px, min_w=min_w,
                            nok=nok)   # (diagnostics)
    # pour: geodesic nearest tree, a clearance band between nets, the switch node kept to its corridor
    pour_nets = [n for n in order if n != info["sw"]]
    blocked = foe | trees.get(info["sw"], np.zeros((ny, nx), bool))
    D = {}
    for n in pour_nets:
        others = blocked.copy()
        for m in order:
            if m != n:
                others |= seeds[m] | trees[m]
        ok = inR & ~_dilate(others, c_px) & nok[n] & ~pko
        D[n] = _geodesic(ok, trees[n]) * h - float(weights.get(n, 0.0))
    out = {}
    for n in order:
        m = trees[n].copy()
        if n in D:
            dn = D[n]
            rest = np.min(np.stack([D[k] for k in D if k != n]), axis=0) if len(D) > 1 else np.full(dn.shape, np.inf)
            m |= np.isfinite(dn) & (dn + clearance + slack <= rest)
        if n in ko:
            m &= ~ko[n] | notes["_forced"].get(n, np.zeros((ny, nx), bool))   # routes laid through the keepouts
        m &= ~pko                            # no pour in a pour keepout (routes there are tracks: ko_tracks)
        g = _mask_polys(m & inR, x0, y0, h)
        if g is not None and not g.is_empty:
            out[n] = g.buffer(0)
    return out, notes


import contextvars

_VIP = contextvars.ContextVar("stage_via_in_pad", default="warn")    # set by synthesize (haslam.stage.options)
# under "forbid": the pads an intent's knobs.stage.exposed_pads approves {(ref, pad, net): approval}
# (haslam.stage.assembly.permissions), where a via of the approval's size may still go
_VIP_PADS = contextvars.ContextVar("stage_via_in_pad_pads", default=None)


def vip_policy():
    """The via-in-pad policy of the running synthesis, in haslam.stage.assembly.permissions' form: True any pad
    ("warn", "allow"), a dict only the approved pads, False none ("forbid")."""
    if _VIP.get() != "forbid":
        return True
    return _VIP_PADS.get() or False


def pad_approved(policy, fp, p, net, size, drill):
    """May a new via of `net` (size, drill) go in pad `p` of `fp` under `policy` (vip_policy)?"""
    if policy is True or not policy:
        return bool(policy)
    from haslam.stage.assembly import accepts
    rule = policy.get((fp.ref, p.number, p.net))
    return bool(rule) and p.net == net and accepts(rule, size, drill)


def vias_in_pads(board, nets=None, *, touch=False, baseline=None):
    """[(ref.pad, net, x, y)] of vias (of `nets`, else any) in an SMD pad of the via's own net: the via's centre
    inside the pad, or with `touch` its drill touching the pad's copper (a hole whose edge reaches the land wicks
    solder from it: the definition "forbid" judges new vias by, haslam.stage.assembly.check_board). `baseline` (a
    board or its path): only the vias not already on it (haslam.stage.assembly.added_vias)."""
    from shapely.geometry import Point
    from haslam.route.critical_recheck import pad_poly
    from haslam.stage.assembly import added_vias
    out = []
    pads = [(fp, p) for fp in board.footprints for p in fp.pads if not p.drill and p.net]
    for v in added_vias(board, baseline):
        if nets is not None and v.net not in nets:
            continue
        pt = Point(v.x, v.y)
        for fp, p in pads:
            if p.net == v.net and any(L in (p.layers or []) for L in ("F.Cu", "B.Cu")):
                L = "F.Cu" if "F.Cu" in p.layers else "B.Cu"
                g = pad_poly(fp, p, L)
                if (g.distance(pt) <= v.drill / 2) if touch else g.contains(pt):
                    out.append((f"{fp.ref}.{p.number}", v.net, round(v.x, 3), round(v.y, 3)))
                    break
    return out


class ViaCheck:
    """Where a through via of `net` may go: its pad keeps `clearance` from every other net's copper on every copper
    layer (tracks, pads, vias), its hole keeps the board's hole clearance from every hole and from other nets' pads,
    and it stays inside the outline less the edge clearance. Items in `removed` (uuids the cut deletes) do not count;
    `extra` geometries (other nets' copper the synthesis adds) and `banned` areas (spots KiCad rejected) do."""

    def __init__(self, board, net, size, drill, clearance, removed=(), extra=(), banned=(), pads_block=None,
                 approved=None):
        from shapely.geometry import LineString, Point
        from shapely.ops import unary_union
        from shapely.prepared import prep
        from haslam.route.critical_recheck import pad_poly
        removed = set(removed)
        r = board.rules
        self.size, self.drill = size, drill
        self.clr = clearance
        self.hclr = max(clearance, float(getattr(r, "hole_clearance", 0.0) or 0.0) if r else 0.0,
                        float(getattr(r, "hole_to_hole", 0.0) or 0.0) if r else 0.0)
        self.hole_cu = float(getattr(r, "hole_clearance", 0.0) or 0.0) if r else 0.0   # hole to other copper
        cu, holes = [], []
        for t in board.tracks:
            if t.net != net and t.uuid not in removed:
                cu.append(LineString([t.start, t.end]).buffer(t.width / 2))
        for v in board.vias:
            if v.uuid in removed:
                continue
            holes.append(Point(v.x, v.y).buffer(v.drill / 2))
            if v.net != net:
                cu.append(Point(v.x, v.y).buffer(v.size / 2))
        for fp in board.footprints:
            for p in fp.pads:
                if p.drill:
                    holes.append(Point(p.x, p.y).buffer(p.drill / 2))
                if p.net == net:
                    continue
                for L in (board.stackup.copper if board.stackup else ("F.Cu", "B.Cu")):
                    if L in (p.layers or []) or any("*" in x for x in p.layers or []):
                        cu.append(pad_poly(fp, p, L))
        for n, by_layer in (board.copper or {}).items():
            if n != net:
                for gs in (by_layer or {}).values():
                    cu += list(gs)
        for k in board.keepouts:                     # rule areas that keep out vias
            if k.vias and k.outline is not None:
                cu.append(k.outline)
        for L in (board.stackup.copper if board.stackup else ("F.Cu", "B.Cu")):
            cu += footprint_copper(board, L)         # no-net footprint copper (net-tie bridges, logos)
        cu += list(extra or ()) + list(banned or ())
        if pads_block if pads_block is not None else _VIP.get() == "forbid":
            # via-in-pad forbidden: every SMD pad (any net, the via's own included) is an obstacle for a via's barrel,
            # except a pad of the via's net in `approved` that admits this via (knobs.stage.exposed_pads; given only
            # by a caller that keeps the approval's count, thermal_vias)
            for fp in board.footprints:
                for p in fp.pads:
                    if not p.drill and not pad_approved(approved or False, fp, p, net, size, drill):
                        for L in (board.stackup.copper if board.stackup else ("F.Cu", "B.Cu")):
                            if L in (p.layers or []):
                                cu.append(pad_poly(fp, p, L))
        me = margin_edges(board)
        if me is not None:
            cu.append(me)
        self.cu = prep(unary_union(cu)) if cu else None
        self.holes = prep(unary_union(holes)) if holes else None
        edge = float(getattr(r, "edge_clearance", 0.0) or 0.0) if r else 0.0
        self.inside = prep(unary_union(board.outline).buffer(-edge)) if board.outline else None

    def ok(self, x, y):
        from shapely.geometry import Point
        p = Point(x, y)
        if self.inside is not None and not self.inside.contains(p.buffer(self.size / 2)):
            return False
        if self.cu is not None and (self.cu.intersects(p.buffer(self.size / 2 + self.clr)) or
                                    self.cu.intersects(p.buffer(self.drill / 2 + self.hole_cu))):
            return False
        if self.holes is not None and self.holes.intersects(p.buffer(self.drill / 2 + self.hclr)):
            return False
        return True


def via_pitch(board, size, drill, clearance):
    """Least centre distance between two new through vias of any nets: their pads `clearance` apart, their holes the
    board's hole-to-hole apart, and each hole the board's hole clearance from the other's pad."""
    r = board.rules
    h2h = float(getattr(r, "hole_to_hole", 0.0) or 0.0) if r else 0.0
    hcl = float(getattr(r, "hole_clearance", 0.0) or 0.0) if r else 0.0
    return max(size + clearance, drill + h2h, (size + drill) / 2 + hcl)


def ground_vias(board, info, gnd_geom, n_vias, size, drill, clearance, check=None, taken=(), pitch=None, grid=0.05):
    """Up to n_vias via centres in the ground pour, nearest first to the loop's ground terminals, each passing
    `check` (ViaCheck) and spaced from `taken` ones."""
    from shapely.geometry import Point
    if gnd_geom is None or gnd_geom.is_empty or n_vias <= 0:
        return []
    from haslam.route.critical_recheck import pad_poly
    terms = [pad_poly(fp, p, info["layer"]) for fp, p in info["terms"] if p.net == info["gnd"]]
    if not terms:
        return []
    inner = gnd_geom.buffer(-(size / 2 + grid))      # the pour is a raster polygon: its edge is known to one pixel
    if inner.is_empty:
        return []
    pitch = max(pitch or 0.0, size + clearance)
    x0, y0, x1, y1 = inner.bounds
    cand = []
    step = pitch / 2
    for x in np.arange(x0, x1 + 1e-9, step):
        for y in np.arange(y0, y1 + 1e-9, step):
            p = Point(x, y)
            if inner.contains(p):
                cand.append((min(t.distance(p) for t in terms), x, y))
    cand.sort()
    chosen = []
    for _d, x, y in cand:
        if check is not None and not check.ok(x, y):
            continue
        if all(math.dist((x, y), c) >= pitch for c in list(chosen) + list(taken)):
            chosen.append((x, y))
            if len(chosen) >= n_vias:
                break
    return chosen


def _remove_zones(path_in, path_out, uuids):
    from haslam.route.critical_write import _blocks, _eat_newline, _uuid_of
    text = Path(path_in).read_text(encoding="utf-8")
    uuids = set(uuids)
    out, pos = [], 0
    for head, a, b in _blocks(text, ("zone",)):
        if _uuid_of(text[a:b]) in uuids:
            out.append(text[pos:a])
            pos = _eat_newline(text, b)
    out.append(text[pos:])
    Path(path_out).write_text("".join(out), encoding="utf-8")


def _via_spec(board, net):
    r = board.rules
    nc = None
    if r is not None and board.nets.get(net) is not None:
        nc = (r.netclasses or {}).get(board.nets[net].netclass)
    size = (nc.via_diameter if nc and nc.via_diameter else None) or max(0.6, (r.via_min if r else 0) or 0)
    drill = (nc.via_drill if nc and nc.via_drill else None) or max(0.3, (r.via_drill_min if r else 0) or 0)
    clr = (nc.clearance if nc and nc.clearance else None) or max(0.2, (r.clearance if r else 0) or 0)
    return size, drill, clr




def _track_spec(board, net):
    r = board.rules
    nc = None
    if r is not None and board.nets.get(net) is not None:
        nc = (r.netclasses or {}).get(board.nets[net].netclass)
    w = (nc.track_width if nc and nc.track_width else None) or max(0.2, (r.track_min if r else 0) or 0)
    clr = (nc.clearance if nc and nc.clearance else None) or max(0.2, (r.clearance if r else 0) or 0)
    return w, clr


def _route_pts(allowed, tree, target):
    """Shortest 8-connected pixel path from `tree` to `target` through allowed pixels: [(iy, ix)] in order, or None."""
    from scipy.sparse.csgraph import dijkstra
    al = allowed | tree | target
    G, flat, idx = _graph(al)
    src = idx[tree]
    src = src[src >= 0]
    tg = idx[target]
    tg = tg[tg >= 0]
    if len(src) == 0 or len(tg) == 0:
        return None
    dist, pred, _s = dijkstra(G, directed=True, indices=src, min_only=True, return_predecessors=True)
    if not np.isfinite(dist[tg]).any():
        return None
    k = tg[np.argmin(dist[tg])]
    out = []
    nx = allowed.shape[1]
    while k >= 0:
        f = flat[k]
        out.append((f // nx, f % nx))
        k = pred[k]
    return out


def _dangling(board, net, layer, R, fills):
    """Track ends of `net` on `layer` inside R that touch no other copper of the net (their pad moved away)."""
    from shapely.geometry import Point
    from shapely.ops import unary_union
    from haslam.route.critical_recheck import pad_poly
    ts = [t for t in board.tracks if t.net == net and t.layer == layer]
    if not ts:
        return []
    base = []
    for fp in board.footprints:
        for p in fp.pads:
            if p.net == net and (layer in (p.layers or []) or any("*" in x for x in p.layers or [])):
                base.append(pad_poly(fp, p, layer))
    base += [Point(v.x, v.y).buffer(v.size / 2) for v in board.vias if v.net == net]
    base += list(((fills or {}).get(net) or {}).get(layer) or [])
    base += list(((board.copper or {}).get(net) or {}).get(layer) or [])
    geoms = [_track_geom(t) for t in ts]
    out = []
    for i, t in enumerate(ts):
        rest = base + geoms[:i] + geoms[i + 1:]
        other = unary_union(rest) if rest else None
        for e in (t.start, t.end):
            pe = Point(e)
            if R.contains(pe) and (other is None or other.distance(pe) > 1e-3):
                out.append((t.uuid, e))
    return out


def satellite_plan(board, info, R, fills, pads, grid, stage_removed=(), stage_seeds=(), gap=0.1, skip=(), stale=(),
                   dangling=True):
    """Re-route the stage's satellite nets that the parts' new poses left stale.

    A satellite net is a non-stage net with tracks on the stage layer inside R (bootstrap, feedback tap, enable, ...).
    It is stale when one of those tracks crowds another net's pad (a moved part sits on it) or ends in the air inside
    R (its pad moved). A stale net's tracks wholly inside R are removed, crossing ones that crowd a pad are trimmed to
    their clear stubs outside R, and its pieces in R (pads, remaining tracks, stubs, vias, its own fill) are joined by
    narrow tracks (the net's class width) with the raster router, clear of every other net's copper and of the stage
    nets' pads and kept copper (the stage pours come afterwards and avoid these tracks). Nets in `skip` are left as
    they are; a net whose pieces cannot all be joined is left as it is too (the legality check reports it).
    `stale` track uuids count as crowding (KiCad named them). dangling=False (another copper layer, info["nets"]
    empty): only the stale tracks and those left ending in the air (a part on that side moved; judged with the
    layer's `fills`) are removed and the gaps routed, other nets' zones there being no obstacle (they refill around
    a track), so the net's other copper on that layer, and the planes around it, stay as they were.
    Returns dict(removed=[uuid], tracks=[(net, layer, width, a, b)], nets={net: status})."""
    from shapely.geometry import LineString, Point
    from shapely.ops import unary_union
    from haslam.route.critical_recheck import pad_poly
    L = info["layer"]
    stage = set(info["nets"])
    skip = set(skip or ())
    cands = {t.net for t in board.tracks if t.layer == L and t.net and t.net not in stage
             and t.net not in skip and R.intersects(_track_geom(t))}
    # satellite vias a moved part's pad now crowds (KiCad clearance on the stage layer): relocated below
    crowded = [v for v in board.vias if dangling and v.net and v.net not in stage and v.net not in skip
               and v.uuid not in set(stage_removed) and R.contains(Point(v.x, v.y))
               and pads.crowds(Point(v.x, v.y).buffer(v.size / 2), v.net)]
    cands = sorted(cands | {v.net for v in crowded})
    res = dict(removed=[], tracks=[], nets={}, vias=[])
    added_geoms = []
    x0, y0, x1, y1 = R.bounds
    h = grid
    nx, ny = max(1, int(math.ceil((x1 - x0) / h))), max(1, int(math.ceil((y1 - y0) / h)))
    inR = None
    for n in cands:
        ts = [t for t in board.tracks if t.net == n and t.layer == L and R.intersects(_track_geom(t))]
        trims = {t.uuid: trim_stale(board, t, R, pads, gap, stale) for t in ts}
        # (another layer: ends left in the air by a part that moved, judged with that layer's fills)
        dang = _dangling(board, n, L, R, fills)
        dang_ids = {u for u, _e in dang}
        crowd_n = [v for v in crowded if v.net == n]
        if all(v is None for v in trims.values()) and not dang and not crowd_n:
            continue
        w, clr = _track_spec(board, n)
        rm, stubs, pieces = [], [], []
        moved_vias, links = [], []
        for v in crowd_n:
            got = _relocate_via(board, info, R, fills, v, grid,
                                removed=set(stage_removed) | set(res["removed"]) | {v.uuid},
                                extra=list(stage_seeds) + added_geoms +
                                [Point(x, y).buffer(sz / 2) for _m, x, y, sz, _d in res["vias"]])
            if got is None:
                continue
            (vx, vy), lk = got
            rm.append(v.uuid)
            moved_vias.append((n, vx, vy, v.size, v.drill))
            links += lk
        for t in ts:
            g = _track_geom(t)
            if R.contains(g) and (dangling or trims[t.uuid] is not None or t.uuid in dang_ids):
                rm.append(t.uuid)     # (other layer: only the stale tracks go; the rest of the net's copper stays)
            elif trims[t.uuid] is not None:
                rm.append(t.uuid)
                for a, b in trims[t.uuid]:
                    stubs.append((n, L, t.width, a, b))
                    pieces.append(LineString([a, b]).buffer(t.width / 2))
            else:
                pieces.append(g)
        for fp in board.footprints:
            for p in fp.pads:
                if p.net == n and (L in (p.layers or []) or any("*" in x for x in p.layers or [])):
                    pp = pad_poly(fp, p, L)
                    if pp.intersects(R):
                        pieces.append(pp)
        pieces += [Point(v.x, v.y).buffer(v.size / 2) for v in board.vias if v.net == n and R.contains(Point(v.x, v.y))
                   and v.uuid not in rm]
        pieces += [Point(x, y).buffer(sz / 2) for _m, x, y, sz, _d in moved_vias]
        pieces += [g for g in ((fills or {}).get(n) or {}).get(L) or [] if g.intersects(R)]
        pieces = [g for g in pieces if g.intersects(R)]
        if inR is None:
            inR = _rasterize(R, x0, y0, nx, ny, h)
        own = _rasterize(unary_union(pieces), x0, y0, nx, ny, h) if pieces else np.zeros((ny, nx), bool)
        comps = _components(own)
        new = []
        if len(comps) > 1:
            removed_all = set(stage_removed) | set(res["removed"]) | set(rm)
            # (another layer: other nets' zones are no obstacle, they refill around a track)
            obst_g = _foes(board, info, R, fills if dangling else {}, removed_all, list(stage_seeds) + added_geoms,
                           exclude=(n,))
            obst = _rasterize(obst_g, x0, y0, nx, ny, h) if obst_g is not None else np.zeros((ny, nx), bool)
            obst &= ~own
            centre_ok = (inR | own) & ~_dilate(obst, (clr + w / 2) / h + 1.0)
            tree = comps[0].copy()
            left = comps[1:]
            while left:
                best = None
                for k, comp in enumerate(left):
                    pts = _route_pts(centre_ok, tree, comp)
                    if pts is not None and (best is None or len(pts) < len(best[1])):
                        best = (k, pts)
                if best is None:
                    break
                k, pts = best
                xy = [(x0 + (ix + 0.5) * h, y0 + (iy + 0.5) * h) for iy, ix in pts]
                if len(xy) == 1:
                    xy = xy * 2
                line = LineString(xy).simplify(h * 0.5) if len(xy) > 2 else LineString(xy)
                cs = list(line.coords)
                for a, b in zip(cs[:-1], cs[1:]):
                    if math.dist(a, b) > 1e-4:
                        new.append((n, L, w, tuple(a), tuple(b)))
                path = np.zeros_like(tree)
                for iy, ix in pts:
                    path[iy, ix] = True
                tree |= _dilate(path, w / 2 / h) | left[k]
                left.pop(k)
            if left:
                res["nets"][n] = dict(status="unrouted", pieces_left=len(left), dangling=len(dang))
                continue
        res["removed"] += rm
        res["tracks"] += stubs + new + links
        res["vias"] += moved_vias
        added_geoms += [LineString([a, b]).buffer(ww / 2) for _n, lay, ww, a, b in stubs + new if lay == L]
        added_geoms += [Point(x, y).buffer(sz / 2) for _m, x, y, sz, _d in moved_vias]
        res["nets"][n] = dict(status="rerouted", removed=len(rm), stubs=len(stubs), tracks=len(new),
                              dangling=len(dang), vias_moved=len(moved_vias))
    return res


def _relocate_via(board, info, R, fills, v, grid, removed=(), extra=()):
    """A new spot for via `v` (of a satellite net) that a moved pad crowds: the nearest raster point of R (a pitch
    of `grid`) where a via of its size passes ViaCheck (clear of every other net on every layer, and of `extra`
    copper the synthesis adds) and from which a track of each other layer's width reaches the old spot clear of
    other nets there (those layers' tracks end at the old spot). Returns ((x, y), [(net, layer, width, a, b)]) or
    None."""
    from shapely.geometry import LineString, Point
    L = info["layer"]
    n = v.net
    gone = set(removed or ())
    _w, clr = _track_spec(board, n)
    ends = {}
    for t in board.tracks:
        if t.net == n and t.layer != L and t.uuid not in gone and \
                min(math.dist(t.start, (v.x, v.y)), math.dist(t.end, (v.x, v.y))) <= v.size / 2 + 1e-6:
            ends[t.layer] = min(ends.get(t.layer, t.width), t.width)
    chk = ViaCheck(board, n, v.size, v.drill, clr, removed=gone, extra=extra)
    foes = {lay: _foes(board, dict(info, layer=lay, nets=[n]), R, fills, gone, ()) for lay in ends}
    x0, y0, x1, y1 = R.bounds
    xs = np.arange(x0 + grid / 2, x1, grid)
    ys = np.arange(y0 + grid / 2, y1, grid)
    X, Y = np.meshgrid(xs, ys)
    d = np.hypot(X - v.x, Y - v.y).ravel()
    for i in np.argsort(d):
        x, y = float(X.ravel()[i]), float(Y.ravel()[i])
        if not R.contains(Point(x, y)) or not chk.ok(x, y):
            continue
        links, ok = [], True
        for lay, tw in ends.items():
            seg = LineString([(v.x, v.y), (x, y)]).buffer(tw / 2)
            if foes[lay] is not None and seg.distance(foes[lay]) < clr:
                ok = False
                break
            links.append((n, lay, tw, (v.x, v.y), (x, y)))
        if ok:
            return (x, y), links
    return None


def _joined_on_layer(board, info, R, fills, net, at, removed=()):
    """The parts, on the stage layer and outside R, of `net`'s copper that KiCad connects to the item at `at` (on
    any layer), nearest R first ([] or None when there are none)."""
    from shapely.geometry import Point
    from shapely.ops import unary_union
    from shapely.strtree import STRtree
    from haslam.route.critical_recheck import pad_poly
    L = info["layer"]
    cu_layers = list(board.stackup.copper) if board.stackup else ["F.Cu", "B.Cu"]
    gone = set(removed or ())
    items = []
    for t in board.tracks:
        if t.net == net and t.uuid not in gone:
            items.append((_track_geom(t), {t.layer}))
    for v in board.vias:
        if v.net == net and v.uuid not in gone:
            items.append((Point(v.x, v.y).buffer(v.size / 2), set(v.layers or cu_layers)))
    for fp in board.footprints:
        for p in fp.pads:
            if p.net == net:
                lays = [l for l in cu_layers if l in (p.layers or []) or any("*" in x for x in p.layers or [])]
                for l in lays:
                    items.append((pad_poly(fp, p, l), set(lays) if p.drill else {l}))
    for l, gs in ((fills or {}).get(net) or {}).items():
        for g in gs:
            parts = getattr(g.difference(R), "geoms", [g.difference(R)]) if l == L else [g]
            items += [(q, {l}) for q in parts if not q.is_empty and q.area > 0]
    if not items:
        return None
    parent = list(range(len(items)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    tree = STRtree([g for g, _l in items])
    for i, (g, ls) in enumerate(items):
        for j in tree.query(g):
            j = int(j)
            if j > i and ls & items[j][1] and g.intersects(items[j][0]):
                a, b = find(i), find(j)
                if a != b:
                    parent[a] = b
    start = [i for i, (g, _l) in enumerate(items) if g.distance(at) < 1e-3]
    if not start:
        # (a zone's reported position is any point of its outline: the net's copper nearest to it)
        start = [min(range(len(items)), key=lambda i: items[i][0].distance(at))]
    root = find(start[0])
    on_l = [g.difference(R) for i, (g, ls) in enumerate(items) if find(i) == root and L in ls]
    on_l = [q for g in on_l for q in getattr(g, "geoms", [g]) if not q.is_empty and q.area > 0]
    return sorted(on_l, key=lambda q: q.distance(R))


def port_route(board, info, R, fills, net, pos, grid, removed=(), extra=()):
    """A track of `net` on the stage layer from its copper outside R at `pos` (the piece KiCad reports open: a pad,
    track or zone fill there) to R, clear of every other net's copper (other stage nets included) by KiCad's
    clearance: the stage's way back to a network of its net that the moved parts left behind. Returns
    dict(tracks=[(net, layer, width, a, b)], seed=its part inside R) or None (the piece is not on the layer, reaches
    R already, or no route fits)."""
    from shapely.geometry import LineString, Point
    from shapely.ops import unary_union
    from haslam.route.critical_recheck import pad_poly
    L = info["layer"]
    w, clr = _track_spec(board, net)
    gone = set(removed or ())
    own = [pad_poly(fp, p, L) for fp in board.footprints for p in fp.pads if p.net == net
           and (L in (p.layers or []) or any("*" in x for x in p.layers or []))]
    own += [_track_geom(t) for t in board.tracks if t.net == net and t.layer == L and t.uuid not in gone]
    own += list(((fills or {}).get(net) or {}).get(L) or []) + list(((board.copper or {}).get(net) or {}).get(L) or [])
    if not own:
        return None
    u = unary_union(own)
    pieces = list(getattr(u, "geoms", [u]))
    at = Point(pos)
    piece = min(pieces, key=lambda g: g.distance(at))
    if piece.distance(at) > w:
        # the open item is on another layer (a plane): the stage-layer copper outside R that KiCad joins to it,
        # nearest first, the first a route reaches R from
        for cand in _joined_on_layer(board, info, R, fills, net, at, gone) or []:
            r = port_route(board, info, R, fills, net, cand.representative_point().coords[0], grid, removed, extra)
            if r is not None:
                return r
        return None
    if piece.intersects(R):
        return None
    win = unary_union([R, piece]).envelope.buffer(clr + w)
    if board.outline:
        edge = float(getattr(board.rules, "edge_clearance", 0.0) or 0.0) if board.rules else 0.0
        win = win.intersection(unary_union(board.outline).buffer(-edge))
    if win.is_empty:
        return None
    # other nets' copper; the stage nets' zone fills are not obstacles (the stage pours replace them inside R, and a
    # staying stage pour refills around the track), their pads, tracks and vias are
    stage = set(info["nets"])
    fl = {n: v for n, v in (fills or {}).items() if n not in stage}
    foes = _foes(board, dict(info, nets=[net]), win, fl, gone, extra, pour_keepouts=False)
    x0, y0, x1, y1 = win.bounds
    h = grid
    nx, ny = max(1, int(math.ceil((x1 - x0) / h))), max(1, int(math.ceil((y1 - y0) / h)))
    inW = _rasterize(win, x0, y0, nx, ny, h)
    foe = _rasterize(foes, x0, y0, nx, ny, h) if foes is not None else np.zeros((ny, nx), bool)
    src = _rasterize(piece, x0, y0, nx, ny, h)
    foe &= ~src
    centre_ok = inW & ~_dilate(foe, (clr + w / 2) / h + 1.0)    # (+1 pixel: the raster's quantization)
    tgt = _rasterize(R, x0, y0, nx, ny, h) & centre_ok
    if not src.any() or not tgt.any():
        return None
    pts = _route_pts(centre_ok | src, src, tgt)
    if pts is None:
        return None
    xy = [(x0 + (ix + 0.5) * h, y0 + (iy + 0.5) * h) for iy, ix in pts]
    if len(xy) < 2:
        return None
    cs = list(LineString(xy).simplify(h * 0.5).coords)
    segs = [(net, L, w, tuple(a), tuple(b)) for a, b in zip(cs[:-1], cs[1:]) if math.dist(a, b) > 1e-4]
    if not segs:
        return None
    seed = unary_union([LineString([a, b]).buffer(w / 2) for _n, _l, _w, a, b in segs]).intersection(R)
    return dict(tracks=segs, seed=seed)


def thermal_pads(board, cell, info):
    """The thermal pads of the stage's heat sources on the stage layer: for the controller and the switches
    (high, low, rectifier), the footprint's SMD pad on a stage net that is larger than every other pad of it (an
    exposed pad or tab). [(footprint, pad, polygon)], largest first."""
    from haslam.route.critical_recheck import pad_poly
    by = {fp.uuid: fp for fp in board.footprints}
    L = info["layer"]
    uids = [cell.get("controller")] + [v for v in (cell.get("switches") or {}).values() if v]
    out, seen = [], set()
    for u in uids:
        fp = by.get(u)
        if fp is None or fp.uuid in seen:
            continue
        seen.add(fp.uuid)
        pads = [(p, pad_poly(fp, p, L)) for p in fp.pads if L in (p.layers or [])]
        if len(pads) < 2:
            continue
        pads.sort(key=lambda t: -t[1].area)
        (p0, g0), (_p1, g1) = pads[0], pads[1]
        if g0.area > g1.area + 1e-9 and not p0.drill and p0.net in info["nets"]:
            out.append((fp, p0, g0))
    return sorted(out, key=lambda t: -t[2].area)


def thermal_vias(board, info, fills, tpads, n_total, size, drill, clearance, parts, taken=(), check=None,
                 mode="warn", grid=0.05, approved=None):
    """Up to `n_total` thermal vias for the thermal pads (thermal_pads), shared round-robin, largest pad first: in
    the pad (via in pad: mode "warn" or "allow"), or with mode "forbid" in a ring in the pad net's pour around it,
    except in a pad `approved` ({(ref, pad, net): approval}, haslam.stage.assembly.permissions) admits for a via of
    this size, which takes at most its approval's max_new in the pad;
    each one's pad inside a fill polygon of the pad's net on another layer (the plane it carries the heat to),
    passing `check(net)` (ViaCheck), spaced by the board's hole-to-hole from the same net's vias and by via_pitch
    from other nets' vias in `taken` [(net, x, y)]. Returns [(net, x, y, "REF.pad")], nearest the pad's centre
    first."""
    from shapely.geometry import Point
    from shapely.ops import unary_union
    L = info["layer"]
    r = board.rules
    h2h = float(getattr(r, "hole_to_hole", 0.0) or 0.0) if r else 0.0
    same = max(drill + h2h, 1e-6)
    other = via_pitch(board, size, drill, clearance)
    placed = list(taken)
    queues = []
    for fp, p, g in tpads:
        planes = [x for l, gs in ((fills or {}).get(p.net) or {}).items() if l != L for x in gs]
        if not planes:
            continue
        plane = unary_union(planes).buffer(-size / 2)
        if plane.is_empty:
            continue
        c = g.centroid
        in_pad = mode != "forbid" or pad_approved(approved or False, fp, p, p.net, size, drill)
        if not in_pad:
            pour = parts.get(p.net)
            if pour is None or pour.is_empty:
                continue
            area = pour.buffer(-(size / 2 + grid)).difference(g.buffer(size / 2 + clearance))
        else:
            area = g.buffer(-size / 2)
        area = area.intersection(plane)
        if area.is_empty:
            continue
        x0, y0, x1, y1 = area.bounds
        k0x, k1x = math.floor((x0 - c.x) / same), math.ceil((x1 - c.x) / same)
        k0y, k1y = math.floor((y0 - c.y) / same), math.ceil((y1 - c.y) / same)
        cand = [(c.x + i * same, c.y + j * same) for i in range(k0x, k1x + 1) for j in range(k0y, k1y + 1)]
        cand = sorted((q for q in cand if area.contains(Point(q))), key=lambda q: math.dist(q, (c.x, c.y)))
        cap = (approved or {}).get((fp.ref, p.number, p.net), {}).get("max_new") if mode == "forbid" else None
        queues.append((p.net, f"{fp.ref}.{p.number}", cand, cap if in_pad else None))
    out = []
    while len(out) < n_total and any(q[2] for q in queues):
        for net, ref, cand, cap in queues:
            if len(out) >= n_total:
                break
            if cap is not None and sum(o[3] == ref for o in out) >= cap:
                cand.clear()           # the pad's approval admits no more
                continue
            chk = check(net) if check is not None else None
            while cand:
                x, y = cand.pop(0)
                if all(math.dist((x, y), (fx, fy)) >= (same if fn == net else other) for fn, fx, fy in placed) \
                        and (chk is None or chk.ok(x, y)):
                    placed.append((net, x, y))
                    out.append((net, x, y, ref))
                    break
    return out


def spread_area(board, info, R, fills, parts, net, pad, spread, clearance):
    """Stage-layer copper of `net` beyond R within `spread` mm of the thermal pad `pad`: inside the board less its
    edge clearance, clear (by `clearance`) of every other net's zone fill and of the other stage pours, out of rule
    areas that keep pours out. KiCad's fill keeps the clearance to pads, tracks and vias and drops islands."""
    from shapely.ops import unary_union
    if spread <= 0:
        return None
    L = info["layer"]
    g = pad.buffer(spread).difference(R)
    if board.outline:
        edge = float(getattr(board.rules, "edge_clearance", 0.0) or 0.0) if board.rules else 0.0
        g = g.intersection(unary_union(board.outline).buffer(-edge))
    cut = [x for n, by in (fills or {}).items() if n != net for x in (by or {}).get(L) or []]
    cut += [x for m, x in parts.items() if m != net and x is not None]
    cut += [k.outline for k in board.keepouts if (k.copperpour or k.tracks) and k.outline is not None
            and (not k.layers or L in k.layers or any("*" in y for y in k.layers))]
    cut += footprint_copper(board, L)
    if cut:
        me_err = float(getattr(board.rules, "max_error", 0.0) or 0.0) if board.rules else 0.0
        g = g.difference(unary_union(cut).buffer(clearance + me_err))     # (+ KiCad's arc error: buffers are polygons)
    me = margin_edges(board)
    if me is not None:
        g = g.difference(me)
    return None if g.is_empty else g


_CHAN = {}        # the last synthesis' escape channels (key, the board it holds alive, value)


def _synth_once(b, src, dst, cell, fills, margin, sw_width, n_vias, weights, grid, keep_nets, keepouts, route_first,
                slack, via_bans, via_hints, satellites, sat_skip, stale=(), drop_vias=(), fixed_vias=(),
                allow_human_copper=True, ports=(), n_thermal_vias=0, spread_mm=0.0, ep_connect=None, escapes=None):
    from shapely.geometry import LineString, Point
    from haslam.route.critical_write import append_items, edit, new_uuid
    info = stage_info(b, cell)
    R = region_of(b, info, margin)
    L = info["layer"]
    size, drill, clr = _via_spec(b, info["gnd"])
    pads = PadIndex(b, L)
    gap = 0.0            # PadIndex.crowds: KiCad's clearance between the track's net and each pad
    trims = {}
    held_z = []
    rm_t, rm_v, rm_z, kept = cut_plan(b, info, R, fills, keep_nets, trims=trims, pads=pads, gap=gap, stale=stale,
                                      drop_vias=drop_vias, held_zones=held_z)
    stage_stubs = [(net, lay, w, a, bb) for net, lay, w, st in trims.values() for a, bb in st]
    sat = dict(removed=[], tracks=[], nets={}, vias=[])
    if satellites:
        from haslam.route.critical_recheck import pad_poly
        seeds = [g for gs in kept.values() for g in gs]
        seeds += [pad_poly(fp, p, L) for fp in b.footprints for p in fp.pads if p.net in info["nets"]
                  and (L in (p.layers or []) or any("*" in x for x in p.layers or []))]
        sat = satellite_plan(b, info, R, fills, pads, grid, stage_removed=rm_t, stage_seeds=seeds, gap=gap,
                             skip=sat_skip, stale=stale)
        # the other outer layer: tracks a moved through-hole part now sits on (no pours there: re-routed as tracks)
        L2 = "B.Cu" if L == "F.Cu" else "F.Cu"
        sat2 = satellite_plan(b, dict(info, layer=L2, nets=[]), R, fills, PadIndex(b, L2), grid,
                              stage_removed=rm_t + sat["removed"], gap=gap, skip=sat_skip, stale=stale, dangling=False)
        sat = dict(removed=sat["removed"] + sat2["removed"], tracks=sat["tracks"] + sat2["tracks"],
                   nets=dict(sat["nets"], **{f"{n}@{L2}": v for n, v in sat2["nets"].items()}),
                   vias=sat["vias"] + sat2.get("vias", []))
    sat_vias = [(n, x, y, sz, dr) for n, x, y, sz, dr in sat["vias"]]      # relocated satellite vias
    # stage-net vias the cut drops because a moved pad crowds them, that carry the net's tracks on other layers: moved
    # too (the tracks would be left open), and the stage pour of their net joins them at the new spot
    for v in b.vias:
        if v.uuid not in set(rm_v) or v.net not in info["nets"] or v.uuid in set(drop_vias or ()):
            continue
        if not pads.crowds(Point(v.x, v.y).buffer(v.size / 2), v.net):
            continue
        if not any(t.net == v.net and t.layer != L and t.uuid not in set(rm_t)
                   and min(math.dist(t.start, (v.x, v.y)), math.dist(t.end, (v.x, v.y))) <= v.size / 2 + 1e-6
                   for t in b.tracks):
            continue
        got = _relocate_via(b, info, R, fills, v, grid, removed=set(rm_t) | set(rm_v) | set(sat["removed"]),
                            extra=[LineString([a, bb]).buffer(w / 2) for _n, _l, w, a, bb in stage_stubs + sat["tracks"]]
                            + [Point(x, y).buffer(sz / 2) for _n, x, y, sz, _d in sat_vias])
        if got is None:
            continue
        (vx, vy), lk = got
        sat_vias.append((v.net, vx, vy, v.size, v.drill))
        sat["tracks"] = sat["tracks"] + lk
        kept.setdefault(v.net, []).append(Point(vx, vy).buffer(v.size / 2))
    sat_geoms = [LineString([a, bb]).buffer(w / 2) for _n, lay, w, a, bb in sat["tracks"] if lay == L]
    sat_geoms += [Point(x, y).buffer(sz / 2) for n_, x, y, sz, _d in sat_vias if n_ not in info["nets"]]
    # escape channels (PST4 through-nets, haslam.stage.escape): room reserved for the members' signal pads before the
    # pours take the region; nothing is written for them, the stage's copper keeps off them as off a track
    chan = dict(tracks=[], vias=[], nets=[])
    if escapes:
        from haslam.stage.escape import channel_geoms, channels
        eo = escapes if isinstance(escapes, dict) else {}
        ex_ = [(lay, LineString([a, bb]).buffer(w / 2)) for _n, lay, w, a, bb in stage_stubs + sat["tracks"]] + \
            [(None, Point(x, y).buffer(sz / 2)) for _n, x, y, sz, _d in sat_vias]
        gone_ = set(rm_t) | set(rm_v) | set(sat["removed"])
        # the channels depend on the board, the region and what the cut removes, not on the pours: one computation
        # serves the repair rounds of one synthesis
        key = (id(b), R.wkb, grid, tuple(sorted(gone_)), tuple(sorted(eo.get("internal") or ())),
               tuple(sorted(eo.get("held") or ())) if eo.get("held") is not None else None,
               tuple(sorted((eo.get("currents") or {}).items())), tuple(sorted(eo.get("victims") or ())),
               tuple(sorted(eo.get("price_nets") or ())), tuple(sorted(eo.get("soft") or ())), bool(eo.get("soft_off")),
               tuple((n, tuple(d)) for n, d in sorted((eo.get("approach") or {}).items())),
               tuple((lay, g.wkb) for lay, g in ex_), _VIP.get(), tuple(sorted(_VIP_PADS.get() or ())))
        if _CHAN.get("key") != key:
            _CHAN.clear()
            _CHAN.update(key=key, board=b, value=channels(b, info, R, fills, grid, internal=eo.get("internal") or (),
                                                          held=eo.get("held"), removed=gone_, extra=ex_,
                                                          currents=eo.get("currents"), victims=eo.get("victims"),
                                                          price_nets=eo.get("price_nets") or (),
                                                          soft=eo.get("soft") or (),
                                                          skip=eo.get("soft") if eo.get("soft_off") else (),
                                                          approach=eo.get("approach"), allow_vip=vip_policy()))
        chan = _CHAN["value"]
        sat_geoms += channel_geoms(chan, L)
    chan_all = channel_geoms(chan) if escapes else []
    if sw_width is None:
        sw_pads = _net_pads(b, info, info["sw"], R)
        sw_width = min([min(pp.bounds[2] - pp.bounds[0], pp.bounds[3] - pp.bounds[1]) for _f, _p, pp in sw_pads]
                       or [1.0])      # the narrowest switch-node terminal (the IC's SW pin)
    planes = {z.net for z in b.zones if z.net and any(l != L for l in (z.layers or []))}
    removed = rm_t + rm_v + sat["removed"]
    added = stage_stubs + sat["tracks"]
    # ports: tracks back to a stage net's network outside the region that KiCad found cut off (repair "port")
    port_seeds, n_ports = {}, 0
    for pn, px, py in ports or ():
        pr = port_route(b, info, R, fills, pn, (px, py), grid, removed=removed,
                        extra=[LineString([a, bb]).buffer(w / 2) for n2, _l, w, a, bb in added if n2 != pn])
        if pr is not None:
            added += pr["tracks"]
            if not pr["seed"].is_empty:
                port_seeds.setdefault(pn, []).append(pr["seed"])
            n_ports += 1
    for pn, gs in port_seeds.items():
        kept.setdefault(pn, []).extend(gs)

    def extra_for(net):
        return [LineString([a, bb]).buffer(w / 2) for n2, _l, w, a, bb in added if n2 != net] + \
            [Point(x, y).buffer(sz / 2) for n2, x, y, sz, _d in sat_vias if n2 != net] + chan_all
    bans = [Point(x, y).buffer(r) for x, y, r in via_bans or ()]
    checks = {n: ViaCheck(b, n, size, drill, clr, removed=removed, extra=extra_for(n), banned=bans)
              for n in planes if n in info["nets"]}
    L2 = "B.Cu" if L == "F.Cu" else "F.Cu"
    vchk = {}

    def check_for(n):
        if n not in vchk:
            vchk[n] = checks.get(n) or ViaCheck(b, n, size, drill, clr, removed=removed, extra=extra_for(n),
                                                banned=bans)
        return vchk[n]

    def foes2(n):
        g = [x for key in (n, "*") for x in (((keepouts or {}).get(key) or {}).get(L2) or [])]
        f = _foes(b, dict(info, layer=L2, nets=[n]), R, {}, removed, extra_for(n) + g, pour_keepouts=False)
        return f
    vp = via_pitch(b, size, drill, clr)
    from haslam.route.critical_recheck import pad_poly as _pp
    gone = set(removed)
    # what joins a piece of a stage net without stage copper: a through via or through-hole pad of a net with a
    # plane on another layer (a staying zone of the net on this layer does not: the stage pours knock its fill out
    # around the piece)
    pj = {n: [Point(v.x, v.y).buffer(v.size / 2) for v in b.vias if v.net == n and v.uuid not in gone] +
          [_pp(fp, p, L) for fp in b.footprints for p in fp.pads if p.net == n and p.drill] for n in planes}
    # each stage net's copper that stays, grouped as KiCad connects it (outside R, on other layers): pieces in R that
    # touch one group are joined already
    zj = joined_copper(b, info, R, fills, removed=removed, removed_zones=rm_z, grid=grid)
    jumper = dict(layer=L2, check=check_for, width=lambda n: _track_spec(b, n)[0], clearance=clr, foes=foes2, pitch=vp)
    parts, notes = partition(b, info, R, kept, sw_width, weights or {}, grid, clearance=clr, plane_nets=planes,
                             via_r=size / 2 + clr, via_check=checks, fills=fills, route_first=route_first,
                             slack=slack, keepouts=keepouts, removed=sat["removed"], extra_foes=sat_geoms,
                             jumper=jumper, via_pitch=vp, plane_joins=pj, zone_joins=zj)
    # open pieces first (an open net is illegal), then jumpers (legal, but a detour through the other layer)
    bad = (sum(notes["unreached"].values()), len(notes.get("jumpers") or []))
    if any(bad):
        # pieces walled in: staying stage-net pours give up their space inside the region (cut_plan soft) and the
        # partition runs again; kept when it leaves fewer pieces unreached or jumpered
        _a, _b, _c, kept_s = cut_plan(b, info, R, fills, keep_nets, trims={}, pads=pads, gap=gap, soft=grid,
                                      stale=stale, drop_vias=drop_vias)
        for pn, gs in port_seeds.items():
            kept_s.setdefault(pn, []).extend(gs)
        if any(len(kept_s[n]) != len(kept[n]) or sum(g.area for g in kept_s[n]) < sum(g.area for g in kept[n]) - 1e-6
               for n in kept):
            parts_s, notes_s = partition(b, info, R, kept_s, sw_width, weights or {}, grid, clearance=clr,
                                         plane_nets=planes, via_r=size / 2 + clr, via_check=checks, fills=fills,
                                         route_first=route_first, slack=slack, keepouts=keepouts,
                                         removed=sat["removed"], extra_foes=sat_geoms, jumper=jumper,
                                         via_pitch=vp, plane_joins=pj, zone_joins=zj)
            if (sum(notes_s["unreached"].values()), len(notes_s.get("jumpers") or [])) < bad:
                parts, notes = parts_s, dict(notes_s, soft_pours=True)
    lane_band = None
    if chan["tracks"] or chan["vias"]:
        # the pours' edges come off the raster (a pixel or so inside their clearance band): each stage pour is cut
        # back exactly to the channel's line at its width plus the net's clearance, so the room kept is the room a
        # track of that net needs, no less
        from shapely.ops import unary_union as _uu
        # (+ ARC_LOW_DEF / 2: a buffer's arcs are chords inside the true arc, and the zone file rounds coordinates)
        band = [LineString([a, bb]).buffer(w / 2 + net_clearance(b, n) + ARC_LOW_DEF / 2, 32)
                for n, lay, w, a, bb in chan["tracks"] if lay == L]
        band += [Point(x, y).buffer(sz / 2 + net_clearance(b, n) + ARC_LOW_DEF / 2, 32) for n, x, y, sz, _d in chan["vias"]]
        if band:
            band = _uu(band)
            parts = {n: (g.difference(band) if g is not None and not g.is_empty else g) for n, g in parts.items()}
            lane_band = band
    for j in notes.get("jumpers") or []:
        added += [(j["net"], j["layer"], j["width"], a, bb) for a, bb in j["segs"]]
    added += list(notes.get("ko_tracks") or [])          # routes across pour-only rule areas
    prio = max([int(z.priority or 0) for z in b.zones if L in (z.layers or [])] or [0]) + 1
    # heat spreading on the stage layer: a soft zone of the controller's thermal pad net, written at the lowest priority
    # on the board, so every other zone, track and part wins and it fills only what is left (spread_zone)
    tpads = thermal_pads(b, cell, info)
    spread_g, spread_ref, spread_omitted, spread_zone = None, None, None, None
    ctrl = cell.get("controller")
    tp_ctrl = next(((fp, p, g) for fp, p, g in tpads if fp.uuid == ctrl), None)
    if spread_mm > 0 and tp_ctrl is not None and tp_ctrl[1].net != info["gnd"]:
        spread_ref = f"{tp_ctrl[0].ref}.{tp_ctrl[1].number}"
        spread_omitted = f"thermal pad {spread_ref} is on {tp_ctrl[1].net}, not ground (heat spreads into ground)"
    elif spread_mm > 0 and tp_ctrl is not None:
        net_t, pad_t = tp_ctrl[1].net, tp_ctrl[2]
        spread_ref = f"{tp_ctrl[0].ref}.{tp_ctrl[1].number}"
        # a pour of the net on this layer that stays and reaches the pad already fills what is left: nothing to add
        reach = pad_t.buffer(spread_mm)
        board_pour = next((z for z in b.zones if z.net == net_t and L in (z.layers or []) and z.uuid not in set(rm_z)
                           and not (z.name or "").startswith(STAGE_ZONE_PREFIX) and z.outline is not None
                           and z.outline.intersects(pad_t)), None)
        if board_pour is not None:
            spread_omitted = f"board pour {board_pour.name or board_pour.uuid} of {net_t} reaches {spread_ref}"
        else:
            spread_g = spread_zone_outline(b, info, pad_t, spread_mm)
            if spread_g is not None:
                spread_zone = (net_t, spread_g)
    # thermal halos: a pour that reaches into the halo of its own net's pad, where a staying zone of that net has a
    # thermal relief, takes all of the halo (prevention of KiCad's starved_thermal; thermal_halos)
    halos = thermal_halos(b, info, removed_zones=rm_z)
    held_all = _held_copper(b, info, R, fills, {}, None)
    parts, n_halo = cover_halos(parts, halos, clr, held=held_all, tol=0.01)
    zones = []
    order = [info["gnd"], info["vin"], info["vout"], info["sw"]]
    for n in [x for x in order if x in parts] + [x for x in parts if x not in order]:
        g = parts[n]
        held = _held_copper(b, info, R, fills, parts, n)
        if lane_band is not None:        # a lane's room inside a pour is a hole of the zone (nothing is drawn there)
            held = lane_band if held is None else held.union(lane_band)
        for poly in getattr(g, "geoms", [g]):
            # KiCad's fill keeps no piece narrower than the zone's minimum thickness
            if poly.geom_type != "Polygon" or poly.buffer(-STAGE_ZONE_MIN_THICKNESS / 2).is_empty:
                continue
            poly = poly.simplify(0.01)
            zones.append((n, L, zone_rings(poly, held), f"{STAGE_ZONE_PREFIX}{cell.get('id')}:{n}", prio,
                          STAGE_ZONE_MIN_THICKNESS))
            prio += 1
    # another cell's zones that stay (cut_plan held_zones) are cut by this stage's lanes too, or KiCad fills them
    # over the lanes: written again at their own name and priority with the lanes' band out of their outline
    recut = []
    if lane_band is not None and held_z:
        for z in b.zones:
            if z.uuid not in set(held_z) or z.outline is None or not z.outline.intersects(lane_band):
                continue
            recut.append(z.uuid)
            g2 = z.outline.difference(lane_band)
            for poly in getattr(g2, "geoms", [g2]):
                if poly.geom_type == "Polygon" and not poly.buffer(-STAGE_ZONE_MIN_THICKNESS / 2).is_empty:
                    zones.append((z.net, z.layers[0], zone_rings(poly, lane_band), z.name, int(z.priority or 0),
                                  STAGE_ZONE_MIN_THICKNESS))
    if spread_zone is not None:
        for poly in getattr(spread_zone[1], "geoms", [spread_zone[1]]):
            if poly.geom_type == "Polygon" and not poly.buffer(-STAGE_ZONE_MIN_THICKNESS / 2).is_empty:
                zones.append((spread_zone[0], L, [list(poly.simplify(0.01).exterior.coords)],
                              f"{STAGE_ZONE_PREFIX}{cell.get('id')}:spread", 0, STAGE_ZONE_MIN_THICKNESS))
    forced = [(n, x, y) for n, x, y in notes["forced_vias"]]
    # vias placed from here on keep clear of everything this synthesis added: tracks of other nets (stubs,
    # satellites, jumpers on either layer: extra_for) and the new vias of other nets (their pads are on every layer)
    def new_vias_of_others(net, extra_vias=()):
        return [Point(x, y).buffer(size / 2) for m, x, y in list(forced) + list(fixed_vias or ()) + list(extra_vias)
                if m != net]
    gchk = ViaCheck(b, info["gnd"], size, drill, clr, removed=removed,
                    extra=extra_for(info["gnd"]) + new_vias_of_others(info["gnd"]), banned=bans)
    # vias asked for by a repair (a plane net KiCad found open): the point of the net's pour nearest the hint
    hinted = []
    for n, hx, hy in via_hints or ():
        g = parts.get(n)
        if checks.get(n) is None or g is None or g.is_empty:
            continue
        chk = ViaCheck(b, n, size, drill, clr, removed=removed, extra=extra_for(n) + new_vias_of_others(n, hinted),
                       banned=bans)
        inner = g.buffer(-(size / 2 + grid))         # (a raster polygon: its edge is known to one pixel)
        if inner.is_empty:
            continue
        best = None
        ix0, iy0, ix1, iy1 = inner.bounds
        for x in np.arange(ix0, ix1 + 1e-9, size / 2):
            for y in np.arange(iy0, iy1 + 1e-9, size / 2):
                if inner.contains(Point(x, y)) and all(math.dist((x, y), (fx, fy)) >= vp
                                                       for _n, fx, fy in forced + hinted + list(fixed_vias or ())):
                    d = math.dist((x, y), (hx, hy))
                    if (best is None or d < best[0]) and chk.ok(x, y):
                        best = (d, x, y)
        if best is not None:
            hinted.append((n, best[1], best[2]))
    gv = ground_vias(b, info, parts.get(info["gnd"]), n_vias, size, drill, clr, check=gchk,
                     taken=[(fx, fy) for _n, fx, fy in forced + hinted + list(fixed_vias or ())], pitch=vp, grid=grid)
    vias = [(n, x, y, size, drill, new_uuid(), False) for n, x, y in forced + hinted + list(fixed_vias or ())]
    vias += [(n, x, y, sz, dr, new_uuid(), False) for n, x, y, sz, dr in sat_vias]
    vias += [(info["gnd"], x, y, size, drill, new_uuid(), False) for x, y in gv]
    # thermal vias (their own element, apart from the loop's ground vias): in the heat sources' thermal pads
    tv = []
    if n_thermal_vias > 0 and tpads:
        taken = [(n, x, y) for n, x, y in forced + hinted + list(fixed_vias or ())] + \
                [(info["gnd"], x, y) for x, y in gv] + [(n, x, y) for n, x, y, _s, _d in sat_vias]

        def tchk(net):
            return ViaCheck(b, net, size, drill, clr, removed=removed,
                            extra=extra_for(net) + [Point(x, y).buffer(size / 2) for m, x, y in taken if m != net],
                            banned=bans, approved=_VIP_PADS.get())
        tv = thermal_vias(b, info, fills, tpads, int(n_thermal_vias), size, drill, clr, parts, taken=taken,
                          check=tchk, mode=_VIP.get(), grid=grid, approved=_VIP_PADS.get())
        vias += [(n, x, y, size, drill, new_uuid(), False) for n, x, y, _ref in tv]
    tracks = [(n, lay, w, a, bb, new_uuid(), False) for n, lay, w, a, bb in added]
    zones = [tuple(z) + (new_uuid(),) for z in zones]
    ours = {t[5] for t in tracks} | {v[5] for v in vias}
    tmp = Path(str(dst) + ".cut.kicad_pcb")
    edit(src, tmp, remove=removed)
    _remove_zones(tmp, tmp, [u for u in rm_z if u not in set(held_z) or u in set(recut)])   # (cut_plan held_zones)
    append_items(tmp, dst, tracks=tracks)
    _append_vias(dst, vias)
    _append_zones(dst, zones)
    if spread_zone is not None:
        # the soft zone at the lowest priority: every other zone on the board one above it (their order kept)
        _raise_zone_priorities(dst, keep=[z[6] for z in zones if z[3].endswith(":spread")])
    if ep_connect in ("solid", "relief"):
        for fp, p, _g in tpads:
            _set_pad_zone_connect(dst, p.uuid, 2 if ep_connect == "solid" else 1)
    tmp.unlink(missing_ok=True)
    return dict(cell=cell.get("id"), layer=L, region_mm2=round(R.area, 2), removed=dict(tracks=len(rm_t),
                vias=len(rm_v), zones=len(rm_z), satellite_tracks=len(sat["removed"])),
                added=dict(zones=len(zones), vias=len(vias), tracks=len(tracks)),
                thermal_vias=len(tv), thermal_via_at=[(ref, round(x, 3), round(y, 3)) for _n, x, y, ref in tv],
                thermal_pads=[f"{fp.ref}.{p.number}" for fp, p, _g in tpads],
                thermal_vias_existing={f"{fp.ref}.{p.number}": sum(1 for v in b.vias if v.uuid not in set(removed)
                                                                  and v.net == p.net and g.contains(Point(v.x, v.y)))
                                       for fp, p, g in tpads},
                spread_mm2=round(spread_g.area, 2) if spread_g is not None else 0.0, spread_pad=spread_ref,
                spread_omitted=spread_omitted, ep_connect=ep_connect or "",
                added_uuids=dict(tracks=[t[5] for t in tracks], vias=[v[5] for v in vias],
                                 zones=[z[6] for z in zones]),
                params=dict(margin=margin, sw_width=round(sw_width, 3), n_vias=n_vias, n_thermal_vias=n_thermal_vias,
                            spread_mm=spread_mm, ep_connect=ep_connect or "", weights=weights or {},
                            grid=grid, slack=slack, route_first=list(route_first or ())),
                area_mm2={n: round(g.area, 2) for n, g in parts.items()},
                unreached=notes["unreached"], unreached_at=notes.get("unreached_at", []), forced_vias=len(forced),
                hinted_vias=len(hinted), thermal_halos=n_halo, ports=n_ports,
                negotiated=int(notes.get("negotiated") or 0),
                through_keepout=dict(notes.get("through_keepout") or {}), soft_pours=bool(notes.get("soft_pours")), jumpers=len(notes.get("jumpers") or []), kept_human_nets=sorted(keep_nets or ()), trimmed=len(trims),
                satellites=sat["nets"], escapes=chan["nets"],
                channels=dict(tracks=[[n, lay, w, list(a), list(bb)] for n, lay, w, a, bb in chan["tracks"]],
                              vias=[list(v) for v in chan["vias"]]),
                _vias=[(n, x, y) for n, x, y, *_r in vias], _ours=ours, _info=info,
                _removed=set(removed), _added=list(added), _R=R, _size=(size, drill, clr), _bans=bans)


ARC_LOW_DEF = 0.02          # mm: KiCad's ARC_LOW_DEF, the arc error its DRC uses for a pad outline (error outside)
_ZONE_CONNECT = {"0": "none", "1": "thermal", "2": "solid", "3": "thru_hole_only"}
_THERMAL = {}


def thermal_settings(board):
    """The board file's thermal-relief settings that haslam.board.model leaves out, cached per file:
    dict(zones={zone uuid: thermal_gap}, pads={(footprint uuid, pad index): dict(connect, gap)}) where a pad's
    connect / gap are its own override, else its footprint's (None: inherit the zone's), and custom=(gap bound,
    custom zone_connection rules exist) from the .kicad_dru (rule conditions are not evaluated: the largest
    thermal_relief_gap minimum is a bound)."""
    path = getattr(board, "path", None)
    if path and path in _THERMAL:
        return _THERMAL[path]
    from haslam.board.kicad_file import _f, parse_board
    from haslam.board.sexpr import first, kids, value
    out = dict(zones={}, pads={}, custom=(0.0, False))
    try:
        tree = parse_board(Path(path).read_text(encoding="utf-8")) if path else []
    except Exception:  # noqa: BLE001 (no file: the zones' own settings, below, are all we know)
        tree = []
    for z in kids(tree, "zone") if tree else []:
        fill = first(z, "fill")
        g = _f(value(fill, "thermal_gap"), None) if fill is not None else None
        u = value(z, "uuid") or value(z, "tstamp")
        if u and g is not None:
            out["zones"][u] = g
    for fp in kids(tree, "footprint") if tree else []:
        fu = value(fp, "uuid") or value(fp, "tstamp") or ""
        fc, fg = value(fp, "zone_connect"), _f(value(fp, "thermal_gap"), None)
        for i, pd in enumerate(kids(fp, "pad")):
            pc, pg = value(pd, "zone_connect"), _f(value(pd, "thermal_gap"), None)
            c = _ZONE_CONNECT.get(str(pc if pc is not None else fc)) if (pc if pc is not None else fc) is not None \
                else None
            g = pg if pg else (fg if fg else None)
            if c is not None or g is not None:
                out["pads"][(fu, i)] = dict(connect=c, gap=g)
    gaps, zc = [], False
    for r in (getattr(board.rules, "custom", None) or []) if board.rules else []:
        for c in r.get("constraints") or []:
            if c.get("type") == "thermal_relief_gap" and isinstance(c.get("min"), (int, float)):
                gaps.append(float(c["min"]))
            zc = zc or c.get("type") == "zone_connection"
    out["custom"] = (max(gaps) if gaps else 0.0, zc)
    if path:
        _THERMAL[path] = out
    return out


def thermal_halos(board, info, removed_zones=()):
    """Stage-net pads on the stage layer that a staying zone of their own net (one the synthesis keeps, of lower
    priority than the stage pours) connects by thermal relief, as KiCad 10 resolves it: [(net, pad polygon,
    halo)]. halo = the part inside those zones' outlines (only there can their fill reach) of the pad grown by half the thermal relief gap (the pad's override, else its footprint's, else the
    zone's; custom rules as a bound) plus KiCad's arc error: KiCad's starved-thermal check counts the spokes where
    that zone's fill crosses this outline. A stage pour of the pad's net that covers part of the halo knocks the zone
    out there (a higher-priority zone of the same net); one that covers all of it leaves the zone nothing to count
    (the pad is then connected by the pour alone), one that covers part of it starves the thermal."""
    from haslam.route.critical_recheck import pad_poly
    L = info["layer"]
    stage = set(info["nets"])
    removed_zones = set(removed_zones or ())
    th = thermal_settings(board)
    cgap, czc = th["custom"]
    zs = [z for z in board.zones if z.net in stage and L in (z.layers or []) and z.uuid not in removed_zones
          and not (z.name or "").startswith(STAGE_ZONE_PREFIX) and z.outline is not None
          and not getattr(z, "keepout", False)]
    if not zs:
        return []
    out = []
    for fp in board.footprints:
        for i, p in enumerate(fp.pads):
            if p.net not in stage or not (L in (p.layers or []) or any("*" in x for x in p.layers or [])):
                continue
            ov = th["pads"].get((fp.uuid, i)) or {}
            pp = None
            best = None
            for z in zs:
                if z.net != p.net:
                    continue
                conn = ov.get("connect") or z.connect
                if conn == "thru_hole_only":
                    conn = "thermal" if p.drill else "solid"
                if conn != "thermal" and not czc:
                    continue
                gap = ov.get("gap") or th["zones"].get(z.uuid)
                gap = max(gap if gap is not None else 0.5, cgap)      # 0.5: KiCad's default zone thermal gap
                if pp is None:
                    pp = pad_poly(fp, p, L)
                halo = pp.buffer(gap / 2 + ARC_LOW_DEF)
                if z.outline.intersects(halo):
                    best = halo if best is None or halo.area > best[0].area else best[0], \
                        (best[1] + [z.outline]) if best else [z.outline]
            if best is not None:
                from shapely.ops import unary_union
                out.append((p.net, pp, best[0].intersection(unary_union(best[1]))))
    return out


def cover_halos(parts, halos, clearance, held=None, tol=0.0):
    """parts with every thermal halo (thermal_halos) that its net's pour touches but does not cover added to that
    pour, less the other stage nets' pours grown by `clearance` (and `held` copper grown by it): the staying zone of
    the pad's net is then knocked out of the whole halo (KiCad counts no spoke and the pour alone connects the pad)
    instead of being left a starved part of it. Stage keepouts do not apply: a halo lies inside the staying zone of
    the same net, whose copper fills it otherwise. `tol`: how far the written outline may fall inside the geometry
    (simplify). Returns (parts, number of halos covered)."""
    from shapely.ops import unary_union
    parts = dict(parts)
    k = 0
    for net, _pp, halo in halos:
        g = parts.get(net)
        if g is None or g.is_empty or not g.intersects(halo):
            continue
        h = halo.buffer(tol) if tol > 0 else halo
        if g.contains(h):
            continue
        cut = [p.buffer(clearance) for m, p in parts.items() if m != net and p is not None and not p.is_empty
               and p.distance(h) < clearance]
        if held is not None and not held.is_empty and held.distance(h) < clearance:
            cut.append(held.buffer(clearance))
        add = h.difference(unary_union(cut)) if cut else h
        if not add.is_empty:
            parts[net] = unary_union([g, add]).buffer(0)
            k += 1
    return parts, k


def _held_copper(board, info, R, fills, parts, net):
    """Copper on the stage layer inside R that a pour of `net` must leave where it is: the other stage nets' pours
    and other nets' zone fills (`fills`, the board's KiCad fill). A stage zone has a higher priority than every zone
    on the layer, so KiCad's fill gives it all of its outline: where such copper lies in a hole of the pour, the hole
    has to be in the zone's outline too (pads, tracks and vias of other nets need no hole: KiCad keeps their
    clearance in any zone)."""
    from shapely.ops import unary_union
    L = info["layer"]
    stage = set(info["nets"])
    g = [p for m, p in parts.items() if m != net and p is not None and not p.is_empty]
    for n, by_layer in (fills or {}).items():
        if n not in stage:
            g += [x for x in (by_layer or {}).get(L) or [] if x.intersects(R)]
    return unary_union(g) if g else None


def zone_rings(poly, held=None):
    """Rings of a stage zone for `poly` ([exterior, holes...]): the holes that hold `held` copper (_held_copper);
    other holes (around other nets' pads, tracks, vias) are left to KiCad's clearance."""
    rings = [list(poly.exterior.coords)]
    if held is None or held.is_empty:
        return rings
    from shapely.geometry import Polygon
    for hole in poly.interiors:
        hp = Polygon(hole)
        if hp.is_valid and hp.intersection(held).area > 1e-6:
            rings.append(list(hole.coords))
    return rings


def zone_text(net, layer, rings, name, priority=0, min_thickness=0.15, uid=None):
    """A solid-connect zone with its holes."""
    from haslam.route.critical_write import zone_sexpr
    return zone_sexpr(net, layer, rings, name, uid=uid, priority=priority, min_thickness=min_thickness)


def via_text(net, x, y, size, drill, uid):
    """A through via of `net` (haslam.route.critical_write.via_sexpr, unlocked) marked free: KiCad keeps a free
    via's net; it gives any other via the net of the copper it touches when it loads the board (a stage via placed
    on another net's stored zone fill would otherwise be re-netted to that zone's net)."""
    from haslam.route.critical_write import via_sexpr
    t = via_sexpr(net, x, y, size, drill, uid=uid, locked=False)
    return t.replace("\t\t(net ", "\t\t(free yes)\n\t\t(net ", 1)


def _append_vias(path, vias):
    """Append stage vias [(net, x, y, size, drill, uuid, locked)] to the board file `path` as free vias."""
    if not vias:
        return
    from haslam.route.critical_write import _insert
    text = Path(path).read_text(encoding="utf-8")
    Path(path).write_text(_insert(text, [via_text(*v[:6]) for v in vias]), encoding="utf-8")


def _append_zones(path, zones):
    """Append stage zones [(net, layer, rings, name, priority, min_thickness[, uuid])] to the board file `path`."""
    if not zones:
        return
    from haslam.route.critical_write import _insert
    text = Path(path).read_text(encoding="utf-8")
    Path(path).write_text(_insert(text, [zone_text(*z) for z in zones]), encoding="utf-8")


def spread_zone_outline(board, info, pad, spread):
    """The soft heat-spreading zone's outline: the thermal pad grown by `spread`, inside the board less its edge
    clearance. Written at the lowest priority it yields to every other zone, track and part (KiCad's fill keeps their
    clearance and drops islands), so nothing is subtracted here."""
    from shapely.ops import unary_union
    g = pad.buffer(spread)
    if board.outline:
        edge = float(getattr(board.rules, "edge_clearance", 0.0) or 0.0) if board.rules else 0.0
        g = g.intersection(unary_union(board.outline).buffer(-edge))
    return None if g.is_empty else g


def _raise_zone_priorities(path, keep=(), name_prefix=None, by=1):
    """Every zone in the board file `by` priorities up, except the zones whose uuid is in `keep` (left at their
    priority): those become the lowest on the board, the others keep their order. name_prefix: only the zones whose
    name starts with it (a board's own zones are then left exactly as given)."""
    import re
    from haslam.route.critical_write import _blocks, _uuid_of
    keep = set(keep)
    text = Path(path).read_text(encoding="utf-8")
    out, pos = [], 0
    for _head, a, b in _blocks(text, ("zone",)):
        blk = text[a:b]
        if _uuid_of(blk) not in keep and (name_prefix is None or f'(name "{name_prefix}' in blk):
            m = re.search(r"\(priority\s+(\d+)\)", blk)
            if m:
                blk = blk[:m.start()] + f"(priority {int(m.group(1)) + by})" + blk[m.end():]
            else:                                    # no priority: 0
                i = blk.index("\n") + 1
                blk = blk[:i] + f"\t\t(priority {by})\n" + blk[i:]
        out.append(text[pos:a])
        out.append(blk)
        pos = b
    out.append(text[pos:])
    Path(path).write_text("".join(out), encoding="utf-8")


def _set_pad_zone_connect(path, pad_uuid, mode):
    """Set the zone connection override of the pad with uuid `pad_uuid` in the board file (KiCad: 1 thermal relief,
    2 solid)."""
    import re
    text = Path(path).read_text(encoding="utf-8")
    k = text.find(f'(uuid "{pad_uuid}")')
    if k < 0 or not pad_uuid:
        return False
    a = text.rfind("(pad ", 0, k)
    depth, i = 0, a
    while i < len(text):
        c = text[i]
        if c == '"':
            i = text.index('"', i + 1)
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                break
        i += 1
    blk = text[a:i]
    m = re.search(r"\(zone_connect\s+\d+\)", blk)
    blk = blk[:m.start()] + f"(zone_connect {mode})" + blk[m.end():] if m else blk + f"\n\t\t\t(zone_connect {mode})\n\t\t"
    Path(path).write_text(text[:a] + blk + text[i:], encoding="utf-8")
    return True


def _merge_keepouts(*ks):
    out = {}
    for k in ks:
        for net, by_layer in (k or {}).items():
            for lay, polys in (by_layer or {}).items():
                out.setdefault(net, {}).setdefault(lay, []).extend(polys)
    return out


def synthesize(src, dst, cell, *args, via_in_pad=None, **kw):
    """synthesize_stage(...) with the design's via-in-pad option (haslam.stage.options): "forbid" keeps every new stage
    via out of SMD pads (but for the pads knobs.stage.exposed_pads approves, per pad: haslam.stage.assembly) and
    raises if one is there all the same. The record lists the stage's vias in pads ("via_in_pad") and, under "warn",
    "warnings". Only the vias the stage adds are judged and listed: a via `src` already has is the design's.
    "warn" and "allow" list a via whose centre is in a pad (as before); "forbid" judges by a drill touching one."""
    from haslam.stage.options import VIA_IN_PAD, _intent_knob, via_in_pad as _opt
    mode = via_in_pad if via_in_pad in VIA_IN_PAD else _opt(src)
    pads = None
    if mode == "forbid" and _intent_knob(src, None, "stage", "exposed_pads") is not None:
        from haslam.board.kicad_file import load
        from haslam.stage.assembly import permissions
        pol = permissions(load(str(src)), str(src))
        pads = pol if isinstance(pol, dict) and pol else None
    tok, tok_p = _VIP.set(mode), _VIP_PADS.set(pads)
    try:
        rec = synthesize_stage(src, dst, cell, *args, **kw)
    finally:
        _VIP.reset(tok)
        _VIP_PADS.reset(tok_p)
    rec["via_in_pad_mode"] = mode
    if mode == "forbid":
        # judged on the written board: drill touching a pad (assembly.check_board), new vias only
        from haslam.board.kicad_file import load
        from haslam.stage.assembly import check_board
        b2 = load(dst)
        rec["via_in_pad"] = vias_in_pads(b2, touch=True, baseline=src)
        bad = check_board(b2, pads or False, baseline=src, complete=False)
        if bad:
            raise ValueError(f"stage {cell.get('id')}: via-in-pad forbidden, new vias in pads {bad[:6]}")
        return rec
    try:
        from haslam.board.kicad_file import load
        b2 = load(dst)
        info2 = stage_info(b2, cell)
        vip = vias_in_pads(b2, set(info2["nets"]), baseline=src)
    except Exception as e:  # noqa: BLE001 (the report is diagnostic)
        vip = []
        rec["via_in_pad_error"] = f"{type(e).__name__}: {e}"[:200]
    rec["via_in_pad"] = vip
    if vip and mode == "warn":
        import sys as _sys
        msg = f"stage {cell.get('id')}: {len(vip)} via(s) in SMD pads ({', '.join(v[0] for v in vip[:6])}): needs filled, " \
              f"capped vias at the fab; set knobs.stage.via_in_pad to 'forbid' to avoid, 'allow' to silence"
        rec.setdefault("warnings", []).append(msg)
        print("warning: " + msg, file=_sys.stderr)
    return rec


def synthesize_stage(src, dst, cell, margin=1.0, sw_width=None, n_vias=8, weights=None, grid=0.05, board=None,
                     fills="kicad", keep_nets=(), keepouts=None, repair=False, reference_drc=None, max_repairs=5,
                     satellites=True, route_first=(), slack=0.0, allow_human_copper=True, n_thermal_vias=0,
                     spread_mm=0.0, ep_connect=None, escapes=None):
    """Write `dst` = `src` with the stage of `cell` re-drawn. Returns a record of what was cut and added.

    escapes (default off): True or dict(internal=[net, ...], held=[footprint uuid, ...], currents={net: A},
    victims=[net, ...]) (tools/research/power/search.py internal_nets) reserves an escape channel for every signal pad of the
    stage's members (bootstrap, feedback, VCC, enable, ...) before the pours are drawn (haslam.stage.escape.channels):
    the stage's copper keeps off them, so those pads can still be connected once the stage is held. The record's
    `escapes` lists each net's channel (status, length, vias, the length taken under the hot loop or over the switch
    node) and `channels` their lines; `walled` (with repair: from KiCad's fill of the written board) the pads that
    still cannot be connected.

    keepouts: {net or "*": {layer: [Polygon]}}: regions where that net's stage copper (any stage net for "*") must
    not go (pours, routes, forced and ground vias); the net's own pads stay. satellites: re-route stale satellite
    nets (satellite_plan) before the pours. repair: check the written board with haslam.stage.legal.check against
    `reference_drc` (the reference board's DRC report, dict or JSON path; required) and, while it is not legal,
    apply repair moves and write it again (at most `max_repairs` rounds):

    - a stage net KiCad finds open that the raster router could not reach: route it earlier (route_first);
    - a stage net open on KiCad's fill only (a neck the raster kept and KiCad's fill drops): widen the clearance band
      (slack + one raster pixel, twice), then, for a net with a plane on another layer, a via to the plane at the open item;
    - still open: keep that net's existing copper (keep_nets; stale tracks under moved parts are trimmed);
    - a satellite net left open: leave its copper as it was (no re-route);
    - another net cut off by the stage: no stage copper within its track width plus clearance of its open items;
    - a new DRC error: a via KiCad rejects is banned from that spot; a pad it names gets room from the other stage
      nets' copper (starved_thermal: the thermal spokes of an existing zone); any other item a small keepout.

    The loop also stops (the record's `repair_stop`: reason, round) when nothing open is left and every remaining
    error names only pads and footprints ("part_geometry", with the errors: courtyards, holes, two parts' pads; no
    copper move reaches them), or when every move of a round repeats one already applied that adds no geometry
    (IDEMPOTENT_MOVES; "fixed_point": the next synthesis would be this one again).

    Heat: n_thermal_vias (default 0) thermal vias in the heat sources' thermal pads (thermal_vias; apart from the
    loop's n_vias ground vias); spread_mm (default 0) a soft zone of ground, "<prefix><cell>:spread", over the
    controller's ground thermal pad grown by spread_mm, at the lowest priority on the board (every other zone one
    up), so every other zone, track and part wins and it fills only what is left; omitted, with the reason in
    spread_omitted, when a pour of ground on the layer already reaches the pad or the pad is not on ground.
    ep_connect ("solid" | "relief"; default: the footprint's own) overrides the thermal pads' zone connection. The
    record lists thermal_vias, thermal_via_at, thermal_pads, thermal_vias_existing, spread_mm2 (the soft zone's
    outline; KiCad's fill decides what it keeps), spread_pad, spread_omitted, ep_connect and added_uuids (tracks,
    vias, zones written). n_vias = n_thermal_vias = 0 adds no via the stage layer does not need.

    The record's `legal` is the last check (ok, unconnected_nets, new_errors, stage_nets_open) and `repairs` lists
    the moves made, in order."""
    from haslam.board.kicad_file import load
    b = board or load(src)
    if fills == "kicad":                      # the board's own zone fills (pcbnew refill)
        from haslam.route.critical_recheck import fills_of
        fills = fills_of(str(src))
    P = dict(allow_human_copper=allow_human_copper, margin=margin, sw_width=sw_width, n_vias=n_vias, weights=weights, grid=grid,
             keep_nets=set(keep_nets or ()), keepouts=keepouts, route_first=list(route_first or ()), slack=slack,
             via_bans=[], via_hints=[], satellites=satellites, sat_skip=set(), stale=set(), drop_vias=set(),
             fixed_vias=[], ports=[], n_thermal_vias=n_thermal_vias, spread_mm=spread_mm, ep_connect=ep_connect,
             escapes=escapes)
    rec = _synth_once(b, src, dst, cell, fills, **P)
    if escapes and any((rec.get("unreached") or {}).values()):
        # a stage net left in pieces with the lanes in place: its own tree between its pads is priced for the lanes
        # too (they cross it only where they have no other way, or under it on another layer), and the stage drawn
        # again; kept when fewer pieces stay unreached
        eo = dict(escapes) if isinstance(escapes, dict) else {}
        eo["price_nets"] = sorted(set(eo.get("price_nets") or ()) | {n for n, v in rec["unreached"].items() if v})
        tries = [eo]
        if eo.get("soft"):                    # and without the soft lanes (another cell's nets: that cell draws them)
            tries.append(dict(eo, soft_off=True))
        best_ = None
        for e_ in tries:
            r_ = _synth_once(b, src, dst, cell, fills, **dict(P, escapes=e_))
            if sum(r_["unreached"].values()) < sum((best_ or rec)["unreached"].values()):
                best_, eb = r_, e_
            if best_ is not None and not any(best_["unreached"].values()):
                break
        if best_ is not None:
            P["escapes"] = escapes = eb
            rec = best_ if best_ is r_ else _synth_once(b, src, dst, cell, fills, **P)
        else:
            rec = _synth_once(b, src, dst, cell, fills, **P)
    if not repair:
        return _walled(_public(rec), dst, cell, margin, escapes, fills)
    if reference_drc is None:
        raise ValueError("synthesize(repair=True) needs reference_drc (the reference board's DRC report)")
    import json
    from haslam.stage import legal
    if isinstance(reference_drc, (str, Path)):
        reference_drc = json.loads(Path(reference_drc).read_text())
    info = rec["_info"]
    L = info["layer"]
    repairs, rep_keep = [], {}
    pads = PadIndex(b, L)
    planes = {z.net for z in b.zones if z.net and any(l != L for l in (z.layers or []))}
    import copy

    def excess(r):
        """KiCad's verdict as a count: open items of nets beyond the reference, and new errors."""
        return len(r.get("unconnected") or []) + sum((r.get("new_errors") or {}).values())

    res, best, stop = None, None, None
    for rnd in range(max_repairs + 1):
        res = legal.check(dst, cell, reference_drc, repairs=repairs)
        if best is None or excess(res) < best[0]:
            best = (excess(res), copy.deepcopy({k: v for k, v in P.items() if not k.startswith("_")}),
                    copy.deepcopy(rep_keep), rnd)
        if res["ok"] or rnd == max_repairs:
            break
        parts = part_errors(res)
        if parts is not None:
            # what is left is between parts (courtyards, holes, pads of two footprints): the stage's copper is not
            # among the items KiCad names, so no copper move can change it; the poses decide
            stop = dict(reason="part_geometry", round=rnd, errors=parts)
            break
        moves = _repair_moves(res, rec, P, info, pads, planes, rep_keep, board=b, dst=dst, fills=fills)
        if not moves:
            break
        done = {_move_key(m) for m in repairs if m["action"] in IDEMPOTENT_MOVES}
        if all(m["action"] in IDEMPOTENT_MOVES and _move_key(m) in done for m in moves):
            # every move repeats one already applied and adds no geometry: the next synthesis would draw this one
            # again (a fixed point)
            stop = dict(reason="fixed_point", round=rnd, moves=len(moves))
            break
        repairs += [dict(m, round=rnd + 1) for m in moves]
        rec = _synth_once(b, src, dst, cell, fills, **dict({k: v for k, v in P.items() if not k.startswith("_")},
                                                           keepouts=_merge_keepouts(keepouts, rep_keep)))
    if best is not None and excess(res) > best[0]:
        # a later round did worse than an earlier one (a repair move can): the best round is written again
        rec = _synth_once(b, src, dst, cell, fills, **dict(best[1], keepouts=_merge_keepouts(keepouts, best[2])))
        res = legal.check(dst, cell, reference_drc, repairs=repairs)
        repairs.append(dict(action="back_to_round", round=best[3]))
    out = _public(rec)
    out["repairs"] = repairs
    out["legal"] = {k: v for k, v in res.items() if k in ("ok", "unconnected_nets", "new_errors", "stage_nets_open")}
    if stop is not None:
        out["repair_stop"] = stop
    return _walled(out, dst, cell, margin, escapes, fills)


# repair moves whose repeat adds nothing: the same keep-out disc or via ban at the same spot (pad_room grows each
# time, the others are applied once by their own guards)
IDEMPOTENT_MOVES = ("keepout_error", "keepout_open", "ban_via")


def _move_key(m):
    at = m.get("at")
    if at is not None:
        at = tuple(tuple(q) if isinstance(q, (list, tuple)) else q for q in at)
    return m["action"], m.get("type"), m.get("net"), at


def part_errors(res):
    """The failed check's errors when they are all between parts and nothing is open, else None: every item each
    error names is a pad or a footprint (courtyards overlapping, a hole in another part's courtyard, two parts' pads
    shorted or sharing a mask opening), none is a track, via or zone, so no stage copper takes part in it. Returns
    [dict(type, refs)]."""
    from haslam.drc_items import item_kind, item_ref
    if res.get("ok") or res.get("unconnected_nets") or res.get("unconnected") or not res.get("errors"):
        return None
    out = []
    for e in res["errors"]:
        items = e.get("items") or []
        if not items or any(item_kind(it.get("description")) not in ("pad", "footprint") for it in items):
            return None
        out.append(dict(type=e["type"], refs=sorted({item_ref(it.get("description")) or "" for it in items})))
    return out


def _walled(out, dst, cell, margin, escapes, fills=None):
    """With escapes on: the record's `walled` = the members' signal pads that cannot be connected on the written
    board: [dict(net, missing | closed)]: a net no channel could be reserved for (missing: the pads or "exit" not
    reached, haslam.stage.escape.channels), and a reserved channel the written stage copper does not keep its
    clearance from (closed: haslam.stage.escape.honoured, exact geometry: a route laid through it afterwards)."""
    if not escapes:
        return out
    from haslam.board.kicad_file import load
    from haslam.stage.escape import honoured
    b2 = load(str(dst))
    ch = out.get("channels") or {}
    try:                                  # the pours' copper as KiCad fills them, not their outlines
        from haslam.route.critical_recheck import fills_of
        f2 = fills_of(str(dst)) if (ch.get("tracks") or ch.get("vias")) else None
    except Exception:  # noqa: BLE001 - no KiCad: the outlines (stricter)
        f2 = None
    bad = [dict(net=e["net"], pad=(e.get("pads") or [""])[0], missing=list(e["walled"]))
           for e in out.get("escapes") or [] if e.get("status") == "walled"]
    closed = honoured(b2, dict(tracks=[(n, lay, w, tuple(a), tuple(bb)) for n, lay, w, a, bb in ch.get("tracks") or []],
                               vias=[tuple(v) for v in ch.get("vias") or []]),
                      lambda n: net_clearance(b2, n), prefix=STAGE_ZONE_PREFIX, fills=f2)   # the stage's own pours: KiCad
    #                     refills the board's other zones around a track laid through them
    for c in closed:
        bad.append(dict(net=c["net"], pad="", missing=["closed"], closed=c))
    out["walled"] = bad
    return out


def _public(rec):
    return {k: v for k, v in rec.items() if not k.startswith("_")}


def _islands(board, rec, net, dst, before=None):
    """Pieces of `net`'s zone fill on any layer of the written board `dst` (KiCad refill) that hold no via and no
    through-hole pad of the net: pieces cut off from the rest of an existing zone (by the stage pours, or because
    a moved through-hole part used to join them to the plane) and that hold a pad of the net; a via each joins them
    to the net's plane. (`before`, the input board's fills, is not used to skip pieces: a piece can look the same
    there and still have lost the through-hole pad that joined it.)"""
    from shapely.geometry import Point
    from haslam.route.critical_recheck import fills_of
    polys = [g for gs in (fills_of(str(dst)).get(net) or {}).values() for g in gs]
    joins = [Point(v.x, v.y).buffer(v.size / 2) for v in board.vias if v.net == net and v.uuid not in rec["_removed"]]
    joins += [Point(x, y).buffer(0.2) for n, x, y in rec["_vias"] if n == net]
    joins += [Point(p.x, p.y).buffer(p.drill / 2) for fp in board.footprints for p in fp.pads if p.net == net and p.drill]
    pads = [Point(p.x, p.y) for fp in board.footprints for p in fp.pads if p.net == net]
    return [g for g in polys if not any(g.intersects(v) for v in joins) and any(g.contains(q) for q in pads)]


def _repair_moves(res, rec, P, info, pads, planes, rep_keep, board=None, dst=None, fills=None):
    """Repair moves for one failed legality check (see synthesize). Updates P and rep_keep; returns the moves."""
    from shapely.geometry import LineString, Point
    L = info["layer"]
    stage = set(info["nets"])
    moves = []
    done = set()
    for u in res["unconnected"]:
        n = u["net"]
        if n in done:
            continue
        done.add(n)
        zone_only = all((it.get("description") or "").startswith("Zone") for v in res["unconnected"] if v["net"] == n
                        for it in v["items"])
        if n in stage and zone_only and P["slack"] < 2 * P["grid"] - 1e-9 and not any(
                m["action"] == "widen_neck" for m in moves):
            # a pour piece cut off on KiCad's fill only (a neck the raster kept): the stage layer closes it first
            P["slack"] = round(P["slack"] + P["grid"], 6)
            moves.append(dict(action="widen_neck", net=n, slack=P["slack"]))
            continue
        if n in stage:
            # an open item off the region (a network of the net the moved parts left behind, or its plane on another
            # layer): a port track on the stage layer joins it, before any via does
            off = [tuple(it["pos"]) for v in res["unconnected"] if v["net"] == n for it in v["items"]
                   if it["pos"][0] is not None and not rec["_R"].contains(Point(*it["pos"]))]
            if off and not any(q[0] == n for q in P["ports"]):
                P["ports"] += [(n, x, y) for x, y in off]
                moves.append(dict(action="port", net=n, at=off))
                continue
        if n in stage and zone_only and n in planes and board is not None:
            # an existing zone of the net cut into islands by the stage pours: a via to the net's plane in each piece
            # near the stage that holds none yet (a later round's new islands get theirs too)
            size, drill, clr = rec["_size"]
            chk = ViaCheck(board, n, size, drill, clr, removed=rec["_removed"],
                           extra=[LineString([a, b]).buffer(w / 2) for m, _l, w, a, b in rec["_added"] if m != n],
                           banned=rec["_bans"])
            got = 0
            vp = via_pitch(board, size, drill, clr)
            placed = [(x, y) for _m, x, y in rec["_vias"]]

            def spaced(x, y):
                return all(math.dist((x, y), q) >= vp for q in placed + [(fx, fy) for _m, fx, fy in P["fixed_vias"]])
            for g in _islands(board, rec, n, dst, before=fills):
                me = float(getattr(board.rules, "max_error", 0.0) or 0.0) if board.rules else 0.0
                inner = g.buffer(-(size / 2 + me))          # KiCad's fill polygon: exact to its arc error
                pick = None
                if not inner.is_empty:
                    x0, y0, x1, y1 = inner.bounds
                    pick = next(((x, y) for x in np.arange(x0, x1 + 1e-9, size / 2)
                                 for y in np.arange(y0, y1 + 1e-9, size / 2)
                                 if inner.contains(Point(x, y)) and chk.ok(x, y) and spaced(x, y)), None)
                if pick is None:
                    # a piece too thin for a via of its own: a via in one of its pads (the pad is the net's copper)
                    pick = None if _VIP.get() == "forbid" else next(
                        ((p.x, p.y) for fp in board.footprints for p in fp.pads if p.net == n and not p.drill
                         and g.contains(Point(p.x, p.y)) and chk.ok(p.x, p.y) and spaced(p.x, p.y)), None)
                if pick is not None:
                    P["fixed_vias"].append((n, pick[0], pick[1]))
                    got += 1
            if got:
                moves.append(dict(action="via_in_island", net=n, vias=got))
                continue
        if n in stage:
            if n in rec["unreached"] and n not in P["route_first"]:
                P["route_first"].append(n)
                moves.append(dict(action="route_earlier", net=n))
            elif n not in P["keep_nets"] and P["slack"] < 2 * P["grid"] - 1e-9 and not any(
                    m["action"] == "widen_neck" for m in moves):
                # a neck the raster kept and KiCad's fill drops: one more raster pixel of clearance band (twice)
                P["slack"] = round(P["slack"] + P["grid"], 6)
                moves.append(dict(action="widen_neck", net=n, slack=P["slack"]))
            elif n in planes and n not in P["keep_nets"] and not any(hh[0] == n for hh in P["via_hints"]):
                for v in res["unconnected"]:
                    if v["net"] == n:
                        P["via_hints"] += [(n, it["pos"][0], it["pos"][1]) for it in v["items"]
                                           if it["pos"][0] is not None]
                moves.append(dict(action="via_to_plane", net=n))
            elif n not in P["keep_nets"] and P.get("allow_human_copper", True):
                P["keep_nets"].add(n)
                moves.append(dict(action="keep_human_copper", net=n))
        elif n and n not in P["sat_skip"] and P.get("allow_human_copper", True) and \
                any(k.split("@")[0] == n for k in rec.get("satellites") or {}):
            P["sat_skip"].add(n)
            moves.append(dict(action="keep_satellite", net=n))
        elif n:
            # another net cut off by the stage copper: no stage copper near its open items
            at = [it["pos"] for v in res["unconnected"] if v["net"] == n for it in v["items"] if it["pos"][0] is not None]
            if at:
                tw, tc = _track_spec(board, n) if board is not None else (rec["_size"][2], rec["_size"][2])
                # room for a track of that net beside each open item, and its clearance
                rep_keep.setdefault("*", {}).setdefault(L, []).extend(Point(*p).buffer(tw + tc) for p in at)
                moves.append(dict(action="keepout_open", net=n, at=at))
    ours = {(round(x, 2), round(y, 2)) for _n, x, y in rec["_vias"]}
    for e in res["errors"]:
        for it in e["items"]:
            x, y = it["pos"]
            if x is None:
                continue
            desc = it.get("description") or ""
            mine = it.get("uuid") in rec.get("_ours", ()) or (round(x, 2), round(y, 2)) in ours
            if desc.startswith("Track") and not mine and it.get("uuid") and it["uuid"] not in P["stale"]:
                # existing copper a moved part now crowds: trim and re-route it (stage net: the pours take over)
                P["stale"].add(it["uuid"])
                moves.append(dict(action="reroute_stale_track", type=e["type"], at=(x, y), uuid=it["uuid"]))
                continue
            if desc.startswith("Via") and not mine and it.get("uuid") and it["uuid"] not in P["drop_vias"]:
                P["drop_vias"].add(it["uuid"])
                moves.append(dict(action="drop_via", type=e["type"], at=(x, y), uuid=it["uuid"]))
                continue
            if desc.startswith("Via") and mine:
                P["via_bans"].append((x, y, rec["_size"][0] / 2))   # its pad: no new via pad within clearance of it
                moves.append(dict(action="ban_via", type=e["type"], at=(x, y)))
                continue
            if desc.startswith("Pad"):
                # room around the pad for the stage nets other than its own (thermal spokes, clearance)
                hit = None
                for pn, pp, _f, _p in pads.items:
                    if pp.distance(Point(x, y)) < 1e-3 and (it.get("net") is None or pn == it.get("net")):
                        hit = (pn, pp)
                        break
                if hit is not None:
                    # one clearance more each time KiCad names the pad again
                    grow = rec["_size"][2] * (1 + sum(1 for m in P.setdefault("_pad_room", []) if m == (x, y)))
                    P["_pad_room"].append((x, y))
                    for m in stage - {hit[0]}:
                        rep_keep.setdefault(m, {}).setdefault(L, []).append(hit[1].buffer(grow))
                    moves.append(dict(action="pad_room", type=e["type"], at=(x, y), pad_net=hit[0], grow=grow))
                    continue
            if desc.startswith("Zone"):
                continue                       # a zone's reported position is any point of it: nothing to aim at
            rep_keep.setdefault("*", {}).setdefault(L, []).append(Point(x, y).buffer(rec["_size"][2]))   # a clearance
            moves.append(dict(action="keepout_error", type=e["type"], at=(x, y)))
    return moves
