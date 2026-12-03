# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""What a power stage takes from the rest of the board, in mm^2 per copper layer (PST15 resource account).

A synthesized stage (haslam.stage.copper.synthesize) claims copper area: its pours and tracks on their layer, its
vias on every layer they pass (a through via has a pad on every copper layer unless KiCad removes unused layers,
which the stage's vias do not ask for), its members' pads. Other nets' copper must keep KiCad's clearance from each of
those items, so the area taken on layer l is

    taken_l = union over stage items on l of item.buffer(clearance)

with clearance = the larger of the item net's and the Default class's KiCad clearance, never below the board minimum
(copper.net_clearance; custom .kicad_dru rules are KiCad DRC's business), and for a via also its drill radius plus the
board's hole clearance (the larger of the two). Against another net's zone the zone's own clearance applies too.

Price (Demand): what the rest of the board needs from that area, measured on the board as it stands, not a constant.
Every net the stage does not carry, with pads both inside and outside the stage's members, wants a connection of
length >= its pads' Euclidean minimum spanning tree (a lower bound) at pitch = its class track width + clearance (a
pour is one way of making that connection; its demand is counted the same way). Spread over its pads' bounding box
(RUDY, Spindler and Johannes, DATE 2007), it demands rho_n = L_mst x pitch / bbox area mm^2 of copper per mm^2 of
board over all copper layers together. Taking area A on one of N copper layers displaces
sum_n rho_n x area(A and bbox_n) / N mm^2 of expected routing (layers assumed used evenly; N is a per-board constant
and changes no ranking on one board).

account(...)["objective_mm2"] = that displaced routing summed over layers: mm^2 of other nets' copper the stage is
expected to displace. No conversion to watts is made (none is defensible without the router's cost of a detour); the
search keeps it as its own objective.

Reported, not priced (no measured demand turns them into displaced copper):
- other nets' zones: area(zone and keep-out of items of other nets) per layer and net (a via of another net cuts an
  antipad; a stage pour of higher priority takes the area); by the zone's KiCad fill when given, else its outline
  (an upper bound: a flood pour's outline covers area its fill never had);
- signal tracks on a layer adjacent to such a plane cut, length over the cut (their return path is interrupted; the
  evaluator's board solve meshes KiCad's fills, so the stage's own loop and the victims it models see the cuts
  already: haslam.excite.evaluate);
- region crossings: other nets' MST edges through the area blocked on every copper layer (a via field leaves no
  layer to pass).
"""
from __future__ import annotations

import math

from haslam.stage.copper import STAGE_ZONE_PREFIX, _track_spec, net_clearance, stage_info

__all__ = ["Demand", "account", "of_trial", "of_human", "stage_items_trial", "stage_items_human", "copper_layers"]


def copper_layers(board):
    return list(board.stackup.copper) if board.stackup and board.stackup.copper else ["F.Cu", "B.Cu"]


def _span(board, layers):
    """Copper layers a via spans (its two end layers and every one between)."""
    cu = copper_layers(board)
    idx = [cu.index(x) for x in layers or () if x in cu]
    if not idx:
        return cu
    return cu[min(idx):max(idx) + 1]


def _pad_layers(board, p):
    cu = copper_layers(board)
    out = []
    for x in p.layers or ():
        if x in cu:
            out.append(x)
        elif "*" in x and x.endswith(".Cu"):
            out += cu
    if p.drill and p.kind == "thru_hole":
        out += cu
    return list(dict.fromkeys(out))


def clearance(board, net):
    """KiCad's clearance between copper of `net` and copper of a Default-class net (both classes and the board
    minimum: the larger wins)."""
    return max(net_clearance(board, net), net_clearance(board, None))


def _mst_edges(pts):
    """Euclidean minimum spanning tree (Prim): [(i, j, length)]."""
    n = len(pts)
    if n < 2:
        return []
    inf = float("inf")
    best = [inf] * n
    frm = [-1] * n
    used = [False] * n
    best[0] = 0.0
    out = []
    for _ in range(n):
        i = min((k for k in range(n) if not used[k]), key=lambda k: best[k])
        used[i] = True
        if frm[i] >= 0:
            out.append((frm[i], i, best[i]))
        xi, yi = pts[i]
        for k in range(n):
            if not used[k]:
                d = math.hypot(pts[k][0] - xi, pts[k][1] - yi)
                if d < best[k]:
                    best[k], frm[k] = d, i
    return out


class Demand:
    """Routing demand of the board's other nets (RUDY over each net's pad bounding box, MST length x class pitch).

    nets: [(net, bbox Polygon, rho mm^2/mm^2, L_mst mm, pitch mm, [(a, b)] MST edges)]"""

    def __init__(self, board, exclude=(), members=()):
        from shapely.geometry import box
        from shapely.strtree import STRtree
        self.n_layers = len(copper_layers(board))
        exclude = set(exclude)
        members = set(members)
        pts, on_member = {}, {}
        for fp in board.footprints:
            for p in fp.pads:
                if not p.net or p.net in exclude:
                    continue
                pts.setdefault(p.net, []).append((p.x, p.y))
                on_member.setdefault(p.net, []).append(fp.uuid in members)
        self.nets = []
        for net, ps in sorted(pts.items()):
            ps = list(dict.fromkeys((round(x, 4), round(y, 4)) for x, y in ps))
            if len(ps) < 2 or all(on_member[net]):          # a net wholly inside the stage is the stage's to route
                continue
            edges = _mst_edges(ps)
            L = sum(e[2] for e in edges)
            w, c = _track_spec(board, net)
            pitch = w + c
            xs, ys = [p[0] for p in ps], [p[1] for p in ps]
            # the box a route of this pitch needs at least (a straight two-pad net still has width)
            bb = box(min(xs) - pitch / 2, min(ys) - pitch / 2, max(xs) + pitch / 2, max(ys) + pitch / 2)
            rho = L * pitch / bb.area
            self.nets.append((net, bb, rho, L, pitch, [(ps[i], ps[j]) for i, j, _d in edges]))
        self._tree = STRtree([n[1] for n in self.nets]) if self.nets else None

    def at(self, x, y):
        """rho at a point: mm^2 of routing demanded per mm^2 of board (all layers together)."""
        from shapely.geometry import Point
        if self._tree is None:
            return 0.0
        p = Point(x, y)
        return sum(self.nets[int(k)][2] for k in self._tree.query(p) if self.nets[int(k)][1].covers(p))

    def weighted(self, geom):
        """sum_n rho_n x area(geom and bbox_n): mm^2 of routing (all layers together) demanded inside `geom`."""
        if self._tree is None or geom is None or geom.is_empty:
            return 0.0
        return sum(self.nets[int(k)][2] * self.nets[int(k)][1].intersection(geom).area for k in self._tree.query(geom))

    def displaced(self, geom):
        """Expected mm^2 of other nets' routing displaced by taking `geom` on one copper layer (layers used evenly)."""
        return self.weighted(geom) / max(1, self.n_layers)

    def crossings(self, geom):
        """Other nets' MST edges through `geom`: dict(nets, edges, length_mm inside)."""
        from shapely.geometry import LineString
        nets, edges, length = set(), 0, 0.0
        if self._tree is None or geom is None or geom.is_empty:
            return dict(nets=0, edges=0, length_mm=0.0)
        for k in self._tree.query(geom):
            net, _bb, _r, _L, _p, es = self.nets[int(k)]
            for a, b in es:
                if a == b:
                    continue
                inside = LineString([a, b]).intersection(geom).length
                if inside > 0:
                    nets.add(net)
                    edges += 1
                    length += inside
        return dict(nets=len(nets), edges=edges, length_mm=round(length, 3))


