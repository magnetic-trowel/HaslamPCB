# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Body poses: seed from connectivity, then relax under band tension, pressure, overlap and containment.

Method. Each movable body has variables (x, y, u) with u = theta (radians) x the body's radius, so a turn and a slide
of the same size cost alike. One energy with an analytic gradient is minimised by L-BFGS in stages; between stages
the overlap weight grows (bodies pass through each other early, are apart at the end), spanning trees are rebuilt
and discrete escapes (turn 90/180/270 or to another allowed angle, swap two bodies of one outline) are kept when the
energy drops. All terms act on points that ride the bodies (pads, contact points, push points), so forces give torque.

Terms
    tension      weight x length per connection. Without a plan: a spanning tree of each net's pads, rebuilt per
                 stage. With a plan: each band's taut path with its interior held fixed; only the end segments follow
                 the pads, so the force at a pad is the tangent towards the path's next point.
    pressure     K_PUSH x max(0, wanted - current)^2 per Push, current measured along the original pa->pb direction.
    overlap      weight x depth^2 per touching pair of convex pieces (separating-axis depth, `margin` included);
                 outlines of bodies sharing a side, and through copper against every other body's copper.
    containment  weight x distance^2 of outline corners outside the outline (shrunk by edge_clearance); cut-outs and
                 footprint keep-outs are fixed convex pieces in the overlap term.

