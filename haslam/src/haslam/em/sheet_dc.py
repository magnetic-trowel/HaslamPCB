# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""DC solve of one net's copper as resistive sheets, on a square grid cut by the copper's true outline.

The raster of haslam.em.mesh has one node per cell: a cut narrower than a cell and a bit (a 0.1 mm track with 0.1 mm
clearance through a plane is a 0.3 mm slot) then closes or stays open by where it falls on the grid. Here

  * every connected piece of copper inside a cell is a node of its own, so the two sides of a cut never merge;
  * two pieces in neighbouring cells are joined by the copper that crosses the face between them: conductance
    sigma t w / d, w the width the pieces share on the face, d the distance of their centroids normal to it.

A fill polygon may hold seams: slits whose lips coincide but for the rounding of their vertices to KiCad's 1 nm unit. They
are no gap in the copper and are closed first (`closed`).

The topology is the copper's own at any pitch, and the pitch only sets how finely the current is resolved.

    net_copper(board, net, fills) -> {layer: geometry}
    solve(board, net, fills, injections, pitch) -> ({token: V}, loss W), or None when the copper does not close
"""
from __future__ import annotations

import numpy as np
import shapely
from shapely.geometry import LineString, Point, box
from shapely.ops import unary_union

from haslam import materials as MAT

EPS = 1e-7              # mm: a coordinate on a cell face
# The widest gap taken for contact: KiCad's own DRC epsilon (BOARD_DESIGN_SETTINGS.GetDRCEpsilon, 500 nm in 10.0.7). A seam
# is far narrower: vertices are whole nm, so each lip is within sqrt(2)/2 nm of the true line and the two 1.41 nm apart
# at most. The narrowest etched gap is some hundred times wider.
SEAM_MM = 0.0005


def closed(geoms):
    """The union of geoms with every gap up to SEAM_MM closed; wider gaps and the outline stay as they are."""
    g = unary_union(geoms)
    h = SEAM_MM / 2
    return unary_union([g, g.buffer(h, quad_segs=2, join_style="mitre").buffer(-h, quad_segs=2, join_style="mitre")])


def net_copper(board, net, per_layer):
    """({layer: geometry}, {token: [(layer, geometry)]}, [(x, y, drill, [layers])]) of a net: its fills, copper shapes,
    tracks, pads and via lands; its pads; its barrels (vias and drilled pads)."""
    from haslam.board import transform
    from haslam.em.kicad import _arc_points
    from haslam.place.legalize import pad_shape
    order = list(board.stackup.copper)
    geo, pads, barrels = {}, {}, []

    def add(layer, g):
        if layer in order and g is not None and not g.is_empty:
            geo.setdefault(layer, []).append(g if g.is_valid else g.buffer(0))
    for src in (per_layer, (getattr(board, "copper", None) or {}).get(net) or {}):
        for layer, gs in src.items():
            for g in gs:
                add(layer, g)
    for t in board.tracks:
        if t.net == net and t.width > 0:
            pts = _arc_points(t) if getattr(t, "mid", None) else [t.start, t.end]
            add(t.layer, LineString(pts).buffer(t.width / 2, quad_segs=8))
    for f in board.footprints:
        for p in f.pads:
            if p.net != net:
                continue
            on = [ly for ly in order if ly in p.layers]
            for ly in on:
                g = transform.place_geom(pad_shape(p, ly), f.x, f.y, f.rot, f.side)
                add(ly, g)
                pads.setdefault(f"{f.ref}.{p.number}", []).append((ly, g))
            if p.drill and len(on) > 1:
                barrels.append((*transform.pad_xy(f, p), p.drill, on))
    for v in board.vias:
        ks = [order.index(ly) for ly in v.layers if ly in order] if v.net == net else []
        if ks:
            span = order[min(ks):max(ks) + 1]
            for ly in span:
                add(ly, Point(v.x, v.y).buffer(v.size / 2, quad_segs=8))
            barrels.append((v.x, v.y, v.drill, span))
    return {ly: closed(gs) for ly, gs in geo.items()}, pads, barrels


def cut_cells(geom, x0, y0, n, p):
    """(full, pieces, j, i): the n x n grid's cells wholly inside geom as a boolean array, and every connected piece of
    copper in the others with its cell. n is a power of two: the grid is halved level by level, so each cell is cut
    against the outline near it only."""
    full = np.zeros((n, n), bool)
    g, j, i = np.array([geom], object), np.zeros(1, int), np.zeros(1, int)
    size = n
    while True:
        area = shapely.area(g)
        whole = area >= (size * p) ** 2 * (1 - 1e-9)
        for a, b in zip(j[whole], i[whole]):
            full[a:a + size, b:b + size] = True
        keep = ~whole & (area > 1e-9 * p * p)
        g, j, i = g[keep], j[keep], i[keep]
        if size == 1 or not len(g):
            break
        size //= 2
        g = np.repeat(g, 4)
        j, i = (np.repeat(j, 4) + np.tile([0, 0, size, size], len(j)), np.repeat(i, 4) + np.tile([0, size, 0, size], len(i)))
        g = shapely.intersection(g, shapely.box(x0 + i * p, y0 + j * p, x0 + (i + size) * p, y0 + (j + size) * p))
    parts, k = shapely.get_parts(g, return_index=True)
    ok = (shapely.get_type_id(parts) == 3) & (shapely.area(parts) > 1e-9 * p * p)
    return full, parts[ok], j[k[ok]], i[k[ok]]


def _pairs(ka, kb):
    """Index pairs (a, b) with ka[a] == kb[b]."""
    ob = np.argsort(kb, kind="stable")
    lo, hi = np.searchsorted(kb[ob], ka, "left"), np.searchsorted(kb[ob], ka, "right")
    cnt = hi - lo
    a = np.repeat(np.arange(len(ka)), cnt)
    at = np.arange(cnt.sum()) - np.repeat(np.cumsum(cnt) - cnt, cnt) + np.repeat(lo, cnt)
    return a, ob[at]


class Sheet:
    """One layer's network: nodes (`cx`, `cy`, `geom`) and joins (a, b, squares^-1)."""

    def __init__(self, geom, x0, y0, n, p):
        full, parts, pj, pi = cut_cells(geom, x0, y0, n, p)
        fj, fi = np.nonzero(full)
        nf = len(fj)
        self.p, self.x0, self.y0, self.nf = p, x0, y0, nf
        c = shapely.centroid(parts)
        self.cx = np.r_[x0 + (fi + .5) * p, shapely.get_x(c)]
        self.cy = np.r_[y0 + (fj + .5) * p, shapely.get_y(c)]
        self.n = nf + len(parts)
        fid = np.full((n, n), -1)
        fid[fj, fi] = np.arange(nf)
        self.parts = parts
        A, B, W = [], [], []
        # whole cells side by side
        for a, b in ((fid[:, :-1], fid[:, 1:]), (fid[:-1], fid[1:])):
            m = (a >= 0) & (b >= 0)
            A.append(a[m]), B.append(b[m]), W.append(np.ones(int(m.sum())))
        # the pieces' edges that lie on cell faces: the widths copper crosses the faces with
        ring = shapely.get_exterior_ring(parts)
        xy, r = shapely.get_coordinates(ring, return_index=True)
        s = np.nonzero(r[1:] == r[:-1])[0]
        q, P0, P1 = r[s], xy[s], xy[s + 1]
        for ax, (cell, along, o0, oa) in enumerate(((pi, pj, x0, y0), (pj, pi, y0, x0))):
            def on(side):
                """(face key, node, lo, hi) of the edges on that side of their cells (0 low, 1 high)."""
                at = o0 + (cell[q] + side) * p
                m = (np.abs(P0[:, ax] - at) < EPS) & (np.abs(P1[:, ax] - at) < EPS)
                u, v = P0[m, 1 - ax], P1[m, 1 - ax]
                return (cell[q[m]] + side) * n + along[q[m]], nf + q[m], np.minimum(u, v), np.maximum(u, v)
            fc, fa = (fi, fj) if ax == 0 else (fj, fi)
            # whole cells next to a cut one offer their whole face
            cut = np.zeros((n + 2, n + 2), bool)
            cut[cell + 1, along + 1] = True

            def whole(side):
                m = cut[fc + 1 + (1 if side else -1), fa + 1]
                lo = oa + fa[m] * p
                return (fc[m] + side) * n + fa[m], np.nonzero(m)[0], lo, lo + p
            hi, lo = on(1), on(0)
            for L, H in ((hi, lo), (whole(1), lo), (hi, whole(0))):
                a, b = _pairs(L[0], H[0])
                w = np.minimum(L[3][a], H[3][b]) - np.maximum(L[2][a], H[2][b])
                m = w > EPS
                a, b, w = L[1][a[m]], H[1][b[m]], w[m]
                z = self.cx if ax == 0 else self.cy
                A.append(a), B.append(b), W.append(w / np.maximum(z[b] - z[a], 1e-3 * p))
        self.a, self.b, self.w = np.concatenate(A), np.concatenate(B), np.concatenate(W)
        self.tree = shapely.STRtree(np.r_[shapely.box(x0 + fi * p, y0 + fj * p, x0 + (fi + 1) * p, y0 + (fj + 1) * p), parts])

    def under(self, g):
        """Nodes whose copper centre lies in g; those g touches when it holds none (a pad smaller than a cell)."""
        q = self.tree.query(g, predicate="intersects")
        inside = q[shapely.contains_xy(g, self.cx[q], self.cy[q])] if len(q) else q
        return inside if len(inside) else q