def demand_of(board, cell):
    """The board's routing demand around `cell`: every net except the stage's own power nets, nets wholly on the
    stage's members left out."""
    info = stage_info(board, cell)
    return Demand(board, exclude=info["nets"], members=[fp.uuid for fp in info["fps"]])


SOFT_ZONE_SUFFIX = ":spread"


def stage_items_trial(board, input_board, cell):
    """The stage copper a synthesis put on `board`: its zones (named STAGE_ZONE_PREFIX + cell id) and the tracks and
    vias not on `input_board` (uuids survive pcbnew writes; synthesis adds only stage copper)."""
    old = {t.uuid for t in input_board.tracks} | {v.uuid for v in input_board.vias}
    tag = f"{STAGE_ZONE_PREFIX}{cell.get('id')}:"
    # a soft zone (SOFT_ZONE_SUFFIX: the heat-spreading pour, written at the layer's lowest priority) yields to every
    # other net's copper and part: it takes nothing from the rest of the board, so it is not stage resource
    zones = [z for z in board.zones if (z.name or "").startswith(tag) and not (z.name or "").endswith(SOFT_ZONE_SUFFIX)]
    tracks = [t for t in board.tracks if t.uuid not in old]
    vias = [v for v in board.vias if v.uuid not in old]
    return zones, tracks, vias