Approximations: convex pieces are conservative hulls (a non-convex outline is split into convex parts); the overlap
gradient ignores the turn of the separating axis; containment tests corners and edge midpoints only (a body edge can
clip a reflex corner of the board); `legal` is the exact check.
"""
from __future__ import annotations

import math
import time

import numpy as np
import shapely
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import minimum_spanning_tree
from scipy.sparse.linalg import spsolve
from scipy.spatial import cKDTree
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import nearest_points, unary_union

from .model import ALL, Design, Plan

PLANE_W = 0.1      # length weight of a pour-served net: its pads join the pour locally, distance barely matters
K_PUSH = 20.0      # pressure stiffness, energy per mm^2 of missing gap: well above unit tension per mm
K_GAP = 200.0      # standing-gap stiffness: a few nets pulling (~5 per mm) leave the gap ~0.01 mm short
GAP_HUBER = 0.25   # mm: beyond this shortfall a gap pulls with a constant force (2 K_GAP GAP_HUBER = 100), so a
                   # gap needing millimetres cannot drive bodies into each other (W_STEP x margin overlap beats it)
W_STEP = 2000.0    # overlap weight of a small step: the board is legal before it and must stay so throughout
W_REF = 100.0      # overlap / containment weight that `energy` reports with
EPS_LEN = 0.05     # mm, smooths |d| so a zero-length connection still has a gradient
SLACK = 0.01       # mm kept from walls so the penalty's residual depth stays legal
MAX_V = 16         # vertices per convex piece
SUPPORT_TOL = 0.02  # mm: vertices this close to the extreme form the contact feature


# ---- geometry helpers ------------------------------------------------------------------------------------

def _polys(g):
    if g is None or g.is_empty:
        return []
    if g.geom_type == "Polygon":
        return [g]
    if hasattr(g, "geoms"):
        return [p for q in g.geoms for p in _polys(q)]
    return []


def _solid(g):
    """A geometry with area: lines, points and zero-area polygons get a thin buffer."""
    if g is None or g.is_empty:
        return None
    if not g.is_valid:
        g = g.buffer(0)
    if g.area < 1e-9:
        g = g.buffer(0.01)
    return None if g.is_empty else g


def _merge_convex(parts):
    """Greedy union of edge-sharing convex parts while the union stays convex (fewer pieces, same cover)."""
    parts = list(parts)
    if len(parts) > 150:
        return parts
    changed = True
    while changed:
        changed = False
        for i in range(len(parts)):
            for j in range(i + 1, len(parts)):
                a, b = parts[i], parts[j]
                if a.intersection(b).length <= 1e-9:
                    continue
                u = unary_union([a, b])
                if u.geom_type == "Polygon" and u.convex_hull.area - u.area <= 1e-9 * max(1.0, u.area):
                    parts[i] = u.convex_hull
                    del parts[j]
                    changed = True
                    break
            if changed:
                break
    return parts


def _bound_verts(poly):
    """Vertices (<= MAX_V) of a convex polygon containing `poly`."""
    h = poly.convex_hull
    v = np.asarray(h.exterior.coords)[:-1]
    if len(v) > MAX_V:
        # simplify moves the boundary in by at most tol; the mitre buffer moves it back out, so the cover holds
        tol = 0.02
        h2 = h.simplify(tol).buffer(tol, join_style="mitre").convex_hull
        v = np.asarray(h2.exterior.coords)[:-1]
        if len(v) > MAX_V:
            v = np.asarray(h.minimum_rotated_rectangle.exterior.coords)[:-1]
    return v


def _convex_pieces(geom):
    """Conservative convex cover of a geometry: list of (k, 2) vertex arrays."""
    g = _solid(geom)
    if g is None:
        return []
    out = []
    for p in _polys(g):
        hull = p.convex_hull
        if p.area >= 0.97 * hull.area:
            out.append(_bound_verts(p))
            continue
        tris = [t for t in _polys(shapely.constrained_delaunay_triangles(p)) if t.area > 1e-12]
        for q in _merge_convex(tris) or [hull]:
            out.append(_bound_verts(q))
    return out


def _eff(geom, side):
    """Local geometry in the 'effective' frame: y mirrored for a back-side body, so board = R(theta) p + t."""
    return affinity.scale(geom, xfact=1, yfact=-1, origin=(0, 0)) if side == "B" else geom


def _eff_pts(pts, side):
    p = np.asarray(pts, float).reshape(-1, 2).copy()
    if side == "B":
        p[:, 1] = -p[:, 1]
    return p


def _tf(X, bi, loc):
    """Effective-local points -> board. X (N+1, 3) poses (x, y, theta rad); bi (n,) body; loc (n, 2) or (n, k, 2)."""
    th = X[bi, 2]
    c, s = np.cos(th), np.sin(th)
    if loc.ndim == 3:
        c, s = c[:, None], s[:, None]
        tx, ty = X[bi, 0][:, None], X[bi, 1][:, None]
    else:
        tx, ty = X[bi, 0], X[bi, 1]
    lx, ly = loc[..., 0], loc[..., 1]
    return np.stack([c * lx + s * ly + tx, -s * lx + c * ly + ty], axis=-1)


def _acc(G, X, bi, pts, g):
    """Add dE/dpoint (n, 2) at board points riding bodies bi to the pose gradient G (x, y, theta)."""
    n = G.shape[0]
    G[:, 0] += np.bincount(bi, g[:, 0], n)
    G[:, 1] += np.bincount(bi, g[:, 1], n)
    r = pts - X[bi, :2]
    # d(point)/d(theta) = (r_y, -r_x) for the KiCad rotation sense
    G[:, 2] += np.bincount(bi, g[:, 0] * r[:, 1] - g[:, 1] * r[:, 0], n)


class _Pieces:
    """Convex pieces padded to a common vertex count (padding repeats the last vertex)."""

    def __init__(self, items):
        # items: [(verts (k,2) eff-local or board for the world body, body, side mask, through flag)]
        self.n = len(items)
        K = max([len(v) for v, *_ in items], default=3)
        self.V = np.zeros((self.n, K, 2))
        self.valid = np.zeros((self.n, K), bool)
        self.body = np.array([b for _, b, *_ in items], int)
        self.mask = np.array([m for _, _, m, _ in items], int)
        self.through = np.array([t for *_, t in items], bool)
        for i, (v, *_) in enumerate(items):
            k = len(v)
            self.V[i, :k] = v
            self.V[i, k:] = v[-1]
            self.valid[i, :k] = True
        self.c = (self.V * self.valid[..., None]).sum(1) / np.maximum(self.valid.sum(1), 1)[:, None]
        self.r = np.linalg.norm(self.V - self.c[:, None], axis=2).max(1) if self.n else np.zeros(0)


def _normals(V):
    E = np.roll(V, -1, axis=1) - V
    L = np.linalg.norm(E, axis=2)
    n = np.stack([-E[..., 1], E[..., 0]], -1) / np.maximum(L, 1e-12)[..., None]
    bad = L < 1e-9
    if bad.any():
        # padded (zero) edges reuse the first edge's normal: a duplicate axis is harmless
        n = np.where(bad[..., None], n[:, :1, :], n)
    return n


def _sat(VA, mA, VB, mB, margin):
    """Separating-axis penetration of convex pairs. Returns (hit index, depth, direction B should move, contact)."""
    axes = np.concatenate([_normals(VA), _normals(VB)], axis=1)
    PA = np.einsum("mad,mkd->mak", axes, VA)
    PB = np.einsum("mad,mkd->mak", axes, VB)
    minA, maxA, minB, maxB = PA.min(2), PA.max(2), PB.min(2), PB.max(2)
    o1, o2 = maxA - minB, maxB - minA
    o = np.minimum(o1, o2) + margin[:, None]
    ia = o.argmin(1)
    ar = np.arange(len(ia))
    depth = o[ar, ia]
    hit = np.nonzero(depth > 0)[0]
    if len(hit) == 0:
        return hit, depth[hit], np.zeros((0, 2)), np.zeros((0, 2))
    ia, depth = ia[hit], depth[hit]
    n = axes[hit, ia]
    plus = o1[hit, ia] <= o2[hit, ia]
    pa, pb = PA[hit, ia], PB[hit, ia]
    selA = np.where(plus[:, None], pa >= maxA[hit, ia][:, None] - SUPPORT_TOL, pa <= minA[hit, ia][:, None] + SUPPORT_TOL)
    selB = np.where(plus[:, None], pb <= minB[hit, ia][:, None] + SUPPORT_TOL, pb >= maxB[hit, ia][:, None] - SUPPORT_TOL)
    selA &= mA[hit]
    selB &= mB[hit]
    cA = (VA[hit] * selA[..., None]).sum(1) / np.maximum(selA.sum(1), 1)[:, None]
    cB = (VB[hit] * selB[..., None]).sum(1) / np.maximum(selB.sum(1), 1)[:, None]
    d = n * np.where(plus, 1.0, -1.0)[:, None]
    return hit, depth, d, 0.5 * (cA + cB)


def _side_mask(body):
    return 3 if body.both_sides else (2 if body.side == "B" else 1)


def _keepout_mask(design, layers):
    if ALL in layers:
        return 3
    m = (1 if design.layers and design.layers[0] in layers else 0) | (2 if design.layers and design.layers[-1] in layers else 0)
    return m or 3


def _region(design, extra=0.0):
    o = design.outline
    if o is None or o.is_empty or o.area <= 0:
        return None
    r = o.buffer(-(design.edge_clearance + extra)) if design.edge_clearance + extra > 0 else o
    return None if r.is_empty else r


def _width_factor(w):
    return math.sqrt(max(w, 0.05) / 0.2)


# ---- the energy model --------------------------------------------------------------------------------------

class _Model:
    def __init__(self, design: Design, plan: Plan | None, pushes, margin: float, gaps=None):
        self.d = design
        self.plan = plan
        self.margin = margin
        B = design.bodies
        self.N = N = len(B)
        self.W = N                                       # index of the world (walls), a fixed body at the origin
        self.fixed = np.array([b.fixed for b in B] + [True], bool)
        self.X0 = np.zeros((N + 1, 3))
        for i, b in enumerate(B):
            self.X0[i] = (b.x, b.y, math.radians(b.theta))
        # pads: effective-local centres
        self.pad_loc = []
        for b in B:
            pts = [(p.shape.centroid.x, p.shape.centroid.y) if not p.shape.is_empty else (0.0, 0.0) for p in b.pads]
            self.pad_loc.append(_eff_pts(pts, b.side) if pts else np.zeros((0, 2)))
        # outline pieces of bodies + walls
        items, self.radius = [], np.ones(N + 1)
        outl = []
        for i, b in enumerate(B):
            g = _solid(b.outline)
            if g is None:
                g = _solid(unary_union([p.shape for p in b.pads] + [c.shape for c in b.copper]))
            if g is None:
                g = Point(0, 0).buffer(0.1)
            g = _eff(g, b.side)
            outl.append(g)
            m = _side_mask(b)
            for v in _convex_pieces(g):
                items.append((v, i, m, False))
            env = np.asarray(g.envelope.exterior.coords) if g.envelope.geom_type == "Polygon" else np.zeros((1, 2))
            self.radius[i] = max(0.5, float(np.hypot(env[:, 0], env[:, 1]).max()))
        self.region = _region(design, SLACK)
        if self.region is not None:
            for p in _polys(self.region):
                for ring in p.interiors:
                    for v in _convex_pieces(Polygon(ring)):
                        items.append((v, self.W, 3, False))
        for kp, kl, kinds in design.keepouts:
            if "footprints" in set(kinds or ()):
                for v in _convex_pieces(_solid(kp).buffer(SLACK) if _solid(kp) is not None else None):
                    items.append((v, self.W, _keepout_mask(design, kl), False))
        self.O = _Pieces(items)
        # copper pieces, only when some through copper exists
        cu, has_t = [], False
        for i, b in enumerate(B):
            for p in list(b.pads) + list(b.copper):
                t = ALL in p.layers
                has_t |= t
                for v in _convex_pieces(_eff(p.shape, b.side) if _solid(p.shape) is not None else None):
                    cu.append((v, i, 3, t))
        self.C = _Pieces(cu) if has_t else None
        # containment points: outline piece corners and edge midpoints, plus copper corners outside the outline
        self.reg_ext = self.reg_bnd = None
        if self.region is not None:
            ob = self.O.body < N
            V, M = self.O.V[ob], self.O.valid[ob]
            mid = 0.5 * (V + np.roll(V, -1, axis=1))
            mm = M & np.roll(M, -1, axis=1)
            pts = np.concatenate([V[M], mid[mm]])
            bis = np.concatenate([np.repeat(self.O.body[ob], M.sum(1)), np.repeat(self.O.body[ob], mm.sum(1))])
            extra_p, extra_b = [], []
            for i, b in enumerate(B):
                for p in b.pads:
                    s = _solid(p.shape)
                    if s is not None and not outl[i].contains(_eff(s, b.side)):
                        for v in _convex_pieces(_eff(s, b.side)):
                            extra_p.append(v)
                            extra_b.append(np.full(len(v), i))
            if extra_p:
                pts = np.concatenate([pts] + extra_p)
                bis = np.concatenate([bis] + extra_b)
            self.cpt, self.cbi = pts, bis.astype(int)
            ext = unary_union([Polygon(p.exterior) for p in _polys(self.region)])
            self.reg_ext = ext
            self.reg_bnd = ext.boundary
            shapely.prepare(ext)
        # pushes: points converted to effective-local frames now, so they ride the bodies
        self.push = []
        for q in pushes or ():
            a = q.a if 0 <= q.a < N else self.W
            b = q.b if 0 <= q.b < N else self.W
            if a == b:
                continue
            pa, pb = np.asarray(q.pa, float), np.asarray(q.pb, float)
            la, lb = self._to_local(a, pa), self._to_local(b, pb)
            u = pb - pa
            d0 = float(np.linalg.norm(u))
            if d0 < 1e-9:
                u = self.X0[b, :2] - self.X0[a, :2] if a != self.W and b != self.W else np.array([1.0, 0.0])
                if np.linalg.norm(u) < 1e-9:
                    u = np.array([1.0, 0.0])
                u = u / np.linalg.norm(u)
            else:
                u = u / d0
            self.push.append((a, b, la, lb, u, d0 + float(q.mm)))
        if self.push:
            self.pa_b = np.array([p[0] for p in self.push])
            self.pb_b = np.array([p[1] for p in self.push])
            self.pa_l = np.array([p[2] for p in self.push])
            self.pb_l = np.array([p[3] for p in self.push])
            self.pu = np.array([p[4] for p in self.push])
            self.pwant = np.array([p[5] for p in self.push])
        self.gap = gaps.arrays(N) if gaps is not None and len(gaps) else None
        self.seg = None
        self.tension_scale = 1.0
        self.trust = None

    def _to_local(self, bi, p):
        if bi == self.W:
            return p.copy()
        x, y, th = self.X0[bi]
        c, s = math.cos(th), math.sin(th)
        dx, dy = p[0] - x, p[1] - y
        return np.array([c * dx - s * dy, s * dx + c * dy])

    def _pin(self, bi, pi):
        if not (0 <= bi < self.N) or not (0 <= pi < len(self.pad_loc[bi])):
            return None
        return self.pad_loc[bi][pi]

    # -- tension segments, rebuilt per stage (trees follow the bodies; band paths are fixed per call) --
    def set_wires(self, X):
        ea_b, ea_l, eb_b, eb_l, w, grp = [], [], [], [], [], []
        g_const, g_target, g_ten = [], [], []
        gid = {}
        d = self.d

        def group(net):
            spec = d.nets.get(net)
            if spec is None or spec.target_len is None:
                return -1
            if net not in gid:
                gid[net] = len(g_const)
                g_const.append(0.0)
                g_target.append(float(spec.target_len))
                g_ten.append(float(spec.tension))
            return gid[net]

        if self.plan is not None:
            for band in self.plan.bands:
                if tuple(band.a) == tuple(band.b):
                    continue           # plane stub: pulls nothing
                la, lb = self._pin(*band.a), self._pin(*band.b)
                if la is None or lb is None:
                    continue
                spec = d.nets.get(band.net)
                ten = band.tension if band.tension is not None else spec.tension if spec is not None else 1.0
                wt = ten * _width_factor(band.width or (spec.width if spec else 0.2))
                pts = []
                for _, leg in band.path or ():
                    for p in leg:
                        p = (float(p[0]), float(p[1]))
                        if not pts or (abs(pts[-1][0] - p[0]) + abs(pts[-1][1] - p[1])) > 1e-9:
                            pts.append(p)
                inner = np.asarray(pts[1:-1], float).reshape(-1, 2)
                g = group(band.net)
                if len(inner):
                    if g >= 0:
                        g_const[g] += float(np.linalg.norm(np.diff(inner, axis=0), axis=1).sum())
                    ea_b += [band.a[0], self.W]
                    ea_l += [la, inner[-1]]
                    eb_b += [self.W, band.b[0]]
                    eb_l += [inner[0], lb]
                    w += [wt, wt]
                    grp += [g, g]
                else:
                    ea_b.append(band.a[0]); ea_l.append(la); eb_b.append(band.b[0]); eb_l.append(lb)
                    w.append(wt); grp.append(g)
        else:
            for name, spec in d.nets.items():
                pins = [(bi, pi) for bi, pi in spec.pins if self._pin(bi, pi) is not None]
                if len(pins) < 2:
                    continue
                wt = spec.tension * _width_factor(spec.width) * (PLANE_W if spec.plane else 1.0)
                bi = np.array([p[0] for p in pins])
                loc = np.array([self._pin(*p) for p in pins])
                P = _tf(X, bi, loc)
                if len(pins) == 2:
                    edges = [(0, 1)]
                else:
                    D = np.linalg.norm(P[:, None] - P[None], axis=2) + 1e-9
                    T = minimum_spanning_tree(D).tocoo()
                    edges = list(zip(T.row, T.col))
                g = group(name)
                for i, j in edges:
                    ea_b.append(pins[i][0]); ea_l.append(loc[i]); eb_b.append(pins[j][0]); eb_l.append(loc[j])
                    w.append(wt); grp.append(g)
            links = getattr(d, "ground_links", None)      # ground hook: local ground groups pull before a plan
            for a, b, ten, wd in (links() if links is not None else []):
                la, lb = self._pin(*a), self._pin(*b)
                if la is None or lb is None:
                    continue
                ea_b.append(a[0]); ea_l.append(la); eb_b.append(b[0]); eb_l.append(lb)
                w.append(ten * _width_factor(wd)); grp.append(-1)
        self.seg = (np.array(ea_b, int), np.array(ea_l, float).reshape(-1, 2), np.array(eb_b, int),
                    np.array(eb_l, float).reshape(-1, 2), np.array(w, float), np.array(grp, int))
        self.g_const = np.array(g_const)
        self.g_target = np.array(g_target)
        self.g_ten = np.array(g_ten)

    # -- energy and gradient --
    def eval(self, X, wo, wc, grad=True):
        G = np.zeros_like(X) if grad else None
        E = {"tension": 0.0, "length": 0.0, "pressure": 0.0, "gaps": 0.0, "overlap": 0.0, "containment": 0.0}
        # tension
        if self.seg is not None and len(self.seg[0]):
            ab, al, bb, bl, w, grp = self.seg
            Pa, Pb = _tf(X, ab, al), _tf(X, bb, bl)
            dv = Pb - Pa
            L = np.sqrt((dv * dv).sum(1) + EPS_LEN ** 2)
            free = grp < 0
            coef = np.where(free, w, 0.0)
            E["length"] = float(L.sum())
            et = float((w[free] * L[free]).sum())
            if (~free).any():
                Lg = np.bincount(grp[~free], L[~free], len(self.g_target)) + self.g_const
                T = np.maximum(self.g_target, 1.0)
                dev = Lg - self.g_target
                et += float((self.g_ten * dev ** 2 / (2 * T)).sum())
                coef[~free] = (self.g_ten * dev / T)[grp[~free]]
            E["tension"] = et * self.tension_scale
            if grad:
                gb = (coef * self.tension_scale / L)[:, None] * dv
                _acc(G, X, bb, Pb, gb)
                _acc(G, X, ab, Pa, -gb)
        # pressure
        if self.push:
            Pa, Pb = _tf(X, self.pa_b, self.pa_l), _tf(X, self.pb_b, self.pb_l)
            cur = ((Pb - Pa) * self.pu).sum(1)
            de = np.maximum(0.0, self.pwant - cur)
            E["pressure"] = float(K_PUSH * (de ** 2).sum())
            if grad:
                g = (2 * K_PUSH * de)[:, None] * self.pu
                _acc(G, X, self.pb_b, Pb, -g)
                _acc(G, X, self.pa_b, Pa, g)
        # standing gaps: |Pb - Pa| >= need between features that ride the bodies
        if self.gap is not None:
            ab, al, bb, bl, need = self.gap
            Pa, Pb = _tf(X, ab, al), _tf(X, bb, bl)
            dv = Pb - Pa
            dist = np.sqrt((dv * dv).sum(1) + 1e-12)
            de = np.maximum(0.0, need - dist)
            h = GAP_HUBER
            E["gaps"] = float(K_GAP * np.where(de < h, de ** 2, h * (2 * de - h)).sum())
            if grad and de.any():
                g = (2 * K_GAP * np.minimum(de, h) / dist)[:, None] * dv
                _acc(G, X, bb, Pb, -g)
                _acc(G, X, ab, Pa, g)
        # overlap of outlines (and walls)
        self._last_c = None
        ov, ct = self._pairs(X, self.O, outline=True)
        cu = (0.0, 0.0)
        if self.C is not None:
            cu = self._pairs(X, self.C, outline=False)
        if grad:
            for res in (self._last_o, self._last_c):
                if res is None:
                    continue
                ia, ib, dep, dirv, cp, wts = res
                g = (2 * wts * dep)[:, None] * dirv
                _acc(G, X, ia, cp, g)
                _acc(G, X, ib, cp, -g)
        E["overlap"] = ov + cu[0]
        E["containment"] = ct + cu[1]
        # containment against the outline's exterior
        if self.reg_ext is not None and len(self.cpt):
            mv = ~self.fixed[self.cbi]
            bi, loc = self.cbi[mv], self.cpt[mv]
            P = _tf(X, bi, loc)
            out = ~shapely.contains_xy(self.reg_ext, P[:, 0], P[:, 1])
            if out.any():
                Po = P[out]
                lines = shapely.shortest_line(shapely.points(Po), self.reg_bnd)
                Q = shapely.get_coordinates(lines).reshape(-1, 2, 2)[:, 1]
                v = Q - Po
                E["containment"] += float((v * v).sum())
                if grad:
                    _acc(G, X, bi[out], Po, -2 * wc * v)
        E["total"] = E["tension"] + E["pressure"] + E["gaps"] + wo * E["overlap"] + wc * E["containment"]
        if grad:
            G[self.fixed] = 0.0
        return E, G

    def _pairs(self, X, Pc, outline):
        """Broad phase + SAT for one piece set. Returns (overlap depth^2 sum, wall depth^2 sum); keeps the contacts."""
        store = "_last_o" if outline else "_last_c"
        setattr(self, store, None)
        if Pc.n < 2:
            return 0.0, 0.0
        C = _tf(X, Pc.body, Pc.c)
        if outline:
            tree = cKDTree(C)
            pr = tree.query_pairs(2 * Pc.r.max() + self.margin + 1e-6, output_type="ndarray")
        else:
            ti = np.nonzero(Pc.through)[0]
            if not len(ti):
                return 0.0, 0.0
            tree = cKDTree(C)
            lst = tree.query_ball_point(C[ti], Pc.r[ti] + Pc.r.max() + self.margin + 1e-6)
            pr = np.array([(t, j) for t, js in zip(ti, lst) for j in js], int).reshape(-1, 2)
        if not len(pr):
            return 0.0, 0.0
        i, j = pr[:, 0], pr[:, 1]
        bi, bj = Pc.body[i], Pc.body[j]
        keep = (bi != bj) & ~(self.fixed[bi] & self.fixed[bj])
        if outline:
            keep &= (Pc.mask[i] & Pc.mask[j]) != 0
        else:
            # a through pair is seen from both ends: keep one
            keep &= ~(Pc.through[j] & (j < i))
        keep &= np.linalg.norm(C[i] - C[j], axis=1) <= Pc.r[i] + Pc.r[j] + self.margin + 1e-6
        i, j = i[keep], j[keep]
        if not len(i):
            return 0.0, 0.0
        wall = (Pc.body[i] == self.W) | (Pc.body[j] == self.W)
        marg = np.where(wall, 0.0, self.margin)
        VA, VB = _tf(X, Pc.body[i], Pc.V[i]), _tf(X, Pc.body[j], Pc.V[j])
        hit, dep, dirv, cp = _sat(VA, Pc.valid[i], VB, Pc.valid[j], marg)
        if not len(hit):
            return 0.0, 0.0
        wl = wall[hit]
        wts = np.where(wl, self._wc, self._wo)
        setattr(self, store, (Pc.body[i[hit]], Pc.body[j[hit]], dep, dirv, cp, wts))
        return float((dep[~wl] ** 2).sum()), float((dep[wl] ** 2).sum())

    def total(self, X, wo, wc, grad=True):
        self._wo, self._wc = wo, wc
        return self.eval(X, wo, wc, grad)


def _restricted(design):
    return [i for i, b in enumerate(design.bodies) if not b.fixed and b.angles]


def _snap(theta_deg, angles):
    a = np.asarray(angles, float)
    diff = np.abs((a - theta_deg + 180.0) % 360.0 - 180.0)
    return float(a[int(diff.argmin())]) % 360.0


def _write(design, X, snapped):
    for i, b in enumerate(design.bodies):
        if b.fixed:
            continue
        b.x, b.y = float(X[i, 0]), float(X[i, 1])
        b.theta = snapped.get(i, math.degrees(X[i, 2]) % 360.0)


def _minimize(m, X, wo, wc, maxiter, free=None, max_step=0.25):
    """FIRE (damped dynamics that drops velocity on an uphill step) on (x, y, theta x radius).

    Chosen over L-BFGS: the contact torques are an approximate gradient and the depth is only piecewise smooth, which
    breaks line searches; FIRE only needs forces that point downhill on average. Each body moves at most `max_step`
    mm (arc length for turns) per step, so large weights cannot throw bodies across the board."""
    N = m.N
    mov = ~m.fixed[:N]
    if free is not None:
        mov &= free
    idx = np.nonzero(mov)[0]
    if not len(idx) or maxiter <= 0:
        return X
    X = X.copy()
    rot = np.array([m.d.bodies[i].angles is None for i in idx], float)
    R = m.radius[idx]
    o = m.d.outline
    box = o.bounds if o is not None and not o.is_empty else None
    v = np.zeros((len(idx), 3))
    dt = dt_max = None
    alpha, npos = 0.1, 0
    best_e, best_x = math.inf, X.copy()
    for _ in range(int(maxiter)):
        E, G = m.total(X, wo, wc)
        m.nit += 1
        e = E["total"]
        if e < best_e:
            best_e, best_x = e, X.copy()
        F = -np.stack([G[idx, 0], G[idx, 1], G[idx, 2] / R * rot], axis=1)
        fn = np.linalg.norm(F)
        if fn < 1e-9:
            break
        if dt is None:
            # first step moves the hardest-pushed body by a fifth of max_step, whatever the weights' scale
            fmax = float(np.linalg.norm(F, axis=1).max())
            dt = math.sqrt(0.2 * max_step / fmax)
            dt_max, dt_min = 10 * dt, 0.01 * dt
        if (F * v).sum() > 0:
            vn = np.linalg.norm(v)
            v = (1 - alpha) * v + alpha * vn * F / fn
            npos += 1
            if npos > 5:
                dt = min(dt * 1.1, dt_max)
                alpha *= 0.99
        else:
            v[:] = 0.0
            dt *= 0.5
            alpha, npos = 0.1, 0
        v += dt * F
        dz = dt * v
        n = np.linalg.norm(dz, axis=1)
        big = n > max_step
        if big.any():
            dz[big] *= (max_step / n[big])[:, None]
            v[big] *= (max_step / n[big])[:, None]
        X[idx, 0] += dz[:, 0]
        X[idx, 1] += dz[:, 1]
        X[idx, 2] += dz[:, 2] / R
        if m.trust is not None:
            # trust region: a plan's tangents and gaps are only valid near the poses it was made for
            ref, r = m.Xref[idx], m.trust
            off = X[idx, :2] - ref[:, :2]
            n = np.linalg.norm(off, axis=1)
            far = n > r
            if far.any():
                X[idx[far], :2] = ref[far, :2] + off[far] * (r / n[far])[:, None]
            X[idx, 2] = ref[:, 2] + np.clip(X[idx, 2] - ref[:, 2], -r / R, r / R)
        if box is not None:
            X[idx, 0] = np.clip(X[idx, 0], box[0], box[2])
            X[idx, 1] = np.clip(X[idx, 1], box[1], box[3])
        dt = max(dt, dt_min)
    E = m.total(X, wo, wc, grad=False)[0]["total"]
    return X if E <= best_e else best_x


def _shape_key(b):
    o = b.outline
    if o is None or o.is_empty:
        return None
    return (round(o.area, 4), tuple(round(v, 4) for v in o.bounds), len(b.pads), b.side, b.angles, b.both_sides)


def _escapes(m, X, wo, wc, rng, budget=24):
    """Discrete moves kept only when the stage energy drops."""
    B = m.d.bodies
    mov = [i for i in range(m.N) if not B[i].fixed]
    if not mov:
        return X, 0
    E0 = m.total(X, wo, wc, grad=False)[0]["total"]
    acc = 0
    cands = []
    for i in rng.permutation(mov)[:budget]:
        i = int(i)
        if B[i].angles:
            for a in B[i].angles:
                cands.append(("turn_to", i, math.radians(float(a))))
        else:
            for dt in (90.0, 180.0, 270.0):
                cands.append(("turn", i, math.radians(dt)))
    groups = {}
    for i in mov:
        k = _shape_key(B[i])
        if k is not None:
            groups.setdefault(k, []).append(i)
    pairs = [(a, b) for g in groups.values() if len(g) > 1 for ai, a in enumerate(g) for b in g[ai + 1:]]
    if pairs:
        for k in rng.permutation(len(pairs))[:budget]:
            cands.append(("swap",) + pairs[int(k)])
    for c in cands:
        Y = X.copy()
        if c[0] == "turn":
            Y[c[1], 2] += c[2]
        elif c[0] == "turn_to":
            if abs((Y[c[1], 2] - c[2] + math.pi) % (2 * math.pi) - math.pi) < 1e-9:
                continue
            Y[c[1], 2] = c[2]
        else:
            a, b = c[1], c[2]
            Y[[a, b]] = X[[b, a]]
        E = m.total(Y, wo, wc, grad=False)[0]["total"]
        if E < E0 - 1e-9:
            X, E0 = Y, E
            acc += 1
    return X, acc


def _relocate(m, X, bodies, wo, wc, rng, n=48):
    """Jump each stuck body to the best of n random spots and turns (kept only when the energy drops): a body wedged
    between walls has no downhill path out."""
    B = m.d.bodies
    o = m.region if m.region is not None else m.d.outline
    if o is None or o.is_empty:
        return X, 0
    x0, y0, x1, y1 = o.bounds
    E0 = m.total(X, wo, wc, grad=False)[0]["total"]
    acc = 0
    for i in bodies:
        if B[i].fixed:
            continue
        angs = [math.radians(a) for a in B[i].angles] if B[i].angles else [X[i, 2] + k * math.pi / 2 for k in range(4)]
        best = None
        for _ in range(n):
            Y = X.copy()
            if m.trust is not None:
                # inside the trust region: keep the angle, jump within the radius
                a, r = rng.uniform(0, 2 * math.pi), m.trust * math.sqrt(rng.uniform())
                Y[i, 0], Y[i, 1] = m.Xref[i, 0] + r * math.cos(a), m.Xref[i, 1] + r * math.sin(a)
            else:
                Y[i, 0], Y[i, 1] = rng.uniform(x0, x1), rng.uniform(y0, y1)
                Y[i, 2] = angs[int(rng.integers(len(angs)))]
            E = m.total(Y, wo, wc, grad=False)[0]["total"]
            if E < E0 - 1e-9 and (best is None or E < best[0]):
                best = (E, Y)
        if best is not None:
            E0, X = best
            acc += 1
    return X, acc


def _movable_items(design):
    """Violations a move can fix: those involving a movable body (a fixed connector over the edge is the design's)."""
    B = design.bodies
    return [it for it in legal(design) if not B[it[1]].fixed or (it[2] >= 0 and not B[it[2]].fixed)]


def _viol_score(items):
    return sum(d for *_, d in items)


def portal_kinds(plan, only_over=True):
    """{portal index: kind} of the plan's (overfull) portals. Kinds:
    same-part  both ends on one body (pad rows, fine pitch): no move opens it;
    pad-exit   an end on a body where every band through it starts or ends (a pad's way out);
    via        an end on a planned via;
    open       an end in open space (a piece of a longer gap);
    part-edge  a body and the board edge or a keep-out;
    part-part  two bodies.
    On real boards the plan's pad-exit and same-part overflow does not predict draw failures (obd-solar: 113 of
    122 mm pad-exit, 4 failed bands); part-part, part-edge and open gaps are the ones a move should open."""
    thru = {}
    for bi, b in enumerate(plan.bands):
        for _L, ps in b.legs:
            for p in ps:
                thru.setdefault(p, set()).add(bi)
    out = {}
    for i, p in enumerate(plan.portals):
        if only_over and p.over <= 1e-9:
            continue
        a, b = p.owner_a, p.owner_b
        if a == b and a >= 0:
            k = "same-part"
        elif a == -2 or b == -2:
            k = "via"
        else:
            bands = thru.get(i, ())
            ends = [o for o in (a, b) if o >= 0]
            if bands and any(all(o in (plan.bands[x].a[0], plan.bands[x].b[0]) for x in bands) for o in ends):
                k = "pad-exit"
            elif a == -3 or b == -3:
                k = "open"
            elif a == -1 or b == -1:
                k = "part-edge"
            else:
                k = "part-part"
        out[i] = k
    return out


DRIVEN = ("part-part", "part-edge", "open")


def driven_overflow(plan, kinds=None):
    """Overflow of the gaps a move should open (see `portal_kinds`), mm."""
    kinds = portal_kinds(plan) if kinds is None else kinds
    return float(sum(plan.portals[i].over for i, k in kinds.items() if k in DRIVEN))


class Gaps:
    """Standing minimum separations between features of two bodies (or a body and a fixed wall), per layer.

    The rule: the gap between two parts must stay at least as wide as the bands that pass between them. Each gap
    is two body-local points (they ride the bodies) and a needed distance. It is learnt from every plan's loaded
    portals (need = portal span - usable width + load, so a full portal holds and an overfull one opens) and from
    Pushes (need = span + mm). A gap the planner keeps loading holds its largest need; one it stops loading shrinks
    by `decay` per round and is dropped after `keep` idle rounds, so room is given back slowly, not snapped shut."""

    def __init__(self, decay=0.85, keep=6, quantum=0.5):
        self.items = {}        # key -> [a, b, la, lb, need, layer, idle, fresh]
        self.decay, self.keep, self.q = decay, keep, quantum

    def __len__(self):
        return len(self.items)

    def begin(self):
        for it in self.items.values():
            it[7] = False

    def end(self):
        for k in list(self.items):
            it = self.items[k]
            if not it[7]:
                it[4] *= self.decay
                it[6] += 1
                if it[6] > self.keep:
                    del self.items[k]

    def _local(self, design, i, p):
        p = np.asarray(p, float)
        if i < 0:
            return p.copy()
        b = design.bodies[i]
        th = math.radians(b.theta)
        c, s = math.cos(th), math.sin(th)
        dx, dy = p[0] - b.x, p[1] - b.y
        return np.array([c * dx - s * dy, s * dx + c * dy])   # effective-local frame (see _eff)

    def note(self, design, a, b, pa, pb, need, layer=""):
        N = len(design.bodies)
        a = a if 0 <= a < N else -1
        b = b if 0 <= b < N else -1
        if a == b or (a < 0 or design.bodies[a].fixed) and (b < 0 or design.bodies[b].fixed):
            return
        if not math.isfinite(need) or need <= 0:
            return
        la, lb = self._local(design, a, pa), self._local(design, b, pb)
        if (a, b) > (b, a):
            a, b, la, lb = b, a, lb, la
        key = (a, b, layer, *np.round(np.concatenate([la, lb]) / self.q).astype(int).tolist())
        it = self.items.get(key)
        if it is None:
            self.items[key] = [a, b, la, lb, float(need), layer, 0, True]
        elif it[7]:
            it[4] = max(it[4], float(need))
        else:
            it[4] = max(float(need), self.decay * it[4])
            it[6], it[7] = 0, True

    def from_plan(self, design, plan, slack=0.0, reach=30.0):
        """Every loaded portal between two different owners (a planned via is not a feature: it moves with plans).

        A portal with an end in open space (mesh.OPEN, -3: a grid vertex) is one piece of a longer wall-to-wall gap
        whose capacity it reports; the walls of that gap are found by casting along the portal's line to the first
        copper on its layer (or the board edge), and the gap is held between those two hit points.
        `slack` mm is added to each loaded gap's need: room for one more band, so the next plan's small shifts fit."""
        kinds = portal_kinds(plan, only_over=False)
        open_groups = {}
        for i, p in enumerate(plan.portals):
            if p.load <= 1e-9 or p.owner_a == p.owner_b:
                continue
            if p.owner_a == -2 or p.owner_b == -2:
                continue
            if p.owner_a < -2 or p.owner_b < -2:
                # pieces of one gap report the same capacity and load: cast once per group
                key = (p.layer, round(p.length, 4), round(p.load, 4))
                open_groups.setdefault(key, p)
                continue
            span = math.dist(p.a, p.b)
            need = span - p.length + p.load + slack
            if kinds.get(i) == "pad-exit":
                need = min(need, span)     # held at its present width, never asked to open (see portal_kinds)
            self.note(design, p.owner_a, p.owner_b, p.a, p.b, need, p.layer)
        if not open_groups:
            return
        walls = {}
        for (layer, _ln, _ld), p in open_groups.items():
            if layer not in walls:
                cu = design.copper_on(layer)
                geo = [g for g, *_ in cu]
                walls[layer] = (shapely.STRtree(geo) if geo else None, geo, [bi for _, _, bi, _ in cu],
                                design.outline.boundary if design.outline is not None else None)
            ends = []
            a, b = np.asarray(p.a, float), np.asarray(p.b, float)
            u = b - a
            n = float(np.linalg.norm(u))
            if n < 1e-9:
                continue
            u /= n
            for owner, start, d in ((p.owner_a, a, -u), (p.owner_b, b, u)):
                if owner >= -1:
                    ends.append((owner, start))
                else:
                    ends.append(self._cast(walls[layer], start, d, reach))
            if any(e is None for e in ends) or ends[0][0] == ends[1][0]:
                continue
            (oa, pa), (ob, pb) = ends
            span = float(np.linalg.norm(pb - pa))
            self.note(design, oa, ob, pa, pb, span - p.length + p.load + slack, layer)

    @staticmethod
    def _cast(wall, start, d, reach):
        """First wall hit from `start` along unit `d`: (body index or -1 for the board edge, point) or None."""
        tree, geo, owner, edge = wall
        ray = LineString([start + 1e-4 * d, start + reach * d])
        best = None
        cands = [(i, geo[i]) for i in tree.query(ray, predicate="intersects")] if tree is not None else []
        if edge is not None:
            cands.append((-1, edge))
        for i, g in cands:
            x = ray.intersection(g)
            if x.is_empty:
                continue
            pts = shapely.get_coordinates(x)
            t = (pts - start) @ d
            k = int(np.argmin(t))
            if best is None or t[k] < best[0]:
                best = (float(t[k]), -1 if i == -1 else owner[i], pts[k])
        return None if best is None else (best[1], best[2])

    def from_pushes(self, design, pushes):
        for q in pushes:
            self.note(design, q.a, q.b, q.pa, q.pb, math.dist(q.pa, q.pb) + float(q.mm), q.layer)

    def arrays(self, N):
        """(body a, local a, body b, local b, need) with the world (walls) as body N."""
        its = list(self.items.values())
        ab = np.array([N if it[0] < 0 else it[0] for it in its], int)
        bb = np.array([N if it[1] < 0 else it[1] for it in its], int)
        return (ab, np.array([it[2] for it in its]).reshape(-1, 2), bb, np.array([it[3] for it in its]).reshape(-1, 2),
                np.array([it[4] for it in its]))

    def short(self, design):
        """Gaps narrower than they need to be now: (count, total mm short)."""
        if not self.items:
            return 0, 0.0
        X = np.array([(b.x, b.y, math.radians(b.theta)) for b in design.bodies] + [(0.0, 0.0, 0.0)])
        ab, al, bb, bl, need = self.arrays(len(design.bodies))
        d = np.linalg.norm(_tf(X, bb, bl) - _tf(X, ab, al), axis=1)
        de = np.maximum(0.0, need - d)
        return int((de > 1e-3).sum()), float(de.sum())


# ---- public API ----------------------------------------------------------------------------------------------

def energy(design: Design, plan: Plan | None = None, pushes=(), margin: float = 0.25) -> dict:
    """Energy terms at the current poses. overlap / containment are sums of depth^2 (mm^2); total weighs them by
    W_REF; length is the plain length of the tension connections."""
    m = _Model(design, plan, pushes, margin)
    m.set_wires(m.X0)
    return m.total(m.X0, W_REF, W_REF, grad=False)[0]


def seed(design: Design, seed: int = 0) -> None:
    """First poses of the movable bodies from connectivity alone (quadratic placement, spread into the outline)."""
    B = design.bodies
    N = len(B)
    mov = np.array([not b.fixed for b in B], bool)
    if not mov.any():
        return
    rng = np.random.default_rng(seed)
    region = _region(design, 0.5) or _region(design) or (design.outline if design.outline is not None
                                                         and not design.outline.is_empty else None)
    if region is None:
        region = Polygon([(0, 0), (100, 0), (100, 100), (0, 100)])
    cx, cy = region.centroid.x, region.centroid.y
    # body graph: clique per net with weight 2 w / k, plane nets weak
    rows, cols, vals = [], [], []
    for spec in design.nets.values():
        bs = sorted({bi for bi, _ in spec.pins if 0 <= bi < N})
        k = len(bs)
        if k < 2:
            continue
        w = spec.tension * _width_factor(spec.width) * (PLANE_W if spec.plane else 1.0) * 2.0 / k
        for a in range(k):
            for b in range(a + 1, k):
                rows += [bs[a], bs[b]]
                cols += [bs[b], bs[a]]
                vals += [w, w]
    links = getattr(design, "ground_seed_links", None)    # ground hook: group members start together
    for a, b, w in (links() if links is not None else []):
        rows += [a, b]
        cols += [b, a]
        vals += [w, w]
    A = coo_matrix((vals, (rows, cols)), shape=(N, N)).tocsr()
    deg = np.asarray(A.sum(1)).ravel()
    L = (coo_matrix((deg, (range(N), range(N))), shape=(N, N)) - A).tocsr()
    mi, fi = np.nonzero(mov)[0], np.nonzero(~mov)[0]
    reg = 1e-3 * max(float(deg.mean()), 1e-3)
    Lmm = L[mi][:, mi] + coo_matrix((np.full(len(mi), reg), (range(len(mi)), range(len(mi))))).tocsr()
    fx = np.array([B[i].x for i in fi]) if len(fi) else np.zeros(0)
    fy = np.array([B[i].y for i in fi]) if len(fi) else np.zeros(0)
    Lmf = L[mi][:, fi]
    rx = reg * cx - (Lmf @ fx if len(fi) else 0)
    ry = reg * cy - (Lmf @ fy if len(fi) else 0)
    try:
        xq = np.atleast_1d(spsolve(Lmm.tocsc(), rx))
        yq = np.atleast_1d(spsolve(Lmm.tocsc(), ry))
        if not (np.isfinite(xq).all() and np.isfinite(yq).all()):
            raise ValueError
    except Exception:
        xq, yq = np.full(len(mi), cx), np.full(len(mi), cy)
    xq = xq + rng.normal(0, 1e-3, len(mi))
    yq = yq + rng.normal(0, 1e-3, len(mi))
    # spread: rank by quadratic coordinate, place at area quantiles of the region's box, blend with the scaled solution
    x0, y0, x1, y1 = region.bounds
    area = np.array([max(B[i].outline.area if B[i].outline is not None else 1.0, 0.1) for i in mi])

    def spread(q, lo, hi):
        o = np.argsort(q, kind="stable")
        cum = (np.cumsum(area[o]) - 0.5 * area[o]) / area.sum()
        r = np.empty_like(q)
        r[o] = lo + cum * (hi - lo)
        s = q.std()
        sc = (q - q.mean()) / s * (hi - lo) / math.sqrt(12) + 0.5 * (lo + hi) if s > 1e-9 else np.full_like(q, 0.5 * (lo + hi))
        return 0.7 * r + 0.3 * np.clip(sc, lo, hi)

    xs, ys = spread(xq, x0, x1), spread(yq, y0, y1)
    inside = shapely.contains_xy(region, xs, ys)
    for k in np.nonzero(~inside)[0]:
        p = nearest_points(region, Point(xs[k], ys[k]))[0]
        xs[k], ys[k] = p.x, p.y
    for k, i in enumerate(mi):
        B[i].x, B[i].y = float(xs[k]), float(ys[k])
    # angles: best of 4 (or of the allowed set) by distance of each pad to the other pins of its net
    pin_net = {}
    for name, spec in design.nets.items():
        for bi, pi in spec.pins:
            if 0 <= bi < N and 0 <= pi < len(B[bi].pads):
                pin_net.setdefault(bi, []).append((pi, spec))
    for i in mi:
        b = B[i]
        opts = list(b.angles) if b.angles else [0.0, 90.0, 180.0, 270.0]
        best, bt = None, opts[0]
        for t in opts:
            b.theta = float(t) % 360.0
            c = 0.0
            for pi, spec in pin_net.get(i, ()):
                others = [design.pad_point(bj, pj) for bj, pj in spec.pins if bj != i and 0 <= bj < N
                          and 0 <= pj < len(B[bj].pads)]
                if not others:
                    continue
                p = design.pad_point(i, pi)
                o = np.mean(others, axis=0)
                c += spec.tension * (PLANE_W if spec.plane else 1.0) * math.hypot(p[0] - o[0], p[1] - o[1])
            if best is None or c < best - 1e-9:
                best, bt = c, float(t) % 360.0
        b.theta = bt


def relax(design: Design, plan: Plan | None = None, pushes=(), iters: int = 400, seed: int = 0, margin: float = 0.25,
          final: bool = False, gaps: Gaps | None = None, trust: float | None = None, tension: float = 1.0) -> dict:
    """Minimise the energy over the movable bodies' poses, in place. See the module docstring.

    gaps: standing minimum separations (`Gaps`) the loop carries between rounds. trust: mm; when given, no body
    moves farther than this (turns: arc length at its radius) and the discrete escapes are off, so a round stays
    where its plan is valid. tension: scale of the tension term (0 = bands pull nothing)."""
    t0 = time.time()
    B = design.bodies
    m = _Model(design, plan, pushes, margin, gaps)
    m.nit = 0
    X = m.X0.copy()
    if trust is not None:
        m.trust, m.Xref = float(trust), X.copy()
    m.tension_scale = float(tension)
    snapped = {}
    for i in _restricted(design):
        snapped[i] = _snap(B[i].theta, B[i].angles)
        X[i, 2] = math.radians(snapped[i])
    m.set_wires(X)
    before = m.total(X, W_REF, W_REF, grad=False)[0]
    rng = np.random.default_rng(seed)
    n_st = 8
    per = max(4, iters // n_st)
    # start soft only when bodies overlap a lot (a fresh seed); a settled board keeps its order
    crowded = before["overlap"] > 0.05 * max(1, m.N)
    ws = list(np.geomspace(0.05 if crowded else 2.0, 50.0, n_st))
    if final:
        ws += [300.0, 2000.0]
    if trust is not None and not crowded:
        # a small step from legal poses: no ramp (bodies must not pass through each other), one stage
        ws, per = [W_STEP], max(4, iters)
    accepted = 0
    for k, wo in enumerate(ws):
        wc = max(5.0, 2.0 * wo)     # walls win a squeeze against bodies: they cannot give way
        m.set_wires(X)
        X = _minimize(m, X, wo, wc, per)
        if k < len(ws) - 2 and trust is None:
            X, a = _escapes(m, X, wo, wc, rng)
            accepted += a
    for i in snapped:
        snapped[i] = _snap(math.degrees(X[i, 2]), B[i].angles)
        X[i, 2] = math.radians(snapped[i])
    _write(design, X, snapped)
    items = _movable_items(design)
    note = ""
    if final and items:
        best = (_viol_score(items), X.copy())
        wo = 2000.0
        for t in range(8):
            involved = {a for _, a, b, _ in items if a >= 0} | {b for _, a, b, _ in items if b >= 0}
            free = np.zeros(m.N, bool)
            free[list(involved)] = True
            if t >= 2:
                free[:] = True          # neighbours have to give way too
            if t >= 4 and m.trust is not None:
                m.trust *= 2.0          # legality beats staying near the plan
            wo *= 2.5
            m.tension_scale = 0.2 * tension   # legality first; tension only steers where the room is taken
            if t % 2 == 1:
                X, a = _relocate(m, X, sorted(involved), wo, 4 * wo, rng)
                accepted += a
            X = _minimize(m, X, wo, 4 * wo, per, free=free)
            _write(design, X, snapped)
            items = _movable_items(design)
            if _viol_score(items) < best[0]:
                best = (_viol_score(items), X.copy())
            if not items:
                break
        m.tension_scale = float(tension)
        if items:
            X = best[1]
            _write(design, X, snapped)
            items = _movable_items(design)
            note = "board too full or blocked: returned the least illegal poses found"
    m.set_wires(X)
    after = m.total(X, W_REF, W_REF, grad=False)[0]
    return {"before": before, "after": after, "moves": accepted, "iterations": m.nit, "legal": not items,
            "violations": len(items), "note": note, "seconds": time.time() - t0}


def legal(design: Design, margin: float = 0.0) -> list:
    """Exact check at the current poses: [(kind, body a, body b or -1, depth mm)]; kinds overlap, copper, outside,
    keepout. Overlap/copper pairs closer than `margin` count (touching counts only when margin > 0)."""
    B = design.bodies
    out = []
    outs, cop = [], []
    for b in B:
        g = _solid(b.outline)
        outs.append(b.place(g) if g is not None else None)
        cop.append([(b.place(s), ALL in p.layers) for p in list(b.pads) + list(b.copper)
                    if (s := _solid(p.shape)) is not None])

    def depth(a, c):
        dist = a.distance(c)
        if dist > 0:
            return margin - dist
        inter = a.intersection(c)
        if inter.area <= 1e-9:
            return margin if margin > 0 else 0.0
        r = inter.minimum_rotated_rectangle
        v = np.asarray(r.exterior.coords)
        s = np.linalg.norm(np.diff(v, axis=0), axis=1)
        return margin + float(s.min())

    idx = [i for i, g in enumerate(outs) if g is not None]
    if idx:
        tree = shapely.STRtree([outs[i] for i in idx])
        qa, qb = tree.query([outs[i] for i in idx], predicate="dwithin", distance=margin) if margin > 0 else \
            tree.query([outs[i] for i in idx], predicate="intersects")
        for a, b in zip(qa, qb):
            i, j = idx[a], idx[b]
            if i >= j:
                continue
            bi, bj = B[i], B[j]
            if not (bi.both_sides or bj.both_sides or bi.side == bj.side):
                continue
            dp = depth(outs[i], outs[j])
            if dp > 1e-9:
                out.append(("overlap", i, j, dp))
    # through copper against every other body's copper, any side
    flat = [(i, g, t) for i, lst in enumerate(cop) for g, t in lst]
    if any(t for *_, t in flat):
        tree = shapely.STRtree([g for _, g, _ in flat])
        seen = set()
        for k, (i, g, t) in enumerate(flat):
            if not t:
                continue
            for h in tree.query(g, predicate="dwithin", distance=margin) if margin > 0 else \
                    tree.query(g, predicate="intersects"):
                j, gj, tj = flat[h]
                if j == i:
                    continue
                key = (min(k, h), max(k, h))
                if tj and key in seen:
                    continue
                seen.add(key)
                dp = depth(g, gj)
                if dp > 1e-9:
                    out.append(("copper", i, j, dp))
    region = _region(design)
    if design.outline is not None and not design.outline.is_empty:
        for i, b in enumerate(B):
            parts = ([outs[i]] if outs[i] is not None else []) + [g for g, _ in cop[i]]
            if not parts:
                continue
            g = unary_union(parts)
            if region is None:
                out.append(("outside", i, -1, 1.0))
                continue
            diff = g.difference(region)
            if diff.area > 1e-9:
                pts = shapely.points(shapely.get_coordinates(g))
                dmax = float(shapely.distance(region, pts).max()) if len(pts) else 0.0
                out.append(("outside", i, -1, max(dmax, math.sqrt(diff.area))))
    for kp, kl, kinds in design.keepouts:
        if "footprints" not in set(kinds or ()):
            continue
        km = _keepout_mask(design, kl)
        for i, b in enumerate(B):
            if outs[i] is None or not (_side_mask(b) & km):
                continue
            inter = outs[i].intersection(kp)
            if inter.area > 1e-9:
                out.append(("keepout", i, -1, depth(outs[i], kp)))
    return out
