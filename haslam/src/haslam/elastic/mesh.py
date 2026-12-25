# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Free space of one copper layer as a constrained Delaunay triangulation; its shared edges are the portals.

Walls. Every obstacle (pad or module copper on the layer, planned via, track keep-out) is inflated by
m = min_clearance + min_width / 2, so any centre line inside the free space is legal for the thinnest track.
The board edge is treated as a wall that sits (edge_clearance - min_clearance) inside the outline, which makes the
same m apply to it (copper keeps edge_clearance from the edge).

Triangulation (MESH). 'cells' (default): the free space cut by a cell grid, each piece meshed by constrained
Delaunay; the grid corners in open space are open vertices, and collinear portals through them form one chain that
spans a wall-to-wall gap. 'delaunay': a conforming Delaunay mesh of the walls refined to quality, Steiner points
snapped to a board lattice (stable under small moves); a portal with an open end then takes the wall-to-wall chord
along its line as its gap (_open_chords). Measured on the three dev boards: 'delaunay' has fewer fresh crossings on
two of them, but more carried lines that no longer thread after a move and about 2-3 s more per warm round.

Capacity. A portal of free length g between inflated walls has the physical gap g + 2m; bands of footprint
(width + clearance + DRAW_MARGIN) fit when their sum <= gap - clearance - DRAW_MARGIN
= g + min_clearance + min_width - DRAW_MARGIN = `length`. g is the portal length clipped by the distance from each
end to the wall at the other end (oblique portals overstate the gap).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon

EDGE = -1      # owner of a portal end on the board edge or a keep-out
VIA = -2       # owner of a portal end on a planned via
OPEN = -3      # a portal end inside open space (a vertex of the cell grid, on no wall)
_TOL = 1e-6
DRAW_MARGIN = 0.005  # mirrors realise.MARGIN: the drawer keeps this over every clearance, so capacity holds it
_QUAD = 2      # quad segments of inflated arcs: few vertices, the mesh size follows them


def margin(design):
    return design.min_clearance + design.min_width / 2.0


WALLS = "inflated"   # 'raw': every pad and copper piece is its own wall at its own outline (a gap between two pins
                     # is a portal of its true width, each pin keeps its own exits); 'inflated': walls grown by the
                     # margin (pieces closer than two margins merge into one wall)


def wall_margin(design):
    """How far the mesh's walls stand off the copper: the margin when walls are inflated, 0 for raw walls."""
    return margin(design) if WALLS == "inflated" else 0.0


def inflate(design, geom, extra=0.0):
    """A wall as the mesh sees it: geom grown by the margin (plus `extra`), mitred corners."""
    return shapely.buffer(geom, margin(design) + extra, quad_segs=_QUAD, join_style="mitre", mitre_limit=1.5)


def free_space(design, layer, vias=()):
    """Free space polygon of `layer` (legal centre lines of the thinnest track) and its wall pieces.

    Returns (free, pieces, owners, pads, nets): pieces are the inflated obstacle polygons, owners their body index
    (or EDGE / VIA), pads their (body, pad) key (pad index, or -(k + 1) for module copper k) or None, nets their
    net name ('' for none)."""
    m = wall_margin(design)
    board = shapely.buffer(design.outline, -(design.edge_clearance - design.min_clearance + m),
                           quad_segs=_QUAD, join_style="mitre")
    geoms, owners, pads, nets = [], [], [], []
    for poly, net, bi, key in _copper_keyed(design, layer):
        geoms.append(poly)
        owners.append(bi)
        pads.append((bi, key) if bi >= 0 else None)
        nets.append(net or "")
    for v in vias:
        geoms.append(Point(v.x, v.y).buffer(v.size / 2.0, quad_segs=_QUAD))
        owners.append(VIA)
        pads.append(None)
        nets.append(v.net or "")
    for rect, net, bi, _pi, _k in spokes(design, layer):
        geoms.append(rect)              # a thermal spoke the drawer keeps free: a wall of the pad's net
        owners.append(bi)
        pads.append(None)
        nets.append(net)
    for poly, lays, kinds, bi in design.rule_areas():
        if "tracks" in kinds and (layer in lays or "*" in lays):
            geoms.append(poly)
            owners.append(bi if bi >= 0 else EDGE)
            pads.append(None)
            nets.append("")
    if geoms:
        arr = shapely.make_valid(np.asarray(geoms, dtype=object))
        pieces = inflate(design, arr) if m > 0 else arr
        free = shapely.difference(board, shapely.union_all(pieces))
    else:
        pieces = np.empty(0, dtype=object)
        free = board
    free = _clean(free)
    return free, pieces, np.asarray(owners, dtype=np.int64), pads, nets


SPOKE_W = 0.5      # mirrors realise.SPOKE_W: thermal spoke width a pour needs to reach a pad of its net, mm
SPOKE_GAP = 0.5    # mirrors realise.SPOKE_GAP: thermal gap between such a pad and its pour, mm