def stage_items_human(board, cell, margin=1.0):
    """The copper of the board's own stage inside the stage region (copper.region_of at `margin`, as synthesis draws
    its pours): the stage nets' zones on the stage layer clipped to the region (their zones on other layers, e.g. a
    ground plane, stay on every trial board too: not the stage's), their tracks that reach into it (any layer) and
    their vias inside it. For the yardstick only."""
    import copy
    from shapely.geometry import LineString, Point
    from haslam.stage.copper import region_of
    info = stage_info(board, cell)
    R = region_of(board, info, margin)
    nets = set(info["nets"])
    zones = []
    for z in board.zones:
        if z.net in nets and list(z.layers or ()) == [info["layer"]] and z.outline is not None \
                and z.outline.intersects(R):
            zc = copy.copy(z)
            zc.outline = z.outline.intersection(R)
            zones.append(zc)
    tracks = [t for t in board.tracks if t.net in nets and LineString([t.start, t.end]).intersects(R)]
    vias = [v for v in board.vias if v.net in nets and R.contains(Point(v.x, v.y))]
    return zones, tracks, vias


def _union(gs):
    from shapely.ops import unary_union
    gs = [g for g in gs if g is not None and not g.is_empty]
    return unary_union(gs) if gs else None


def _area(g):
    return 0.0 if g is None or g.is_empty else float(g.area)


def account(board, cell, zones, tracks, vias, fills=None, demand=None, pads=True):
    """The resource account of a stage made of `zones`, `tracks`, `vias` (haslam.board.model items on `board`) plus
    its members' pads (pads=True).

    fills: {net: {layer: [Polygon]}} (KiCad's fill of the board the other nets' zones are read from) or None
    (zone outlines: an upper bound). demand: a Demand (default demand_of(board, cell)).

    Returns dict(layers={layer: dict(taken_mm2, pours_mm2, tracks_mm2, vias_mm2, pads_mm2, routing_mm2,
    zones_taken={net: mm2})}, vias=dict(count, by_net, layer_passes), plane_cuts=[dict(layer, net, mm2,
    signal_over_cut_mm)], crossings=dict(blocked_all_layers_mm2, nets, edges, length_mm), routing_mm2,
    zones_taken_mm2, objective_mm2, n_layers)."""
    from shapely.geometry import LineString, Point
    from shapely.ops import unary_union
    from haslam.route.critical_recheck import pad_poly
    info = stage_info(board, cell)
    cu = copper_layers(board)
    demand = demand if demand is not None else demand_of(board, cell)
    hole_clr = float(getattr(board.rules, "hole_clearance", 0.0) or 0.0) if board.rules else 0.0
    edge = unary_union(board.outline) if board.outline else None
    # keep-outs per layer per kind per net
    ko = {l: {k: {} for k in ("pours", "tracks", "vias", "pads")} for l in cu}

    def put(layer, kind, net, raw, clr):
        """an item's copper `raw` on `layer`; other nets keep `clr` from it"""
        if layer in ko and raw is not None and not raw.is_empty:
            ko[layer][kind].setdefault(net or "", []).append((raw, clr))
    stage_zone_ids = {z.uuid for z in zones}
    for z in zones:
        if z.outline is None:
            continue
        for l in z.layers or ():
            put(l, "pours", z.net, z.outline, clearance(board, z.net))
    for t in tracks:
        g = (LineString([t.start, t.mid, t.end]) if t.mid else LineString([t.start, t.end]))
        put(t.layer, "tracks", t.net, g.buffer(t.width / 2), clearance(board, t.net))
    by_net, passes = {}, 0
    for v in vias:
        # the via's pad grown by the clearance, or its hole grown by the hole clearance: the larger
        c = max(clearance(board, v.net), v.drill / 2 + hole_clr - v.size / 2)
        g = Point(v.x, v.y).buffer(v.size / 2)
        span = _span(board, v.layers)
        passes += len(span)
        by_net[v.net] = by_net.get(v.net, 0) + 1
        for l in span:
            put(l, "vias", v.net, g, c)
    if pads:
        for fp in info["fps"]:
            for p in fp.pads:
                for l in _pad_layers(board, p):
                    put(l, "pads", p.net, pad_poly(fp, p, l), clearance(board, p.net))
    # other nets' zones: their fill (or outline) per layer
    zone_areas = {}
    for z in board.zones:
        if z.uuid in stage_zone_ids or not z.net or z.outline is None:
            continue
        for l in z.layers or ():
            if l not in ko:
                continue
            got = [g for g in ((fills or {}).get(z.net) or {}).get(l) or [] if g.intersects(z.outline)] if fills else []
            zone_areas.setdefault((l, z.net), []).append((z, _union(got) if got else z.outline))
    layers, taken_all, plane_cuts = {}, {}, []
    adj = {l: [cu[i] for i in (k - 1, k + 1) if 0 <= i < len(cu)] for k, l in enumerate(cu)}
    stage_nets = set(info["nets"])
    for l in cu:
        per_kind = {k: _union([g.buffer(c) for its in d.values() for g, c in its]) for k, d in ko[l].items()}
        taken = _union(list(per_kind.values()))
        if taken is not None and edge is not None:
            taken = taken.intersection(edge)
        taken_all[l] = taken
        zt = {}
        for (zl, zn), items in zone_areas.items():
            if zl != l:
                continue
            # a zone keeps the larger of its own clearance and the item's from other nets' copper
            zc = max([float(_z.clearance or 0.0) for _z, _a in items] + [0.0])
            others = _union([g.buffer(max(c, zc)) for d in ko[l].values() for n, its in d.items() if n != zn
                             for g, c in its])
            if others is None:
                continue
            cut = _union([others.intersection(a.buffer(0)) for _z, a in items])
            a_mm2 = _area(cut)
            if a_mm2 <= 0:
                continue
            zt[zn] = round(a_mm2, 3)
            # signal tracks on an adjacent layer over the cut: their return path in this plane is interrupted
            over = 0.0
            for t in board.tracks:
                if t.layer in adj[l] and t.net != zn and t.net not in stage_nets:
                    over += LineString([t.start, t.end]).intersection(cut).length
            plane_cuts.append(dict(layer=l, net=zn, mm2=round(a_mm2, 3), signal_over_cut_mm=round(over, 3)))
        layers[l] = dict(taken_mm2=round(_area(taken), 3),
                         **{f"{k}_mm2": round(_area(g), 3) for k, g in per_kind.items()},
                         routing_mm2=round(demand.displaced(taken), 4), zones_taken=zt)
    blocked = None
    for l in cu:
        g = taken_all[l]
        blocked = g if blocked is None else (None if g is None else blocked.intersection(g))
        if blocked is None or blocked.is_empty:
            blocked = None
            break
    cross = demand.crossings(blocked)
    routing = sum(v["routing_mm2"] for v in layers.values())
    zones_taken = sum(a for v in layers.values() for a in v["zones_taken"].values())
    return dict(layers=layers, vias=dict(count=len(vias), by_net=by_net, layer_passes=passes),
                plane_cuts=plane_cuts, crossings=dict(blocked_all_layers_mm2=round(_area(blocked), 3), **cross),
                routing_mm2=round(routing, 4), zones_taken_mm2=round(zones_taken, 3),
                objective_mm2=round(routing, 4), n_layers=len(cu),
                basis=dict(clearance="max(item net class, Default class, board minimum); vias also drill/2 + hole "
                                     "clearance; custom DRU rules not applied",
                           routing="RUDY: Euclidean MST length (lower bound) x (track width + clearance) over the "
                                   "pads' bounding box; the stage's power nets and nets wholly on stage members "
                                   "excluded; divided by the copper layer count (layers used evenly)",
                           zones="other nets' zones by " + ("KiCad fill" if fills else "outline (upper bound)")))