def solve(board, net, per_layer, inj, pitch):
    import scipy.sparse as sp
    from scipy.sparse.csgraph import connected_components
    from scipy.sparse.linalg import splu
    geo, pads, barrels = net_copper(board, net, per_layer)
    bs = [g.bounds for g in geo.values()]
    x0, y0 = min(b[0] for b in bs) - pitch, min(b[1] for b in bs) - pitch
    side = max(max(b[2] for b in bs) - x0, max(b[3] for b in bs) - y0) + pitch
    n = 2 ** int(np.ceil(np.log2(side / pitch)))
    thick = dict(zip(board.stackup.copper, board.stackup.cu_thickness))
    sheets, off, N = {}, {}, 0
    A, B, G = [], [], []
    for ly, g in geo.items():
        s = sheets[ly] = Sheet(g, x0, y0, n, pitch)
        off[ly] = N
        A.append(s.a + N), B.append(s.b + N), G.append(s.w * thick[ly] / MAT.RHO_CU_OHM_MM)
        N += s.n
    ties = []                                    # node lists that are one conductor
    for tok, lst in pads.items():
        got = [off[ly] + sheets[ly].under(g) for ly, g in lst]
        if tok in inj:
            ties.append(np.concatenate(got))
            if not len(ties[-1]):
                raise ValueError(f"pad {tok} has no copper")
    tok_node = {tok: ties[k][0] for k, tok in enumerate(t for t in pads if t in inj)}
    if set(inj) - set(tok_node):
        raise KeyError(f"no pad {sorted(set(inj) - set(tok_node))[0]}")
    order = list(board.stackup.copper)
    depth = {}
    z = 0.0
    for k, ly in enumerate(order):
        depth[ly] = z
        z += board.stackup.cu_thickness[k] + (board.stackup.gaps[k] if k < len(board.stackup.gaps) else 0.0)
    for x, y, drill, lys in barrels:
        disk, last = Point(x, y).buffer(max(drill, 0.05) / 2, quad_segs=8), None
        for ly in lys:
            c = off[ly] + sheets[ly].under(disk) if ly in sheets else []
            if not len(c):
                continue
            ties.append(c)
            if last is not None:
                h = depth[ly] - depth[last[0]]
                A.append([last[1]]), B.append([c[0]])
                G.append([MAT.barrel_area_mm2(max(drill, 0.05), MAT.VIA_PLATING_MM) / (MAT.RHO_CU_OHM_MM * h)])
            last = (ly, c[0])
    A, B, G = np.concatenate(A).astype(int), np.concatenate(B).astype(int), np.concatenate(G)
    ta = np.concatenate([np.repeat(t[0], len(t)) for t in ties])
    _, root = connected_components(sp.coo_matrix((np.ones(len(ta)), (ta, np.concatenate(ties))), shape=(N, N)), directed=False)
    M = root.max() + 1
    A, B = root[A], root[B]
    _, comp = connected_components(sp.coo_matrix((np.ones(len(A)), (A, B)), shape=(M, M)), directed=False)
    at = {tok: root[k] for tok, k in tok_node.items()}
    home = {comp[k] for k in at.values()}
    if len(home) != 1:
        return None
    use = np.nonzero(comp == home.pop())[0]
    new = np.full(M, -1)
    new[use] = np.arange(len(use))
    m = (A != B) & (new[A] >= 0)
    a, b, g = new[A[m]], new[B[m]], G[m]
    K = len(use)
    L = sp.coo_matrix((np.r_[g, g, -g, -g], (np.r_[a, b, a, b], np.r_[a, b, b, a])), shape=(K, K)).tocsc()
    rhs = np.zeros(K)
    for t, i in inj.items():
        rhs[new[at[t]]] += i
    ref = new[next(iter(at.values()))]
    free = np.r_[0:ref, ref + 1:K]
    v = np.zeros(K)
    if K > 1:
        lu = splu(L[free][:, free], permc_spec="MMD_AT_PLUS_A", diag_pivot_thresh=0.0, options=dict(SymmetricMode=True))
        v[free] = lu.solve(rhs[free])
    V = {t: float(v[new[k]]) for t, k in at.items()}
    return V, sum(inj[t] * V[t] for t in inj)
