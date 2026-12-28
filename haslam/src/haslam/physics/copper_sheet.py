# SPDX-License-Identifier: GPL-3.0-or-later
"""Resistive sheet FEM for the routed width gate. Geometry in mm, RMS currents.

Linear triangles on the union of actual copper. Pads are ideal contacts. Via
lands are contacts linked by plated barrels. AC uses slab loss and coupled
vertical barrel sections. Horizontal trace inductance and cross-net coupling are excluded.
"""

import math
from functools import lru_cache

import numpy as np
import shapely as sh
from scipy import sparse
from scipy.sparse.linalg import spsolve
from scipy.sparse.csgraph import connected_components

from haslam import materials as mat
from haslam.em.skin import slab
from haslam.route import arcs

_REVIEW_MAPS = ("review", "review_triangles")


class Unsupported(ValueError):
    pass


class OpenCircuit(ValueError):
    pass


def factor(hz, thickness):
    if not math.isfinite(hz) or hz < 0 or not math.isfinite(thickness) or thickness <= 0:
        raise ValueError("Expected nonnegative frequency and positive copper thickness")
    return max(1.0, slab(hz, thickness * 1e-3, 1e3 / mat.RHO_CU_OHM_MM))


def _sustained_density(pts, area, current, incumbent=0.0):
    """Maximum 0.1 mm neighborhood RMS over all triangle centroids.

    A center below the incumbent may have a stronger neighborhood. Only
    discard centers whose entire neighborhood cannot beat the incumbent.
    Return no index when this layer cannot improve the previous maximum.
    """
    peak = int(np.argmax(current))
    if current[peak] <= incumbent:
        return incumbent, None
    from scipy.spatial import cKDTree
    tree = cKDTree(pts)
    radius = 0.1
    energy = area * current**2
    initial = tree.query_ball_point(pts[peak], radius)
    best = math.sqrt(energy[initial].sum() / area[initial].sum())
    index = peak if best > incumbent else None
    best = max(best, incumbent)
    high = np.flatnonzero(current > best)
    if not len(high):
        return best, index
    # Bound memory even at a heavily tessellated contact. For dense fields
    # enumerating every center once costs less than building a second tree.
    if len(high) * 4 < len(pts):
        candidates = np.flatnonzero(cKDTree(pts[high]).query_ball_point(
            pts, radius, return_length=True))
    else:
        candidates = np.arange(len(pts))
    for i in range(0, len(candidates), 128):
        ids = candidates[i:i + 128]
        rows = tree.query_ball_point(pts[ids], radius)
        edges = np.cumsum([len(row) for row in rows])
        starts = np.r_[0, edges[:-1]]
        neighbors = np.concatenate(rows)
        rms2 = np.add.reduceat(energy[neighbors], starts) / np.add.reduceat(area[neighbors], starts)
        j = int(np.argmax(rms2))
        value = math.sqrt(rms2[j])
        if value > best:
            best, index = value, int(ids[j])
    return best, index


def _axis(start, stop, pitch, features):
    """Halve intervals near contact edges, corners and width transitions."""
    lo = np.arange(start, stop, pitch)
    if features is None:
        return lo, lo + pitch
    indices = np.floor((features - start) / pitch).astype(int)
    split = np.zeros(len(lo), bool)
    for shift in (-1, 0, 1):
        split[np.clip(indices + shift, 0, len(lo)-1)] = True
    edges = np.sort(np.r_[lo, lo[split] + pitch / 2, lo[-1] + pitch])
    return edges[:-1], edges[1:]


