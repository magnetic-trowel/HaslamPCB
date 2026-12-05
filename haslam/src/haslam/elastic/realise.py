# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Corridor drawing: turn each planned band into legal copper, inside its own corridor first.

Per band and leg: region = buffer(planned path) & board inset & not (other nets' copper inflated by clearance +
width/2, holes by hole clearance, thermal spokes a pour still needs), then the shortest centre line in that region:
constrained Delaunay triangles + Dijkstra + funnel, with a visibility graph over the region's reflex vertices as
fallback. Ends that the full width cannot reach use extra "neck" stages (region at `NetSpec.neck` width near the pad
only, length priced up), so a path is full width until it must neck.

Two passes. Pass 1 draws every band that fits its own corridor (pads of bands still to come keep an escape ring
free). Pass 2 takes the rest, in order: the same legs in a 3x wider corridor; then a hop: the whole band over every
layer inside a widened region, with via candidates where a via is legal on all layers (a lattice, rings next to the
pads, points along the planned path, a fine lattice inside a pad's own pocket), priced HOP_VIA_COST per via and
OFF_LAYER per mm off the planned layers. Nothing drawn is ripped up: a band that still does not fit fails and its
choke becomes a `Push`.

Clearances: `design.pair_clearance(a, b)` (KiCad's net classes and custom rules, attached by io.load) when present,
else the larger class clearance; `design.hole_rules` for copper to holes and hole to hole. Inflated obstacles are
conservative polygons (mitred corners bevelled tangent to the true round offset, round ends as circumscribed
octagons) plus MARGIN; `check` measures exactly and wants CHECK_SLACK over every clearance, so a clean check means
KiCad finds no clearance error either (pad arcs here are inscribed polygons, KiCad's are true arcs).
"""
from __future__ import annotations

import math

import numpy as np
import shapely
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree
from shapely.geometry import LineString, MultiPolygon, Point, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import nearest_points

from .model import Drawn, Push, ViaSite

EPS = 1e-6            # visibility tolerance: region is grown by this before segment tests
MARGIN = 0.005        # drawing slack over every clearance: pad arcs are inscribed polygons (KiCad's max_error), mm
CHECK_SLACK = 0.002   # check() wants this much over each clearance, so check-clean implies KiCad-clean, mm
SPOKE_W = 0.5         # thermal spoke width a pour needs to reach a pad of its net, mm
SPOKE_GAP = 0.5       # thermal gap between such a pad and its pour, mm
NECK_REACH = 2.0      # longest necked stretch, mm from the pad copper
NECK_COST = 3.0       # necked length costs this much, so necks stay as short as the copper allows
TANGENT_TOL = 1e-3   # mm
WIDEN = 3.0           # fallback corridor: this many times the first one
HOP_GROW = (3.0, 6.0)  # hop regions: these many times the first corridor's half width, tried in turn
OFF_LAYER = 2.0       # length factor on layers the plan did not give the band (hops)
HOP_VIA_COST = 3.0    # a via as a length equivalent when hopping over drawn copper, mm
HOP_CANDIDATES = 120  # via candidates per hop search
RING1 = 1.0           # escape ring around pads still to be drawn, pass 1: this many track widths
RING2 = 1.0           # pass 2: at least this many (via size + clearance)
POCKET_AREA = 30.0    # mm2: a pad's free piece smaller than this gets its own fine via lattice
STITCH_REACH = 6.0    # how far from an island pad a stitch may reach to the main group, mm
RIP_HOP = (3.0,)      # hop regions the failed band may still use inside a rip-up trial
RIP_MAX = 40          # failed bands given a rip-up try per call (bounds the time on hopeless plans)
RIP_CANDIDATES = 3    # rip-up: drawn bands considered per failed band (singles, then pairs)
HOP_REACH = 5.0       # longest graph edge between inner nodes of a hop search, mm (paths are string-pulled after)
SAMPLE = 0.25         # spacing of choke probes along a failed path, mm
COS8 = math.cos(math.pi / 8)   # quad_segs=2 circles: radius / COS8 circumscribes the true circle


# ---- small geometry helpers ---------------------------------------------------------------------------------

def _polys(g):
    if g is None or g.is_empty:
        return []
    if isinstance(g, Polygon):
        return [g]
    if isinstance(g, MultiPolygon):
        return list(g.geoms)
    return [p for p in getattr(g, "geoms", []) if isinstance(p, Polygon) and not p.is_empty]


def _area(g):
    """Keep only the 2-D part of a geometry (intersections can leave lines and points)."""
    ps = _polys(g)
    if not ps:
        return Polygon()
    return ps[0] if len(ps) == 1 else MultiPolygon(ps)


def _disc(x, y, r):
    """A disc that contains the true disc of radius r (octagon circumscribed)."""
    return Point(x, y).buffer(r / COS8, quad_segs=2)


def _grow(g, d):
    """Conservative outward offset of a polygon: exact sides, corners bevelled tangent to the round offset."""
    return g.buffer(d, join_style="mitre", mitre_limit=1.0)


def _grow_segment(a, b, d):
    """Conservative offset of a track centre segment (round ends): the hull of two octagons turned so that two of
    their sides run along the segment, which keeps the long sides at exactly d."""
    phi = math.atan2(b[1] - a[1], b[0] - a[0])
    ang = phi + math.pi / 8 + np.arange(8) * math.pi / 4
    ring = np.stack([np.cos(ang), np.sin(ang)], 1) * (d / COS8)
    pts = np.vstack([ring + a, ring + b])
    return shapely.convex_hull(shapely.multipoints(pts))


def _coarse(g):
    """Fewer vertices for round copper (circles, ovals, rounded rectangles): an octagon around the convex hull,
    aligned with its minimum rotated rectangle. Contains g, so it stays a conservative obstacle."""
    if not isinstance(g, Polygon) or len(g.exterior.coords) <= 13 or g.interiors:
        return g
    hull = g.convex_hull
    if hull.area > g.area * 1.02 + 1e-9:
        return g
    pts = np.asarray(hull.exterior.coords)
    rc = np.asarray(hull.minimum_rotated_rectangle.exterior.coords)
    a0 = math.atan2(rc[1, 1] - rc[0, 1], rc[1, 0] - rc[0, 0])
    ang = a0 + np.arange(8) * math.pi / 4
    n = np.stack([np.cos(ang), np.sin(ang)], 1)
    h = (pts @ n.T).max(0)
    out = []
    for i in range(8):
        j = (i + 1) % 8
        m = np.array([n[i], n[j]])
        out.append(np.linalg.solve(m, [h[i], h[j]]))
    o = Polygon(out)
    return o if o.is_valid and o.area < g.area * 1.25 else g


def _plen(pts):
    p = np.asarray(pts, float)
    return float(np.hypot(*np.diff(p, axis=0).T).sum()) if len(p) > 1 else 0.0


def _clean(pts):
    """Drop repeated points and merge collinear runs."""
    out = []
    for p in pts:
        p = (float(p[0]), float(p[1]))
        if out and abs(out[-1][0] - p[0]) < 1e-9 and abs(out[-1][1] - p[1]) < 1e-9:
            continue
        out.append(p)
    i = 1
    while i < len(out) - 1:
        a, b, c = out[i - 1], out[i], out[i + 1]
        ux, uy, vx, vy = b[0] - a[0], b[1] - a[1], c[0] - b[0], c[1] - b[1]
        lu, lv = math.hypot(ux, uy), math.hypot(vx, vy)
        if abs(ux * vy - uy * vx) <= 1e-9 * lu * lv + 1e-12 and ux * vx + uy * vy > 0:
            del out[i]
        else:
            i += 1
    return out


# ---- obstacle stores ----------------------------------------------------------------------------------------

class _Fixed:
    """Fixed copper of one layer (pads, module copper) at the current poses, with a cache of inflations."""

    def __init__(self, design, layer):
        items = []
        for g, net, bi, pi in design.copper_on(layer):
            try:
                g = g if g.is_valid else g.buffer(0)
            except Exception:   # unusable shape: skip it rather than fail every band
                continue
            if not g.is_empty:
                items.append((g, net, bi, pi))
        self.raw = [it[0] for it in items]
        self.coarse = [_coarse(g) for g in self.raw]
        self.net = [it[1] for it in items]
        self.body = [it[2] for it in items]
        self.pad = [it[3] for it in items]
        self.tree = shapely.STRtree(self.raw)
        self.cache = {}

    def near(self, geom, dist):
        if not self.raw:
            return np.zeros(0, int)
        return np.sort(self.tree.query(geom, predicate="dwithin", distance=dist))

    def grown(self, i, d):
        key = (i, round(d, 6))
        g = self.cache.get(key)
        if g is None:
            g = self.cache[key] = _grow(self.coarse[i], d)
        return g


class _Dyn:
    """Copper drawn in this call: track segments of one layer, or vias (all layers)."""

    def __init__(self):
        self.geom, self.hw, self.net, self.seg, self.drill = [], [], [], [], []
        self._b = np.zeros((0, 4))
        self.cache = {}

    def add(self, geom, hw, net, seg=None, drill=0.0):
        self.drill.append(drill)
        self.geom.append(geom)
        self.hw.append(hw)
        self.net.append(net)
        self.seg.append(seg)
        self._b = np.vstack([self._b, np.asarray(geom.bounds)[None, :] + [-hw, -hw, hw, hw]])

    def remove(self, i):
        self._b[i] = np.nan      # never matches a bounds query again

    def near(self, bounds, d):
        if not self.geom:
            return []
        b = self._b
        m = (b[:, 0] <= bounds[2] + d) & (b[:, 2] >= bounds[0] - d) & (b[:, 1] <= bounds[3] + d) & \
            (b[:, 3] >= bounds[1] - d)
        return list(np.nonzero(m)[0])

    def grown(self, i, d):
        key = (i, round(d, 6))
        out = self.cache.get(key)
        if out is None:
            g = self.geom[i]
            out = _grow_segment(*self.seg[i], d) if self.seg[i] is not None else _disc(g.x, g.y, d)
            self.cache[key] = out
        return out


class _Holes:
    """Drilled holes of the bodies' pads: (x, y, radius, net). A hole without a net (NPTH) keeps every net away."""

    def __init__(self, design):
        pts = []
        for b in design.bodies:
            for p in b.pads:
                if p.drill and p.drill > 0:
                    try:
                        c = b.place(p.shape).centroid
                    except Exception:
                        continue
                    pts.append((c.x, c.y, p.drill / 2, p.net))
        self.xy = np.array([(x, y) for x, y, _, _ in pts]).reshape(-1, 2)
        self.r = np.array([r for _, _, r, _ in pts])
        self.net = [n for _, _, _, n in pts]
        self.tree = cKDTree(self.xy) if len(pts) else None
        self.maxr = float(self.r.max()) if len(pts) else 0.0

    def near(self, area, d):
        if self.tree is None:
            return []
        x0, y0, x1, y1 = area.bounds
        c = ((x0 + x1) / 2, (y0 + y1) / 2)
        rad = math.hypot(x1 - x0, y1 - y0) / 2 + d + self.maxr
        return sorted(self.tree.query_ball_point(c, rad))


def _hole_rules(design):
    hr = getattr(design, "hole_rules", None) or {}
    base = float(getattr(design, "hole_clearance", 0.0) or 0.0)

    def g(k, dflt):
        v = hr.get(k)
        return float(v) if v else dflt
    return dict(pth=g("hole_clearance_pth", base), npth=g("hole_clearance_npth", g("hole_clearance_pth", base)),
                via=g("hole_clearance_via", base), h2h_pad=g("hole_to_hole_pad", 0.0),
                h2h_via=g("hole_to_hole_via", 0.0),
                edge=max(design.edge_clearance, g("edge_clearance", 0.0)))


def _spokes(design):
    """Thermal spokes of pads served by a pour of their own net on that layer: per layer
    [dict(net, centre, rects=[4 polygons], clr, blocked=set())]. Spokes run along the pad's axes (45 degrees off for
    round pads, KiCad's default), SPOKE_W wide, reaching SPOKE_GAP + SPOKE_W past the pad's edge."""
    served = {(n, ly) for n, ly, _ in getattr(design, "pours", []) or []}
    rules = getattr(design, "pour_rules", None) or {}
    out = {ly: [] for ly in design.layers}
    if not served:
        return out
    for ly in design.layers:
        for g, net, bi, pi in design.copper_on(ly):
            if pi < 0 or (net, ly) not in served or g.is_empty or getattr(design.bodies[bi], "ghost", False):
                continue
            mode = str((rules.get((net, ly)) or {}).get("connect") or "thermal").lower()
            if "solid" in mode or "full" in mode or "yes" in mode:
                continue                        # a solid connection has no spokes to keep clear
            c = np.asarray(g.centroid.coords[0])
            pts = np.asarray(g.exterior.coords)[:, :2]
            rmax = float(np.hypot(*(pts - c).T).max())
            rc = np.asarray(g.minimum_rotated_rectangle.exterior.coords)
            a0 = math.atan2(rc[1, 1] - rc[0, 1], rc[1, 0] - rc[0, 0])
            if g.area > 0.85 * math.pi * rmax * rmax:
                a0 += math.pi / 4
            rects = []
            for k in range(4):
                u = np.array([math.cos(a0 + k * math.pi / 2), math.sin(a0 + k * math.pi / 2)])
                ext = float(((pts - c) @ u).max())
                rects.append(LineString([c, c + u * (ext + SPOKE_GAP + SPOKE_W)]).buffer(SPOKE_W / 2,
                                                                                    cap_style="flat"))
            clr = float((rules.get((net, ly)) or {}).get("clearance", 0.0) or 0.0)
            out[ly].append(dict(net=net, centre=(float(c[0]), float(c[1])), rects=rects, clr=clr, blocked=set(),
                                keep=set(range(4))))
    return out


def _fixed_spoke_blocks(design, spokes, rules):
    """Spokes that fixed copper of other nets (neighbouring pads, module copper) already blocks: e['blocked']."""
    for ly, entries in spokes.items():
        if not entries:
            continue
        items = design.copper_on(ly)
        tree = shapely.STRtree([g for g, _, _, _ in items])
        for e in entries:
            for k, rect in enumerate(e["rects"]):
                for j in tree.query(rect, predicate="dwithin", distance=rules.maxclr + e["clr"]):
                    g, n, _, _ = items[int(j)]
                    if n != e["net"] and g.distance(rect) < max(e["clr"], rules.pair(e["net"], n)):
                        e["blocked"].add(k)
                        break


class _Rules:
    """Clearances between nets: KiCad's resolution (net classes and custom rules) when io.load attached it as
    `design.pair_clearance`, else the larger of the two class clearances."""

    def __init__(self, design):
        self.d = design
        self.maxclr = max([n.clearance for n in design.nets.values()] + [design.min_clearance])
        # obstacle queries must reach the largest clearance any rule can ask for
        rb = getattr(design, "rule_board", None)
        for r in getattr(rb, "rules", None) or []:
            for c in getattr(r, "constraints", None) or []:
                if getattr(c, "type", "") == "clearance" and (getattr(c, "min", None) or 0) > 0:
                    self.maxclr = max(self.maxclr, float(c.min))
        self._pair = {}
        if rb is None and callable(getattr(design, "pair_clearance", None)):
            # a rule function without its rule set: learn its largest value over the nets once
            names = sorted(design.nets) + [""]
            for i, a in enumerate(names):
                for b in names[i + 1:]:
                    self.pair(a, b)

    def clr(self, net):
        ns = self.d.nets.get(net)
        return ns.clearance if ns is not None else self.d.min_clearance

    def pair(self, net, other_net):
        key = (net, other_net) if net <= other_net else (other_net, net)
        v = self._pair.get(key)
        if v is None:
            v = max(self.clr(net), self.clr(other_net))
            f = getattr(self.d, "pair_clearance", None)
            if callable(f):
                try:
                    v = max(v, float(f(net, other_net)))
                except Exception:   # a rule engine hiccup must not stop drawing: class clearance stands
                    pass
            self._pair[key] = v
            # queries reach as far as the largest clearance seen so far
            self.maxclr = max(self.maxclr, v)
        return v


class _Ctx(_Rules):
    def __init__(self, design):
        super().__init__(design)
        self.fixed = {ly: _Fixed(design, ly) for ly in design.layers}
        self.tracks = {ly: _Dyn() for ly in design.layers}
        self.vias = _Dyn()
        self.inner = {}
        out = design.outline
        if not out.is_valid:
            out = out.buffer(0)
        self.outline = out
        self.maxhw = 0.0   # widest drawn copper so far (half width or via radius)
        self.reserve = {}      # (body, pad) -> ring width kept free for its undrawn bands
        self.reserving = False
        self.maxreserve = 0.0
        self.holes = _Holes(design)
        self.hr = _hole_rules(design)
        self.spokes = _spokes(design)
        _fixed_spoke_blocks(design, self.spokes, self)
        self.spoke_tree = {}
        for ly, sp in self.spokes.items():
            rects = [r for e in sp for r in e["rects"]]
            self.spoke_tree[ly] = (shapely.STRtree(rects), [(e, k) for e in sp for k in range(4)]) if rects else None

    def hole_parts(self, net, r, area, drill=0.0):
        """Discs a copper centre of radius r (track half width or via radius) must avoid: other nets' holes by
        the hole clearance; with `drill` (a via), every hole by hole-to-hole as well."""
        parts = []
        hc = max(self.hr["pth"], self.hr["npth"], self.hr["via"])
        for k in self.holes.near(area, r + hc + max(self.hr["h2h_pad"], self.hr["h2h_via"]) + drill):
            x, y = self.holes.xy[k]
            hn = self.holes.net[k]
            if hn != net or not hn:
                d = self.hr["pth"] if hn else self.hr["npth"]
                if d > 0:
                    parts.append(_disc(x, y, self.holes.r[k] + d + r + MARGIN))
            if drill > 0 and self.hr["h2h_pad"] > 0:
                parts.append(_disc(x, y, self.holes.r[k] + self.hr["h2h_pad"] + drill / 2 + MARGIN))
        bounds = area.bounds
        for i in self.vias.near(bounds, r + hc + self.hr["h2h_via"] + drill + 1.0):
            g = self.vias.geom[i]
            hr_ = self.vias.drill[i] / 2
            if self.vias.net[i] != net and self.hr["via"] > 0 and hr_ > 0:
                parts.append(_disc(g.x, g.y, hr_ + self.hr["via"] + r + MARGIN))
            if drill > 0 and self.hr["h2h_via"] > 0 and hr_ > 0:
                parts.append(_disc(g.x, g.y, hr_ + self.hr["h2h_via"] + drill / 2 + MARGIN))
        return parts

    def keep_spokes(self, bands):
        """Pick, per pour-served pad, two spokes that fixed copper leaves free and the fewest planned paths of other
        nets pass (KiCad wants at least two). They stay free of every other net from the start: a single band can
        take two sides at once, so counting blocked sides as bands are drawn is not enough."""
        lines = {}
        for bd in bands:
            for ly, pts in bd.path:
                if len(pts) > 1:
                    lines.setdefault(ly, []).append((bd.net, LineString(pts), bd.width / 2))
        for ly, entries in self.spokes.items():
            ls = lines.get(ly, [])
            tree = shapely.STRtree([g for _, g, _ in ls]) if ls else None
            for e in entries:
                free = [k for k in range(4) if k not in e["blocked"]]
                score = {}
                for k in free:
                    n = 0
                    if tree is not None:
                        for j in tree.query(e["rects"][k], predicate="dwithin", distance=self.maxclr + self.maxhw + 1.0):
                            net, g, hw = ls[int(j)]
                            if net != e["net"] and g.distance(e["rects"][k]) < hw + max(e["clr"], self.pair(net, e["net"])):
                                n += 1
                    score[k] = n
                e["keep"] = set(sorted(free, key=lambda k: (score[k], k))[:2])

    def spoke_parts(self, layer, net, r, area):
        """The spokes kept for pour-served pads of other nets: copper of `net` stays clear of them."""
        t = self.spoke_tree.get(layer)
        if t is None:
            return []
        tree, idx = t
        parts = []
        for j in tree.query(area, predicate="dwithin", distance=r + self.maxclr + 1.0):
            e, k = idx[int(j)]
            if e["net"] == net or k not in e["keep"]:
                continue
            parts.append(_grow(e["rects"][k], max(e["clr"], self.pair(net, e["net"])) + r + MARGIN))
        return parts

    def extra(self, fx, i):
        """Escape ring kept free around a pad whose own bands are still to be drawn."""
        return self.reserve.get((fx.body[i], fx.pad[i]), 0.0) if self.reserving else 0.0

    def inset(self, hw):
        key = round(hw, 6)
        g = self.inner.get(key)
        if g is None:
            # negative offset: concave outline corners are bevelled tangent (conservative)
            g = self.inner[key] = self.outline.buffer(-(self.hr["edge"] + hw + MARGIN), join_style="mitre",
                                                      mitre_limit=1.0)
        return g

    def keepouts(self, layer, what):
        for k in self.d.keepouts:
            try:
                poly, lays, kinds = k
            except Exception:
                continue
            if what in kinds and (layer is None or layer in lays or "*" in lays):
                yield poly

    def obstacles(self, layer, net, c, hw, area):
        """Union of everything a centre line of half width hw of `net` must avoid on `layer` near `area`."""
        parts = []
        reach = hw + self.maxclr + MARGIN + self.maxreserve
        fx = self.fixed[layer]
        for i in fx.near(area, reach):
            if fx.net[i] != net or not net:
                parts.append(fx.grown(int(i), self.pair(net, fx.net[i]) + hw + MARGIN + self.extra(fx, i)))
        bounds = area.bounds
        reach += self.maxhw
        tr = self.tracks[layer]
        for i in tr.near(bounds, reach):
            if tr.net[i] != net:
                parts.append(tr.grown(i, tr.hw[i] + self.pair(net, tr.net[i]) + hw + MARGIN))
        for i in self.vias.near(bounds, reach):
            if self.vias.net[i] != net:
                parts.append(self.vias.grown(i, self.vias.hw[i] + self.pair(net, self.vias.net[i]) + hw + MARGIN))
        for poly in self.keepouts(layer, "tracks"):
            parts.append(_grow(poly, hw + MARGIN))
        parts += self.hole_parts(net, hw, area)
        parts += self.spoke_parts(layer, net, hw, area)
        return shapely.union_all(parts) if parts else Polygon()

    def free(self, layer, net, c, hw, area):
        reg = area.intersection(self.inset(hw))
        if reg.is_empty:
            return Polygon()
        obs = self.obstacles(layer, net, c, hw, reg)
        return _area(reg.difference(obs) if not obs.is_empty else reg)


# ---- shortest path in a region (staged visibility graph) ----------------------------------------------------

def _reflex(region):
    """Reflex vertices of a region (with their ring neighbours), the only possible bends of a shortest path."""
    P, A, B = [], [], []
    for poly in _polys(region):
        poly = orient(poly, 1.0)
        for ring in [poly.exterior, *poly.interiors]:
            c = np.asarray(ring.coords)[:-1, :2]
            if len(c) < 3:
                continue
            a, b = np.roll(c, 1, 0), np.roll(c, -1, 0)
            cr = (c - a)[:, 0] * (b - c)[:, 1] - (c - a)[:, 1] * (b - c)[:, 0]
            m = cr < -1e-12
            P.append(c[m])
            A.append(a[m])
            B.append(b[m])
    if not P:
        z = np.zeros((0, 2))
        return z, z, z
    return np.vstack(P), np.vstack(A), np.vstack(B)


class _Stage:
    def __init__(self, region, cost, extra=None):
        self.region = region
        self.test = region.buffer(EPS, quad_segs=1)
        shapely.prepare(self.test)
        self.cost = cost
        P, A, B = _reflex(region)
        if extra is not None and len(extra):
            nan = np.full_like(extra, np.nan)
            P, A, B = np.vstack([P, extra]), np.vstack([A, nan]), np.vstack([B, nan])
        self.P, self.A, self.B = P, A, B

    def covers(self, pts):
        if not len(pts):
            return np.zeros(0, bool)
        return shapely.covers(self.test, shapely.points(pts))

    def add(self, pts):
        nan = np.full_like(pts, np.nan)
        base = len(self.P)
        self.P, self.A, self.B = np.vstack([self.P, pts]), np.vstack([self.A, nan]), np.vstack([self.B, nan])
        return base


def _tangent(P, A, B, i, j):
    """Pairs (i, j) whose segment is tangent at both ends (both ring neighbours on one side), a shortest-path
    necessity; free nodes (NaN neighbours) always pass. A neighbour within TANGENT_TOL of the line counts as on it
    (corridor edges are chains of almost collinear vertices)."""
    ok = np.ones(len(i), bool)
    for u, v in ((i, j), (j, i)):
        d = P[v] - P[u]
        ln = np.hypot(d[:, 0], d[:, 1])
        ln[ln == 0] = 1.0
        a, b = A[u] - P[u], B[u] - P[u]
        c1 = (d[:, 0] * a[:, 1] - d[:, 1] * a[:, 0]) / ln
        c2 = (d[:, 0] * b[:, 1] - d[:, 1] * b[:, 0]) / ln
        c1 = np.where(np.abs(c1) < TANGENT_TOL, 0.0, c1)
        c2 = np.where(np.abs(c2) < TANGENT_TOL, 0.0, c2)
        ok &= (c1 * c2 >= 0) | np.isnan(c1) | np.isnan(c2)
    return ok


def _visible(st, prune, lattice=None, reach=None):
    """Visible node pairs (i < j) of one stage and their lengths. Two nodes marked in `lattice` are joined only within
    `reach`: the via lattice fills open space with nodes, so long edges are chains, and all-pairs is what costs."""
    if lattice is None:
        i, j = np.triu_indices(len(st.P), 1)
    else:
        # `lattice` marks nodes whose long edges may be dropped (everything but the band's ends)
        pr = cKDTree(st.P).query_pairs(reach, output_type="ndarray")
        ends = np.nonzero(~lattice)[0]
        others = np.arange(len(st.P))
        extra = [np.stack([np.full(len(others), e), others], 1) for e in ends]
        pr = np.vstack([pr] + extra) if extra else pr
        pr = np.sort(pr.astype(np.int64), axis=1)
        pr = pr[pr[:, 0] != pr[:, 1]]
        key = np.unique(pr[:, 0] * len(st.P) + pr[:, 1]) if len(pr) else np.zeros(0, np.int64)
        i, j = key // len(st.P), key % len(st.P)
    d = np.hypot(*(st.P[j] - st.P[i]).T)
    keep = (d > 1e-9) & (_tangent(st.P, st.A, st.B, i, j) if prune else True)
    i, j, d = i[keep], j[keep], d[keep]
    if len(i):
        vis = shapely.covers(st.test, shapely.linestrings(np.stack([st.P[i], st.P[j]], 1)))
        i, j, d = i[vis], j[vis], d[vis]
    return i, j, d


def _shortest(stages, s, t):
    saved = [(st.P.copy(), st.A.copy(), st.B.copy()) for st in stages]
    r = _shortest_once(stages, s, t, True)
    if r is None:
        # the tangent filter only prunes; never let it be the reason a band fails
        for st, (P, A, B) in zip(stages, saved):
            st.P, st.A, st.B = P, A, B
        r = _shortest_once(stages, s, t, False)
    return r


def _shortest_once(stages, s, t, prune):
    """Shortest polyline from s (in stage 0) to t (in the last stage), moving through the stages in order.
    Returns [(x, y, stage)] or None."""
    stages[0].add(np.array([s], float))
    s_local = len(stages[0].P) - 1
    t_local = stages[-1].add(np.array([t], float))
    trans = []   # (stage k, node in k, node in k+1)
    for k in range(len(stages) - 1):
        cur, nxt = stages[k], stages[k + 1]
        m = nxt.covers(cur.P)
        idx = np.nonzero(m)[0]
        if len(idx):
            # a transition node is not a bend inside its stage, so it must escape the tangent filter
            cur.A[idx] = np.nan
            cur.B[idx] = np.nan
            base = nxt.add(cur.P[idx])
            trans += [(k, int(a), base + n) for n, a in enumerate(idx)]
    offs = np.cumsum([0] + [len(st.P) for st in stages])
    rows, cols, wts = [], [], []
    for k, st in enumerate(stages):
        n = len(st.P)
        if n < 2:
            continue
        i, j, d = _visible(st, prune)
        rows += [i + offs[k], j + offs[k]]
        cols += [j + offs[k], i + offs[k]]
        wts += [d * st.cost, d * st.cost]
    for k, a, b in trans:
        rows.append(np.array([a + offs[k]]))
        cols.append(np.array([b + offs[k + 1]]))
        wts.append(np.array([1e-12]))
    N = int(offs[-1])
    if not rows:
        return None
    g = coo_matrix((np.concatenate(wts), (np.concatenate(rows), np.concatenate(cols))), shape=(N, N)).tocsr()
    src, dst = s_local + offs[0], t_local + offs[-2]
    dist, pred = dijkstra(g, directed=True, indices=src, return_predecessors=True)
    if not np.isfinite(dist[dst]):
        return None
    allP = np.vstack([st.P for st in stages])
    stage_of = np.repeat(np.arange(len(stages)), [len(st.P) for st in stages])
    out, v = [], dst
    while v >= 0:
        out.append((float(allP[v, 0]), float(allP[v, 1]), int(stage_of[v])))
        if v == src:
            break
        v = pred[v]
    return out[::-1]


def _cross(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _funnel(portals):
    """String-pull through a chain of portals [(left, right)] (first and last are the end points twice)."""
    apex = left = right = portals[0][0]
    ai = li = ri = 0
    path = [apex]
    i = 1
    while i < len(portals):
        L, R = portals[i]
        if _cross(apex, right, R) >= 0:            # R tightens the funnel's right side
            if apex == right or _cross(apex, left, R) < 0:
                right, ri = R, i
            else:                                  # it crosses the left side: the left corner is a bend
                path.append(left)
                apex, ai = left, li
                left = right = apex
                li = ri = ai
                i = ai + 1
                continue
        if _cross(apex, left, L) <= 0:             # L tightens the left side
            if apex == left or _cross(apex, right, L) > 0:
                left, li = L, i
            else:
                path.append(right)
                apex, ai = right, ri
                left = right = apex
                li = ri = ai
                i = ai + 1
                continue
        i += 1
    if path[-1] != portals[-1][0]:
        path.append(portals[-1][0])
    return path


def _cdt_path(region, test, s, t):
    """Shortest-ish centre line by constrained Delaunay triangles, Dijkstra over triangle adjacency and the funnel.
    Returns (points or None, connected): connected False means s and t lie in different pieces (no path at all)."""
    ps, pt = Point(s), Point(t)
    poly = None
    for p in _polys(region):
        q = p.buffer(EPS, quad_segs=1)
        if q.covers(ps):
            if not q.covers(pt):
                return None, False
            poly = p
            break
    if poly is None:
        return None, False
    try:
        tris = shapely.get_parts(shapely.constrained_delaunay_triangles(poly))
    except Exception:
        return None, True
    tris = tris[shapely.get_type_id(tris) == 3]
    if not len(tris):
        return None, True
    C = shapely.get_coordinates(tris)
    if len(C) != 4 * len(tris):
        return None, True
    C = C.reshape(-1, 4, 2)[:, :3]
    n = len(tris)
    V, inv = np.unique(C.reshape(-1, 2), axis=0, return_inverse=True)
    T = inv.reshape(-1, 3)
    E = np.sort(np.stack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]], 1).reshape(-1, 2), axis=1)
    owner = np.repeat(np.arange(n), 3)
    key = E[:, 0].astype(np.int64) * len(V) + E[:, 1]
    o = np.argsort(key, kind="stable")
    same = key[o[1:]] == key[o[:-1]]
    ea, eb = o[:-1][same], o[1:][same]
    ta, tb = owner[ea], owner[eb]
    cen = C.mean(1)
    wgt = np.hypot(*(cen[ta] - cen[tb]).T) + 1e-9

    def locate(p):
        hit = np.nonzero(shapely.intersects_xy(tris, p[0], p[1]))[0]
        if len(hit):
            return int(hit[0])
        dd = shapely.distance(tris, Point(p))
        k = int(np.argmin(dd))
        return k if dd[k] < 1e-5 else None

    a, b = locate(s), locate(t)
    if a is None or b is None:
        return None, True
    if a != b:
        g = coo_matrix((np.concatenate([wgt, wgt]), (np.concatenate([ta, tb]), np.concatenate([tb, ta]))),
                       shape=(n, n)).tocsr()
        dist, pred = dijkstra(g, directed=True, indices=a, return_predecessors=True)
        if not np.isfinite(dist[b]):
            return None, False
        chain, v = [], b
        while v != a:
            chain.append(v)
            v = pred[v]
        chain.append(a)
        chain.reverse()
    else:
        chain = [a]
    edge_of = {}
    for x, y, k in zip(ta, tb, ea):
        edge_of[(int(x), int(y))] = k
        edge_of[(int(y), int(x))] = k
    portals = [(tuple(s), tuple(s))]
    for x, y in zip(chain[:-1], chain[1:]):
        k = edge_of[(x, y)]
        p, q = V[E[k, 0]], V[E[k, 1]]
        d = cen[y] - cen[x]
        cp = d[0] * (p[1] - cen[x][1]) - d[1] * (p[0] - cen[x][0])
        L, R = (p, q) if cp > 0 else (q, p)
        portals.append(((float(L[0]), float(L[1])), (float(R[0]), float(R[1]))))
    portals.append((tuple(t), tuple(t)))
    path = _funnel(portals)
    if not shapely.covers(test, LineString(path)) if len(path) > 1 else True:
        return None, True
    return [(float(x), float(y)) for x, y in path], True


def _covered_prefix(pts, full_test):
    """Longest prefix of a polyline that the full width still covers: (prefix points, k) where pts[:k] are whole
    and the prefix may end on a split point inside segment k-1 -> k."""
    out = [tuple(pts[0])]
    for k in range(1, len(pts)):
        p, q = np.asarray(out[-1]), np.asarray(pts[k])
        if shapely.covers(full_test, LineString([p, q])):
            out.append(tuple(q))
            continue
        lo, hi = 0.0, 1.0
        for _ in range(12):
            mid = (lo + hi) / 2
            if shapely.covers(full_test, LineString([p, p + mid * (q - p)])):
                lo = mid
            else:
                hi = mid
        if lo > 1e-6:
            out.append(tuple(p + lo * (q - p)))
        return out, k
    return out, len(pts)


# ---- choke analysis -----------------------------------------------------------------------------------------

def _intervals(seg, p, n, geom):
    """Parameter intervals (along unit normal n from p) where the cast segment meets geom."""
    try:
        x = seg.intersection(geom)
    except Exception:
        return []
    if x.is_empty:
        return []
    out = []
    for part in getattr(x, "geoms", [x]):
        if part.is_empty:
            continue
        c = np.asarray(shapely.get_coordinates(part))
        if not len(c):
            continue
        t = (c - p) @ n
        out.append((float(t.min()), float(t.max())))
    return out


def _cast(ctx, layers, net, c, need_w, p, n, L, use_drawn=True):
    """Gap around p along direction n bounded by fixed walls: (deficit, owner_l, owner_r, pt_l, pt_r)."""
    p, n = np.asarray(p, float), np.asarray(n, float)
    seg = LineString([p - n * L, p + n * L])
    blocked = []   # (t0, t1, owner, clearance)
    inside = _intervals(seg, p, n, ctx.outline)
    inside.sort()
    cur = -L
    for a, b in inside:
        if a > cur + 1e-9:
            blocked.append((cur, a, -1, ctx.d.edge_clearance))
        cur = max(cur, b)
    if cur < L - 1e-9:
        blocked.append((cur, L, -1, ctx.d.edge_clearance))
    consumers = []
    for ly in layers:
        fx = ctx.fixed[ly]
        for i in fx.near(seg, 0.0):
            if fx.net[i] == net and net:
                continue
            for a, b in _intervals(seg, p, n, fx.raw[i]):
                blocked.append((a, b, fx.body[i], ctx.pair(net, fx.net[i])))
        for poly in ctx.keepouts(ly, "tracks" if len(layers) == 1 else "vias"):
            for a, b in _intervals(seg, p, n, poly):
                blocked.append((a, b, -1, 0.0))
        if use_drawn:
            tr = ctx.tracks[ly]
            for i in tr.near(seg.bounds, 0.0):
                if tr.net[i] != net:
                    g = tr.geom[i].buffer(tr.hw[i], quad_segs=4)
                    for a, b in _intervals(seg, p, n, g):
                        consumers.append((a, b, ctx.pair(net, tr.net[i])))
    if use_drawn:
        for i in ctx.vias.near(seg.bounds, 0.0):
            if ctx.vias.net[i] != net:
                g = ctx.vias.geom[i].buffer(ctx.vias.hw[i], quad_segs=4)
                for a, b in _intervals(seg, p, n, g):
                    consumers.append((a, b, ctx.pair(net, ctx.vias.net[i])))
    blocked.sort()
    # free intervals between blocked ones
    free, cur, left = [], -L, None
    for a, b, own, cl in blocked:
        if a > cur + 1e-9:
            free.append((cur, a, left, (own, cl)))
        if b >= cur:
            cur, left = b, (own, cl)
    if cur < L - 1e-9:
        free.append((cur, L, left, None))
    if not free:
        # p is buried in walls: report the walls nearest to p on both sides with the full need
        lo = max([w for w in blocked if w[0] <= 0] or [blocked[0]], key=lambda w: w[0]) if blocked else None
        own = lo[2] if lo else -1
        return need_w + 2 * c, own, own, tuple(p), tuple(p)
    a, b, left, right = min(free, key=lambda f: 0.0 if f[0] <= 0 <= f[1] else min(abs(f[0]), abs(f[1])))
    if left is None or right is None:
        return -1.0, -1, -1, tuple(p), tuple(p)
    need = need_w + left[1] + right[1]   # wall clearances: copper pair clearance, edge clearance, keep-out 0
    for ca, cb, cl in consumers:
        lo_, hi_ = max(ca, a), min(cb, b)
        if hi_ > lo_:
            need += (hi_ - lo_) + cl
    return need - (b - a), left[0], right[0], tuple(p + n * a), tuple(p + n * b)


def _choke(ctx, layer, net, c, w, path, region, half):
    """Push for a leg that did not fit: the narrowest place along the planned path."""
    pts = np.asarray(path, float)
    if len(pts) < 2:
        p = pts[0] if len(pts) else (0.0, 0.0)
        return Push(-1, -1, tuple(map(float, p)), tuple(map(float, p)), 0.05, layer, "realise")
    seglen = np.hypot(*np.diff(pts, axis=0).T)
    samples = []
    for k in range(len(pts) - 1):
        if seglen[k] < 1e-9:
            continue
        d = (pts[k + 1] - pts[k]) / seglen[k]
        nrm = np.array([-d[1], d[0]])
        m = max(1, int(math.ceil(seglen[k] / SAMPLE)))
        for s in np.linspace(0, 1, m + 1)[:-1] if k < len(pts) - 2 else np.linspace(0, 1, m + 1):
            samples.append((pts[k] + s * (pts[k + 1] - pts[k]), nrm))
    if not samples:
        p = tuple(map(float, pts[0]))
        return Push(-1, -1, p, p, 0.05, layer, "realise")
    test = region.buffer(EPS) if not region.is_empty else region
    inside = shapely.covers(test, shapely.points([s[0] for s in samples])) if not test.is_empty else \
        np.zeros(len(samples), bool)
    cand = [s for s, ok in zip(samples, inside) if not ok] or samples
    if len(cand) > 40:
        cand = [cand[i] for i in np.linspace(0, len(cand) - 1, 40).round().astype(int)]
    best = None
    for p, nrm in cand:
        r = _cast(ctx, [layer], net, c, w, p, nrm, half)
        if best is None or r[0] > best[0] + 1e-9:
            best = r
    deficit, a, b, pa, pb = best
    return Push(int(a), int(b), tuple(map(float, pa)), tuple(map(float, pb)), float(max(deficit, 0.05)), layer,
                "realise")


# ---- vias ---------------------------------------------------------------------------------------------------

def _via_region(ctx, net, c, r, area, drill=0.0):
    """Where a via centre of radius r (hole `drill`) of `net` is legal on every layer inside `area`: against fixed
    copper, drawn tracks and vias of other nets, holes (hole clearance, hole to hole), free thermal spokes, via
    keep-outs and the edge."""
    reg = _area(area.intersection(ctx.inset(r)))
    if reg.is_empty:
        return reg
    parts = []
    reach = r + ctx.maxclr + MARGIN + ctx.maxhw + ctx.maxreserve
    bounds = reg.bounds
    for ly in ctx.d.layers:
        fx = ctx.fixed[ly]
        for i in fx.near(reg, reach):
            if fx.net[i] != net or not net:
                parts.append(fx.grown(int(i), ctx.pair(net, fx.net[i]) + r + MARGIN + ctx.extra(fx, i)))
        tr = ctx.tracks[ly]
        for i in tr.near(bounds, reach):
            if tr.net[i] != net:
                parts.append(tr.grown(i, tr.hw[i] + ctx.pair(net, tr.net[i]) + r + MARGIN))
        for poly in ctx.keepouts(ly, "vias"):
            parts.append(_grow(poly, r + MARGIN))
        parts += ctx.spoke_parts(ly, net, r, reg)
    for i in ctx.vias.near(bounds, reach):
        if ctx.vias.net[i] != net:
            parts.append(ctx.vias.grown(i, ctx.vias.hw[i] + ctx.pair(net, ctx.vias.net[i]) + r + MARGIN))
    parts += ctx.hole_parts(net, r, reg, drill)
    return _area(reg.difference(shapely.union_all(parts)) if parts else reg)


def _place_via(ctx, site, net, c):
    """Legal via position on every layer near the site (within ~1 diameter), or None."""
    r = site.size / 2
    ok = _via_region(ctx, net, c, r, _disc(site.x, site.y, site.size + r), site.drill)
    if ok.is_empty:
        return None
    pt = Point(site.x, site.y)
    if ok.covers(pt):
        return site.x, site.y
    inner = ok.buffer(-1e-4)
    q = nearest_points(inner if not inner.is_empty else ok, pt)[0]
    return float(q.x), float(q.y)


def _via_push(ctx, site, net, c):
    best = None
    for ang in (0.0, 45.0, 90.0, 135.0):
        t = math.radians(ang)
        r = _cast(ctx, ctx.d.layers, net, c, site.size, (site.x, site.y), (math.cos(t), math.sin(t)),
                  2 * site.size + 1.0, use_drawn=False)
        if r[0] > 0 and (best is None or r[0] < best[0]):
            best = r
    if best is None:
        p = (float(site.x), float(site.y))
        return Push(-1, -1, p, p, 0.05, "", "realise")
    d, a, b, pa, pb = best
    return Push(int(a), int(b), tuple(map(float, pa)), tuple(map(float, pb)), float(max(d, 0.05)), "", "realise")


# ---- one band -----------------------------------------------------------------------------------------------

class _Fail(Exception):
    def __init__(self, push=None):
        super().__init__("band does not fit")
        self.push = push


def _end_copper(ctx, end, layer):
    """(copper polygon, centre, body index, is_pad) of a leg end: ('pad', bi, pi) or ('via', x, y, size)."""
    if end[0] == "via":
        _, x, y, size = end
        return Point(x, y).buffer(size / 2, quad_segs=8), (x, y), -1, False
    _, bi, pi = end
    d = ctx.d
    body = d.bodies[bi]
    pad = body.pads[pi]
    if layer not in d.pad_layers(body, pad):
        raise _Fail(Push(bi, -1, d.pad_point(bi, pi), d.pad_point(bi, pi), 0.05, layer, "realise"))
    g = body.place(pad.shape)
    if not g.is_valid:
        g = g.buffer(0)
    return g, d.pad_point(bi, pi), bi, True


def _nearest(region, c):
    """The point of region nearest to c, as a (0 or 1, 2) array."""
    if region.is_empty:
        return np.zeros((0, 2))
    q = nearest_points(region, Point(c))[0]
    return np.array([[q.x, q.y]])


def _endpoint(region, T, centre):
    """Prefer the copper centre; else the legal point of the copper nearest to it. None if none is legal."""
    if region.is_empty:
        return None
    c = Point(centre)
    if region.buffer(EPS).covers(c) and T.covers(c):
        return tuple(map(float, centre))
    inner = T.buffer(-min(0.02, 0.1 * math.sqrt(max(T.area, 1e-9))))
    cand = _area(region.intersection(inner if not inner.is_empty else T))
    if cand.is_empty:
        return None
    q = nearest_points(cand, c)[0]
    return float(q.x), float(q.y)


def _leg(ctx, net, c, w, neck, layer, path, start, end, half):
    """Draw one leg; returns [(pts, width)] pieces or raises _Fail."""
    Ta, ca, _, _ = _end_copper(ctx, start, layer)
    Tb, cb, _, _ = _end_copper(ctx, end, layer)
    path = [tuple(map(float, p)) for p in path] or [ca, cb]
    line = LineString(path) if len(path) > 1 else Point(path[0])
    corridor = shapely.union_all([line.buffer(half, quad_segs=2), Ta.buffer(NECK_REACH + w, quad_segs=2),
                                  Tb.buffer(NECK_REACH + w, quad_segs=2),
                                  LineString([ca, path[0]]).buffer(w, quad_segs=2),
                                  LineString([path[-1], cb]).buffer(w, quad_segs=2)])
    full = ctx.free(layer, net, c, w / 2, corridor)
    s, t = _endpoint(full, Ta, ca), _endpoint(full, Tb, cb)
    if s is not None and t is not None:
        # triangles + funnel first: near-linear in the region's size; the visibility graph only as a fallback
        test = full.buffer(EPS, quad_segs=1)
        shapely.prepare(test)
        r, connected = _cdt_path(full, test, s, t)
        if r is not None:
            return [(r, w)]
        if connected:
            r = _shortest([_Stage(full, 1.0)], s, t)
            if r is not None:
                return [([(x, y) for x, y, _ in r], w)]
    if neck < w - 1e-9:
        stages = []
        full_st = _Stage(full, 1.0)
        fP = np.vstack([np.asarray(p.exterior.coords)[:-1, :2] for p in _polys(full)] or [np.zeros((0, 2))])
        nreg = ctx.free(layer, net, c, neck / 2, corridor)
        zone_a = _area(nreg.intersection(Ta.buffer(NECK_REACH, quad_segs=2)))
        zone_b = _area(nreg.intersection(Tb.buffer(NECK_REACH, quad_segs=2)))
        s = _endpoint(full, Ta, ca)
        if s is None:
            s = _endpoint(zone_a, Ta, ca)
            if s is not None:
                # transition candidates: full-region corners near the pad and the full point nearest the pad
                ext = np.vstack([fP, _nearest(full, ca)])
                ext = ext[shapely.covers(zone_a.buffer(EPS), shapely.points(ext))] if len(ext) else ext
                stages.append(_Stage(zone_a, NECK_COST, ext))
        stages.append(full_st)
        t = _endpoint(full, Tb, cb)
        if t is None:
            t = _endpoint(zone_b, Tb, cb)
            if t is not None:
                near = _nearest(full, cb)
                if len(near):
                    full_st.add(near)
                stages.append(_Stage(zone_b, NECK_COST))
        if s is not None and t is not None:
            if len(stages) == 1:
                r = None   # neither end needs a neck: the full attempt already failed
            elif stages[0] is not full_st and stages[-1] is not full_st and full.is_empty:
                # nothing fits at full width here: one neck stage from a to b if the pads are that close
                both = _area(zone_a.union(zone_b))
                r = _shortest([_Stage(both, NECK_COST)], s, t)
            else:
                r = _shortest(stages, s, t)
            if r is not None:
                return _split_necks(r, stages, full_st, w, neck)
    raise _Fail()


def _split_necks(r, stages, full_st, w, neck):
    """Turn a staged path into (points, width) pieces; the full width reaches along each necked end as far as it
    fits, so the necks are as short as the copper allows."""
    pts = [(x, y) for x, y, _ in r]
    fi = stages.index(full_st) if full_st in stages else -1
    st = [k for _, _, k in r]
    if fi < 0 or fi not in st:
        return [(_clean(pts), neck)]
    first, last = st.index(fi), len(st) - 1 - st[::-1].index(fi)
    pieces = []
    head, tail = pts[:first + 1], pts[last:]
    full_head, full_tail = [pts[first]], [pts[last]]
    if len(head) > 1:
        cov, k = _covered_prefix(head[::-1], full_st.test)
        full_head = cov[::-1]
        if k < len(head):
            pieces.append((head[:len(head) - k] + [cov[-1]], neck))
    middle = full_head + pts[first + 1:last]
    neck_tail = None
    if len(tail) > 1:
        cov, k = _covered_prefix(tail, full_st.test)
        full_tail = cov
        if k < len(tail):
            neck_tail = ([cov[-1]] + tail[k:], neck)
    pieces.append((middle + full_tail, w))
    if neck_tail:
        pieces.append(neck_tail)
    out = []
    for p, wd in pieces:
        p = _clean(p)
        if len(p) >= 2:
            out.append((p, wd))
    return out


def _legs(band, vias, design=None):
    """[(layer, path, start end, end end)] of a band; ends are ('pad', bi, pi) or ('via', x, y, size)."""
    a, b = tuple(band.a), tuple(band.b)
    path = list(band.path)
    if not path and not band.vias and design is not None and a != b:
        # no plan for it: try the straight line on a layer both pads are on
        la = design.pad_layers(design.bodies[a[0]], design.bodies[a[0]].pads[a[1]])
        lb = design.pad_layers(design.bodies[b[0]], design.bodies[b[0]].pads[b[1]])
        common = [ly for ly in design.layers if ly in la and ly in lb]
        if common:
            path = [(common[0], [design.pad_point(*a), design.pad_point(*b)])]
    if a == b:   # plane stub: pad -> via joining a pour
        if not vias or not path:
            raise _Fail()
        v = vias[0]
        return [(path[0][0], path[0][1], ("pad",) + a, ("via", v.x, v.y, v.size))]
    if len(path) != len(vias) + 1:
        raise _Fail()
    out = []
    for k, (layer, pts) in enumerate(path):
        s = ("pad",) + a if k == 0 else ("via", vias[k - 1].x, vias[k - 1].y, vias[k - 1].size)
        e = ("pad",) + b if k == len(path) - 1 else ("via", vias[k].x, vias[k].y, vias[k].size)
        out.append((layer, pts, s, e))
    return out


def _lattice(region, n_max, pitch_min):
    """Grid points inside a region, at most about n_max of them (deterministic)."""
    if region.is_empty:
        return np.zeros((0, 2))
    x0, y0, x1, y1 = region.bounds
    pitch = max(pitch_min, math.sqrt(region.area / max(n_max, 1)))
    xs = np.arange(x0 + pitch / 2, x1, pitch)
    ys = np.arange(y0 + pitch / 2, y1, pitch)
    if not len(xs) or not len(ys):
        c = region.representative_point()
        return np.array([[c.x, c.y]])
    g = np.stack(np.meshgrid(xs, ys), -1).reshape(-1, 2)
    g = g[shapely.covers(region, shapely.points(g))]
    return g


def _hop(ctx, net, c, w, ns, a, b, path_all, half, planned=()):
    """Re-route a whole band over every layer inside a widened region, with via candidates where a via is legal on
    every layer, so it can hop over copper drawn across its way. Returns ([(layer, pts)], [(x, y)]) or raises."""
    d = ctx.d
    ends = []
    for bi, pi in (a, b):
        body = d.bodies[bi]
        pad = body.pads[pi]
        g = body.place(pad.shape)
        ends.append((g if g.is_valid else g.buffer(0), d.pad_point(bi, pi), d.pad_layers(body, pad)))
    (Ta, ca, la), (Tb, cb, lb) = ends
    pts = [tuple(map(float, p)) for p in path_all] or [ca, cb]
    line = LineString([ca] + pts + [cb])
    area = shapely.union_all([line.buffer(half, quad_segs=2), Ta.buffer(NECK_REACH + w, quad_segs=2),
                              Tb.buffer(NECK_REACH + w, quad_segs=2)])
    r = (ns.via_size if ns else 0.6) / 2
    vreg = _via_region(ctx, net, c, r, area, ns.via_drill if ns else 0.3)
    vin = vreg.buffer(-1e-4) if not vreg.is_empty else vreg
    cands = _lattice(vin, HOP_CANDIDATES, max(2 * r, 0.5))
    # where vias are wanted most: right next to each end pad (escape from a boxed-in pad) and along the planned
    # path (over the copper it crosses); the lattice alone is too coarse to find narrow legal spots
    extra = []
    ang = np.linspace(0, 2 * math.pi, 16, endpoint=False)
    ring = np.stack([np.cos(ang), np.sin(ang)], 1)
    for T, cc in ((Ta, ca), (Tb, cb)):
        rad = math.sqrt(max(T.area, 1e-6) / math.pi)
        for k in (1.0, 1.6, 2.4):
            extra.append(np.asarray(cc) + ring * (rad + k * (r + c)))
    pl_ = line.length
    if pl_ > 0:
        extra.append(np.array([line.interpolate(x).coords[0] for x in np.arange(0.25, pl_, 0.5)]).reshape(-1, 2))
    extra = np.vstack(extra)
    if not vin.is_empty and len(extra):
        extra = extra[shapely.covers(vin, shapely.points(extra))]
        cands = np.vstack([cands, extra]) if len(cands) else extra
    stages, s_nodes, t_nodes, cand_nodes = [], [], [], []
    regs = {ly: ctx.free(ly, net, c, w / 2, area) for ly in d.layers}
    pocket_spots = []
    pockets = {}     # end -> [(layer, pocket, has via spots)]
    for ly, reg in regs.items():
        for e, (T, cc, lays) in enumerate(((Ta, ca, la), (Tb, cb, lb))):
            if ly in lays and not reg.is_empty:
                p = _endpoint(reg, T, cc)
                pocket = next((q for q in _polys(reg) if p is not None and q.buffer(EPS).covers(Point(p))), None)
                if pocket is None:
                    continue
                spots = np.zeros((0, 2))
                if pocket.area < POCKET_AREA and not vin.is_empty:
                    # a pad hemmed in by copper drawn earlier: a fine lattice of via spots in its own pocket
                    spots = _lattice(_area(vin.intersection(pocket)), 40, 0.1)
                    if len(spots):
                        pocket_spots.append(spots)
                pockets.setdefault(e, []).append((ly, pocket, pocket.area >= POCKET_AREA or len(spots) > 0))
    # an end whose every pocket is small and holds no via spot can only be joined inside that pocket
    for e in (0, 1):
        if not pockets.get(e):
            raise _Fail()
    for e in (0, 1):
        if not any(ok for _, _, ok in pockets[e]):
            together = any(l1 == l2 and p.equals(q) for l1, p, _ in pockets[e] for l2, q, _ in pockets[1 - e])
            if not together:
                raise _Fail()
    if pocket_spots:
        cands = np.vstack([cands] + pocket_spots) if len(cands) else np.vstack(pocket_spots)
    for ly in d.layers:
        reg = regs[ly]
        if reg.is_empty:
            continue
        # length off the planned layers is priced up: a hop should cross over and come back, not take the other
        # layer's room for a long run that the plan gave to other bands
        dc = getattr(d, "ground_draw_cost", None)          # ground hook: the price of a hop on a plane layer
        cost = ((dc(net, ly) if dc is not None else d.plane_cost if ly in d.plane_layers else 1.0)
                * (1.0 if ly in planned or not planned else OFF_LAYER))
        st = _Stage(reg, cost)
        st.layer = ly
        m = st.covers(cands) if len(cands) else np.zeros(0, bool)
        ids = np.nonzero(m)[0]
        base = st.add(cands[ids]) if len(ids) else len(st.P)
        cand_nodes.append({int(g): base + k for k, g in enumerate(ids)})
        for T, cc, lays, lst in ((Ta, ca, la, s_nodes), (Tb, cb, lb, t_nodes)):
            if ly in lays:
                p = _endpoint(reg, T, cc)
                if p is not None:
                    lst.append((len(stages), st.add(np.array([p], float))))
        stages.append(st)
    if not s_nodes or not t_nodes:
        raise _Fail()
    offs = np.cumsum([0] + [len(st.P) for st in stages])
    N = int(offs[-1])
    S, T = N, N + 1
    rows, cols, wts = [], [], []
    for k, st in enumerate(stages):
        if len(st.P) < 2:
            continue
        lat = np.ones(len(st.P), bool)
        lat[[n for kk, n in s_nodes + t_nodes if kk == k]] = False
        i, j, dd = _visible(st, True, lat, HOP_REACH)
        rows += [i + offs[k], j + offs[k]]
        cols += [j + offs[k], i + offs[k]]
        wts += [dd * st.cost, dd * st.cost]
    # a via joins the same candidate on every pair of layers (through via)
    for g in range(len(cands)):
        on = [(k, cn[g]) for k, cn in enumerate(cand_nodes) if g in cn]
        for x in range(len(on)):
            for y in range(len(on)):
                if x != y:
                    rows.append(np.array([on[x][1] + offs[on[x][0]]]))
                    cols.append(np.array([on[y][1] + offs[on[y][0]]]))
                    wts.append(np.array([HOP_VIA_COST]))
    for k, n in s_nodes:
        rows.append(np.array([S]))
        cols.append(np.array([n + offs[k]]))
        wts.append(np.array([1e-12]))
    for k, n in t_nodes:
        rows.append(np.array([n + offs[k]]))
        cols.append(np.array([T]))
        wts.append(np.array([1e-12]))
    g = coo_matrix((np.concatenate(wts), (np.concatenate(rows), np.concatenate(cols))), shape=(N + 2, N + 2)).tocsr()
    dist, pred = dijkstra(g, directed=True, indices=S, return_predecessors=True)
    if not np.isfinite(dist[T]):
        raise _Fail()
    allP = np.vstack([st.P for st in stages])
    stage_of = np.repeat(np.arange(len(stages)), [len(st.P) for st in stages])
    seq, v = [], pred[T]
    while v >= 0 and v != S:
        seq.append((int(stage_of[v]), float(allP[v, 0]), float(allP[v, 1])))
        v = pred[v]
    seq.reverse()
    legs, vias = [], []
    cur_k, cur = seq[0][0], [seq[0][1:]]
    for k, x, y in seq[1:]:
        if k == cur_k:
            cur.append((x, y))
            continue
        # layer change at a via candidate (several hops at one point collapse into one via)
        if len(cur) > 1:
            legs.append((stages[cur_k].layer, cur))
        if not vias or vias[-1] != (x, y):
            vias.append((x, y))
        cur_k, cur = k, [(x, y)]
    legs.append((stages[cur_k].layer, cur))
    tests = {st.layer: st.test for st in stages}
    legs = [(ly, _clean(_pull(p, tests[ly]))) for ly, p in legs]
    return [(ly, [(p, w)]) for ly, p in legs if len(p) >= 2], vias


def _pull(pts, test):
    """Greedy shortcut of a polyline inside a region: from each kept point jump to the farthest visible one."""
    out, i = [pts[0]], 0
    while i < len(pts) - 1:
        j = len(pts) - 1
        while j > i + 1 and not shapely.covers(test, LineString([pts[i], pts[j]])):
            j -= 1
        out.append(pts[j])
        i = j
    return out


# ---- public API ---------------------------------------------------------------------------------------------

def _band_len(band):
    if band.length:
        return float(band.length)
    return sum(_plen(p) for _, p in band.path)


def realise(design, plan, order=None, corridor=None, fallback=True):
    """Draw every band of `plan` inside its own corridor. See the module docstring. `fallback=False` keeps every
    band to its own corridor (no widening, no hopping)."""
    ctx = _Ctx(design)
    drawn = Drawn()
    bands = list(plan.bands)
    ctx.keep_spokes(bands)

    def width_of(bd):
        ns = design.nets.get(bd.net)
        return float(bd.width) if bd.width and bd.width > 0 else (ns.width if ns else design.min_width)

    if order is None:
        def key(i):
            bd = bands[i]
            ns = design.nets.get(bd.net)
            ten = bd.tension if bd.tension is not None else ns.tension if ns else 1.0
            return (bd.rank, -width_of(bd), -ten, _band_len(bd), i)
        order = sorted(range(len(bands)), key=key)
    else:
        order = [i for i in order if 0 <= i < len(bands)]
    failed, pushes = set(), []

    # vias first: their sites are the planner's decisions and they block every layer
    placed = {}        # (net, x, y) key of the site -> [ViaSite, set of band indices]
    band_vias = {}
    for i in order:
        bd = bands[i]
        if not bd.routed:
            failed.add(i)
            continue
        c = ctx.clr(bd.net)
        vs = []
        try:
            for v in bd.vias:
                k = (bd.net, round(v.x, 4), round(v.y, 4))
                if k in placed:
                    placed[k][1].add(i)
                    vs.append(placed[k][0])
                    continue
                q = _place_via(ctx, v, bd.net, c)
                if q is None:
                    failed.add(i)
                    pushes.append((i, _via_push(ctx, v, bd.net, c)))
                    break
                site = ViaSite(bd.net, q[0], q[1], v.size, v.drill)
                idx = len(ctx.vias.geom)
                ctx.vias.add(Point(q), v.size / 2, bd.net, drill=v.drill)
                ctx.maxhw = max(ctx.maxhw, v.size / 2)
                placed[k] = [site, {i}, idx, "plan"]
                vs.append(site)
        except Exception:
            failed.add(i)
        band_vias[i] = vs

    stages = {}
    # escape rings: a pad whose bands are still to come keeps one track width free around it, so that copper
    # drawn earlier does not box it in (dropped for a band that fits no other way)
    pending = {}
    for i in order:
        if i in failed:
            continue
        for end in {tuple(bands[i].a), tuple(bands[i].b)}:
            pending.setdefault(end, []).append(i)

    ring_phase = [1]

    def update_ring(end):
        left = [width_of(bands[j]) for j in pending.get(end, ())]
        if left:
            # pass 1 keeps a track's width free; pass 2 (free-form detours and hops) room for a via as well
            nsj = design.nets.get(bands[pending[end][0]].net)
            via = (nsj.via_size if nsj else 0.6) + ctx.clr(bands[pending[end][0]].net)
            ctx.reserve[end] = max(left) * RING1 if ring_phase[0] == 1 else max(max(left) * RING1, via * RING2)
            ctx.maxreserve = max(ctx.maxreserve, ctx.reserve[end])
        else:
            ctx.reserve.pop(end, None)

    for end in pending:
        update_ring(end)

    deferred = []

    def schedule():
        # pass 1: every band in its own corridor only; pass 2: the rest with the fallbacks. Detours and hops then
        # come after everything that follows the plan, so they cannot block bands that would have fit.
        for i in order:
            yield i, 1
        ring_phase[0] = 2
        for end in list(ctx.reserve):
            update_ring(end)
        for i in list(deferred):
            yield i, 2

    def settle(i):
        bd = bands[i]
        for end in {tuple(bd.a), tuple(bd.b)}:
            if i in pending.get(end, ()):
                pending[end].remove(i)
            update_ring(end)

    band_copper = {}      # band -> dict(tracks=[(layer, index in ctx.tracks)], vias=[placed keys of its hop vias])
    released = set()      # bands whose planned vias were given up (they hopped)

    def prep(i):
        """The band's drawing parameters, or raise _Fail (with a Push when one can be made)."""
        bd = bands[i]
        ns = design.nets.get(bd.net)
        w = width_of(bd)
        c = ctx.clr(bd.net)
        P = dict(i=i, bd=bd, net=bd.net, ns=ns, w=w, c=c,
                 neck=min(w, ns.neck) if ns and ns.neck > 0 else w,
                 half=corridor if corridor is not None else max(1.5, 4 * (w + c)))
        P["legs"] = _legs(bd, band_vias.get(i, []), design)
        for layer, _p, _s, _e in P["legs"]:
            if layer not in ctx.fixed:
                raise _Fail()
        return P

    def cascade(P, tries, grows):
        """1 own corridor, 2 the same legs in a wider corridor, 3 a hop over drawn copper across layers."""
        bd, net, c, w = P["bd"], P["net"], P["c"], P["w"]
        if P["i"] not in released:
            for st_name, hw_ in tries:
                try:
                    return ([(ly, _leg(ctx, net, c, w, P["neck"], ly, p_, s_, e_, hw_)) for ly, p_, s_, e_ in P["legs"]],
                            [], st_name)
                except Exception:
                    pass
        if bd.a != bd.b:
            for grow in grows:
                try:
                    pcs, vs = _hop(ctx, net, c, w, P["ns"], tuple(bd.a), tuple(bd.b),
                                   [p for _, pts in bd.path for p in pts], P["half"] * grow,
                                   planned={ly for ly, _ in bd.path})
                    return pcs, vs, "hopped"
                except Exception:
                    pass
        return None, [], None

    def full_cascade(P):
        h = P["half"]
        return cascade(P, (("corridor", h), ("widened", h * WIDEN)), HOP_GROW)

    def commit(P, pieces, new_vias, stage):
        i, net, ns = P["i"], P["net"], P["ns"]
        stages[i] = stage
        rec = band_copper[i] = dict(tracks=[], vias=[])
        if stage == "hopped" and i not in released:
            # the planned vias of this band are not used: release them
            released.add(i)
            for site in band_vias.get(i, []):
                for key, val in list(placed.items()):
                    if val[0] is site:
                        val[1].discard(i)
                        if not val[1]:
                            ctx.vias.remove(val[2])
                            del placed[key]
        r = (ns.via_size if ns else 0.6) / 2
        for x, y in new_vias:
            site = ViaSite(net, x, y, 2 * r, ns.via_drill if ns else 0.3)
            k = (net, round(x, 4), round(y, 4), "hop", i)
            placed[k] = [site, {i}, len(ctx.vias.geom), "hop"]
            ctx.vias.add(Point(x, y), r, net, drill=site.drill)
            ctx.maxhw = max(ctx.maxhw, r)
            rec["vias"].append(k)
        for layer, parts in pieces:
            for pts, wd in parts:
                pts = _clean(pts)
                for a, b in zip(pts[:-1], pts[1:]):
                    drawn.tracks.append({"net": net, "layer": layer, "a": [a[0], a[1]], "b": [b[0], b[1]],
                                         "width": wd, "band": i})
                    rec["tracks"].append((layer, len(ctx.tracks[layer].geom)))
                    ctx.tracks[layer].add(LineString([a, b]), wd / 2, net, (a, b))
                    ctx.maxhw = max(ctx.maxhw, wd / 2)

    def uncommit(j):
        rec = band_copper.pop(j)
        for layer, k in rec["tracks"]:
            ctx.tracks[layer].remove(k)
        drawn.tracks[:] = [t for t in drawn.tracks if t.get("band") != j]
        for key in rec["vias"]:
            val = placed.pop(key, None)
            if val is not None:
                ctx.vias.remove(val[2])
        stages.pop(j, None)

    for i, phase in schedule():
        if i in failed:
            continue
        bd = bands[i]
        if phase == 2 or not fallback:
            settle(i)
        try:
            P = prep(i)
        except _Fail as f:
            failed.add(i)
            if f.push is not None:
                pushes.append((i, f.push))
            continue
        except Exception:
            failed.add(i)
            continue
        half = P["half"]
        if fallback and phase == 1:
            # its own pads are its own net: no ring needed against itself while it draws
            saved = {e: ctx.reserve.pop(e) for e in {tuple(bd.a), tuple(bd.b)} if e in ctx.reserve}
            ctx.reserving = True
            pieces, new_vias, stage = cascade(P, (("corridor", half),), ())
            ctx.reserving = False
            ctx.reserve.update(saved)
            if pieces is None:
                deferred.append(i)
                continue
            settle(i)
        elif fallback:
            ctx.reserving = True
            pieces, new_vias, stage = full_cascade(P)
            ctx.reserving = False
            if pieces is None and _rings_near(ctx, design, bd, half * HOP_GROW[-1]):
                # the escape rings may be what blocks it: once more without them
                pieces, new_vias, stage = cascade(P, (("widened", half * WIDEN),), HOP_GROW[-1:])
        else:
            pieces, new_vias, stage = cascade(P, (("corridor", half),), ())
        if pieces is None:
            failed.add(i)
            try:
                push = _first_choke(ctx, P["legs"], P["net"], P["c"], P["w"], half)
            except Exception:
                push = None
            if push is not None:
                pushes.append((i, push))
            continue
        commit(P, pieces, new_vias, stage)

    # 4 limited rip-up of this call's own copper: a band that still fails may take the place of one or two drawn
    # bands whose copper lies in its corridor, if all of them can then be drawn again; else nothing changes
    drawn.ripped = 0
    if fallback:
        tried = 0
        for i in sorted(failed, key=order.index if len(order) == len(bands) else (lambda x: x)):
            if i in band_copper or not bands[i].routed or tried >= RIP_MAX:
                continue
            tried += 1
            try:
                P = prep(i)
            except Exception:
                continue
            cands = _blockers(ctx, bands, band_copper, P, design)
            trials = [(j,) for j in cands[:RIP_CANDIDATES]]
            trials += [(j, k) for x, j in enumerate(cands[:RIP_CANDIDATES]) for k in cands[x + 1:RIP_CANDIDATES]]
            for S in trials:
                snap = _snapshot(ctx, drawn, placed, stages, band_copper, released)
                for j in S:
                    uncommit(j)
                ok = False
                # the failed band gets the freed room in its own (widened) corridor; hops were tried already
                h = P["half"]
                pieces, new_vias, stage = cascade(P, (("corridor", h), ("widened", h * WIDEN)), RIP_HOP)
                if pieces is not None:
                    commit(P, pieces, new_vias, "ripped")
                    ok = True
                    for j in S:
                        Pj = prep(j)
                        pj, vj, sj = full_cascade(Pj)
                        if pj is None:
                            ok = False
                            break
                        commit(Pj, pj, vj, sj)
                if ok:
                    failed.discard(i)
                    drawn.ripped += 1
                    break
                _restore(snap, ctx, drawn, placed, stages, band_copper, released)
    pushes = [p for i, p in pushes if i in failed]      # a band recovered by rip-up has no choke

    # a failed band's vias blocked others while drawing (conservative) but are not emitted: no partial copper
    drawn.via_bands, drawn.via_origin = [], []
    for val in placed.values():
        users = sorted(val[1] - failed)
        if users:
            drawn.vias.append(val[0])
            drawn.via_bands.append(users[0])
            drawn.via_origin.append(val[3])
    drawn.failed = sorted(failed)
    drawn.pushes = pushes
    drawn.stages = stages
    drawn.stitch = None
    drawn.ground = None
    hook = getattr(design, "ground_drawn", None)       # ground hook: return vias beside hot vias
    if hook is not None and fallback:
        try:
            drawn.ground = hook(ctx, design, drawn)
        except Exception as e:      # a repair: never lose the drawing over it
            drawn.ground = dict(error=f"{type(e).__name__}: {e}")
    if fallback and getattr(design, "pours", None):
        try:
            drawn.stitch = _stitch(ctx, design, drawn)
        except Exception as e:      # stitching is a repair: never lose the drawing over it
            drawn.stitch = dict(error=f"{type(e).__name__}: {e}")
    return drawn


def _blockers(ctx, bands, band_copper, P, design):
    """Drawn bands of other nets with the most copper inside a failed band's corridor (its planned layers)."""
    bd = P["bd"]
    pts = [p for _, ps in bd.path for p in ps]
    if len(pts) < 2:
        return []
    area = LineString(pts).buffer(P["half"])
    lays = {ly for ly, _ in bd.path}
    score = {}
    for j, rec in band_copper.items():
        if bands[j].net == bd.net:
            continue
        L = 0.0
        for ly, k in rec["tracks"]:
            if ly in lays:
                g = ctx.tracks[ly].geom[k]
                if g.intersects(area):
                    L += g.intersection(area).length
        if L > 0:
            score[j] = L
    return sorted(score, key=lambda j: (-score[j], j))


def _snapshot(ctx, drawn, placed, stages, band_copper, released):
    def dyn(d):
        return (list(d.geom), list(d.hw), list(d.net), list(d.seg), list(d.drill), d._b.copy(), dict(d.cache))
    return dict(tracks={ly: dyn(d) for ly, d in ctx.tracks.items()}, vias=dyn(ctx.vias), maxhw=ctx.maxhw,
                drawn=list(drawn.tracks), placed={k: [v[0], set(v[1]), v[2], v[3]] for k, v in placed.items()},
                stages=dict(stages), copper={k: dict(tracks=list(v["tracks"]), vias=list(v["vias"]))
                                             for k, v in band_copper.items()}, released=set(released))


def _restore(snap, ctx, drawn, placed, stages, band_copper, released):
    def dyn(d, t):
        d.geom, d.hw, d.net, d.seg, d.drill, d._b, d.cache = list(t[0]), list(t[1]), list(t[2]), list(t[3]), \
            list(t[4]), t[5].copy(), dict(t[6])
    for ly, t in snap["tracks"].items():
        dyn(ctx.tracks[ly], t)
    dyn(ctx.vias, snap["vias"])
    ctx.maxhw = snap["maxhw"]
    drawn.tracks[:] = snap["drawn"]
    placed.clear()
    placed.update({k: [v[0], set(v[1]), v[2], v[3]] for k, v in snap["placed"].items()})
    stages.clear()
    stages.update(snap["stages"])
    band_copper.clear()
    band_copper.update({k: dict(tracks=list(v["tracks"]), vias=list(v["vias"])) for k, v in snap["copper"].items()})
    released.clear()
    released.update(snap["released"])


def _rings_near(ctx, design, bd, reach):
    """True when an escape ring lies within reach of the band's planned path (else dropping rings cannot help)."""
    pts = [p for _, ps in bd.path for p in ps]
    if not ctx.reserve or len(pts) < 2:
        return bool(ctx.reserve)
    line = LineString(pts)
    for (bi, pi) in ctx.reserve:
        try:
            if line.distance(Point(design.pad_point(bi, pi))) <= reach:
                return True
        except Exception:
            return True
    return False


def _first_choke(ctx, legs, net, c, w, half):
    """Choke Push of the first leg that does not fit its own corridor."""
    for layer, path, s_, e_ in legs:
        if len(path) < 2:
            continue
        full = ctx.free(layer, net, c, w / 2, LineString(path).buffer(half))
        test = full.buffer(EPS) if not full.is_empty else full
        if test.is_empty or not test.covers(LineString(path)):
            return _choke(ctx, layer, net, c, w, path, full, half)
    layer, path = legs[0][0], legs[0][1]
    return _choke(ctx, layer, net, c, w, path, Polygon(), half) if len(path) else None


def check(design, drawn):
    """Exact legality of drawn copper: [(kind, net a, net b, (x, y), shortfall mm)], with CHECK_SLACK over every
    clearance (pad arcs are inscribed polygons, KiCad's are true arcs). Kinds: clearance (different nets too close),
    hole_clearance (copper to another net's hole), hole_to_hole (a drawn via's hole), edge, keepout, dangling (a
    track end on no copper of its net), starved (a pour-served pad of another net left with fewer than 2 free
    thermal spokes by drawn copper)."""
    rules = _Rules(design)
    hr = _hole_rules(design)
    out, seen = [], set()

    def emit(kind, na, nb, pt, short):
        k = (kind, min(na, nb), max(na, nb), round(pt[0], 3), round(pt[1], 3))
        if k not in seen:
            seen.add(k)
            out.append((kind, na, nb, (float(pt[0]), float(pt[1])), float(short)))

    via_geoms = [(Point(v.x, v.y), v.size / 2, v.net) for v in drawn.vias]
    outline = design.outline if design.outline.is_valid else design.outline.buffer(0)
    bnd = outline.boundary
    for li, layer in enumerate(design.layers):
        geoms, hw, net, kind = [], [], [], []
        for g, n, _, _ in design.copper_on(layer):
            geoms.append(g)
            hw.append(0.0)
            net.append(n)
            kind.append("pad")
        for t in drawn.tracks:
            if t["layer"] == layer:
                a, b = tuple(t["a"]), tuple(t["b"])
                geoms.append(LineString([a, b]) if a != b else Point(a))
                hw.append(t["width"] / 2)
                net.append(t["net"])
                kind.append("track")
        for g, r, n in via_geoms:
            geoms.append(g)
            hw.append(r)
            net.append(n)
            kind.append("via")
        if not geoms:
            continue
        tree = shapely.STRtree(geoms)
        dmax = 2 * max(hw) + rules.maxclr
        ii, jj = tree.query(geoms, predicate="dwithin", distance=dmax)
        for i, j in zip(ii, jj):
            if i >= j or net[i] == net[j] and net[i]:
                continue
            if kind[i] == "pad" and kind[j] == "pad":
                continue
            if kind[i] == "via" and kind[j] == "via" and li > 0:
                continue
            need = rules.pair(net[i], net[j])
            d = geoms[i].distance(geoms[j]) - hw[i] - hw[j]
            if d < need + CHECK_SLACK - 1e-9:
                sl = shapely.shortest_line(geoms[i], geoms[j])
                c = np.asarray(sl.coords).mean(0) if sl is not None and not sl.is_empty else (0, 0)
                emit("clearance", net[i], net[j], c, need + CHECK_SLACK - d)
        for i in range(len(geoms)):
            if kind[i] == "pad":
                continue
            g = geoms[i]
            d = g.distance(bnd) - hw[i]
            if not outline.covers(g):
                emit("edge", net[i], "", np.asarray(g.centroid.coords)[0], hr["edge"] + max(d, 0) + hw[i])
            elif d < hr["edge"] + CHECK_SLACK - 1e-9:
                emit("edge", net[i], "", np.asarray(g.centroid.coords)[0], hr["edge"] + CHECK_SLACK - d)
            for k in design.keepouts:
                try:
                    poly, lays, kinds = k
                except Exception:
                    continue
                if layer not in lays and "*" not in lays:
                    continue
                if ("tracks" if kind[i] == "track" else "vias") not in kinds:
                    continue
                if g.distance(poly) < hw[i] - 1e-6:
                    emit("keepout", net[i], "", np.asarray(g.centroid.coords)[0], hw[i] - g.distance(poly))
        # dangling track ends: not shared with another same-net track or via, and not on same-net copper
        ends = {}
        for i in range(len(geoms)):
            if kind[i] != "track":
                continue
            cs = np.asarray(geoms[i].coords)
            for p in (cs[0], cs[-1]):
                ends.setdefault((net[i], round(p[0], 5), round(p[1], 5)), []).append(i)
        pads = {}
        for i in range(len(geoms)):
            if kind[i] in ("pad", "via"):
                pads.setdefault(net[i], []).append(geoms[i] if kind[i] == "pad" else geoms[i].buffer(hw[i], 16))
        tracks_by_net = {}
        for i in range(len(geoms)):
            if kind[i] == "track":
                tracks_by_net.setdefault(net[i], []).append(i)
        for (n, x, y), users in ends.items():
            if len(users) > 1:
                continue
            p = Point(x, y)
            if any(g.buffer(1e-5).covers(p) for g in pads.get(n, [])):
                continue
            if any(j != users[0] and geoms[j].distance(p) < 1e-5 for j in tracks_by_net.get(n, [])):
                continue
            if any(pn == n and pl == layer and pg.covers(p) for pn, pl, pg in getattr(design, "pours", []) or []):
                continue                  # a stitch into the net's own pour
            dd = min([g.distance(p) for g in pads.get(n, [])] or [0.0])
            emit("dangling", n, "", (x, y), dd)
    _check_holes(design, drawn, hr, emit)
    _check_spokes(design, drawn, rules, emit)
    return out


def _check_holes(design, drawn, hr, emit):
    """Drawn copper to other nets' holes (pads and drawn vias), and drawn via holes to every other hole."""
    holes = _Holes(design)
    vias = list(drawn.vias)
    items = [(LineString([tuple(t["a"]), tuple(t["b"])]) if tuple(t["a"]) != tuple(t["b"]) else Point(t["a"]),
              t["width"] / 2, t["net"], 0.0) for t in drawn.tracks]
    items += [(Point(v.x, v.y), v.size / 2, v.net, v.drill / 2) for v in vias]
    for g, r, n, hole in items:
        b = g.bounds
        c = ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
        reach = math.hypot(b[2] - b[0], b[3] - b[1]) / 2 + r + max(hr.values()) + holes.maxr + 1.0
        for k in (holes.tree.query_ball_point(c, reach) if holes.tree is not None else []):
            x, y = holes.xy[k]
            hn = holes.net[k]
            dist = g.distance(Point(x, y))
            if hn != n or not hn:
                need = hr["pth"] if hn else hr["npth"]
                if need > 0 and dist - holes.r[k] - r < need + CHECK_SLACK - 1e-9:
                    emit("hole_clearance", n, hn, (x, y), need + CHECK_SLACK - (dist - holes.r[k] - r))
            if hole > 0 and hr["h2h_pad"] > 0 and dist - holes.r[k] - hole < hr["h2h_pad"] + CHECK_SLACK - 1e-9:
                emit("hole_to_hole", n, hn, (x, y), hr["h2h_pad"] + CHECK_SLACK - (dist - holes.r[k] - hole))
        for j, v in enumerate(vias):
            if math.hypot(v.x - c[0], v.y - c[1]) > reach:
                continue
            dist = g.distance(Point(v.x, v.y))
            if dist < 1e-9 and v.net == n:
                continue                  # the item itself, or a track ending on its own via
            if v.net != n and hr["via"] > 0 and dist - v.drill / 2 - r < hr["via"] + CHECK_SLACK - 1e-9:
                emit("hole_clearance", n, v.net, (v.x, v.y), hr["via"] + CHECK_SLACK - (dist - v.drill / 2 - r))
            if hole > 0 and hr["h2h_via"] > 0 and dist > 1e-9 and \
                    dist - v.drill / 2 - hole < hr["h2h_via"] + CHECK_SLACK - 1e-9:
                emit("hole_to_hole", n, v.net, (v.x, v.y), hr["h2h_via"] + CHECK_SLACK - (dist - v.drill / 2 - hole))


def _check_spokes(design, drawn, rules, emit):
    """Pour-served pads left with fewer than two free thermal spokes by copper of other nets (fixed and drawn)."""
    spokes = _spokes(design)
    if not any(spokes.values()):
        return
    _fixed_spoke_blocks(design, spokes, rules)      # KiCad counts neighbours' copper as well
    _drawn_spoke_blocks(design, spokes, rules, drawn)
    for entries in spokes.values():
        for e in entries:
            if len(e["blocked"]) >= 3:
                emit("starved", e["net"], "", e["centre"], float(len(e["blocked"])))


# ---- pours: the fill KiCad would make, its connected groups, stitching -----------------------------------------

class _UF:
    def __init__(self):
        self.p = {}

    def find(self, a):
        self.p.setdefault(a, a)
        while self.p[a] != a:
            self.p[a] = self.p[self.p[a]]
            a = self.p[a]
        return a

    def join(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[max(ra, rb)] = min(ra, rb)


def _pour_fill(design, rules, net, layer, poly, tracks, vias, holes, hr):
    """The pour of `net` on `layer` as KiCad fills it: minus other nets' copper and holes grown by the pour's
    clearance, minus the edge band, minus pieces narrower than the pour's minimum thickness. [Polygon]."""
    pr = (getattr(design, "pour_rules", None) or {}).get((net, layer)) or {}
    pc = float(pr.get("clearance", 0.0) or 0.0)
    mt = float(pr.get("min_thickness", 0.0) or 0.0)
    edge = max(design.edge_clearance, hr["edge"])
    area = poly.intersection(design.outline.buffer(-edge, join_style="mitre", mitre_limit=1.0))
    if area.is_empty:
        return []
    parts = []
    for g, n, _, _ in design.copper_on(layer):
        if n != net or not n:
            if g.distance(area) < pc + rules.maxclr + 1.0:
                parts.append(_grow(g, max(pc, rules.pair(net, n))))
    for t in tracks:
        if t["layer"] == layer and t["net"] != net:
            a, b = tuple(t["a"]), tuple(t["b"])
            parts.append(_grow_segment(a, b, t["width"] / 2 + max(pc, rules.pair(net, t["net"]))))
    for v in vias:
        if v.net != net:
            parts.append(_disc(v.x, v.y, v.size / 2 + max(pc, rules.pair(net, v.net))))
    for k in range(len(holes.r)):
        if holes.net[k] != net or not holes.net[k]:
            x, y = holes.xy[k]
            parts.append(_disc(x, y, holes.r[k] + max(pc, hr["pth"] if holes.net[k] else hr["npth"])))
    fill = area.difference(shapely.union_all(parts)) if parts else area
    if mt > 0:
        fill = fill.buffer(-mt / 2 + 1e-6, join_style="mitre", mitre_limit=1.0).buffer(mt / 2 - 1e-6,
                                                                                       join_style="mitre",
                                                                                       mitre_limit=1.0)
    return [p for p in _polys(fill) if p.area > 1e-6]


def _pour_groups(design, drawn, rules=None):
    """Connectivity of every pour net after drawing: {net: dict(pieces={(layer, i): Polygon}, group=find(node),
    main=root, pads=[(body, pad, root)], starved=[(body, pad, layer, spokes reaching the main group)])}.

    Nodes: fill pieces, the net's pads (a through pad joins its layers), its drawn tracks and vias. Edges: copper
    touching copper; a track or via over a fill piece; a pad to a piece through a free thermal spoke that lands
    in it. The main group is the one with the most fill area."""
    rules = rules or _Rules(design)
    hr = _hole_rules(design)
    holes = _Holes(design)
    pours = {}
    for n, ly, g in getattr(design, "pours", []) or []:
        if ly in design.layers:
            pours.setdefault(n, {}).setdefault(ly, []).append(g)
    spokes = _spokes(design)
    _fixed_spoke_blocks(design, spokes, rules)
    _drawn_spoke_blocks(design, spokes, rules, drawn)
    out = {}
    for net, by_layer in pours.items():
        uf = _UF()
        pieces = {}
        for ly, gs in by_layer.items():
            for i, p in enumerate(_pour_fill(design, rules, net, ly, shapely.union_all(gs), drawn.tracks,
                                             drawn.vias, holes, hr)):
                pieces[("piece", ly, i)] = p
        ptree = {}
        for ly in by_layer:
            keys = [k for k in pieces if k[1] == ly]
            ptree[ly] = (shapely.STRtree([pieces[k] for k in keys]), keys) if keys else None

        def touching(ly, geom, d=1e-6):
            """Fill pieces that geom overlaps enough for the fill to connect (a graze at the edge is not)."""
            t = ptree.get(ly)
            if t is None:
                return []
            tree, keys = t
            mt = float(((getattr(design, "pour_rules", None) or {}).get((net, ly)) or {}).get("min_thickness") or 0.1)
            out = []
            for j in tree.query(geom, predicate="intersects"):
                k = keys[int(j)]
                if geom.intersection(pieces[k]).area >= 0.5 * mt * mt:
                    out.append(k)
            return out

        conn = (getattr(design, "pour_rules", None) or {})
        # copper of the net
        cu = []      # (node, layer or None for all, geometry incl. width)
        for bi, b in enumerate(design.bodies):
            for pi, p in enumerate(b.pads):
                if p.net == net:
                    g = b.place(p.shape)
                    for ly in design.pad_layers(b, p):
                        cu.append((("pad", bi, pi), ly, g))
            for k, c in enumerate(b.copper):        # module copper (and part-attached ground vias) is net copper
                if c.net == net:
                    g = b.place(c.shape)
                    for ly in design.pad_layers(b, c):
                        cu.append((("copper", bi, k), ly, g))
        for k, t in enumerate(drawn.tracks):
            if t["net"] == net:
                a, b = tuple(t["a"]), tuple(t["b"])
                g = (LineString([a, b]) if a != b else Point(a)).buffer(t["width"] / 2, quad_segs=4)
                cu.append((("track", k), t["layer"], g))
        for k, v in enumerate(drawn.vias):
            if v.net == net:
                for ly in design.layers:
                    cu.append((("via", k), ly, Point(v.x, v.y).buffer(v.size / 2, quad_segs=4)))
        for node, _, _ in cu:
            uf.find(node)
        for k in pieces:
            uf.find(k)
        # copper to copper (same layer)
        for ly in design.layers:
            items = [(node, g) for node, l2, g in cu if l2 == ly]
            if not items:
                continue
            tree = shapely.STRtree([g for _, g in items])
            ii, jj = tree.query([g for _, g in items], predicate="intersects")
            for i, j in zip(ii, jj):
                if i < j:
                    uf.join(items[i][0], items[j][0])
        # tracks and vias over the fill; pads through spokes (or solid)
        starved = []
        for node, ly, g in cu:
            if ly not in by_layer:
                continue
            if node[0] != "pad":
                for k in touching(ly, g):
                    uf.join(node, k)
                continue
            mode = str((conn.get((net, ly)) or {}).get("connect") or "thermal").lower()
            if "solid" in mode or "full" in mode or "yes" in mode:
                for k in touching(ly, g):
                    uf.join(node, k)
                continue
            e = next((e for e in spokes.get(ly, []) if math.hypot(e["centre"][0] - g.centroid.x,
                                                                   e["centre"][1] - g.centroid.y) < 1e-6), None)
            if e is None:
                for k in touching(ly, g):
                    uf.join(node, k)
                continue
            reach = []
            for s in range(4):
                if s in e["blocked"]:
                    continue
                for k in touching(ly, e["rects"][s], 0.0):
                    uf.join(node, k)
                    reach.append((s, k))
            e["reach"] = reach
            starved.append((node, ly, e))
        area = {}
        for k, p in pieces.items():
            r = uf.find(k)
            area[r] = area.get(r, 0.0) + p.area
        main = max(area, key=area.get) if area else None
        pads = [(node[1], node[2], uf.find(node)) for node, _, _ in cu if node[0] == "pad"]
        st = []
        for node, ly, e in starved:
            ok = sum(1 for s, k in e["reach"] if uf.find(k) == main)
            if ok < 2:
                st.append((node[1], node[2], ly, ok))
        out[net] = dict(pieces=pieces, uf=uf, main=main, pads=sorted(set(pads)), starved=st, copper=cu)
    return out


def _drawn_spoke_blocks(design, spokes, rules, drawn):
    """Add the spokes drawn copper of other nets blocks to e['blocked']."""
    for ly, entries in spokes.items():
        if not entries:
            continue
        rects = [r for e in entries for r in e["rects"]]
        idx = [(e, k) for e in entries for k in range(4)]
        tree = shapely.STRtree(rects)
        items = [(LineString([tuple(t["a"]), tuple(t["b"])]) if tuple(t["a"]) != tuple(t["b"]) else Point(t["a"]),
                  t["width"] / 2, t["net"]) for t in drawn.tracks if t["layer"] == ly]
        items += [(Point(v.x, v.y), v.size / 2, v.net) for v in drawn.vias]
        for g, r, n in items:
            for j in tree.query(g, predicate="dwithin", distance=r + rules.maxclr + 1.0):
                e, k = idx[int(j)]
                if e["net"] != n and g.distance(e["rects"][k]) - r < max(e["clr"], rules.pair(n, e["net"])):
                    e["blocked"].add(k)


def _islands(groups):
    """[(net, root, [(body, pad)], [piece keys])] of every group holding pads of the net but not the main one."""
    out = []
    for net in sorted(groups):
        g = groups[net]
        if g["main"] is None:
            continue
        by = {}
        for bi, pi, r in g["pads"]:
            if r != g["main"]:
                by.setdefault(r, set()).add((bi, pi))
        for r in sorted(by, key=str):
            pieces = sorted((k for k in g["pieces"] if g["uf"].find(k) == r), key=str)
            out.append((net, r, sorted(by[r]), pieces))
    return out


def _stitch(ctx, design, drawn, rounds=3):
    """Join every island of a pour net (pads whose fill piece, or the pad itself, is cut off from the net's main
    fill group) to the main group: a via where the island's fill and the main fill of another layer overlap and a
    via is legal on every layer; else a short track from an island pad into the main fill on its layer, or to a
    legal via inside the main fill of another layer. Returns {islands_before, islands_after, vias, tracks}."""
    rep = dict(islands_before=None, islands_after=0, vias=0, tracks=0)
    for _ in range(rounds):
        groups = _pour_groups(design, drawn, ctx)
        isl = _islands(groups)
        if rep["islands_before"] is None:
            rep["islands_before"] = len(isl)
        rep["islands_after"] = len(isl)
        if not isl:
            break
        progress = False
        for net, root, pads, pieces in isl:
            g = groups[net]
            ns = design.nets.get(net)
            r = (ns.via_size if ns else 0.6) / 2
            drill = ns.via_drill if ns else 0.3
            w = ns.width if ns else design.min_width
            neck = min(w, max(ns.neck, design.min_width)) if ns and ns.neck > 0 else w
            c = ctx.clr(net)
            main = {k: p for k, p in g["pieces"].items() if g["uf"].find(k) == g["main"]}
            done = False
            # A: a via joining an island piece to the main fill of another layer
            for k in pieces:
                if done:
                    break
                P = g["pieces"][k]
                for mk, M in main.items():
                    if mk[1] == k[1]:
                        continue
                    ov = _area(P.intersection(M))
                    if ov.is_empty:
                        continue
                    vr = _via_region(ctx, net, c, r, ov, drill)
                    if vr.is_empty:
                        continue
                    best = max(_polys(vr), key=lambda q: q.area).representative_point()
                    _add_stitch_via(ctx, drawn, net, best.x, best.y, 2 * r, drill)
                    rep["vias"] += 1
                    done = True
                    break
            # B: a short track from an island pad, inside the pocket it can reach, to the main group: its fill or
            # copper on the pad's layer, or a legal via spot over the main group on another layer
            main_cu = [(ly, gg) for node, ly, gg in g["copper"] if g["uf"].find(node) == g["main"]]
            for bi, pi in pads:
                if done:
                    break
                body = design.bodies[bi]
                pad = body.pads[pi]
                pc = design.pad_point(bi, pi)
                T = body.place(pad.shape)
                best = None
                for ly in design.pad_layers(body, pad):
                    if ly not in ctx.fixed:
                        continue
                    near = Point(pc).buffer(STITCH_REACH)
                    reg = ctx.free(ly, net, c, neck / 2, near)
                    e = _endpoint(reg, T, pc)
                    pocket = next((q for q in _polys(reg) if e is not None and q.buffer(EPS).covers(Point(e))), None)
                    if pocket is None:
                        continue
                    cand = []
                    # same layer: main fill or main copper inside the pocket
                    # a track end must sit well inside the fill to join it (a graze does not)
                    mt = float(((getattr(design, "pour_rules", None) or {}).get((net, ly)) or {})
                               .get("min_thickness") or 0.1)
                    same = [M.buffer(-(neck / 2 + mt + 0.05)) for mk, M in main.items() if mk[1] == ly] + \
                           [gg.buffer(-0.01) for l2, gg in main_cu if l2 == ly]
                    for M in same:
                        tgt = _area(M.intersection(pocket))
                        if not tgt.is_empty:
                            q = nearest_points(tgt, Point(pc))[0]
                            cand.append((q.distance(Point(pc)), q.x, q.y, None))
                    # other layers: a via inside the pocket over main fill or main copper there
                    for l2 in design.layers:
                        if l2 == ly:
                            continue
                        other = [M for mk, M in main.items() if mk[1] == l2] + \
                                [gg.buffer(-0.01) for l3, gg in main_cu if l3 == l2]
                        over = _area(shapely.union_all([_area(M.intersection(pocket)) for M in other]) if other
                                     else Polygon())
                        if over.is_empty:
                            continue
                        vr = _via_region(ctx, net, c, r, over, drill)
                        pts = _lattice(vr, 40, 0.15)
                        for x, y in pts:
                            cand.append((math.hypot(x - pc[0], y - pc[1]) + HOP_VIA_COST, float(x), float(y), l2))
                    cand.sort()
                    for _, x, y, via_layer in cand[:6]:
                        end = ("via", x, y, 2 * r if via_layer else 0.02)
                        pieces_ = None
                        # full width where it fits, else all at the neck width: a stitch only has to connect, and
                        # plane nets ask for wide copper that does not pass where a pocket is narrow
                        for sw in (w, neck):
                            try:
                                pieces_ = _leg(ctx, net, c, sw, neck, ly, [pc, (x, y)], ("pad", bi, pi), end,
                                               STITCH_REACH)
                                break
                            except Exception:
                                pass
                        if pieces_ is None:
                            continue
                        L = sum(_plen(p) for p, _ in pieces_) + (HOP_VIA_COST if via_layer else 0.0)
                        if best is None or L < best[0]:
                            best = (L, ly, pieces_, (x, y) if via_layer else None)
                        break
                if best is not None:
                    _, ly, pieces_, via = best
                    if via is not None:
                        _add_stitch_via(ctx, drawn, net, via[0], via[1], 2 * r, drill)
                        rep["vias"] += 1
                    for pts, wd in pieces_:
                        pts = _clean(pts)
                        for a, b in zip(pts[:-1], pts[1:]):
                            drawn.tracks.append({"net": net, "layer": ly, "a": [a[0], a[1]], "b": [b[0], b[1]],
                                                 "width": wd, "band": -1})
                            ctx.tracks[ly].add(LineString([a, b]), wd / 2, net, (a, b))
                            rep["tracks"] += 1
                    done = True
            progress |= done
        if not progress:
            break
    return rep


def _add_stitch_via(ctx, drawn, net, x, y, size, drill):
    drawn.vias.append(ViaSite(net, float(x), float(y), size, drill))
    drawn.via_bands.append(-1)
    drawn.via_origin.append("stitch")
    ctx.vias.add(Point(x, y), size / 2, net, drill=drill)
    ctx.maxhw = max(ctx.maxhw, size / 2)


def pour_report(design, drawn):
    """{net: {'pads': n, 'island_pads': [(body, pad)], 'starved': [(body, pad, layer, spokes to main)]}}."""
    out = {}
    for net, g in _pour_groups(design, drawn).items():
        isl = [(bi, pi) for bi, pi, r in g["pads"] if r != g["main"]]
        out[net] = dict(pads=len({(bi, pi) for bi, pi, _ in g["pads"]}), island_pads=sorted(set(isl)),
                        starved=g["starved"])
    return out


def check_summary(design, drawn):
    """{kind: count} of check(design, drawn), for the driver's log."""
    out = {}
    for k in check(design, drawn):
        out[k[0]] = out.get(k[0], 0) + 1
    return out



def stats(drawn, plan):
    """Drawn/failed counts, length per layer, vias, necked length, drawn over planned taut length."""
    bands = list(plan.bands)
    failed = set(drawn.failed)
    per_layer, per_band, necked = {}, {}, 0.0
    for t in drawn.tracks:
        L = math.hypot(t["b"][0] - t["a"][0], t["b"][1] - t["a"][1])
        per_layer[t["layer"]] = per_layer.get(t["layer"], 0.0) + L
        bi = t.get("band")
        if bi is not None:
            per_band[bi] = per_band.get(bi, 0.0) + L
            if 0 <= bi < len(bands) and bands[bi].width and t["width"] < bands[bi].width - 1e-9:
                necked += L
    planned = sum(_band_len(bands[i]) for i in per_band if 0 <= i < len(bands))
    drawn_len = sum(per_band.values())
    stage_counts = {"corridor": 0, "widened": 0, "hopped": 0, "failed": len(failed)}
    for st in getattr(drawn, "stages", {}).values():
        stage_counts[st] = stage_counts.get(st, 0) + 1
    added = sum(1 for o in getattr(drawn, "via_origin", []) if o == "hop")
    stitch_vias = sum(1 for o in getattr(drawn, "via_origin", []) if o == "stitch")
    return {"bands": len(bands), "drawn": len(bands) - len(failed), "failed": len(failed),
            "stages": stage_counts, "added_vias": added, "stitch_vias": stitch_vias,
            "ripped": getattr(drawn, "ripped", 0), "stitch": getattr(drawn, "stitch", None),
            "length": per_layer, "total_length": float(sum(per_layer.values())), "vias": len(drawn.vias),
            "necked_length": necked, "detour": (drawn_len / planned) if planned > 0 else None,
            "pushes": len(drawn.pushes)}