def spokes(design, layer):
    """Thermal spokes kept free on `layer`: [(rectangle, net, body, pad, k)] for pads of a net with a pour on the
    layer (design.pours) that is not solid-connected (design.pour_rules), two of the four per pad. The four spokes
    and the ones fixed copper of other nets blocks are the drawer's (realise._spokes, _fixed_spoke_blocks); of the
    free ones the two farthest from other nets' fixed copper are kept (the drawer chooses by planned paths instead;
    it should read this choice: Plan.spokes). Cached on the design per layer and poses."""
    served = {(n, ly) for n, ly, _ in getattr(design, "pours", None) or []}
    if not served or not any(ly == layer for _n, ly in served):
        return []
    key = tuple((b.x, b.y, b.theta, b.side) for b in design.bodies)
    cache = design.__dict__.setdefault("_spoke_cache", {})
    if key not in cache:
        cache.clear()
        cache[key] = {}
    if layer in cache[key]:
        return cache[key][layer]
    rules = getattr(design, "pour_rules", None) or {}
    pair = getattr(design, "pair_clearance", None)
    items = design.copper_on(layer)
    tree = shapely.STRtree([g for g, _n, _b, _p in items]) if items else None
    out = []
    nopour = [k[0] for k in design.rule_areas() if "pours" in k[2] and (layer in k[1] or "*" in k[1])]
    for g, net, bi, pi in items:
        if pi < 0 or (net, layer) not in served or g.is_empty or getattr(design.bodies[bi], "ghost", False):
            continue
        if any(g.within(kp) for kp in nopour):
            continue                    # inside a no-pour rule area (mirrors realise._spokes)
        mode = str((rules.get((net, layer)) or {}).get("connect") or "thermal").lower()
        if "solid" in mode or "full" in mode or "yes" in mode:
            continue
        c = np.asarray(g.centroid.coords[0])
        pts = np.asarray(g.exterior.coords)[:, :2]
        rmax = float(np.hypot(*(pts - c).T).max())
        rc = np.asarray(g.minimum_rotated_rectangle.exterior.coords)
        a0 = math.atan2(rc[1, 1] - rc[0, 1], rc[1, 0] - rc[0, 0])
        if g.area > 0.85 * math.pi * rmax * rmax:
            a0 += math.pi / 4
        clr = float((rules.get((net, layer)) or {}).get("clearance", 0.0) or 0.0)
        cand = []
        for k in range(4):
            u = np.array([math.cos(a0 + k * math.pi / 2), math.sin(a0 + k * math.pi / 2)])
            ext = float(((pts - c) @ u).max())
            rect = LineString([c, c + u * (ext + SPOKE_GAP + SPOKE_W)]).buffer(SPOKE_W / 2, cap_style="flat")
            room, blocked = np.inf, False
            for j in tree.query(rect, predicate="dwithin", distance=clr + 2.0):
                og, on, _ob, _op = items[int(j)]
                if on == net:
                    continue
                need = max(clr, float(pair(net, on)) if pair is not None and on else design.min_clearance,
                           design.local_clearance(_ob, _op))
                dd = og.distance(rect)
                room = min(room, dd)
                if dd < need:
                    blocked = True
            if not blocked:
                cand.append((-room, k, rect))
        for _r, k, rect in sorted(cand, key=lambda x: (x[0], x[1]))[:2]:
            out.append((rect, net, bi, pi, k))
    cache[key][layer] = out
    return out


def _copper_keyed(design, layer):
    """Design.copper_on with a key per piece: a pad's index, or -(k + 1) for the body's module copper k (so a
    module's copper can be an end of its own net's bands, see LayerMesh.entries). The board's copper graphics have
    body EDGE. A pad with a clearance of its own is grown by what that asks beyond its net's class, which the
    planner's pair clearances (_Planner._gap) already keep."""
    out = []
    for bi, b in enumerate(design.bodies):
        for pi, p in enumerate(b.pads):
            if layer in design.pad_layers(b, p):
                g = b.place(p.shape)
                if p.clearance > 0:
                    ns = design.nets.get(p.net)
                    more = p.clearance - max(ns.clearance if ns is not None else 0.0, design.min_clearance)
                    if more > 0:
                        g = shapely.buffer(g, more, quad_segs=_QUAD, join_style="mitre", mitre_limit=1.5)
                out.append((g, p.net, bi, pi))
        for k, c in enumerate(b.copper):
            if layer in design.pad_layers(b, c):
                out.append((b.place(c.shape), c.net, bi, -(k + 1)))
    out += [(g, net, EDGE, -1) for g, net, ly in design.board_copper if ly == layer]
    return out


def _clean(g):
    """Polygonal part of g, without slivers that only make degenerate triangles."""
    if g is None or g.is_empty:
        return Polygon()
    parts = [p for p in shapely.get_parts(g) if p.geom_type == "Polygon" and p.area > 1e-6]
    if not parts:
        return Polygon()
    return shapely.make_valid(shapely.multipolygons(parts)) if len(parts) > 1 else shapely.make_valid(parts[0])


