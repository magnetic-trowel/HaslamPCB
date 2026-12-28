# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Post-route repair driven by KiCad's DRC.

Each round runs kicad-cli DRC (zones refilled, as the scorer does) on the current board and
reads every error-level violation and missing connection:

- a track narrower than its rule (track_width on a routed track) is widened to the
  required minimum in place when the plan's clearances leave room, else ripped up;
- any other violation that involves routed copper (a track or via the router drew) rips up
  the routed items involved (escalating to their whole nets, then to a free re-route);
- a pad with too few thermal spokes (starved_thermal), or cut off from its zone, gets
  spokes drawn as tracks from inside the pad into the zone's fill: KiCad counts a track
  connected to the pad, with one end inside the pad's relief outline and the other in the
  zone's fill, as a spoke. Where no such track fits, the pad's spoke corridors are kept
  clear of other nets (constraints.thermal_corridors) and the routed copper in them is
  ripped up;
- a missing connection between parts of a net that other nets' copper cut apart inside a
  zone (Freerouting counts every pin inside a plane as connected; KiCad's fill does not):
  the net's planes are replaced in the next DSN by the fill pieces KiCad's filler actually
  produced, holes as windows, so the router sees the parts KiCad sees and joins them;
- any other missing connection marks its net for routing again, with its planes left out
  of the DSN;
- after the rounds, before the last mile and again after it (stitch_pours): a missing
  connection on a net with a zone gets through vias where the fill of a part KiCad sees apart
  lies over another part's fill on another layer (haslam.route.pour_stitch: a pour on each face
  that nothing joins, an island around an exposed pad), judged like a round.

Locked routing in the input (pre-routes, e.g. from haslam.route.critical) is never ripped,
widened or unlocked. The remaining routing is locked (exported as fixed wiring), Freerouting
routes only what is open, in a new item order every round (translate.permute), the session is imported on top,
the routing unlocked again, and the result checked by the next round's DRC. A round's board
replaces the output only if it is better (clean; then fewer violations in all; then fewer
missing connections), so the output never gets worse. Stops when the board is clean, nothing
more can be done, FAILS rounds in a row were not better, the round limit is reached, or time
runs out. When the time left is too short for a routed round, the spoke tracks that round
would have drawn go into the last mile's first round and are judged with its joins by its
DRC; only when the last mile does not run are they added alone (_spokes_round), judged by
the same rule.
"""
from haslam.budget import left as time_left, lend, now as clock_now, wall_rate
import json
import math
import re
import shutil
import time
from pathlib import Path

from haslam import budget as _budget
from haslam.board import pcbnew_io
from haslam.drc_items import item_nets
from haslam.proc import publish

from . import constraints, drc, freerouting, specctra, translate
from .quantize import DSN, fit
from .specctra import Q, find, findall

_MIN = re.compile(r"min (?:width )?([\d.]+) mm")
_SPOKES = re.compile(r"min spoke count (\d+); actual (\d+)")
_DRC_LAYER = re.compile(r"\(layer ([^;)]+)")
_ON_LAYERS = re.compile(r" on (.+?)(?:, priority|, length|$)")


def _key(s):
    """Better boards sort higher: clean, then fewer violations in all (errors plus missing
    connections), then fewer missing connections."""
    return (s["errors"] == 0 and s["unconnected"] == 0, -(s["errors"] + s["unconnected"]), -s["unconnected"])


def _is_zone(desc):
    return (desc or "").startswith(("Zone", "Teardrop"))


def _routed_geom(r, grow=0.0):
    from shapely.geometry import LineString, Point
    if r["kind"] == "via":
        return Point(r["pos"]).buffer(r["size"] / 2 + grow, quad_segs=16)
    return LineString([r["a"], r["b"]]).buffer(r["width"] / 2 + grow, quad_segs=8)


def _widened(plan, r, shown_min):
    """Width for a routed track KiCad found narrower than its minimum: the message's minimum
    (shown to 0.1 um) plus one 0.1 um step, kept inside the class's [min, max] on that layer,
    so a min = max rule (0.19079 mm) is met instead of overshot to 0.1909."""
    rc = plan.classes.get(plan.net_class.get(r.get("net"))) if plan is not None else None
    lo, hi = (getattr(rc, "limits", None) or {}).get(r.get("layer"), (None, None))
    return fit(shown_min + DSN, lo, hi, DSN, "up")


class _Space:
    """Foreign copper around routed items, with the clearance the plan requires, to decide
    whether a track can be widened in place or a spoke track drawn."""

    def __init__(self, routed, info, plan):
        from shapely.strtree import STRtree
        from .constraints import _pad_shapes, _poly
        self.routed, self.plan = routed, plan
        self.items = []   # (geometry, net, kind, layer or None, obstacle class or None, uuid)
        for u, r in routed.items():
            self.items.append((_routed_geom(r), r["net"], "routed", r.get("layer"), None, u))
        for pd in info.get("pads") or []:
            _, real = _pad_shapes(pd)
            cls = plan.pin_class.get((pd.get("comp"), pd.get("pin")))
            for l, g in real.items():
                if g is not None and not g.is_empty:
                    self.items.append((g, pd.get("net") or "", "pad", l, cls, None))
        for g in info.get("graphics") or []:
            for l, polys in (g.get("layers") or {}).items():
                for rr in polys:
                    pg = _poly(rr)
                    if pg is not None:
                        self.items.append((pg, g.get("net") or "", "graphic", l, None, None))
        for net, shapes, cls, _ in getattr(plan, "net_graphics", []):  # copper pins of a net
            for l, g in shapes.items():
                self.items.append((g, net, "pad", l, cls, None))
        for ob in plan.obstacles:
            if ob.kind not in ("keepout", "wire_keepout"):
                continue  # via keepouts do not bind tracks
            lay = None if ob.layer == "signal" else ob.layer
            if ob.why.startswith("rule area") and not isinstance(ob.geom, tuple):
                # rule areas forbid tracks of every net
                self.items.append((ob.geom, "", "keepout", lay, None, None))
                continue
            # the plan's other keepouts (NPTH holes, cut-outs and stray edges, mask openings,
            # copper graphics) at their class's clearance: a spoke track drawn across one was
            # an error of its own (a solder mask bridge, a hole or edge clearance)
            g = ob.geom
            if isinstance(g, tuple):
                if g[0] != "circle":
                    continue
                from shapely.geometry import Point
                g = Point(g[1], g[2]).buffer(g[3] / 2, quad_segs=16)
            self.items.append((g, "", "obstacle", lay, ob.cls, None))
        self.tree = STRtree([it[0] for it in self.items]) if self.items else None

    def _need(self, net, layer, it):
        if it[2] == "keepout":
            return 1e-6
        cls = self.plan.net_class.get(net)
        other = it[1]
        if it[2] == "routed":
            ocls = self.plan.net_class.get(other)
            a, b = sorted((cls, ocls)) if cls and ocls else (cls, ocls)
            v = self.plan.matrix.get((a, b, layer), (0.2, 0.2, 0.2))
            r = self.routed.get(it[5])
            return v[1] if r is not None and r["kind"] == "via" else v[0]
        if it[2] in ("pad", "obstacle") and it[4] in self.plan.obstacle_classes:
            return max(self.plan.obstacle_classes[it[4]].values.get((cls, layer), (0.2, 0.2))[0], 1e-6)
        vals = [oc.values.get((cls, layer)) for n, oc in self.plan.obstacle_classes.items() if n.startswith("haslam_cu")]
        return max([v[0] for v in vals if v is not None] or [0.2])

    def fits_geom(self, net, layer, geom):
        """Whether copper `geom` of `net` on `layer` keeps every required clearance."""
        if self.tree is None:
            return True
        for i in self.tree.query(geom.buffer(1.0)):
            it = self.items[int(i)]
            if it[1] == net and net:
                continue
            if it[3] is not None and it[3] != layer:
                continue
            if it[2] == "keepout":
                # a rule area forbids overlap, not proximity (KiCad's disallow test): its need of 1e-6 less the
                # tolerance below was 0, so copper across one passed (a widened track or a spoke through it)
                if geom.intersects(it[0]) and geom.intersection(it[0]).area > 1e-9:
                    return False
                continue
            if geom.distance(it[0]) < self._need(net, layer, it) - 1e-6:
                return False
        return True

    def fits(self, uuid, width):
        """Whether routed track `uuid` widened to `width` keeps every required clearance."""
        from shapely.geometry import LineString
        r = self.routed[uuid]
        seg = LineString([r["a"], r["b"]]).buffer(width / 2, quad_segs=8)
        return self.fits_geom(r["net"], r["layer"], seg)


# ----------------------------------------------------------------------------- spokes
def spoke_tracks(pad, zone, layer, need, plan, space, taken=None, skip=(), *, width=None):
    """Up to `need` tracks of the pad's net from inside `pad` straight into the fill of
    `zone` (a zone_fills record) on `layer`, each clear of foreign copper, shortest first,
    in directions at least 45 degrees apart: [{net, layer, a, b, width}]. Fill pieces whose
    key (zone uuid, layer, index) is in `skip` are not targets."""
    import shapely
    from shapely.geometry import LineString, Point
    from shapely.ops import unary_union
    from .constraints import _pad_shapes, _poly, pad_share_width
    net = pad.get("net")
    cls = plan.net_class.get(net)
    if not net or cls is None or need <= 0:
        return []
    w = pad_share_width(plan, pad, plan.classes[cls].widths.get(layer)) if width is None else width
    _, real = _pad_shapes(pad)
    cop = real.get(layer)
    if not w or cop is None or cop.is_empty:
        return []
    start = Point(pad["pos"])
    if not cop.contains(start):
        start = cop.representative_point()
    reach = math.sqrt(cop.area) + (pad.get("thermal_gap") or 0.5) + 2.0
    # only the fill near the pad counts: a ray reaches `reach` from it, and the fill clipped to a
    # box `w` + 1 mm wider shrinks the same inside the ray's range (a board-wide pour shrunk whole
    # for every starved pad took 4 of 5 minutes of a repair round on bastardkb dilemma)
    m = reach + w + 1.0
    win = shapely.box(start.x - m, start.y - m, start.x + m, start.y + m)
    pieces = [g.intersection(win) for i, g in enumerate(_poly(r) for r in (zone.get("layers") or {}).get(layer) or [])
              if g is not None and (zone.get("uuid"), layer, i) not in skip and g.intersects(win)]
    if not pieces:
        return []
    core = unary_union(pieces).buffer(-(w / 2 + 0.01))   # track ends this far inside the fill
    if core.is_empty:
        return []
    base = (pad.get("spoke_angle") or 0.0) + (pad.get("orient") or 0.0)   # spokes lie in the pad's frame
    cands, seen = [], set()
    for ang in [base + 90 * k for k in range(4)] + [base + 15 * k for k in range(24)]:
        a = round(ang % 360, 3)
        if a in seen:
            continue
        seen.add(a)
        r = math.radians(a)
        # y down, as constraints.thermal_corridors (`+ sin` mirrored the spokes of a rotated pad)
        ray = LineString([(start.x, start.y), (start.x + reach * math.cos(r), start.y - reach * math.sin(r))])
        inter = ray.intersection(core)
        if inter.is_empty:
            continue
        pts = shapely.get_coordinates(inter)
        d0 = min(ray.project(Point(x, y)) for x, y in pts)
        end = None
        for step in (0.05, 0.02, 0.005):
            p = ray.interpolate(d0 + step)
            if core.contains(p):
                end = p
                break
        if end is None:
            continue
        seg = LineString([(start.x, start.y), (end.x, end.y)])
        if space.fits_geom(net, layer, seg.buffer(w / 2, quad_segs=8)):
            cands.append((seg.length, a, seg))
    taken = [] if taken is None else taken
    out = []
    for _, a, seg in sorted(cands):
        if any(abs((a - b + 180) % 360 - 180) < 45 for b in taken):
            continue
        taken.append(a)
        (ax, ay), (bx, by) = seg.coords
        out.append(dict(net=net, layer=layer, a=[round(ax, 6), round(ay, 6)], b=[round(bx, 6), round(by, 6)],
                        width=w))
        if len(out) >= need:
            break
    return out


# ----------------------------------------------------------------------------- analysis
def needs_fills(report, info=None):
    """Whether a DRC report has zone trouble the fill geometry helps with: a starved thermal, an
    unconnected pair that names a zone, or (with `info`) an open net that has a zone on the board.
    Which pairs KiCad names varies from run to run (a net's cut-off fill island is named as the
    zone in one DRC and as a pad of its island in the next, at 2 threads as at 16), so the open
    nets and the board's zones decide, not the names."""
    if any(v.get("type") == "starved_thermal" for v in drc.errors(report)):
        return True
    if any(_is_zone(it.get("description")) for u in report.get("unconnected_items") or []
           for it in u.get("items") or []):
        return True
    zoned = {z.get("net") for z in (info or {}).get("zones") or [] if z.get("net")}
    return bool(zoned & _unconnected_nets(report))