def _local(poly, left, right, bottom, top, cells):
    """The copper near each cell. An overlay costs in proportion to the vertices of both shapes, so clipping
    every cell against a whole plane is quadratic in its detail. Tiles of about sqrt(cells) a side, on the
    cells' own grid lines, leave each cell only its neighbourhood and the clipped cell the same."""
    row, col = np.divmod(cells, len(left))
    across, up = math.isqrt(len(left) - 1) + 1, math.isqrt(len(bottom) - 1) + 1
    tile, of = np.unique(np.c_[row // up, col // across], axis=0, return_inverse=True)
    y, x = tile[:, 0] * up, tile[:, 1] * across
    near = sh.box(left[x], bottom[y], right[np.minimum(x + across, len(left)) - 1],
                  top[np.minimum(y + up, len(bottom)) - 1])
    near = sh.intersection(near, poly)
    for i in np.flatnonzero(sh.get_type_id(near) == 7):  # An edge along the tile's side comes along as a line.
        near[i] = sh.MultiPolygon([g for g in near[i].geoms if g.geom_type == "Polygon"])
    return near[of.ravel()]


@lru_cache(maxsize=16)
def _triangles(poly, pitch, adaptive=False):
    """Clip to a common grid before triangulation so narrow features survive."""
    if not hasattr(sh, "constrained_delaunay_triangles") or sh.geos_version < (3, 10):
        raise Unsupported("requires Shapely >=2.1 with GEOS >=3.10")
    x, y, u, v = poly.bounds
    pitch = max(pitch, math.sqrt((u - x) * (v - y) / 12000), (u - x) / 12000, (v - y) / 12000)
    # A tensor grid keeps shared edges conforming. Bound the fully split
    # mesh by the same cell budget as the uniform solver.
    if adaptive:
        pitch = max(pitch, 2 * math.sqrt((u-x)*(v-y)/12000), (u-x)/6000, (v-y)/6000)
        fx, fy = sh.get_coordinates(poly).T
    else:
        fx = fy = None
    left, right = _axis(x, u, pitch, fx)
    bottom, top = _axis(y, v, pitch, fy)
    cells = sh.box(left, bottom[:, None], right, top[:, None]).ravel()
    # Most cells in wide copper are regular. Avoid GEOS overlays and CDT there.
    sh.prepare(poly)
    inside = sh.contains_properly(poly, cells)
    regular = sh.get_coordinates(cells[inside]).reshape(-1, 5, 2)
    boundary = np.flatnonzero(~inside & sh.intersects(poly, cells))
    parts = sh.get_parts(sh.intersection(cells[boundary], _local(poly, left, right, bottom, top, boundary),
                                         grid_size=1e-7))
    parts = parts[sh.area(parts) > 1e-13]
    tri = sh.get_parts(sh.constrained_delaunay_triangles(parts))
    return np.concatenate(
        [regular[:, [0, 1, 2]], regular[:, [0, 2, 3]], sh.get_coordinates(tri).reshape(-1, 4, 2)[:, :3]]
    ).round(7)


def evaluate(net, tracks, vias, pads, fills, inj, t_of, board_h, films, hz=0, pitch=0.25, z=None, *, electrical_only=False, adaptive=False, loss_map=False):
    """Unit RMS response. films is layer -> heat loss W/(mm² K), z in mm. A film may instead be an object with
    at(width_mm) -> heat loss, and top, the width it is constant from: narrow copper sheds more per area."""
    if loss_map and not electrical_only and (loss_map not in _REVIEW_MAPS or hz):
        raise ValueError("loss_map requires electrical_only")
    ts = tuple(
        (t.layer, tuple(t.start), tuple(t.end), t.width, tuple(t.mid) if t.mid else None)
        for t in tracks
        if t.net == net and t.width > 0
    )
    fs = tuple((l, g) for l, gs in fills.items() for g in gs if not g.is_empty)
    vs = tuple((v.x, v.y, v.size, v.drill, tuple(v.layers or ()), v.type) for v in vias if v.net == net)
    layers = sorted({t[0] for t in ts} | {l for l, _ in fs})
    if not layers or not 0 < pitch < math.inf:
        raise Unsupported("no copper or invalid pitch")
    ps = tuple((tok, g, tuple(ll or ())) for tok, g, ll in pads)
    # Include bare via-in-pad landings even when the entire route is internal.
    if vs:
        faces = {layer for _, _, ll in ps for layer in ll if layer in t_of and layer not in layers}
        for layer in sorted(faces):
            if any(layer in ll and g.distance(sh.Point(x, y)) <= size / 2
                   for _, g, ll in ps for x, y, size, *_ in vs):
                layers.append(layer)
    if len({p[0] for p in ps}) != len(ps):
        from collections import Counter
        repeated = {k for k, count in Counter(p[0] for p in ps).items() if count > 1}
        if loss_map and loss_map not in _REVIEW_MAPS:
            raise Unsupported("duplicate pad tokens")
        # A terminal the plan drives through several lands of one number (a fuse clip, a battery terminal, a
        # transistor's tab and pins) is one piece of the part's metal, far thicker than the copper: its lands
        # share one node (_mesh). An unexcited repeated number (e.g. connector shell tabs) does
        # not imply an ideal short between physically disjoint lands. Only
        # actual contact can merge them. Keep these internal IDs out of pad_V.
        ps = tuple((("land", i, k) if k in repeated and not inj.get(k) else k, g, ll)
                   for i, (k, g, ll) in enumerate(ps))
    flow = tuple(sorted((k, v) for k, v in inj.items() if v))
    if (
        not set(dict(flow)) <= {p[0] for p in ps}
        or not math.isclose(sum(v for k, v in flow if v > 0), -sum(v for k, v in flow if v < 0), rel_tol=1e-7)
        or not flow
    ):
        raise Unsupported("unknown or unbalanced injection")
    props = tuple((l, t_of.get(l, 0.035), films[l], (z or {}).get(l)) for l in layers)
    # A uniform sheet scales exactly with resistivity. Cache only scalar diagnostics.
    uniform = not vs and len({p[1] for p in props}) == 1
    ratio = factor(hz, props[0][1]) if uniform else 1.0
    r = _solve(ts, fs, vs, ps, flow, props, board_h, 0 if uniform else hz, pitch, electrical_only, adaptive, loss_map).copy()
    for key in ("drop", "power") if electrical_only else ("drop", "power", "rise"):
        r[key] *= ratio
    if loss_map == 'closed':
        r['moments']=r['moments'].copy()
        r['pad_origins_mm']=r['pad_origins_mm'].copy()
    if loss_map == "vectors":
        r["vectors"] = [(l,x.copy(),j.copy()) for l,x,j in r["vectors"]]
    if loss_map in _REVIEW_MAPS:
        r["density"] = [(l, x.copy(), j.copy(), w * ratio) for l, x, j, w in r["density"]]
        if not electrical_only:
            r["rise_map"] = {l: v.copy() for l, v in r["rise_map"].items()}
    if loss_map:
        r["pad_V"] = {k:v * ratio for k,v in r["pad_V"].items()}
        if loss_map != "ports" and loss_map not in _REVIEW_MAPS:
            r["loss_map"] = [(layer, xy.copy(), w * ratio) for layer, xy, w in r["loss_map"]]
    return r


@lru_cache(maxsize=12)
def _mesh(ts, fs, vs, ps, props, height, pitch, electrical_only, adaptive, loss_map):
    """One bounded, immutable-by-convention assembly per geometric net.
    Excitations and frequency change conductances, not the mesh topology.
    """
    nodes = {}
    for k, _, _ in ps:
        nodes.setdefault(k, len(nodes))       # the lands of one driven terminal share a node
    n = len(nodes)
    blocks, barrels, sinks = [], [], []
    merged = {}
    layers = [p[0] for p in props]
    depths = {l: d for l, t, h, d in props}
    for j, (x, y, size, drill, span, kind) in enumerate(vs):
        active = [l for l in layers if kind in ("through", None, "") or l in span]
        if len(active) > 1:
            if any(depths[l] is None for l in active):
                if set(active) != {"F.Cu", "B.Cu"}:
                    raise Unsupported("via requires stackup depths")
                depths.update({"F.Cu": 0.0, "B.Cu": height})
            active.sort(key=depths.get)
        for l in active:
            nodes[j, l] = n
            n += 1
        for a, b in zip(active, active[1:]):
            length = depths[b] - depths[a]
            if length <= 0 or drill <= 0:
                raise Unsupported("invalid barrel geometry")
            barrels.append((nodes[j, a], nodes[j, b], mat.barrel_area_mm2(drill), length, x, y, a))
    for layer, t, h, _ in props:
        shapes = [g for l, g in fs if l == layer]
        for l, a, b, w, m in ts:
            if l == layer:
                arc = arcs.sme_to_csa(a, m, b) if m else None
                path = arcs.arc_coords(*arc) if arc else [a, b]
                shapes.append(sh.LineString(path).buffer(w / 2, quad_segs=12))
        contacts = [(nodes[k], g) for k, g, ll in ps if layer in ll or "*.Cu" in ll]
        contacts += [
            (nodes[j, layer], sh.Point(x, y).buffer(size / 2))
            for j, (x, y, size, *_) in enumerate(vs)
            if (j, layer) in nodes
        ]
        if not contacts:
            continue
        contact_shapes = [g for _, g in contacts]
        # A via tangent to a pad can miss intersects() by one floating-point
        # ulp after rotating the footprint. Snap only below the 1 nm PCB grid,
        # before assigning mesh nodes to the common ideal contact.
        i, j = sh.STRtree(contact_shapes).query(contact_shapes, predicate="dwithin", distance=1e-10)
        if len(i) > len(contacts):
            # A via in a pad shares its ideal contact, but the barrel
            # to the next layer must retain its finite resistance.
            graph = sparse.coo_matrix((np.ones(len(i)), (i, j)), shape=(len(contacts),) * 2)
            _, labels = connected_components(graph, directed=False)
            groups = {}
            for label, contact in zip(labels, contacts):
                groups.setdefault(label, []).append(contact)
            contacts = []
            for group in groups.values():
                ids = sorted(k for k, g in group)
                # A single same-net via land may touch several terminals.
                # Unify ideal contacts on this face, never the barrel ends.
                roots = set()
                for k in ids:
                    while k in merged:
                        k = merged[k]
                    roots.add(k)
                rep = min(roots)
                merged.update((k, rep) for k in roots if k != rep)
                contacts.append((ids[0], sh.union_all([g for _, g in group])))
        if not shapes:
            continue
        metal = sh.union_all(shapes, grid_size=1e-7)
        domain = sh.difference(metal, sh.union_all([g for i, g in contacts]), grid_size=1e-7)
        if domain.is_empty:
            continue
        tri = _triangles(domain, pitch, adaptive)
        if not len(tri):
            continue
        # Keep the same lexicographic numbering without structured-record sorting.
        xy = tri.reshape(-1, 2)
        order = np.lexsort((xy[:, 1], xy[:, 0]))
        sorted_xy = xy[order]
        first = np.r_[True, np.any(sorted_xy[1:] != sorted_xy[:-1], axis=1)]
        pts = sorted_xy[first]
        ids = np.empty(len(order), dtype=np.int32)
        ids[order] = np.cumsum(first, dtype=np.int32) - 1
        del order, sorted_xy, first, xy
        labels = np.full(len(pts), -1)
        tree = sh.STRtree(sh.points(pts))
        for i, g in contacts:
            ix = tree.query(g, predicate="dwithin", distance=3e-7)
            if np.any(labels[ix] >= 0):
                raise Unsupported("overlapping contacts")
            labels[ix] = i
            if hasattr(h, "at"):
                at = sh.get_coordinates(g.centroid)
                near = sh.union_all([sh.intersection(part, _around(at, h.top)) for part in (metal, g)])
                sinks.append((i, h.at(_local_width(near, at, h.top))[0] * g.area))
            else:
                sinks.append((i, h * g.area))
        free = labels < 0
        labels[free] = n + np.arange(free.sum())
        n += free.sum()
        ix = labels[ids.reshape(-1, 3)]
        d = np.roll(tri, 1, axis=1) - np.roll(tri, -1, axis=1)
        area = abs(d[:, 0, 0] * d[:, 1, 1] - d[:, 0, 1] * d[:, 1, 0]) / 2
        if not math.isclose(float(area.sum()), domain.area, rel_tol=1e-5, abs_tol=1e-7):
            raise Unsupported("mesh area mismatch")
        if np.any(area <= 0):
            raise Unsupported("degenerate triangle")
        grad = d / (2 * area[:, None, None])
        if loss_map in ('vectors','closed') or loss_map in _REVIEW_MAPS:
            # Rotate opposite edges into signed inward normals.
            sign = np.sign(d[:,0,0]*d[:,1,1] - d[:,0,1]*d[:,1,0])
            grad = grad[:,:,::-1] * [-1.,1.] * sign[:,None,None]
        base = (grad @ grad.transpose(0, 2, 1)) * area[:, None, None]
        geometry = None if electrical_only and not loss_map else (
            tri if loss_map in ('closed', 'review_triangles') else tri.mean(axis=1))
        if hasattr(h, "at") and not electrical_only:
            whole = sh.union_all([metal] + [g for _, g in contacts])
            h = h.at(_local_width(whole, tri.mean(axis=1), h.top))[:, None]
        blocks.append((ix, base, area, grad, geometry, layer, t, h))
        del tri, d, ids, labels, pts, tree
    if merged:
        # Through lands can make an earlier layer's representatives aliases.
        for k in sorted(merged):
            merged[k] = merged.get(merged[k], merged[k])
        if any(i < len(ps) for i in merged):
            lookup = np.arange(n)
            for i, root in merged.items():
                lookup[i] = root
            blocks = [(lookup[ix], *data) for ix, *data in blocks]
            sinks = [(merged.get(i, i), h) for i, h in sinks]
            for k in {k for k, _, _ in ps}:
                nodes[k] = merged.get(nodes[k], nodes[k])
    barrels = [(merged.get(a, a), merged.get(b, b), *tail) for a, b, *tail in barrels]
    if not blocks:
        raise Unsupported("empty mesh")
    return nodes, n, blocks, barrels, sinks, layers, depths


def _around(points, reach):
    """The box of `points` with `reach` on every side: copper farther away cannot hold a disc of diameter `reach` that
    covers one of them."""
    lo, hi = points.min(axis=0) - 1.001 * reach, points.max(axis=0) + 1.001 * reach
    return sh.box(*lo, *hi)


def _local_width(metal, points, top):
    """Width of the copper at each point: the diameter of the largest disc in the copper that covers it, in steps of
    sqrt(2) down from `top` (the middle of its step, so within 19 %). In tiles: the inner offset of a plane with
    thousands of holes takes minutes in one piece, and a point's width depends only on the copper within `top`."""
    out = np.empty(len(points))
    tile = np.floor(points / (4 * top)).astype(int)
    for x in np.unique(tile[:, 0]):
        column = np.flatnonzero(tile[:, 0] == x)
        strip = sh.intersection(metal, _around(points[column], top))
        for y in np.unique(tile[column, 1]):
            mine = column[tile[column, 1] == y]
            out[mine] = _disc_width(sh.intersection(strip, _around(points[mine], top)), points[mine], top)
    return out


def _disc_width(metal, points, top):
    """_local_width of one tile."""
    out, left, w, mid = np.full(len(points), top), np.arange(len(points)), top, 1.0
    at = sh.points(points)
    while len(left):
        core = metal.buffer(-w / 2)
        fits = np.zeros(len(left), bool) if core.is_empty else sh.dwithin(core, at[left], w / 2 * (1 + 1e-6))
        out[left[fits]] = w * mid
        left = left[~fits]
        w, mid = w / math.sqrt(2), 2 ** .25
        if w < 1e-3:                    # a corner: no disc reaches it, its neighbours' width is not far off
            out[left] = w
            break
    return out


@lru_cache(maxsize=64)
def _solve(ts, fs, vs, ps, flow, props, height, hz, pitch, electrical_only=False, adaptive=False, loss_map=False):
    ports_only = loss_map=="ports"
    if ports_only:
        loss_map=False  # Reuse the DC mesh without caching spatial maps for each port.
    total = sum(v for k, v in flow if v > 0)
    loads = {k: v / total for k, v in flow}
    nodes, n, blocks, barrels, sinks, layers, depths = _mesh(
        ts, fs, vs, ps, props, height, pitch, electrical_only, adaptive, loss_map)
    rows, cols, elec, therm = [], [], [], []
    film = np.zeros(n)

    def add(ix, base, ge, gt):
        ix = ix.astype(np.int32, copy=False)  # scipy's sparse index type
        rows.append(np.repeat(ix, ix.shape[1], axis=1).ravel())
        cols.append(np.tile(ix, (1, ix.shape[1])).ravel())
        elec.append((base * ge).ravel())
        if not electrical_only:
            therm.append((base * gt).ravel())

    for ix, base, area, grad, pts, l, t, h in blocks:
        add(ix, base, t / (mat.RHO_CU_OHM_MM * factor(hz, t)), t * mat.K_CU * 1e-3)
        if not electrical_only:
            np.add.at(film, ix, area[:, None] * h / 3)
    for i, h in sinks:
        film[i] += h
    for a, b, A, L, *_ in barrels:
        add(
            np.array([[a, b]]),
            np.array([[1.0, -1.0], [-1.0, 1.0]]),
            A / L / (mat.RHO_CU_OHM_MM * factor(hz, mat.VIA_PLATING_MM)),
            A / L * mat.K_CU * 1e-3,
        )
    indices = np.concatenate(rows), np.concatenate(cols)
    del rows, cols

    def matrix(values):
        data = values[0] if len(values) == 1 else np.concatenate(values)
        values.clear()
        return sparse.coo_matrix((data, indices), shape=(n, n)).tocsr()

    G = matrix(elec)
    _, cc = connected_components(G, directed=False)
    ref = nodes[next(iter(loads))]
    active = cc == cc[ref]
    if any(not active[nodes[k]] for k in loads):
        raise OpenCircuit("injected terminals disconnected")
    # The voltage reference is defined only in the driven component. Do not
    # short both ends of an isolated, magnetically coupled island to zero.
    barrels = [section for section in barrels if active[section[0]]]
    keep = active.copy()
    keep[ref] = False
    I = np.zeros(n)
    for k, v in loads.items():
        I[nodes[k]] += v
    rho = mat.RHO_CU_OHM_MM * factor(hz, mat.VIA_PLATING_MM)
    partial = mutual = 0.
    if barrels and hz:
        from .barrel import solve
        try:
            V, branch, partial, mutual = solve(G, keep, I, barrels, depths, rho, hz)
        except ValueError as e:
            raise Unsupported(str(e)) from e
    else:
        V = np.zeros(n)
        from . import incremental
        V[keep] = incremental.solve(G[keep][:, keep], I[keep])
        branch = [(V[a] - V[b]) * A / (L * rho) for a, b, A, L, *_ in barrels]
    if not np.isfinite(V).all() or (not (barrels and hz) and np.max(abs(G @ V - I)) > 1e-5):
        raise Unsupported("ill-conditioned sheet solve")
    heat = np.zeros(n) if not electrical_only else None
    samples = []
    vectors = []
    if loss_map=='closed':
        # Ideal land voltage merges distinct vertices. Reconnect their solved
        # nodal fluxes to a common center, including attached through barrels.
        origins=np.zeros((len(nodes),3))
        for i,(k,g,ll) in enumerate(ps):
            origins[i]=(*g.centroid.coords[0],min((depths[l] for l in layers if l in ll or '*.Cu' in ll),default=0.))
        for (j,l),index in [(k,i) for k,i in nodes.items() if isinstance(k,tuple)]:
            origins[index]=(*vs[j][:2],depths[l])
        moments=[]
        for i,(k,_,_) in enumerate(ps):
            if nodes[k]!=i and k in loads:
                a,b=origins[i],origins[nodes[k]]
                moments.append(np.r_[(a+b)/2,(b-a)*loads[k]][None,:])
    dissipated = 0.
    density = 0.0
    for ix, base, area, grad, pts, l, t, h in blocks:
        field = np.linalg.norm(np.einsum("ni,nij->nj", V[ix], grad), axis=1)
        J = field / (mat.RHO_CU_OHM_MM * factor(hz, t))
        watts = area * t * field * J
        if electrical_only or loss_map in _REVIEW_MAPS:
            if loss_map:
                if loss_map=='closed':
                    tri=pts
                    pts=tri.mean(axis=1)
                    conduct=t/(mat.RHO_CU_OHM_MM*factor(hz,t))
                    current=-np.einsum('ni,nij->nj',V[ix],grad)*(area*conduct)[:,None]
                    moments.append(np.c_[pts,np.full(len(pts),depths[l]),current,np.zeros(len(pts))])
                    rows,cols=np.nonzero(ix<len(nodes))
                    start=origins[ix[rows,cols]]
                    stop=np.c_[tri[rows,cols],np.full(len(rows),depths[l])]
                    net=np.einsum('ij,ij->i',base[rows,cols],V[ix[rows]])*conduct
                    moments.append(np.c_[(start+stop)/2,(stop-start)*net[:,None]])
                if loss_map not in _REVIEW_MAPS:
                    samples.append((l, pts, watts))
                if loss_map in _REVIEW_MAPS:
                    density_xy = -np.einsum("ni,nij->nj", V[ix], grad) / (mat.RHO_CU_OHM_MM * factor(hz, t))
                    vectors.append((l, pts, density_xy, watts))
                if loss_map == 'vectors':
                    current = -np.einsum("ni,nij->nj", V[ix], grad) * (area*t/(mat.RHO_CU_OHM_MM*factor(hz,t)))[:,None]
                    vectors.append((l,pts,current))
            dissipated += float(watts.sum())
            if electrical_only:
                continue
        np.add.at(heat, ix, (watts / 3)[:, None])
        if loss_map in _REVIEW_MAPS:
            continue
        density, k = _sustained_density(pts, area, J, density)
        if k is not None:
            where = (*pts[k], l)
    barrel_loss = []
    currents = []
    for (a, b, A, L, x, y, l), amp in zip(barrels, branch):
        if electrical_only or loss_map in _REVIEW_MAPS:
            if loss_map:
                if loss_map=='closed':
                    ends=np.array([origins[a],[x,y,depths[l]],[x,y,depths[l]+L],origins[b]])
                    moments.append(np.c_[(ends[:-1]+ends[1:])/2,np.diff(ends,axis=0)*amp])
                barrel_loss.append((x, y, l, float(abs(amp)**2 * rho * L / A)))
                if loss_map in _REVIEW_MAPS:
                    currents.append((x, y, l, float(amp.real), barrel_loss[-1][-1]))
                else:
                    pair = layers[layers.index(l):layers.index(l)+2]
                    for side in pair:
                        samples.append((side, np.array([[x,y]]), np.array([abs(amp)**2*rho*L/(A*len(pair))])))
            dissipated += abs(amp)**2 * rho * L / A
            if not electrical_only:
                heat[[a, b]] += abs(amp)**2 * rho * L / (2 * A)
            continue
        j = abs(amp) / A
        currents.append((x, y, l, float(j * A)))
        heat[[a, b]] += abs(amp)**2 * rho * L / (2 * A)
        if j > density:
            density, where = j, (x, y, l)
    sources = [V[nodes[k]] for k, v in loads.items() if v > 0]
    sinks = [k for k, v in loads.items() if v < 0]
    if np.iscomplexobj(V):
        drop, load = max((abs(src - V[nodes[k]]), k) for k in sinks for src in sources)
    else:
        load = min(sinks, key=lambda k: V[nodes[k]])
        drop = max(sources) - V[nodes[load]]
    if electrical_only or loss_map in _REVIEW_MAPS:
        power = float((I @ V).real)
        if power <= 0 or not math.isclose(dissipated, power, rel_tol=1e-5):
            raise Unsupported("power balance")
        review = dict(drop=float(drop), power=power, load=load, nodes=int(active.sum()),
                    **({"pad_V": {k:complex(V[nodes[k]]) for k,_,_ in ps if active[nodes[k]]}} if ports_only else {}),
                    **({'moments':np.vstack(moments),
                        'pad_origins_mm':{k:tuple(origins[i]) for i,(k,_,_) in enumerate(ps) if k in loads}}
                       if loss_map=='closed' else {}),
                    **({"vectors":vectors} if loss_map == "vectors" else {}),
                    **({"density": vectors, "via_dc": tuple(currents)} if loss_map in _REVIEW_MAPS else {}),
                    **({"barrel_loss": tuple(barrel_loss), "loss_map": samples, "pad_V": {k:complex(V[nodes[k]]) for k,_,_ in ps if active[nodes[k]]}} if loss_map else {}))
        if loss_map in _REVIEW_MAPS or loss_map == "closed":
            # Report actual contracted terminals, including transitive
            # contacts across layers. Voltage equality cannot distinguish
            # an ideal short from genuine equipotential observations.
            groups = {}
            for k, _, _ in ps:
                if active[nodes[k]]:
                    groups.setdefault(nodes[k], []).append(k)
            review["ideal_pad_groups"] = tuple(tuple(g) for g in groups.values() if len(g)>1)
        if electrical_only:
            return review
    if not math.isclose(float(heat.sum()), float((I @ V).real), rel_tol=1e-5) or (not loss_map and density <= 0):
        raise Unsupported("power balance")
    K = matrix(therm) + sparse.diags(film)
    temp = np.zeros(n)
    temp[active] = spsolve(K[active][:, active], heat[active])
    if not np.isfinite(temp).all():
        raise Unsupported("thermal solve")
    if loss_map in _REVIEW_MAPS:
        rejected = float(film @ temp)
        if not math.isclose(rejected, power, rel_tol=1e-5):
            raise Unsupported("thermal power balance")
        review.update(rise=float(temp.max()), rejected=rejected,
                      rise_map={l: temp[ix].mean(axis=1) for ix, _, _, _, _, l, _, _ in blocks})
        return review
    hot = max((temp[ix].mean(axis=1).max(), l, j) for j, (ix, _, _, _, _, l, _, _) in enumerate(blocks))
    ix, _, _, _, pts, l, _, _ = blocks[hot[2]]
    return dict(
        drop=float(drop),
        via_partial_nh=partial, via_mutual_nh=mutual,
        power=float((I @ V).real),
        load=load,
        rise=float(temp.max()),
        j=float(density),
        j_at=where,
        hot_at=(*pts[temp[ix].mean(axis=1).argmax()], l),
        nodes=int(active.sum()),
        barrel_currents=tuple(currents),
    )