@dataclass
class LayerMesh:
    layer: str
    free: object                  # shapely free-space polygon
    verts: np.ndarray             # (V, 2)
    tris: np.ndarray              # (T, 3) vertex indices
    nbr: np.ndarray               # (T, 3) neighbour across edge k (opposite vertex k), -1 on a wall
    tri_portal: np.ndarray        # (T, 3) local portal index of edge k, -1 on a wall
    centroid: np.ndarray          # (T, 2)
    incentre: np.ndarray          # (T, 2)
    inradius: np.ndarray          # (T,)
    pa: np.ndarray                # (P, 2) portal end points
    pb: np.ndarray
    pva: np.ndarray               # (P,) vertex index of each end
    pvb: np.ndarray
    ptri: np.ndarray              # (P, 2) the two triangles
    owner_a: np.ndarray           # (P,) body index, EDGE or VIA
    owner_b: np.ndarray
    length: np.ndarray            # (P,) usable width (fit: sum(width + clearance) <= length)
    vert_owner: np.ndarray        # (V,) owner of each vertex
    m: float
    vert_net: np.ndarray = None   # (V,) net of the wall each vertex lies on ('' edge, open space or no net)
    wit_a: np.ndarray = None      # (P, 2) the wall points that limit each portal's width (its ends unless a wall
    wit_b: np.ndarray = None      #        at one end comes closer to the other end, then that wall's point)
    _pad_verts: dict = field(default_factory=dict)   # (body, pad) -> vertex indices on its inflated wall (pad < 0:
                                                     # module copper -(pad + 1) of the body)
    _wall_edges: dict = field(default_factory=dict)  # sorted vertex pair -> triangle with that wall edge
    _tree: object = None
    _vwall: dict = None
    _vpads: dict = None
    _vtris: tuple = None

    @property
    def n_portals(self):
        return len(self.pa)

    @property
    def net_a(self):
        """Net of the wall at each portal's end a ('' for the edge, open space or copper without a net)."""
        return self.vert_net[self.pva]

    @property
    def net_b(self):
        return self.vert_net[self.pvb]

    def locate(self, x, y):
        """Triangle containing (x, y), -1 outside the free space."""
        return int(self.locate_many(np.array([[x, y]], float))[0])

    def locate_many(self, pts):
        """Vectorised locate: (n, 2) points -> triangle index or -1."""
        pts = np.asarray(pts, float).reshape(-1, 2)
        out = np.full(len(pts), -1, dtype=np.int64)
        if len(self.tris) == 0 or len(pts) == 0:
            return out
        if self._tree is None:
            self._tree = shapely.STRtree(shapely.polygons(self.verts[self.tris]))
        qi, ti = self._tree.query(shapely.points(pts), predicate="intersects")
        # first hit wins; points on a shared edge belong to either triangle
        order = np.argsort(qi, kind="stable")
        qi, ti = qi[order], ti[order]
        first = np.unique(qi, return_index=True)[1]
        out[qi[first]] = ti[first]
        return out

    def touching(self, body_index, pad_index):
        """Triangles with an edge on the pad's inflated wall (falls back to triangles with a vertex on it)."""
        return [t for t, _e in self.entries(body_index, pad_index)]

    def entries(self, body_index, pad_index):
        """[(triangle, (p, q))]: the triangles a band leaving the pad starts in, with the wall segment it crosses
        (p == q when the triangle only touches the wall in a vertex). Empty when the pad is buried in obstacles.
        pad_index < 0 is the body's module copper -(pad_index + 1): a band of its net may end on its wall too."""
        vs = self._pad_verts.get((body_index, pad_index))
        if vs is None or len(vs) == 0:
            return []
        if self._vwall is None:
            # per vertex its wall edges, and how many pads it lies on (a junction of merged pads is shared)
            self._vwall = {}
            for (u, v), t in self._wall_edges.items():
                self._vwall.setdefault(u, []).append((u, v, t))
                self._vwall.setdefault(v, []).append((u, v, t))
            self._vpads = {}
            for key, vv in self._pad_verts.items():
                for x in vv:
                    self._vpads.setdefault(int(x), set()).add(key)
        key = (body_index, pad_index)
        on = set(int(v) for v in vs)
        out, mine = set(), set()
        for x in on:
            for u, v, t in self._vwall.get(x, ()):
                if u in on and v in on:
                    e = (t, (tuple(self.verts[u]), tuple(self.verts[v])))
                    out.add(e)
                    # an edge on two overlapping inflated pads would let both leave through one point
                    if self._vpads.get(u, set()) & self._vpads.get(v, set()) == {key}:
                        mine.add(e)
        if out:
            return sorted(mine or out)
        # touching only in vertices: prefer the ones on this pad alone, so neighbours merged with it leave
        # through different points (a shared junction would hide their order)
        own = [x for x in sorted(on) if len(self._vpads.get(x, ())) <= 1] or sorted(on)
        if self._vtris is None:
            # triangles around each vertex (CSR), built once
            flat = self.tris.ravel()
            o = np.argsort(flat, kind="stable")
            self._vtris = (np.searchsorted(flat[o], np.arange(len(self.verts) + 1)), o // 3)
        ptr, tri_of = self._vtris
        ownset = set(own)
        ts = sorted({int(t) for x in own for t in tri_of[ptr[x]:ptr[x + 1]]})
        res = []
        for t in ts:
            v = next(int(x) for x in self.tris[t] if int(x) in ownset)
            p = tuple(self.verts[v])
            res.append((t, (p, p)))
        return res

    def clearance(self, pts):
        """Distance from each point to the nearest physical wall (copper, via or the edge wall), mm; negative or
        zero outside the free space. A via of radius r with clearance c fits where clearance >= r + c."""
        pts = np.asarray(pts, float).reshape(-1, 2)
        if self.free.is_empty or len(pts) == 0:
            return np.full(len(pts), -1.0)
        geo = shapely.points(pts)
        d = shapely.distance(shapely.boundary(self.free), geo)
        inside = shapely.contains_xy(self.free, pts[:, 0], pts[:, 1])
        return np.where(inside, d + self.m, -1.0)

    def is_free(self, x, y, r):
        """True when a disc of radius r (copper plus its clearance) around (x, y) is free on this layer."""
        return bool(self.clearance([(x, y)])[0] >= r)


def build(design, layer, vias=(), seg=None):
    """Mesh the free space of `layer` (with `vias` as extra obstacles). `seg`: longest wall segment, mm (walls
    are split so open areas get usable triangles instead of slivers spanning the board)."""
    free, pieces, owners, pad_keys, piece_nets = free_space(design, layer, vias)
    m = wall_margin(design)
    if seg is None:
        b = design.outline.bounds
        seg = max(1.0, min(4.0, 0.03 * max(b[2] - b[0], b[3] - b[1])))
    empty = LayerMesh(layer, free, np.zeros((0, 2)), np.zeros((0, 3), np.int64), np.zeros((0, 3), np.int64),
                      np.zeros((0, 3), np.int64), np.zeros((0, 2)), np.zeros((0, 2)), np.zeros(0),
                      np.zeros((0, 2)), np.zeros((0, 2)), np.zeros(0, np.int64), np.zeros(0, np.int64),
                      np.zeros((0, 2), np.int64), np.zeros(0, np.int64), np.zeros(0, np.int64), np.zeros(0),
                      np.zeros(0, np.int64), m, np.zeros(0, dtype=object), np.zeros((0, 2)), np.zeros((0, 2)))
    if free.is_empty:
        return empty
    parts = triangulate(free, seg)
    if parts is None:
        return empty
    if len(parts) == 0:
        return empty
    xy = shapely.get_coordinates(parts)
    nc = shapely.get_num_coordinates(parts)
    if not np.all(nc == 4):
        keep = nc == 4
        starts = np.concatenate([[0], np.cumsum(nc)[:-1]])
        idx = (starts[keep][:, None] + np.arange(3)[None, :]).ravel()
        xy = xy[idx]
    else:
        xy = xy.reshape(-1, 4, 2)[:, :3].reshape(-1, 2)
    # weld vertices: CDT reuses input coordinates exactly, rounding only guards against -0.0 and the like
    key = np.round(xy / 1e-7).astype(np.int64)
    _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    verts = xy[first]
    tris = inv.reshape(-1, 3).astype(np.int64)
    # drop degenerate triangles (repeated vertex or no area)
    p0, p1, p2 = verts[tris[:, 0]], verts[tris[:, 1]], verts[tris[:, 2]]
    area2 = (p1[:, 0] - p0[:, 0]) * (p2[:, 1] - p0[:, 1]) - (p1[:, 1] - p0[:, 1]) * (p2[:, 0] - p0[:, 0])
    ok = (np.abs(area2) > 1e-10) & (tris[:, 0] != tris[:, 1]) & (tris[:, 1] != tris[:, 2]) & (tris[:, 0] != tris[:, 2])
    tris = tris[ok]
    if len(tris) == 0:
        return empty
    T = len(tris)
    # edge k of a triangle is opposite vertex k
    ea = np.stack([tris[:, 1], tris[:, 2], tris[:, 0]], axis=1).ravel()
    eb = np.stack([tris[:, 2], tris[:, 0], tris[:, 1]], axis=1).ravel()
    lo, hi = np.minimum(ea, eb), np.maximum(ea, eb)
    ekey = lo * (len(verts) + 1) + hi
    order = np.argsort(ekey, kind="stable")
    sk = ekey[order]
    same = np.nonzero(sk[1:] == sk[:-1])[0]
    # an edge shared by exactly two triangles is a portal; more than two only arises from bad input, skip those
    if len(same):
        triple = np.zeros(len(sk), bool)
        dup = np.nonzero((sk[2:] == sk[:-2]))[0]
        triple[dup] = triple[dup + 1] = triple[dup + 2] = True
        same = same[~(triple[same] | triple[same + 1])]
    e1, e2 = order[same], order[same + 1]
    nbr = np.full(T * 3, -1, np.int64)
    tri_portal = np.full(T * 3, -1, np.int64)
    nbr[e1], nbr[e2] = e2 // 3, e1 // 3
    P = len(e1)
    tri_portal[e1] = tri_portal[e2] = np.arange(P)
    nbr, tri_portal = nbr.reshape(T, 3), tri_portal.reshape(T, 3)
    pva, pvb = lo[e1], hi[e1]
    pa, pb = verts[pva], verts[pvb]
    ptri = np.stack([e1 // 3, e2 // 3], axis=1)

    # wall (unshared) edges: per vertex its incident wall segments, used for the oblique-gap clip
    wall = np.ones(T * 3, bool)
    wall[e1] = wall[e2] = False
    wi = np.nonzero(wall)[0]
    wa, wb = lo[wi], hi[wi]
    wall_edges = {(int(u), int(v)): int(e // 3) for u, v, e in zip(wa, wb, wi)}

    gap = np.linalg.norm(pb - pa, axis=1)
    # the two wall points that limit each portal (its ends, unless a wall at one end comes closer to the other)
    wit_a, wit_b = pa.copy(), pb.copy()
    if len(wi) and P:
        inc_v = np.concatenate([wa, wb])
        inc_e = np.concatenate([np.arange(len(wi)), np.arange(len(wi))])
        o = np.argsort(inc_v, kind="stable")
        inc_v, inc_e = inc_v[o], inc_e[o]
        start = np.searchsorted(inc_v, np.arange(len(verts)))
        stop = np.searchsorted(inc_v, np.arange(len(verts)), side="right")
        sa, sb = verts[wa], verts[wb]
        for k in range(int((stop - start).max(initial=0))):
            for src, dst in ((pva, pvb), (pvb, pva)):
                has = (stop[dst] - start[dst]) > k
                if not has.any():
                    continue
                e = inc_e[start[dst][has] + k]
                d, q = _seg_closest(verts[src[has]], sa[e], sb[e])
                # a wall that also touches the other end (same piece) says nothing about the gap, nor does one
                # running along the portal (a sliver triangle on a straight wall: its offset is not a gap)
                wd = sb[e] - sa[e]
                pd = verts[dst[has]] - verts[src[has]]
                nrm = np.maximum(np.linalg.norm(wd, axis=1) * np.linalg.norm(pd, axis=1), 1e-12)
                cos = np.abs((wd * pd).sum(axis=1)) / nrm
                g = gap[has]
                better = (d > 1e-4) & (cos < 0.9) & (d < g)
                gap[has] = np.where(better, d, g)
                hi = np.nonzero(has)[0][better]
                # witness: the source end and its closest point on the wall at the other end, kept as (a-side, b-side)
                if src is pva:
                    wit_a[hi], wit_b[hi] = verts[src[has]][better], q[better]
                else:
                    wit_b[hi], wit_a[hi] = verts[src[has]][better], q[better]

    c = verts[tris].mean(axis=1)
    la = np.linalg.norm(verts[tris[:, 2]] - verts[tris[:, 1]], axis=1)
    lb = np.linalg.norm(verts[tris[:, 0]] - verts[tris[:, 2]], axis=1)
    lc = np.linalg.norm(verts[tris[:, 1]] - verts[tris[:, 0]], axis=1)
    per = la + lb + lc
    inc = (la[:, None] * verts[tris[:, 0]] + lb[:, None] * verts[tris[:, 1]]
           + lc[:, None] * verts[tris[:, 2]]) / per[:, None]
    q0, q1, q2 = verts[tris[:, 0]], verts[tris[:, 1]], verts[tris[:, 2]]
    ar = 0.5 * np.abs((q1[:, 0] - q0[:, 0]) * (q2[:, 1] - q0[:, 1]) - (q1[:, 1] - q0[:, 1]) * (q2[:, 0] - q0[:, 0]))
    inr = 2 * ar / per

    # vertex owners: nearest wall piece, or the edge wall when nothing is closer
    V = len(verts)
    # a vertex on no wall edge lies inside open space (cell grid); else the edge until a piece claims it
    vert_owner = np.full(V, OPEN, np.int64)
    if len(wi):
        vert_owner[np.unique(np.concatenate([wa, wb]))] = EDGE
    pad_verts = {}
    vert_net = np.full(V, "", dtype=object)
    if len(pieces):
        pts = shapely.points(verts)
        tree = shapely.STRtree(pieces)
        qi, gi = tree.query(pts, predicate="dwithin", distance=1e-4)
        if len(qi):
            d = shapely.distance(pts[qi], pieces[gi])
            o = np.lexsort((d, qi))
            qi, gi = qi[o], gi[o]
            f = np.unique(qi, return_index=True)[1]
            vert_owner[qi[f]] = owners[gi[f]]
            pn_arr = np.asarray(piece_nets, dtype=object)
            vert_net[qi[f]] = pn_arr[gi[f]]
            for gidx in np.unique(gi):
                key = pad_keys[gidx]
                if key is not None:
                    pad_verts.setdefault(key, []).append(qi[gi == gidx])
        pad_verts = {k: np.unique(np.concatenate(v)) for k, v in pad_verts.items()}
    if MESH != "cells":
        _open_chords(free, verts, pva, pvb, vert_owner, gap, wit_a, wit_b)
    return LayerMesh(layer, free, verts, tris, nbr, tri_portal, c, inc, inr, pa, pb, pva, pvb, ptri,
                     vert_owner[pva], vert_owner[pvb], gap + 2 * m - design.min_clearance - DRAW_MARGIN,
                     vert_owner,
                     m, vert_net, wit_a, wit_b, pad_verts, wall_edges)


QUALITY = 1.4       # refine triangles whose circumradius exceeds this times their shortest edge (about 21 degrees)
REFINE_MIN = 0.3    # mm: no refinement of triangles with an edge shorter than this (small wall features)
REFINE_ROUNDS = 8
LATTICE = 0.5       # mm: Steiner points are snapped to this board lattice


def _circumcentres(a, b, c):
    d = 2 * (a[:, 0] * (b[:, 1] - c[:, 1]) + b[:, 0] * (c[:, 1] - a[:, 1]) + c[:, 0] * (a[:, 1] - b[:, 1]))
    d = np.where(np.abs(d) < 1e-15, 1e-15, d)
    a2, b2, c2 = (a * a).sum(1), (b * b).sum(1), (c * c).sum(1)
    ux = (a2 * (b[:, 1] - c[:, 1]) + b2 * (c[:, 1] - a[:, 1]) + c2 * (a[:, 1] - b[:, 1])) / d
    uy = (a2 * (c[:, 0] - b[:, 0]) + b2 * (a[:, 0] - c[:, 0]) + c2 * (b[:, 0] - a[:, 0])) / d
    return np.stack([ux, uy], axis=1)


def _conform(pts, segs):
    """Delaunay triangulation of pts that holds every wall segment (segments it misses are split at their middle,
    CONFORM_ROUNDS times at most): (simplices, segments, points), simplices None when it does not conform.
    A round that leaves no fewer segments missing than the one before has made no progress: walls that overlap or
    run closer than their split length never conform, and each further round doubles the points (a 486 breakout's
    pour fill grew to 9 M points and 11 GB before the last round gave up), so it gives up at once."""
    from scipy.spatial import Delaunay, QhullError
    missing = None
    for _ in range(CONFORM_ROUNDS):
        try:
            tri = Delaunay(pts)
        except QhullError:
            return None, segs, pts
        S = tri.simplices
        e = np.sort(np.concatenate([S[:, [0, 1]], S[:, [1, 2]], S[:, [2, 0]]]), axis=1)
        n = len(pts) + 1
        have = np.unique(e[:, 0] * n + e[:, 1])
        sg = np.sort(segs, axis=1)
        miss = ~np.isin(sg[:, 0] * n + sg[:, 1], have)
        if not miss.any():
            return S, segs, pts
        if missing is not None and miss.sum() >= missing:
            return None, segs, pts
        missing = int(miss.sum())
        mids = (pts[segs[miss, 0]] + pts[segs[miss, 1]]) / 2
        base = len(pts)
        pts = np.concatenate([pts, mids])
        new_ids = np.arange(base, base + len(mids))
        a, b = segs[miss, 0], segs[miss, 1]
        segs = np.concatenate([segs[~miss], np.stack([a, new_ids], 1), np.stack([new_ids, b], 1)])
    return None, segs, pts


CHORD_REACH = 10.0  # mm: an open chord is followed this far each way (beyond it no gap is narrow)


def _open_chords(free, verts, pva, pvb, vert_owner, gap, wit_a, wit_b):
    """A portal with an end in open space (a Steiner point) is a piece of the wall-to-wall chord along its line: its
    gap becomes that chord's length (followed CHORD_REACH each way at most) and its witnesses the chord's two wall
    points (in place)."""
    op = np.nonzero((vert_owner[pva] == OPEN) | (vert_owner[pvb] == OPEN))[0]
    if not len(op):
        return
    a, b = verts[pva[op]], verts[pvb[op]]
    L = np.linalg.norm(b - a, axis=1)
    ok = L > 1e-9
    op, a, b, L = op[ok], a[ok], b[ok], L[ok]
    u = (b - a) / L[:, None]
    # wall segments of the free space
    rs = []
    for p in shapely.get_parts(free):
        for r in [p.exterior, *p.interiors]:
            c = np.asarray(r.coords)[:, :2]
            rs.append(np.stack([c[:-1], c[1:]], axis=1))
    W = np.concatenate(rs)
    tree = shapely.STRtree(shapely.linestrings(W))
    rays = shapely.linestrings(np.stack([a - u * CHORD_REACH, b + u * CHORD_REACH], axis=1))
    qi, wi = tree.query(rays)           # bounding boxes; the exact test below
    # intersection parameter along each portal's line (0 at a, L at b) and along the wall segment (0..1)
    o, dv = a[qi], u[qi]
    p0, p1 = W[wi, 0], W[wi, 1]
    e = p1 - p0
    den = dv[:, 0] * e[:, 1] - dv[:, 1] * e[:, 0]
    w = p0 - o
    with np.errstate(divide="ignore", invalid="ignore"):
        t = (w[:, 0] * e[:, 1] - w[:, 1] * e[:, 0]) / den
        sw = (w[:, 0] * dv[:, 1] - w[:, 1] * dv[:, 0]) / den
    good = (np.abs(den) > 1e-12) & (sw >= -1e-9) & (sw <= 1 + 1e-9)
    qi, t = qi[good], t[good]
    lo = np.full(len(op), -CHORD_REACH)
    hi = L + CHORD_REACH
    back = t <= 1e-9
    np.maximum.at(lo, qi[back], t[back])
    fwd = t >= L[qi] - 1e-9
    np.minimum.at(hi, qi[fwd], t[fwd])
    chord = hi - lo
    j = op
    gap[j] = np.maximum(gap[j], chord)
    wit_a[j] = a + u * lo[:, None]
    wit_b[j] = a + u * hi[:, None]


def _triangulate_cells(free, seg):
    """Triangles of `free` as an array of polygons, or None.

    The free space is cut by a grid of cells (3 seg wide) on a fixed precision first: CDT only uses wall vertices,
    so open areas would otherwise get slivers across the board whose midpoints make poor step costs and whose
    host triangle is meaningless for via loads. The snapped overlay gives both sides of a cell line the same
    vertices, so its edges weld into portals."""
    x0, y0, x1, y1 = free.bounds
    cell = 3.0 * seg
    nx, ny = max(1, math.ceil((x1 - x0) / cell)), max(1, math.ceil((y1 - y0) / cell))
    gx = x0 + np.arange(nx) * cell
    gy = y0 + np.arange(ny) * cell
    X, Y = np.meshgrid(gx, gy)
    cells = shapely.box(X.ravel(), Y.ravel(), X.ravel() + cell, Y.ravel() + cell)
    tree = shapely.STRtree(cells)
    hit = tree.query(free, predicate="intersects")
    try:
        pieces = shapely.intersection(free, cells[hit], grid_size=1e-6)
    except shapely.errors.GEOSException:
        pieces = np.array([shapely.set_precision(shapely.make_valid(free), 1e-6)], dtype=object)
    polys = []
    for g in pieces:
        polys.extend(p for p in shapely.get_parts(g) if p.geom_type == "Polygon" and p.area > 1e-6)
    if not polys:
        return None
    polys = shapely.segmentize(np.asarray(polys, dtype=object), seg)
    out = []
    for p in polys:
        try:
            out.append(shapely.get_parts(shapely.constrained_delaunay_triangles(p)))
        except shapely.errors.GEOSException:
            continue        # a piece GEOS cannot triangulate stays a hole; bands route around it
    if not out:
        return None
    return np.concatenate(out)


MESH = "cells"     # 'delaunay': conforming Delaunay of the walls, refined (_triangulate); 'cells': the cell-grid cut
STEINER = 0.0      # Steiner grid spacing in open space, in units of `seg` (0: none, refinement only)
STEINER_CLEAR = 0.5  # ... kept at least this many spacings from every wall (no slivers, no fans at a wall)
CONFORM_ROUNDS = 12  # wall segments split at most this often until the Delaunay mesh holds them all


def triangulate(free, seg):
    """Triangles of `free` with the planner's mesher (MESH): the one entry point for everything that meshes as the
    planner does (its layers, the ground pour fills), so they cannot drift apart."""
    return _triangulate(free, seg) if MESH == "delaunay" else _triangulate_cells(free, seg)


def _triangulate(free, seg):
    """Triangles of `free` as an array of polygons, or None: a conforming Delaunay mesh of the walls (each wall split
    into pieces of at most `seg`) plus Steiner points on a grid of STEINER * seg spacing kept STEINER_CLEAR spacings
    away from every wall. Walls the Delaunay mesh does not hold are split at their middle and the mesh made again
    (CONFORM_ROUNDS times at most); then every triangle lies inside or outside the free space and the inside ones
    are kept. The Steiner points give open space well-shaped triangles with interior vertices of degree about six,
    instead of the cell grid's corners that were apexes of long fans of thin triangles (fake crossings round them,
    threads failing in slivers). Falls back to the cell-grid cut (_triangulate_cells) when the walls cannot be
    conformed."""
    polys = [p for p in shapely.get_parts(free) if p.geom_type == "Polygon" and p.area > 1e-6]
    if not polys:
        return None
    rings = []
    for p in polys:
        for r in [p.exterior, *p.interiors]:
            c = np.asarray(shapely.segmentize(r, seg).coords)[:-1, :2]
            if len(c) >= 3:
                rings.append(c)
    if not rings:
        return None
    pts = np.concatenate(rings)
    segs, off = [], 0
    for c in rings:
        n = len(c)
        idx = np.arange(off, off + n)
        segs.append(np.stack([idx, np.roll(idx, -1)], axis=1))
        off += n
    segs = np.concatenate(segs)
    # Steiner points: a grid in open space, far from every wall
    h = max(STEINER, 1.0) * seg
    x0, y0, x1, y1 = free.bounds
    gx = np.arange(x0 + h / 2, x1, h)
    gy = np.arange(y0 + h / 2, y1, h)
    if STEINER > 0 and len(gx) and len(gy):
        G = np.stack(np.meshgrid(gx, gy), axis=-1).reshape(-1, 2)
        inside = shapely.contains_xy(free, G[:, 0], G[:, 1])
        G = G[inside]
        if len(G):
            G = G[shapely.distance(shapely.boundary(free), shapely.points(G)) >= STEINER_CLEAR * h]
        pts = np.concatenate([pts, G])
    key = np.round(pts / 1e-7).astype(np.int64)
    _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    pts = pts[first]
    segs = inv.ravel()[segs]
    segs = segs[segs[:, 0] != segs[:, 1]]
    boundary = shapely.boundary(free)
    shapely.prepare(free)
    S = None
    for _r in range(REFINE_ROUNDS + 1):
        S, segs, pts = _conform(pts, segs)
        if S is None:
            return _triangulate_cells(free, seg)
        c = pts[S].mean(axis=1)
        S = S[shapely.contains_xy(free, c[:, 0], c[:, 1])]
        if _r == REFINE_ROUNDS or not len(S):
            break
        # quality refinement (Ruppert-like, batched): circumcentres of thin triangles that are not tiny, unless
        # they would land close to a wall (there the wall's own vertices decide)
        P0, P1, P2 = pts[S[:, 0]], pts[S[:, 1]], pts[S[:, 2]]
        la = np.linalg.norm(P1 - P2, axis=1)
        lb = np.linalg.norm(P2 - P0, axis=1)
        lc = np.linalg.norm(P0 - P1, axis=1)
        short = np.minimum(np.minimum(la, lb), lc)
        area2 = np.abs((P1[:, 0] - P0[:, 0]) * (P2[:, 1] - P0[:, 1]) - (P1[:, 1] - P0[:, 1]) * (P2[:, 0] - P0[:, 0]))
        R = la * lb * lc / np.maximum(2 * area2, 1e-15)
        bad = (R / np.maximum(short, 1e-12) > QUALITY) & (short > REFINE_MIN)
        if not bad.any():
            break
        cc = _circumcentres(P0[bad], P1[bad], P2[bad])
        rr = R[bad]
        # a circumcentre that encroaches a wall (outside, or closer to it than half its radius) splits the nearest
        # wall segment instead (Ruppert): the wall's discretisation follows the thin triangles next to it
        near = ~shapely.contains_xy(free, cc[:, 0], cc[:, 1])
        if len(cc):
            near |= shapely.distance(boundary, shapely.points(cc)) <= 0.5 * rr
        split = False
        if near.any():
            seg_lines = shapely.linestrings(np.stack([pts[segs[:, 0]], pts[segs[:, 1]]], axis=1))
            _q, si = shapely.STRtree(seg_lines).query_nearest(shapely.points(cc[near]))
            si = np.unique(si)
            si = si[np.linalg.norm(pts[segs[si, 1]] - pts[segs[si, 0]], axis=1) > 2 * REFINE_MIN]
            if len(si):
                mids = (pts[segs[si, 0]] + pts[segs[si, 1]]) / 2
                base = len(pts)
                pts = np.concatenate([pts, mids])
                ids = np.arange(base, base + len(si))
                m = np.zeros(len(segs), bool)
                m[si] = True
                segs = np.concatenate([segs[~m], np.stack([segs[m, 0], ids], 1), np.stack([ids, segs[m, 1]], 1)])
                split = True
        cc = cc[~near]
        if not len(cc):
            if split:
                continue
            break
        # on a fixed lattice in board coordinates: a small body move keeps the same Steiner points (stable mesh, the
        # warm start threads through the same open vertices); one point per neighbourhood, none on an existing one
        cc = np.unique(np.round(cc / LATTICE) * LATTICE, axis=0)
        cc = cc[shapely.contains_xy(free, cc[:, 0], cc[:, 1])]
        if len(cc):
            cc = cc[shapely.distance(boundary, shapely.points(cc)) > REFINE_MIN]
        if not len(cc):
            if split:
                continue
            break
        from scipy.spatial import cKDTree
        tree = cKDTree(pts)
        dd, _ = tree.query(cc)
        cc = cc[dd > REFINE_MIN]
        if not len(cc):
            if split:
                continue
            break
        keep = np.ones(len(cc), bool)
        ct = cKDTree(cc)
        for i, j in sorted(ct.query_pairs(REFINE_MIN * 2)):
            if keep[i] and keep[j]:
                keep[j] = False
        pts = np.concatenate([pts, cc[keep]])
    if S is None or not len(S):
        return None
    return shapely.polygons(pts[S])


def _seg_closest(p, a, b):
    """(distance, closest point) of points p to segments ab, row-wise."""
    ab = b - a
    L2 = (ab * ab).sum(axis=1)
    t = np.where(L2 > 0, ((p - a) * ab).sum(axis=1) / np.where(L2 > 0, L2, 1.0), 0.0)
    q = a + np.clip(t, 0.0, 1.0)[:, None] * ab
    return np.linalg.norm(p - q, axis=1), q


def _seg_dist(p, a, b):
    """Distance of points p to segments ab, row-wise."""
    ab = b - a
    L2 = (ab * ab).sum(axis=1)
    t = np.where(L2 > 0, ((p - a) * ab).sum(axis=1) / np.where(L2 > 0, L2, 1.0), 0.0)
    t = np.clip(t, 0.0, 1.0)
    q = a + t[:, None] * ab
    return np.linalg.norm(p - q, axis=1)