def _unconnected_nets(report):
    """The nets of a DRC report's unconnected pairs."""
    return {n for u in report.get("unconnected_items") or [] for it in u.get("items") or []
            for n in item_nets(it.get("description"))}


def analyse(report, routed, info=None, plan=None, fills=None, layer_map=None, copper=None):
    """What a DRC report asks for, given `routed` = {uuid: routing item} and, optionally,
    KiCad's zone fills (pcbnew_io.zone_fills), user -> canonical layer names and all routing
    on the board (`copper`, default `routed`; locked pre-routes count as copper, are never
    ripped or widened):
    widen {uuid: mm}, items {uuid} and nets {net} to rip up, spokes [track], connect {net}
    (planes to replace by fill pieces), open {net: set(layers) or None}, thermal {pad uuid}
    (spoke corridors), unattributed [type]."""
    widen, items, nets, opened, other = {}, set(), set(), {}, []
    spokes, connect = [], set()
    pads = {pd.get("uuid"): pd for pd in (info or {}).get("pads", []) if pd.get("uuid")}
    zones = {z["uuid"]: z for z in fills or []}
    lmap = layer_map or {}
    want_corridor = set()
    space = None
    taken = {}

    def get_space():
        nonlocal space
        if space is None:
            space = _Space(copper if copper is not None else routed, info, plan)
        return space

    def try_spokes(pad, zone, layers, need, skip=()):
        if not zones or plan is None or info is None or pad is None or zone is None:
            return False
        for l in layers:
            got = spoke_tracks(pad, zone, l, need, plan, get_space(), taken.setdefault((pad["uuid"], l), []),
                               skip=skip)
            if got:
                spokes.extend(got)
                return len(got) >= need
        return False

    parts = {}

    def own_pieces(pad):
        """Fill pieces already joined to `pad` (its part of the net): a spoke into one of them
        joins nothing."""
        net = pad.get("net")
        if net not in parts:
            cu_ = plan.copper if plan is not None else (info or {}).get("copper", [])
            parts[net] = net_clusters(net, info, copper if copper is not None else routed, fills, cu_)
        for c in parts[net]:
            if pad["uuid"] in c["pads"]:
                return set(c["pieces"]) | set(c["teardrops"])
        return set()

    for v in drc.errors(report):
        its = v.get("items") or []
        if v.get("type") == "starved_thermal":
            pad = next((pads[it["uuid"]] for it in its if it.get("uuid") in pads), None)
            zone = next((zones[it["uuid"]] for it in its if it.get("uuid") in zones), None)
            m = _DRC_LAYER.search(v.get("description") or "")
            layer = lmap.get(m.group(1).strip(), m.group(1).strip()) if m else None
            s = _SPOKES.search(v.get("description") or "")
            need = max(1, int(s.group(1)) - int(s.group(2))) if s else 2
            if pad is not None and not (layer and try_spokes(pad, zone, [layer], need)):
                want_corridor.add(pad["uuid"])
            continue
        ours = [it for it in its if it.get("uuid") in routed]
        if not ours:
            other.append(v.get("type"))
            continue
        if v.get("type") == "track_width":
            m = _MIN.search(v.get("description", ""))
            for it in ours:
                r = routed[it["uuid"]]
                w = _widened(plan, r, float(m.group(1))) if m else None
                if w and r["kind"] in ("track", "arc") and info is not None and plan is not None:
                    if get_space().fits(it["uuid"], w):
                        widen[it["uuid"]] = w
                        continue
                items.add(it["uuid"])
                nets.add(r["net"])
            continue
        for it in ours:
            items.add(it["uuid"])
            nets.add(routed[it["uuid"]]["net"])
    # a net with fills is judged by its parts (net_clusters), not by which of its items KiCad's
    # unconnected pairs name: those names vary between DRCs of one board (atrivatech ch32v003: GND's
    # cut-off island named as a zone pair in 2 of 6 runs of one input, spokes in the others and a
    # split plane in those 2)
    filled = {z.get("net") for z in zones.values() if z.get("net")} if (info is not None and plan is not None) \
        else set()
    by_parts = sorted(filled & _unconnected_nets(report))
    for u in report.get("unconnected_items") or []:
        its = u.get("items") or []
        uns = {n for it in its for n in item_nets(it.get("description"))}
        if uns and uns <= set(by_parts):
            continue
        zone_its = [it for it in its if _is_zone(it.get("description"))]
        if not zone_its:
            for n in uns:
                opened[n] = None  # re-route; a plane of the net may have hidden the gap
            continue
        pad_its = [it for it in its if it.get("uuid") in pads]
        if pad_its:  # a pad cut off from its zone: a spoke track joins them
            pad = pads[pad_its[0]["uuid"]]
            zone = next((zones[it["uuid"]] for it in zone_its if it.get("uuid") in zones), None)
            layers = [l for l in pad.get("layers") or [] if zone and l in zone.get("layers", {})]
            if zone and try_spokes(pad, zone, layers, 1, skip=own_pieces(pad)):
                continue
            want_corridor.add(pad["uuid"])
        zl = set()
        for it in zone_its:
            m = _ON_LAYERS.search(it.get("description") or "")
            if m:
                zl.update(lmap.get(x.strip(), x.strip()) for x in m.group(1).split(" and "))
        for n in uns:
            if zones:
                connect.add(n)
            cur = opened.get(n, set())
            opened[n] = None if cur is None else (cur | zl)
    for n in by_parts:
        _zone_net_parts(n, info, plan, copper if copper is not None else routed, fills, zones, lmap,
                        try_spokes, own_pieces, want_corridor, connect, opened)
    thermal = set()
    if want_corridor and info is not None and plan is not None:
        from shapely.strtree import STRtree
        from .constraints import thermal_corridors
        keys = list(routed)
        tree = STRtree([_routed_geom(routed[k]) for k in keys]) if keys else None
        for geo, layer, pad in thermal_corridors(info, plan, want_corridor):
            thermal.add(pad["uuid"])
            if tree is None:
                continue
            for i in tree.query(geo, predicate="intersects"):
                r = routed[keys[int(i)]]
                if r["net"] != pad["net"] and (r["kind"] == "via" or r.get("layer") == layer):
                    items.add(r["uuid"])
                    nets.add(r["net"])
    return dict(widen=widen, items=items, nets=nets, spokes=spokes, connect=connect, open=opened,
                thermal=thermal, unattributed=other)


