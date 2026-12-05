# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Free space of one copper layer as a constrained Delaunay triangulation; its shared edges are the portals.

Walls. Every obstacle (pad or module copper on the layer, planned via, track keep-out) is inflated by
m = min_clearance + min_width / 2, so any centre line inside the free space is legal for the thinnest track.
The board edge is treated as a wall that sits (edge_clearance - min_clearance) inside the outline, which makes the
same m apply to it (copper keeps edge_clearance from the edge).

Capacity. A portal of free length g between inflated walls has the physical gap g + 2m; bands of footprint
(width + clearance) fit when their sum <= gap - clearance = g + min_clearance + min_width = `length`. g is the
portal length clipped by the distance from each end to the wall at the other end (oblique portals overstate the gap).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import shapely
from shapely.geometry import Point, Polygon

EDGE = -1      # owner of a portal end on the board edge or a keep-out
VIA = -2       # owner of a portal end on a planned via
OPEN = -3      # a portal end inside open space (a vertex of the cell grid, on no wall)
_TOL = 1e-6
_QUAD = 2      # quad segments of inflated arcs: few vertices, the mesh size follows them


def margin(design):
    return design.min_clearance + design.min_width / 2.0


def inflate(design, geom, extra=0.0):
    """A wall as the mesh sees it: geom grown by the margin (plus `extra`), mitred corners."""
    return shapely.buffer(geom, margin(design) + extra, quad_segs=_QUAD, join_style="mitre", mitre_limit=1.5)


def free_space(design, layer, vias=()):
    """Free space polygon of `layer` (legal centre lines of the thinnest track) and its wall pieces.

    Returns (free, pieces, owners, pads, nets): pieces are the inflated obstacle polygons, owners their body index
    (or EDGE / VIA), pads their (body, pad) key or None, nets their net name ('' for none)."""
    m = margin(design)
    board = shapely.buffer(design.outline, -(design.edge_clearance - design.min_clearance + m),
                           quad_segs=_QUAD, join_style="mitre")
    geoms, owners, pads, nets = [], [], [], []
    for poly, net, bi, pi in design.copper_on(layer):
        geoms.append(poly)
        owners.append(bi)
        pads.append((bi, pi) if pi >= 0 else None)
        nets.append(net or "")
    for v in vias:
        geoms.append(Point(v.x, v.y).buffer(v.size / 2.0, quad_segs=_QUAD))
        owners.append(VIA)
        pads.append(None)
        nets.append(v.net or "")
    for poly, lays, kinds in design.keepouts:
        if "tracks" in kinds and (layer in lays or "*" in lays):
            geoms.append(poly)
            owners.append(EDGE)
            pads.append(None)
            nets.append("")
    if geoms:
        arr = shapely.make_valid(np.asarray(geoms, dtype=object))
        pieces = inflate(design, arr)
        free = shapely.difference(board, shapely.union_all(pieces))
    else:
        pieces = np.empty(0, dtype=object)
        free = board
    free = _clean(free)
    return free, pieces, np.asarray(owners, dtype=np.int64), pads, nets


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
    _pad_verts: dict = field(default_factory=dict)   # (body, pad) -> vertex indices on its inflated wall
    _wall_edges: dict = field(default_factory=dict)  # sorted vertex pair -> triangle with that wall edge
    _tree: object = None
    _vwall: dict = None
    _vpads: dict = None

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
        (p == q when the triangle only touches the wall in a vertex). Empty when the pad is buried in obstacles."""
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
        mask = np.isin(self.tris, own)
        res = []
        for t in np.nonzero(mask.any(axis=1))[0]:
            v = int(self.tris[t][mask[t]][0])
            p = tuple(self.verts[v])
            res.append((int(t), (p, p)))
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
    m = margin(design)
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
    parts = _triangulate(free, seg)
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
    return LayerMesh(layer, free, verts, tris, nbr, tri_portal, c, inc, inr, pa, pb, pva, pvb, ptri,
                     vert_owner[pva], vert_owner[pvb], gap + design.min_clearance + design.min_width, vert_owner,
                     m, vert_net, wit_a, wit_b, pad_verts, wall_edges)


def _triangulate(free, seg):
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