def of_trial(board, input_board, cell, fills=None, demand=None):
    """account() of the stage synthesis wrote on `board` (stage_items_trial against `input_board`)."""
    z, t, v = stage_items_trial(board, input_board, cell)
    return account(board, cell, z, t, v, fills=fills, demand=demand)


def of_human(board, cell, margin=1.0, fills=None, demand=None):
    """account() of the board's own stage (stage_items_human): the yardstick's resources."""
    z, t, v = stage_items_human(board, cell, margin)
    return account(board, cell, z, t, v, fills=fills, demand=demand)


def summary(acc):
    """The flat numbers a trial record keeps."""
    return dict(objective_mm2=acc["objective_mm2"], routing_mm2=acc["routing_mm2"],
                zones_taken_mm2=acc["zones_taken_mm2"], vias=acc["vias"]["count"],
                via_layer_passes=acc["vias"]["layer_passes"],
                taken_mm2={l: v["taken_mm2"] for l, v in acc["layers"].items()},
                blocked_all_layers_mm2=acc["crossings"]["blocked_all_layers_mm2"],
                crossing_nets=acc["crossings"]["nets"],
                plane_cut_mm2=round(sum(c["mm2"] for c in acc["plane_cuts"]), 3),
                signal_over_cut_mm=round(sum(c["signal_over_cut_mm"] for c in acc["plane_cuts"]), 3))