def _zone_net_parts(net, info, plan, copper, fills, zones, lmap, try_spokes, own_pieces, want_corridor, connect,
                    opened):
    """analyse() for an open net with fills, from its parts (net_clusters: the part with the most pads
    first) in a fixed order. Each other part with pads gets a spoke track from its first pad (by uuid)
    into a zone of the net (by zone uuid) on a layer they share, outside the part's own fill pieces;
    a part no spoke joins and that has no fill gets a spoke corridor at its first pad. When the main
    part and the parts left hold fill in more than one part, the net's planes are replaced by its
    pieces (`connect`), and a net with parts left is re-routed on its fills' layers; a net whole by
    its parts but open by KiCad's, on every layer."""
    parts = net_clusters(net, info, copper, fills, plan.copper)
    if not parts:
        return
    pads = {pd["uuid"]: pd for pd in info.get("pads") or [] if pd.get("uuid")}
    own = sorted((z for z in zones.values() if z.get("net") == net), key=lambda z: z["uuid"])
    left = []
    for p in parts[1:]:
        firsts = [pads[u] for u in sorted(p["pads"]) if u in pads]
        joined = False
        for pad in firsts:
            for z in own:
                layers = [l for l in pad.get("layers") or [] if l in z.get("layers", {})]
                if layers and try_spokes(pad, z, layers, 1, skip=own_pieces(pad)):
                    joined = True
                    break
            if joined:
                break
        if not joined:
            left.append(p)
            if firsts and not p["pieces"]:
                want_corridor.add(firsts[0]["uuid"])
    if sum(1 for p in [parts[0]] + left if p["pieces"]) > 1:
        connect.add(net)
    cur = opened.get(net, set())
    if left:
        if cur is not None:
            opened[net] = cur | {lmap.get(l, l) for z in own for l in z.get("layers", {})}
    elif len(parts) == 1:
        opened[net] = None       # whole by its parts, open by KiCad's: re-route it on every layer


# ----------------------------------------------------------------------------- DSN edits
def _drop_planes(tree, nets_layers, canon=None):
    """Remove the planes of nets (on the given canonical layers; all layers when None) from a
    DSN. `canon` maps the DSN's (user) layer names to canonical ones (layer_names): KiCad
    writes a renamed layer's user name, and a plane on it was never dropped."""
    struct = find(tree, "structure")
    n = 0
    for pl in findall(struct, "plane"):
        net = str(pl[1]) if len(pl) > 1 else ""
        if net not in nets_layers:
            continue
        layers = nets_layers[net]
        shape = next((c for c in pl[2:] if isinstance(c, list)), None)
        layer = str(shape[1]) if shape is not None and len(shape) > 1 else ""
        layer = (canon or {}).get(layer, layer)
        if layers is None or not layers or layer in layers:
            struct.remove(pl)
            n += 1
    return n


def net_clusters(net, info, copper, fills, cu):
    """The parts of `net` that KiCad's connectivity sees as connected: items of the net touch
    where their copper overlaps on a layer (fill pieces, pads with their copper on that
    layer, tracks, vias), and pads and vias join their layers. Returns [dict(pads={uuid},
    routed={uuid}, pieces={(zone uuid, layer, index): polygon}, pad_area=float)], the part
    with the most pads first."""
    from shapely.ops import unary_union
    from shapely.strtree import STRtree
    from .constraints import _pad_shapes, _poly, pad_join
    curved = set()
    nodes = []   # (node id, layer, geometry); pads and vias keep one id on every layer
    for pd in info.get("pads") or []:
        if pd.get("net") != net or not pd.get("uuid"):
            continue
        _, real = _pad_shapes(pd)
        for l, rs in (pd.get("conn_by_layer") or {}).items():
            # the copper KiCad's connectivity tests (arcs not grown by the export's error)
            g = unary_union([x for x in (_poly(r) for r in rs) if x is not None])
            if l in real and not g.is_empty:
                real[l] = g
                curved.add((pd["uuid"], l))
        for l, g in real.items():
            if g is not None and not g.is_empty:
                nodes.append((("pad", pd["uuid"]), l, g))
    for u, r in (copper or {}).items():
        if r.get("net") != net:
            continue
        if r["kind"] == "via":
            g = _routed_geom(r)
            for l in cu:
                nodes.append((("routed", u), l, g))
        elif r.get("layer"):
            nodes.append((("routed", u), r["layer"], _routed_geom(r)))
    for z in fills or []:
        if z.get("net") != net:
            continue
        for l, polys in (z.get("layers") or {}).items():
            for i, rings in enumerate(polys):
                g = _poly(rings)
                if g is not None and not g.is_empty:
                    nodes.append((("piece", (z["uuid"], l, i), bool(z.get("teardrop"))), l, g))
    parent = {}

    def root(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for nid, _, _ in nodes:
        root(nid)
    by_layer = {}
    for nid, l, g in nodes:
        by_layer.setdefault(l, []).append((nid, g))
    for layer, items in by_layer.items():
        tree = STRtree([g for _, g in items])
        for nid, g in items:
            for j in tree.query(g, predicate="intersects"):
                other, shape = items[int(j)]
                if other != nid:
                    if nid[0] == other[0] == "pad" and not pad_join(
                            g, shape, (nid[1], layer) in curved or (other[1], layer) in curved):
                        continue
                    ra, rb = root(nid), root(other)
                    if ra != rb:
                        parent[ra] = rb
    groups = {}
    for nid, l, g in nodes:
        c = groups.setdefault(root(nid), dict(pads=set(), routed=set(), pieces={}, teardrops=set(), pad_area=0.0))
        if nid[0] == "pad":
            if nid[1] not in c["pads"]:
                c["pad_area"] += g.area
            c["pads"].add(nid[1])
        elif nid[0] == "routed":
            c["routed"].add(nid[1])
        elif nid[2]:
            c["teardrops"].add(nid[1])
        else:
            c["pieces"][nid[1]] = g
    return sorted(groups.values(), key=lambda c: (-len(c["pads"]), -sum(g.area for g in c["pieces"].values())))


def _fill_planes(tree, fills, nets, lname, info, copper, cu):
    """Replace the planes of `nets` in a DSN by the fill pieces of their main part (see
    net_clusters): Freerouting connects a pin to a plane that holds the pin's centre, KiCad
    through the fill's spokes, so each piece is joined with the copper of the pads it
    touches; the remaining holes are windows. Pieces of the other parts are left out, so
    Freerouting sees their pads and routing as not connected to any plane and joins them to
    the net (for a net with a plane over 30% of the board it routes only items that touch no
    plane). Pieces are shrunk by 60 um and simplified within 50 um, inside real copper;
    windows below 1 mm2 are dropped unless they hold a pad of the net (Freerouting splits a
    plane into convex pieces, and many small windows make that slow)."""
    from shapely.ops import unary_union
    from .constraints import _pad_shapes
    struct = find(tree, "structure")
    out = dict(removed=0, added=0, parts=0, left_out=0)
    for pl in findall(struct, "plane"):
        if len(pl) > 1 and str(pl[1]) in nets:
            struct.remove(pl)
            out["removed"] += 1
    pads = {pd["uuid"]: pd for pd in info.get("pads") or [] if pd.get("uuid")}
    from shapely.geometry import Point, Polygon as _Polygon
    for net in sorted(nets):
        centres = [Point(pd["pos"]) for pd in pads.values() if pd.get("net") == net]
        parts = net_clusters(net, info, copper, fills, cu)
        if not parts:
            continue
        main = parts[0]
        out["parts"] += len(parts)
        out["left_out"] += sum(len(c["pieces"]) for c in parts[1:])
        pad_cu = {}
        for u in main["pads"]:
            for l, g in _pad_shapes(pads[u])[1].items():
                if g is not None and not g.is_empty:
                    pad_cu.setdefault(l, []).append(g)
        for (zu, layer, i), g in sorted(main["pieces"].items(), key=lambda kv: (kv[0][1], kv[0][2], kv[0][0])):
            touching = [x for x in pad_cu.get(layer, []) if x.intersects(g)]
            if touching:
                g = unary_union([g, *touching])
            g = g.buffer(-0.06, join_style="mitre").simplify(0.05, preserve_topology=True)
            for pg in getattr(g, "geoms", [g]):
                if pg.is_empty or pg.area < 1e-4 or pg.geom_type != "Polygon":
                    continue
                node = ["plane", Q(net), ["polygon", lname(layer), "0", *translate._ring(pg.exterior.coords)]]
                for h in pg.interiors:
                    hp = _Polygon(h)
                    if len(h.coords) >= 4 and (hp.area >= 1.0 or any(hp.contains(c) for c in centres)):
                        node.append(["window", ["polygon", lname(layer), "0", *translate._ring(h.coords)]])
                struct.append(node)
                out["added"] += 1
    return out


def layer_names(dsn_tree, copper):
    """{DSN (user) layer name: canonical name} and its inverse, from a KiCad DSN."""
    names = [str(l[1]) for l in findall(find(dsn_tree, "structure"), "layer")]
    to_canon = dict(zip(names, copper))
    to_canon.update({c: c for c in copper})
    return to_canon, dict(zip(copper, names))


# ----------------------------------------------------------------------------- loop
# Escalation: rip only the offending items with the rest fixed; then their whole nets; then
# their whole nets with the rest of the routing left to the router. Every round routes in a
# new order (translate.permute), so a round that repeats a level is a new attempt; the loop
# stops after FAILS rounds in a row that were not better (on A+B no fourth round in a row
# ever improved a board).
# The loop's first step, round 0 (KiCad's DRC of the routed board and its reading: the report every later stage
# reuses), as a stage need (coef, feature, exponent, q95 of measured / fit): fitted 2026-12-17 on 1,756 runs (bridge
# and the joint flow's first bridge in haslamres, 34-4,760 pads), from the router's line to round 0's in the log
ROUND0_NEED = (0.2927, "pads", 0.490, 2.10)


def round0_need(pads):
    """Seconds of budget the repair loop's round 0 needs on a board of `pads` pads."""
    coef, _feature, exp_, q = ROUND0_NEED
    return coef * max(1.0, float(pads)) ** exp_ * q


def round0_wall_s(board):
    """Wall seconds round 0's KiCad DRC of `board` may take on this host: its need at the wall per charged second of
    this process's DRCs, or of all its work where that is slower (before the first DRC the only measure there is)."""
    return max(drc.wall_need_s(board), drc.need_s(board) * wall_rate())


LEVELS = ("items", "nets", "region", "free")   # "region" only with opts region_level (experimental)
FAILS = 2
REGION_TUBE = (2.0, 4.0)   # mm each side of an open connection's straight line: the "region" level's rip-up,
                           # wider on a second region round


def region_rip(report, routed, nets, tube):
    """Routed items (uuids) of `nets`, and every routed item of any net within `tube` mm of the
    straight line between the two items of each of the report's missing connections: the
    region Freerouting re-routes as a whole (its own rip-up), the rest fixed. Experimental (opts
    region_level): on the merge2 final boards every region round was worse and discarded
    (fm4dd i2c24io 3 -> 7 open, kata0510 rp2040 6 -> 18, bancouver40 5 -> 13, noggin 1 -> 4):
    the open connections are not short of room locally but of the topology chosen earlier."""
    from shapely.geometry import LineString, Point
    from shapely.ops import unary_union
    tubes = []
    for u in report.get("unconnected_items") or []:
        ps = [(it["pos"]["x"], it["pos"]["y"]) for it in u.get("items") or [] if it.get("pos")]
        if len(ps) == 2:
            tubes.append((LineString(ps) if ps[0] != ps[1] else Point(ps[0])).buffer(tube))
    area = unary_union(tubes) if tubes else None
    out = {u for u, r in routed.items() if r["net"] in nets}
    if area is not None:
        out |= {u for u, r in routed.items() if _routed_geom(r).intersects(area)}
    return out


AUTO_ROUNDS = 50   # rounds "auto": a bound that only a run of ever-better rounds reaches


def max_rounds(opts):
    """The repair loop's round bound: opts rounds, or AUTO_ROUNDS for "auto" (the loop then
    stops after FAILS rounds in a row that were not better, or on the time)."""
    r = opts.get("rounds", 5)
    return AUTO_ROUNDS if r == "auto" else int(r)


def round_seed(seed, k):
    """The DSN order of repair round k (never 0, which is KiCad's order)."""
    return (seed or 0) * 7919 + k


def _thermal_plan(plan, info, input_path, opts, sev, thermal):
    """The plan with spoke corridors for the pads in `thermal` (starved so far). With
    --thermal-all every pad has its corridors already: re-planning with only the starved ones
    dropped all the others' for the later rounds and the last mile."""
    if opts.get("thermal_pads") == "all":
        return plan
    pol = getattr(plan, "plane_policy", None)
    plan = constraints.plan(info, input_path, dict(opts, severities=sev, thermal_pads=sorted(thermal)))
    plan.plane_policy = pol
    plan.strict_planes = opts.get("strict_planes") or []
    return plan


def loop(input_path, output_path, wd, plan, info, opts, deadline, log=print):
    """Repair `output_path` in place (see the module docstring). Returns a report."""
    wd = Path(wd)
    output_path = Path(output_path)
    rounds = []
    hazards = []    # from the rounds whose board was kept (each kept board builds on the last)
    pending = dict(tracks=None, used=False)   # spoke tracks no routed round had the time to draw
    t_start = clock_now()
    thermal = set(opts.get("thermal_pads") or []) if opts.get("thermal_pads") != "all" else set()
    sev = opts.get("severities") or {}
    fixed = set(opts.get("fixed_uuids") or [])   # the input's locked routing
    lmap, lname_map = {}, {}
    if (wd / "kicad.dsn").exists():
        lmap, lname_map = layer_names(specctra.read(wd / "kicad.dsn"), plan.copper)

    # with the last mile on, the repair rounds leave it its time (it needs a refill, a few
    # grid searches, possibly a nested repair and one DRC)
    reserve = float(opts.get("last_mile_reserve_s", 90.0)) if opts.get("last_mile") else 0.0

    def left():
        return time_left(deadline)

    def check(board, d):
        staged = drc.stage_board(board, input_path, d)
        return drc.run(staged, d / "drc.json", timeout=max(10, left() - 5))

    base_ = {}

    def no_worse(s_, ref):
        """No more errors than `ref`, or no more beyond the input's own (input_errors, read only
        when a board with more errors in all would otherwise be kept)."""
        if s_["errors"] <= ref["errors"]:
            return True
        if "v" not in base_:
            base_["v"] = input_errors(input_path, wd, deadline)
        return errors_no_worse(s_, ref, base_["v"])

    try:
        # finish and the last mile start from this DRC too: it may use the wall time kept for them (budget.lend)
        with lend(round0_wall_s(output_path)):
            best_rep, best_dir = check(output_path, wd / "repair0" / "drc"), wd / "repair0" / "drc"
    except drc.DrcError as e:
        return dict(rounds=[dict(round=0, drc_error=str(e))], final=None)
    best = drc.summary(best_rep)
    rounds.append(dict(round=0, **best))
    log(f"repair round 0: {best['errors']} errors {best['by_type']}, {best['unconnected']} unconnected")
    if best["errors"] and getattr(plan, "current_nets", None) and left() >= drc.need_s(output_path):
        from . import junctions
        candidate = best_dir / "junctions.kicad_pcb"
        try:
            changes = junctions.propose(input_path, output_path, best_dir / "board.kicad_pcb",
                                        candidate, best_rep, info, plan, fixed)
            if changes and left() >= drc.need_s(candidate):
                checked = check(candidate, wd / "junctions" / "drc")
                keep = junctions.improved(best_rep, checked, {c["net"] for c in changes.values()})
                rounds[0]["junctions"] = dict(changes=changes, kept=keep, **drc.summary(checked))
        except (drc.DrcError, ValueError, KeyError, OSError) as e:
            rounds[0]["junctions"] = dict(kept=False, error=str(e))
        if rounds[0].get("junctions", {}).get("kept"):
            publish(candidate, output_path)
            best, best_rep, best_dir = drc.summary(checked), checked, wd / "junctions" / "drc"
            log(f"repair: {len(changes)} width transitions cleared, {best['errors']} errors remain")
    level, fails, split_failed, region_tries = 0, 0, False, 0
    levels = LEVELS if opts.get("region_level") else tuple(x for x in LEVELS if x != "region")
    for k in range(1, max_rounds(opts) + 1):
        if best["errors"] == 0 and best["unconnected"] == 0:
            break
        rec = dict(round=k)
        rounds.append(rec)
        if left() - reserve < 45:
            rec["stopped"] = "time"
            if left() >= SPOKES_MIN_S and needs_fills(best_rep, info):
                # no time for a routed round, but spoke tracks need no router (under counted
                # budgets the router spends its whole share, so a short attempt never reached
                # round 1 and kept every starved thermal: bestelampe 24). They go into the last
                # mile's first round, judged by its DRC; a spokes-only round of their own only
                # when the last mile does not run (a round of their own took the last mile's
                # time: bestelampe 4 -> 6 open)
                pending["tracks"] = _spoke_plan(output_path, input_path, wd / f"repair{k}", best_rep, info, plan,
                                                lmap, fixed, rec)
            break
        rdir = wd / f"repair{k}"
        if rdir.exists():
            shutil.rmtree(rdir)
        rdir.mkdir(parents=True)
        listing = pcbnew_io.edit_routing(output_path, rdir / "listing.kicad_pcb")["routing"]
        copper = {r["uuid"]: r for r in listing}
        routed = {u: r for u, r in copper.items() if not r.get("locked") and u not in fixed}
        fills = None
        if needs_fills(best_rep, info):
            try:  # refilled with the board's rules: next to its project files
                fills = pcbnew_io.zone_fills(drc.stage_board(output_path, input_path, rdir / "fills"))["zones"]
            except pcbnew_io.PcbnewError as e:
                rec["fills_error"] = str(e)
        a = analyse(best_rep, routed, info, plan, fills=fills, layer_map=lmap, copper=copper)
        new_thermal = a["thermal"] - thermal
        if new_thermal and opts.get("thermal_repair", True):
            thermal |= new_thermal
            plan = _thermal_plan(plan, info, input_path, opts, sev, thermal)
        if not (a["widen"] or a["items"] or a["open"] or a["spokes"] or new_thermal):
            rec["stopped"] = "nothing attributable"
            rec["unattributed"] = sorted(set(a["unattributed"]))
            break
        if k > 1 and opts.get("last_mile") and not any(v.get("type") == "starved_thermal" or any(
                it.get("uuid") in routed for it in v.get("items") or []) for v in drc.errors(best_rep)):
            # no error on router copper, only open connections: the last mile joins them, given the
            # time (heypcb kestrel 1,000 s: 28/25/15 open -> 14/6/0)
            rec["stopped"] = "open connections: last mile"
            break
        use_split = bool(a["connect"] and fills and not split_failed)
        if not a["items"] and not a["widen"] and not use_split and level == 0 and a["open"]:
            # only open connections: the router needs room, not the same board again; first the
            # region round them when opts region_level (experimental: it made every board it ran on
            # worse, see the close-nearmiss study), else straight to a free re-route
            level = levels.index("region" if "region" in levels else "free")
        mode = levels[level]
        rec.update(level=mode, widen=len(a["widen"]), spokes=len(a["spokes"]), rip_items=len(a["items"]),
                   rip_nets=sorted(a["nets"]), connect=sorted(a["connect"]), open=sorted(a["open"]),
                   thermal=len(new_thermal), unattributed=sorted(set(a["unattributed"])))
        if mode == "items":
            rip = _with_via_tracks(output_path, set(a["items"]), routed)
        elif mode == "region":
            tube = REGION_TUBE[min(region_tries, len(REGION_TUBE) - 1)]
            region_tries += 1
            rip = _with_via_tracks(output_path, region_rip(best_rep, routed, a["nets"], tube), routed)
            rec["region_tube"] = tube
        else:
            rip = {u for u, r in routed.items() if r["net"] in a["nets"]}
        fixed_board = drc.stage_board(output_path, input_path, rdir / "fixed")
        try:
            pcbnew_io.edit_routing(fixed_board, fixed_board, delete=sorted(rip), widths=a["widen"], add=a["spokes"],
                                   lock_all=mode != "free")
        except pcbnew_io.PcbnewRefused as e:
            # a spoke on a net or layer the board does not have: KiCad would have made it
            # net-0 copper; the round is dropped, the best board stays
            d = e.detail or {}
            rec.update(kept=False, edit_refused=dict(unknown_nets=d.get("unknown_nets"),
                                                     unknown_layers=d.get("unknown_layers")))
            hazards.append(dict(
                code="repair_edit_unknown_net_or_layer", severity="warn", category="data",
                message=(f"Repair round {k} wanted to add copper on nets or layers the board does not have "
                         f"({d.get('unknown_nets')}, {d.get('unknown_layers')}); the round was dropped and "
                         f"nothing was written."),
                objects=list(d.get("unknown_nets") or []) + list(d.get("unknown_layers") or []),
                evidence=dict(round=k, **{x: d.get(x) for x in ("unknown_nets", "unknown_layers")}),
                fix="Report the board: a net or layer name was translated wrongly inside haslam."))
            log(f"repair round {k}: edit refused ({e})")
            fails += 1
            level = min(level + 1, len(levels) - 1)
            if fails >= FAILS:
                rec["stopped"] = "no improvement"
                break
            continue
        cand = rdir / "cand.kicad_pcb"
        if rip or a["open"]:
            dsn_k = rdir / "kicad.dsn"
            exported = pcbnew_io.export_dsn(fixed_board, dsn_k, probes=False)
            tree = specctra.read(dsn_k)
            from .bridge import plane_policy
            plan.plane_policy = plane_policy(opts, free_round_with_open=bool(a["open"]))
            plan.plane_cost = opts.get("plane_cost")
            plan.outer_surcharge = opts.get("outer_surcharge")
            plan.pad_shapes = opts.get("pad_shapes") or "kicad"
            rec["planes"] = plan.plane_policy
            translate.apply(tree, plan, dict(info, arc_wiring=exported.get("arc_wiring")))
            translate.permute(tree, round_seed(opts.get("seed"), k))
            if use_split:
                now = {u: r for u, r in copper.items() if u not in rip}   # the board as exported
                now.update({f"spoke{i}": dict(kind="track", **s) for i, s in enumerate(a["spokes"])})
                rec["planes_split"] = _fill_planes(tree, fills, a["connect"], lambda l: lname_map.get(l, l),
                                                   info, now, plan.copper)
            rec["planes_dropped"] = _drop_planes(tree, {n: v for n, v in a["open"].items()
                                                        if not use_split or n not in a["connect"]}, lmap)
            dsn = rdir / "board.dsn"
            specctra.write(tree, dsn)
            translate.write_rules(plan, dsn)
            budget = max(15.0, min((left() - reserve) * 0.5, left() - reserve - 30))
            from .bridge import router_settings
            grace = opts.get("router_grace")
            grace = freerouting.GRACE_S if grace is None else grace
            run = freerouting.route(dsn, rdir / "board.ses", rdir, passes=opts.get("passes") or 0,
                                    settings=router_settings(plan, opts, repair=True), budget_s=budget,
                                    hard_s=max(budget, min(budget + grace, left() - 15)),
                                    log_path=rdir / "freerouting.log")
            rec["router"] = dict(seconds=run.seconds, state=run.report.get("final_state"),
                                 score=run.report.get("router_score"), killed=run.timed_out,
                                 **({"telemetry": run.report["telemetry"]} if run.report.get("telemetry") else {}))
            if run.ses is None:
                # a failed round like any other: the best board stays, the next round escalates
                rec["kept"] = False
                log(f"repair round {k} ({mode}): the router wrote no session "
                    f"({'killed' if run.timed_out else 'rc=' + str(run.rc)})")
                fails += 1
                level = min(level + 1, len(levels) - 1)
                if use_split:
                    split_failed = True
                if fails >= FAILS:
                    rec["stopped"] = "no improvement"
                    break
                continue
            ses = specctra.read(run.ses)
            translate.fix_session(ses, plan)
            ses_k = rdir / "board_kicad.ses"
            specctra.write(ses, ses_k)
            from .bridge import import_session
            imp = import_session(fixed_board, ses_k, cand)
            rec["import_check"] = imp["import_check"]
            rec["hazards"] = imp["hazards"]
            if any(h["severity"] == "block" for h in imp["hazards"]):
                # copper on nets the session did not route: never kept
                rec["kept"] = False
                log(f"repair round {k} ({mode}): the import put copper on the wrong nets; discarded")
                fails += 1
                level = min(level + 1, len(levels) - 1)
                if fails >= FAILS:
                    rec["stopped"] = "no improvement"
                    break
                continue
            pcbnew_io.edit_routing(cand, cand, unlock_all=True, keep_locked=fixed)
            if opts.get("import_tails") and left() > 60:
                tails = import_tails(cand, input_path, imp, rdir / "tails", log=log,
                                     timeout=max(10.0, min(60.0, 0.1 * (left() - reserve))))
                rec["tails"] = {k: v for k, v in tails.items() if not k.startswith("_")}
        else:
            pcbnew_io.edit_routing(fixed_board, cand, unlock_all=True, keep_locked=fixed)
        if left() < 10:
            rec["stopped"] = "time"
            break
        try:
            rep = check(cand, rdir / "drc")
            if rec.get("tails", {}).get("kept"):
                rep = revert_tails(tails, cand, rep, lambda: check(cand, rdir / "drc_tails"), rec["tails"], log)
        except drc.DrcError as e:
            rec["drc_error"] = str(e)
            break
        s_ = drc.summary(rep)
        rec.update(s_)
        # a round never buys a connection with a DRC error beyond the input's own (no_worse): an
        # error is a defect the last mile cannot repair, an open it can join (olimex crit: a free
        # round traded 2 opens for 1 open + 1 starved thermal, and the board kept it)
        rec["kept"] = _key(s_) > _key(best) and no_worse(s_, best)
        log(f"repair round {k} ({mode}{', spokes ' + str(len(a['spokes'])) if a['spokes'] else ''}"
            f"{', split planes ' + str(len(a['connect'])) if use_split else ''}): "
            f"{s_['errors']} errors {s_['by_type']}, {s_['unconnected']} unconnected "
            f"({'kept' if rec['kept'] else 'discarded'})")
        if rec["kept"]:
            hazards += rec.get("hazards") or []
            publish(cand, output_path)
            best, best_rep, best_dir = s_, rep, rdir / "drc"
            level, fails, region_tries = 0, 0, 0
        else:
            fails += 1
            if use_split:
                # the router could not join the parts with everything else in place: from now
                # on the net's planes are left out and the rest of the routing may move
                split_failed = True
                level = len(levels) - 1 if not (a["items"] or a["widen"]) else min(level + 1, len(levels) - 1)
            else:
                level = min(level + 1, len(levels) - 1)
            if fails >= FAILS:
                rec["stopped"] = "no improvement"
                break
    else:
        # every round allowed ran without a stop of its own (opts rounds; "auto" lifts the cap)
        if len(rounds) > 1 and not rounds[-1].get("stopped"):
            rounds[-1]["stopped"] = "round cap"
    # fill pieces of a net KiCad sees apart get stitching vias (stitch_pours) before the last mile,
    # which joins parts only by routing tracks, and again after it, whose joins of other nets can
    # cut a pour
    got = stitch_pours(input_path, output_path, wd / "stitch0", info, plan, opts, deadline, best, best_rep, rounds,
                       "stitch0", base=lambda: input_errors(input_path, wd, deadline), log=log)
    if got is not None:
        best, best_rep, best_dir, uuids = got
        fixed.update(uuids)
    if opts.get("last_mile"):
        # only a board with errors needs the baseline (one more DRC, minutes on big boards)
        base = input_errors(input_path, wd, deadline) if best["errors"] else {}
        before = best_rep
        best_rep = _last_mile(input_path, output_path, wd, plan, info, opts, deadline, rounds, best, best_rep, fixed,
                              log, base=base, spokes=pending) or best_rep
        best = next((r for r in reversed(rounds) if r.get("final")), {}).get("final") or best
        if best_rep is not before:       # the last mile kept a board: it may have cut a pour
            got = stitch_pours(input_path, output_path, wd / "stitch1", info, plan, opts, deadline, best, best_rep,
                               rounds, "stitch1", base=lambda: input_errors(input_path, wd, deadline), log=log)
            if got is not None:
                best, best_rep, best_dir, _uuids = got
    if pending["tracks"] and not pending["used"] and left() >= SPOKES_MIN_S:
        # the last mile did not run (or is off): the spokes alone, by the loop's rule
        rec = next(r for r in reversed(rounds) if r.get("stopped") == "time")
        got = _spokes_round(output_path, input_path, wd / f"repair{rec['round']}", pending["tracks"], fixed, check,
                            no_worse, best, rec, log)
        if got is not None:
            best, best_rep, best_dir = got
    return dict(rounds=rounds, final=best, thermal_pads=len(thermal), seconds=round(clock_now() - t_start, 1),
                hazards=hazards,
                drc_dir=None if opts.get("last_mile") else str(best_dir),   # the DRC of the board kept
                _report=best_rep)   # its DRC report (for haslam.route.blocked; the bridge takes it out)


SPOKES_MIN_S = 20.0   # time a spokes-only round needs: one refill, one edit and one DRC


def _spoke_plan(output_path, input_path, rdir, best_rep, info, plan, lmap, fixed, rec):
    """The spoke tracks analyse() draws for the starved thermals and zone-cut pads of `best_rep`
    on the board `output_path` (its routing as it is, KiCad's fills of it). Records their count
    in rec["spokes_pending"]; [] when there are none or pcbnew fails."""
    rdir = Path(rdir)
    if rdir.exists():
        shutil.rmtree(rdir)
    rdir.mkdir(parents=True)
    try:
        listing = pcbnew_io.edit_routing(output_path, rdir / "listing.kicad_pcb")["routing"]
        copper = {r["uuid"]: r for r in listing}
        routed = {u: r for u, r in copper.items() if not r.get("locked") and u not in fixed}
        fills = pcbnew_io.zone_fills(drc.stage_board(output_path, input_path, rdir / "fills"))["zones"]
    except pcbnew_io.PcbnewError as e:
        rec["spokes_error"] = str(e)
        return []
    spokes = analyse(best_rep, routed, info, plan, fills=fills, layer_map=lmap, copper=copper)["spokes"]
    rec["spokes_pending"] = len(spokes)
    return spokes


def _spokes_round(output_path, input_path, rdir, spokes, fixed, check, no_worse, best, rec, log=print):
    """The spoke tracks `spokes` (_spoke_plan) added to the board `output_path` as it is, with
    no router and nothing ripped up, judged by loop()'s rule (better, and no worse in errors).
    Updates `rec`; returns (summary, report, drc dir) of the board kept, or None."""
    cand = drc.stage_board(output_path, input_path, Path(rdir) / "fixed")
    rec["spokes_only"] = dict(spokes=len(spokes))
    try:
        pcbnew_io.edit_routing(cand, cand, add=spokes)
        rep = check(cand, Path(rdir) / "drc")
    except pcbnew_io.PcbnewError as e:   # a spoke on a net or layer the board lacks (PcbnewRefused)
        rec["spokes_only"]["edit_error"] = str(e)
        return None
    except drc.DrcError as e:
        rec["spokes_only"]["drc_error"] = str(e)
        return None
    s_ = drc.summary(rep)
    kept = _key(s_) > _key(best) and no_worse(s_, best)
    rec["spokes_only"].update(kept=kept, **s_)
    log(f"repair round {rec.get('round')} (spokes only, {len(spokes)}): {s_['errors']} errors {s_['by_type']}, "
        f"{s_['unconnected']} unconnected ({'kept' if kept else 'discarded'})")
    if not kept:
        return None
    publish(cand, output_path)
    return s_, rep, Path(rdir) / "drc"


STITCH_MIN_S = 20.0   # time a pour-stitch round needs: two refills (fills, KiCad's clusters), one edit, one DRC


def stitch_pours(input_path, board, rdir, info, plan, opts, deadline, best, best_rep, rounds, tag, base=None,
                 log=print):
    """A pour-stitch round on `board` (the best board so far, its summary `best` and DRC report
    `best_rep`): through vias that join the fill pieces of a net KiCad sees apart
    (haslam.route.pour_stitch), for the nets of its missing connections that name a zone or have one
    (pour_stitch.zone_nets), added to the board as it is (locked, like the last mile's joins) and
    judged by KiCad's DRC as a round is: kept only when better and no worse in errors
    (errors_no_worse, `base` the input's own errors or a callable that reads them). Nothing runs,
    and nothing is recorded, when no such missing connection exists, opts stitch_pours is off or
    less than STITCH_MIN_S is left; no DRC runs when no via is planned.
    Appends its record to `rounds` (with `final` when kept). Returns (summary, report, drc dir,
    via uuids) of the board kept, or None."""
    from haslam.board.kicad_file import load
    from . import critical_write as W
    from . import lastmile, pour_stitch
    from .critical_space import Space

    def left():
        return time_left(deadline)
    if not opts.get("stitch_pours", True) or not best.get("unconnected") or left() < STITCH_MIN_S:
        return None
    want = pour_stitch.zone_nets(best_rep, info)
    if not want:
        return None
    rec = dict(round=tag, level="pour stitch")
    rounds.append(rec)
    rdir = Path(rdir)
    try:
        if rdir.exists():
            shutil.rmtree(rdir)
        rdir.mkdir(parents=True)
        staged = drc.stage_board(board, input_path, rdir / "base")
        fills = pcbnew_io.zone_fills(staged)["zones"]
        items = pcbnew_io.copper_items(staged, clusters=True)["items"]
        known = {i.get("net") for i in items if i.get("net")}
        shown = {lastmile.unescape(n): n for n in known}      # the DRC report names nets unescaped
        nets = {n if n in known else shown.get(n) for n in want} - {None}
        sp = Space(load(staged), info, plan=plan, sev=opts.get("severities") or {})
        got = pour_stitch.plan(nets, items, fills, info, sp, log=log)
        rec.update(nets=sorted(nets), vias=len(got["vias"]), joins=got["joins"], left=got["left"])
        if not got["vias"] or left() < 10:
            return None
        uuids = [W.new_uuid() for _ in got["vias"]]
        cand = rdir / "cand.kicad_pcb"
        W.append_items(staged, cand, vias=[(n, x, y, D, d, u, True)
                                           for (n, x, y, D, d), u in zip(got["vias"], uuids)])
        from . import host_close as H
        adaptive = any(j.get("via_source") for j in got["joins"])
        held = H.core_zones(fills)
        trial = drc.stage_board(cand, input_path, rdir / "drc")
        rep = drc.run(trial, rdir / "drc" / "drc.json", timeout=max(10, left() - 5),
                      cache=not (adaptive or held))
        if adaptive and not H.improves(best_rep, rep):
            rec.update(kept=False, reason="no strict per-net improvement or new errors", **drc.summary(rep))
            return None
        if held:
            rec["lost_core_mm2"] = H.lost_core(fills, pcbnew_io.zone_fills(trial)["zones"])
            if rec["lost_core_mm2"]:
                rec.update(kept=False, reason="specialist fill loss", **drc.summary(rep))
                return None
    except Exception as e:  # noqa: BLE001 - a refinement (pcbnew, DRC, geometry): the best board stays
        rec["error"] = f"{type(e).__name__}: {e}"
        log(f"pour stitch: {rec['error']}")
        return None
    s_ = drc.summary(rep)
    rec.update(s_)
    if s_["errors"] > best["errors"] and callable(base):
        base = base()
    rec["kept"] = _key(s_) > _key(best) and errors_no_worse(s_, best, base if not callable(base) else None)
    log(f"pour stitch: {len(uuids)} vias on {', '.join(sorted(nets))}: {s_['errors']} errors {s_['by_type']}, "
        f"{s_['unconnected']} unconnected ({'kept' if rec['kept'] else 'discarded'})")
    if not rec["kept"]:
        return None
    rec["final"] = s_
    publish(cand, board)
    return s_, rep, rdir / "drc", uuids


def import_tails(cand, input_path, imp, wd, log=print, timeout=60.0):
    """Arm D of docs/topics/routing/routing-stages.md (opts import_tails, off by default): rule D
    tails (pad_reroute, exact checks only, no DRC) on the tracks this round's session import added
    to `cand`, written into `cand` in place. Returns a record with the journal (`_journal`, the raw
    board as its input) so a violation on a finished tail can revert it to its raw shape."""
    from . import journal as J
    from . import pad_reroute
    kept = set(imp.get("kept") or ())
    new = {r["uuid"] for r in imp.get("routing") or () if r.get("kind") == "track" and r["uuid"] not in kept}
    rec = dict(new_tracks=len(new), kept=0)
    if not new:
        return rec
    wd = Path(wd)
    wd.mkdir(parents=True, exist_ok=True)
    staged = drc.stage_board(cand, input_path, wd / "raw")
    t0 = clock_now()
    try:
        r = pad_reroute.run(staged, wd / "out.kicad_pcb", workdir=wd / "work", timeout=timeout, log=log, gate=False,
                            only=new)
    except Exception as e:      # noqa: BLE001 - finishing tails never costs the round
        rec["error"] = f"{type(e).__name__}: {e}"[:200]
        return rec
    entries = r.pop("_entries", [])
    rec.update(kept=len(entries), outcome=r.get("outcome"), seconds=round(clock_now() - t0, 1))
    if entries:
        jr = J.Journal(staged.read_text(encoding="utf-8")).add(entries)
        Path(cand).write_text(jr.text(), encoding="utf-8")
        rec["_journal"] = jr
    log(f"tails on the import: {len(entries)} of {len(new)} new tracks' entries finished ({rec['seconds']} s)")
    return rec


def revert_tails(tails, cand, rep, recheck, rec, log=print):
    """When the round's DRC (`rep`) names copper of a finished tail, put that tail (and what built on
    it) back to its raw shape in `cand` and run `recheck` once, before anything is ripped. Returns
    the report the round goes on with."""
    from . import journal as J
    jr = tails.get("_journal")
    if jr is None:
        return rep
    kept = set(jr.by_id)
    named = {u for _t, its in J.violations(rep) for u, _p in its}
    bad = jr.dependants({e.id for e in jr.entries if named & set(e.after)})
    if not bad:
        return rep
    keep = jr.closed(kept - bad)
    Path(cand).write_text(jr.text(keep), encoding="utf-8")
    rec.update(reverted=len(kept) - len(keep), kept=len(keep))
    log(f"tails on the import: {len(kept) - len(keep)} reverted to their raw shape (DRC named them)")
    return recheck()


RIP_ERROR_TYPES = ("clearance", "hole_clearance", "track_width", "copper_edge_clearance", "shorting_items",
                   "hole_to_hole", "via_diameter", "annular_width", "solder_mask_bridge", "tracks_crossing",
                   "items_not_allowed")


def _with_via_tracks(board, rip, routed):
    """`rip` plus the router tracks that end on a via in it (same net): a via ripped alone left
    two tracks on different layers with no via between them, an open the next rounds kept
    (heypcb kestrel: 6 of 17 open connections)."""
    from haslam.board.kicad_file import load
    model = load(board)
    vias = [v for v in model.vias if v.uuid in rip]
    if not vias:
        return set(rip)
    out = set(rip)
    for t in model.tracks:
        if t.uuid in out or t.uuid not in routed:
            continue
        for v in vias:
            if t.net == v.net and any(math.dist(e, (v.x, v.y)) <= v.size / 2 + 1e-3 for e in (t.start, t.end)):
                out.add(t.uuid)
                break
    return out


def _rip_errors(input_path, board, report, d, fixed, left, info=None, plan=None, base=None):
    """(board, report, summary) with the unlocked routing that every error-level violation
    of `report` names taken out (each error must name some; other errors stay as they are),
    or None when that leaves errors or nothing to take out. A starved thermal names a pad
    and a zone, not the copper that starves it: there the unlocked foreign tracks and vias
    in the pad's spoke corridors (constraints.thermal_corridors) are taken out (paw3395
    crit: a Freerouting +1V8 track wrapped round C3's GND pad)."""
    from . import critical_write as W
    routed = {r["uuid"] for r in W.routing(board) if not r["locked"] and r["uuid"] not in fixed}
    rip = set()
    model = None
    for v in drc.errors(report):
        uu = {it.get("uuid") for it in v.get("items") or []}
        if v.get("type") == "starved_thermal" and info is not None and plan is not None:
            if model is None:
                from shapely.geometry import LineString, Point
                from haslam.board.kicad_file import load
                model = load(board)
                geo = [(t.uuid, t.net, t.layer, LineString([t.start, t.end]).buffer(t.width / 2)) for t in model.tracks]
                geo += [(x.uuid, x.net, l, Point(x.x, x.y).buffer(x.size / 2)) for x in model.vias for l in plan.copper]
            pads = {p.get("uuid") for p in info.get("pads") or []} & uu
            from .constraints import thermal_corridors
            hit = set()
            for g, layer, pad in thermal_corridors(info, plan, pads):
                hit |= {u for u, net, l, cg in geo if l == layer and net != pad.get("net") and u in routed
                        and cg.intersects(g)}
            if not hit:
                if base is None:
                    return None
                continue  # no router copper in its corridors: the board's own (base counts it)
            rip |= hit
            continue
        ours = uu & routed
        if not ours and base is not None:
            continue  # names no router copper: the board had it before routing
        if v.get("type") not in RIP_ERROR_TYPES or not ours:
            return None
        rip |= ours
    if not rip:
        return None
    rip = _with_via_tracks(board, rip, routed)
    if Path(d).exists():
        shutil.rmtree(d)
    Path(d).mkdir(parents=True)
    cand = Path(d) / "cand.kicad_pcb"
    W.edit(board, cand, remove=sorted(rip))
    try:
        rep = drc.run(drc.stage_board(cand, input_path, Path(d) / "drc"), Path(d) / "drc" / "drc.json",
                      timeout=max(10, left() - 5))
    except drc.DrcError:
        return None
    s_ = drc.summary(rep)
    if drc.excess(s_, base):
        return None
    return cand, rep, s_


GREEDY_MIN_S = 120.0   # time a greedy last-mile round needs: its joins, the nested reroute and two DRCs
LAST_MILE_MIN_S = 30.0 # time a last-mile round needs (was 60: a short attempt, the restart portfolio's first
                       # waves, then had neither repair nor last mile and ended with time unused)

_BASE = {}


def input_errors(input_path, wd, deadline):
    """{type: count} of the error-level violations the board had before routing (its footprints,
    outline, fixed copper and placement), by KiCad's DRC with its project rules; cached per file.
    Routing cannot remove them, so the last mile and its error rip-out count only errors beyond
    these. None when the check fails: unknown, so nothing says which errors are the input's, and a board is kept only
    with no more errors in all. A check KiCad stalled on is not run again."""
    p = Path(input_path).resolve()
    key = (str(p), p.stat().st_mtime_ns, p.stat().st_size)
    if key not in _BASE:
        d = Path(wd) / "input_drc"
        try:
            rep = drc.run(drc.stage_board(p, p, d), d / "drc.json",
                          timeout=max(10, time_left(deadline) - 60))
            _BASE[key] = drc.summary(rep)["by_type"]
        except (drc.DrcError, OSError) as e:
            _budget.event("input_errors_unknown", what=p.name, why=str(e)[:300])
            if not isinstance(e, drc.DrcStalled):
                return None
            _BASE[key] = None
    return _BASE[key]


def errors_no_worse(s_, ref, base):
    """Whether board summary `s_` has no more DRC errors than `ref`, counting with a baseline
    (`base`, input_errors: the errors the board had before routing) only those beyond it. A
    count of a type the input already has more of is the board's own, and it moves with the
    routing: KiCad names one solder mask bridge per aperture and net it meets first, so the
    copper that joins a solder jumper's or a reversible footprint's pads changes the count
    (marksard rhymestone: the last mile closed all 8 open connections, mask bridges 152 -> 153
    of the input's 172, and the board was discarded for that one). The count is not even
    stable: KiCad's DRC of one and the same protocentral pulse-express board gave 39 and 40."""
    if s_["errors"] <= ref["errors"]:
        return True
    return bool(base) and drc.excess(s_, base) <= drc.excess(ref, base)


def soft_final_ok(guard, input_path, pre_board, pre_sum, final_board, final_sum, d):
    """(keep, why): the physics guard on the last mile's final board against the board before its
    first kept soft round, both staged with the input's rules; no verdict keeps nothing."""
    try:
        Path(d).mkdir(parents=True, exist_ok=True)
        return guard(drc.stage_board(pre_board, input_path, Path(d) / "pre"), pre_sum,
                     drc.stage_board(final_board, input_path, Path(d) / "final"), final_sum)
    except Exception as e:  # noqa: BLE001 - no verdict: the soft tier's copper does not stay
        return False, f"physics guard failed: {type(e).__name__}: {e}"


def _recover_connected_host(cand, project, directory, report, best, base, deadline, rec, log):
    """Try thermal relief before dropping joins on a better-connected stage board.

    Keep the original candidate intact. A recovered board must pass both
    thermal_close's preservation checks and the normal last-mile comparison.
    """
    from . import thermal_close
    status = drc.summary(report)
    if (status["unconnected"] >= best["unconnected"] or
            not status["by_type"].get("starved_thermal") or
            (_key(status) > _key(best) and errors_no_worse(status, best, base)) or
            time_left(deadline) <= 0):
        return None
    root = directory / "connected"
    try:
        source = drc.stage_board(cand, project, root / "source")
        target = drc.stage_board(cand, project, root / "trial")
        partial = bool(status["unconnected"])
        result = thermal_close.challenge(source, target, root, deadline=deadline, log=log, partial=partial)
        rec["thermal_trial"] = result
        if not result["kept"] or time_left(deadline) <= 0:
            return None
        checked = drc.run(target, target.parent / "drc.json", cache=False,
                          timeout=time_left(deadline) if deadline is not None else None)
        final = drc.summary(checked)
        if (final["unconnected"] <= status["unconnected"] and
                thermal_close._improved(report, checked, partial=partial)
                and _key(final) > _key(best) and errors_no_worse(final, best, base)):
            return target, checked
    except (OSError, ValueError, drc.DrcError) as exc:
        rec["thermal_trial_error"] = str(exc)
    return None


def _last_mile(input_path, output_path, wd, plan, info, opts, deadline, rounds, best, best_rep, fixed, log,
               base=None, spokes=None):
    """Last-mile rounds (haslam.route.lastmile) after the repair rounds: join what is still
    open with the grid router, rip what the new copper must cross, and let a nested repair
    loop route the ripped nets with the new copper fixed. Each round works on the previous
    round's board (a join can open the net it ripped, which the next round joins in turn)
    while that board has no more errors beyond the input's (`base`) than the best one; the
    output is replaced only by a board KiCad's DRC finds better with no more errors, or no more
    beyond the input's (errors_no_worse). It runs on boards with errors beyond the input too:
    a join adds only copper checked exactly, and the result is judged by the same rule
    (adafruit ds2482s: a solder-jumper mask bridge beyond the input's 4 kept it from 7 open
    connections). Appends its records to `rounds`
    (each kept one carries `final`). `spokes` {tracks, used}: spoke tracks the repair rounds had
    no time to draw (loop()); they are added to the first round's board before its joins and
    judged with them by that round's DRC (used set True), even when it joins nothing."""
    from . import lastmile

    def left():
        return time_left(deadline)
    sev = opts.get("severities") or {}
    fixed = set(fixed)
    # critical copper the last mile may rip as a last resort (haslam.route.critical passes it with
    # a physics guard; without a guard it stays fixed)
    guard = opts.get("physics_guard")
    soft = set(opts.get("soft_fixed") or ()) if guard is not None else set()
    pre_soft = None
    cur, cur_rep, cur_sum = output_path, best_rep, best
    # starved thermals with spoke tracks pending are the spokes' to fix, not lm0's to rip for
    rip_rep, rip_sum = cur_rep, cur_sum
    if spokes and spokes.get("tracks") and not spokes.get("used"):
        rip_rep = dict(cur_rep, violations=[v for v in cur_rep.get("violations") or []
                                            if v.get("type") != "starved_thermal"])
        rip_sum = dict(cur_sum, by_type={t: n for t, n in (cur_sum.get("by_type") or {}).items()
                                         if t != "starved_thermal"})
    if drc.excess(rip_sum, base) and left() > 90:
        # errors the router keeps making (bms-c1 crit: a Freerouting track 0.19 mm from a
        # 0.3 mm HV tab, in every round): take out the router's own copper that each error
        # names, so the last mile, whose every segment is checked exactly, routes it instead
        got = _rip_errors(input_path, cur, rip_rep, wd / "lastmile0", fixed, left, info=info, plan=plan, base=base)
        if got is not None:
            cur, cur_rep, cur_sum = got
            rounds.append(dict(round="lm0", level="rip errors", **cur_sum))
            log(f"last mile 0: router copper of {best['errors']} errors taken out: {cur_sum['errors']} errors, "
                f"{cur_sum['unconnected']} unconnected")
    # the first round joins only around everything (no rip-up): those joins cost nothing, and a
    # rip-up round whose ripped nets get no reroute in the time left ends worse than it began
    # (siderakb ergo-snm: 16 open; with rip-up 26 joins, 29 ripped, 18 open and discarded, where
    # the free joins alone gave 10)
    free_first = bool(opts.get("last_mile_free_first", True))
    # no bound on the open connections or rounds: joins stop at their deadline, rounds after FAILS in
    # a row not better (a bound of 40 open skipped transistorfet z280's last mile, 2 minutes unused)
    fails = 0
    reached = {}     # net -> the last round whose close() gave it a turn (lastmile.round_robin)
    for j in range(1, AUTO_ROUNDS + 1):
        rip = not (free_first and j == 1)
        # with time for the nested reroute, a rip-up keeps its joins and the reroute takes the
        # ripped nets (judged by KiCad's DRC like any round); without it, rip-ups are transactions,
        # undone unless they leave fewer open connections on the grid alone (heypcb kestrel:
        # transactions throughout 31/22/14 open, greedy with the reroute 18/2/2; fm4dd i2c24io:
        # a greedy cascade with no reroute after it 5 -> 30 open)
        greedy = left() > GREEDY_MIN_S
        if (drc.excess(cur_sum, base) > drc.excess(best, base) or not cur_sum["unconnected"] or fails >= FAILS
                or left() < LAST_MILE_MIN_S):
            break
        rec = dict(round=f"lm{j}", level="last_mile" if rip else "last_mile free")
        rounds.append(rec)
        ldir = wd / f"lastmile{j}"
        if ldir.exists():
            shutil.rmtree(ldir)
        ldir.mkdir(parents=True)
        try:
            staged = drc.stage_board(cur, input_path, ldir / "base")
            with_spokes = bool(spokes and spokes.get("tracks") and not spokes.get("used"))
            if with_spokes:
                pcbnew_io.edit_routing(staged, staged, add=spokes["tracks"])
                spokes["used"] = True
                rec["spokes"] = len(spokes["tracks"])
            fills = pcbnew_io.zone_fills(staged)["zones"]
            cand = ldir / "cand.kicad_pcb"
            # bounded by time, not by a count of joins (kata0510 rp2040: 39 open connections
            # behind 0.4 mm-pitch escapes took 40 joins, the old cap, in 20 s); the round keeps
            # time for its DRC and the rounds after it
            # nets no round reached go first: a round's deadline must not leave the same tail every time
            r = lastmile.close(staged, info, plan, fills, cand, sev=sev,
                               nets=lastmile.round_robin(lastmile.open_nets(cur_rep), reached),
                               fixed=fixed, log=log, soft=soft, rip=rip, txn=not greedy, max_joins=None,
                               deadline=clock_now() + max(LAST_MILE_MIN_S / 2, 0.5 * (left() - LAST_MILE_MIN_S)))
        except Exception as e:  # noqa: BLE001 - the repaired board stays
            rec["error"] = f"{type(e).__name__}: {e}"
            if spokes and rec.get("spokes"):
                spokes["used"] = False   # never judged: loop()'s spokes-only round may still try them
            break
        rec.update(joined=r["joined"], failed=r["failed"], added=len(r["added"]), ripped=len(r["ripped"]),
                   ripped_soft=len(r.get("ripped_soft") or ()), pruned=len(r.get("pruned") or ()))
        reached.update((n, j) for n in r.get("reached") or ())
        soft -= set(r["ripped"])
        if not r["joined"] and with_spokes:
            shutil.copy2(staged, cand)   # nothing joined: the round's board is the spokes alone
        elif not r["joined"] and not r.get("pruned"):
            rec["stopped"] = "nothing joined"
            if not rip:
                continue    # the rip-up rounds work on the same board
            break
        fixed |= set(r["added"])
        sub = {}
        if r["ripped"] and left() > 60:
            # the ripped nets go back to the router around the new, fixed copper
            if (wd / "kicad.dsn").exists():
                shutil.copy2(wd / "kicad.dsn", ldir / "kicad.dsn")
            sub = loop(input_path, cand, ldir, plan, info, dict(opts, last_mile=False, stitch_pours=False,
                                                                 fixed_uuids=sorted(fixed)),
                       deadline, log=log)
            rec["reroute"] = [{k: x.get(k) for k in ("round", "level", "errors", "unconnected", "kept")}
                              for x in sub.get("rounds") or []]
        d = Path(sub.get("drc_dir") or ldir / "drc")   # a reroute ends with its DRC of cand: no second one
        if sub.get("drc_dir"):
            rep = json.loads((d / "drc.json").read_text())
        elif left() < 10:
            rec["stopped"] = "time"
            break
        else:
            try:
                rep = drc.run(drc.stage_board(cand, input_path, d), d / "drc.json", timeout=max(10, left() - 5))
            except drc.DrcError as e:
                rec["drc_error"] = str(e)
                break
        if any((z.get("name") or "").startswith("haslam-pst:") for z in opts.get("crit_zones") or ()):
            recovered = _recover_connected_host(cand, input_path, ldir, rep, best, base, deadline, rec, log)
            if recovered is not None:
                cand, rep = recovered
                d = cand.parent
        s_ = drc.summary(rep)
        if not errors_no_worse(s_, best, base) and not sub.get("drc_dir") and left() > 30:
            # a few joins KiCad faults (a track through a pour's spokes) need not cost the round's
            # other joins: those joins go, and the rest is judged again
            more = {t for t, n in (s_.get("by_type") or {}).items() if n > (best.get("by_type") or {}).get(t, 0)}
            bad = lastmile.drop_joins(cand, cand, r, rep, types=more)
            if bad:
                try:
                    rep = drc.run(drc.stage_board(cand, input_path, d), d / "drc.json", timeout=max(10, left() - 5))
                    s_ = drc.summary(rep)
                    rec["joins_dropped"] = len(bad)
                except drc.DrcError as e:
                    rec["drc_error"] = str(e)
                    break
        rec.update(s_)
        rec["kept"] = _key(s_) > _key(best) and errors_no_worse(s_, best, base)
        if r.get("ripped_soft") and guard is not None:
            # critical copper was re-laid: the routed physics must hold (the joint loop's rule)
            try:
                ok, why = guard(staged, cur_sum, d / "board.kicad_pcb", s_)
            except Exception as e:  # noqa: BLE001 - no physics verdict, no critical copper change
                ok, why = False, f"physics guard failed: {type(e).__name__}: {e}"
            rec["physics"] = why
            log(f"last mile {j}: critical copper re-laid, {why}")
            if not ok:
                # the critical copper stays: the next round works on the same board, without
                # the soft tier
                rec["kept"] = False
                soft = set()
                continue
        log(f"last mile {j}: joined {r['joined']}, ripped {len(r['ripped'])}"
            f"{', stranded copper taken out ' + str(len(r['pruned'])) if r.get('pruned') else ''}"
            f"{', spokes ' + str(rec['spokes']) if rec.get('spokes') else ''}: {s_['errors']} errors {s_['by_type']}, "
            f"{s_['unconnected']} unconnected ({'kept' if rec['kept'] else 'not better'})")
        if rec["kept"]:
            if r.get("ripped_soft") and guard is not None and pre_soft is None:
                # the board before the first kept soft round: the final board is judged against it
                pre_soft = dict(board=wd / "pre_soft.kicad_pcb", best=best, best_rep=best_rep,
                                fixed=set(fixed) - set(r["added"]))
                shutil.copy2(output_path, pre_soft["board"])
            publish(cand, output_path)
            best, best_rep = s_, rep
            rec["final"] = s_
        fails = 0 if rec["kept"] else fails + rip
        if not errors_no_worse(s_, best, base):
            break
        cur, cur_rep, cur_sum = cand, rep, s_
    if pre_soft is not None:
        # rounds after a soft one rip and re-lay copper unguarded (the copper a soft round laid is
        # no longer soft): the board that ends the last mile must hold against the one before the
        # soft tier, by the same guard (ut8ifg ptt-usb-cable: the soft round 6.73 -> 7.17, the last
        # board 9.87 after a later round closed the +5V decap loop the soft round had cut open)
        ok, why = soft_final_ok(guard, input_path, pre_soft["board"], pre_soft["best"], output_path, best,
                                wd / "soft_final")
        rounds.append(dict(round="soft_final", level="physics guard", kept=ok, physics=why))
        log(f"last mile: the final board against the one before the soft tier: {why}"
            f"{'' if ok else '; back to that board, then the last mile without the soft tier'}")
        if not ok:
            publish(pre_soft["board"], output_path)
            best, best_rep = pre_soft["best"], pre_soft["best_rep"]
            rounds[-1]["final"] = best          # the caller reads the board kept from the rounds
            if best["unconnected"] and left() > LAST_MILE_MIN_S:
                nsd = wd / "nosoft"
                nsd.mkdir(exist_ok=True)
                best_rep = _last_mile(input_path, output_path, nsd, plan, info,
                                      {k: v for k, v in opts.items() if k not in ("physics_guard", "soft_fixed")},
                                      deadline, rounds, best, best_rep, pre_soft["fixed"], log, base=base, spokes=None)
    return best_rep
