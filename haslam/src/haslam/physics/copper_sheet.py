# SPDX-License-Identifier: GPL-3.0-or-later
"""Resistive sheet FEM for the routed width gate. Geometry in mm, RMS currents.

Linear triangles on the union of actual copper. Pads are ideal contacts. Pads joined
inside their part (haslam.physics.terminals) are one terminal, and so are pads whose
copper touches. Via
lands are contacts linked by plated barrels. AC uses slab loss and coupled
vertical barrel sections. Horizontal trace inductance and cross-net coupling are excluded.
"""

import math
from functools import lru_cache

import numpy as np
import shapely as sh
from scipy import sparse
from scipy.spatial import cKDTree
from scipy.sparse.linalg import spsolve
from scipy.sparse.csgraph import connected_components

from haslam import materials as mat
from haslam.em.skin import slab
from haslam.route import arcs

from .terminals import terminals


class Unsupported(ValueError):
    pass


class OpenCircuit(ValueError):
    pass


def factor(hz, thickness):
    if not math.isfinite(hz) or hz < 0 or not math.isfinite(thickness) or thickness <= 0:
        raise ValueError("Expected nonnegative frequency and positive copper thickness")
    return max(1.0, slab(hz, thickness * 1e-3, 1e3 / mat.RHO_CU_OHM_MM))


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


@lru_cache(maxsize=4)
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
    boundary = cells[~inside & sh.intersects(poly, cells)]
    parts = sh.get_parts(sh.intersection(boundary, poly, grid_size=1e-7))
    parts = parts[sh.area(parts) > 1e-13]
    tri = sh.get_parts(sh.constrained_delaunay_triangles(parts))
    if len(tri) + 2 * len(regular) > 80000:
        raise Unsupported("sheet mesh size limit")
    return np.concatenate(
        [regular[:, [0, 1, 2]], regular[:, [0, 2, 3]], sh.get_coordinates(tri).reshape(-1, 4, 2)[:, :3]]
    ).round(7)


def evaluate(net, tracks, vias, pads, fills, inj, t_of, board_h, films, hz=0, pitch=0.25, z=None, *, electrical_only=False, adaptive=False):
    """Unit RMS response. films is layer -> heat loss W/(mm² K), z in mm."""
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
    pads = list(pads)
    known = {p[0] for p in pads}
    ids, amps = terminals(pads, inj)
    ps = tuple((i, g, tuple(ll or ())) for i, (_, g, ll) in zip(ids, pads))
    flow = tuple(sorted(((k, v) for k, v in amps.items() if v), key=lambda kv: (repr(kv[0]), kv[1])))
    if (
        not {k for k, v in inj.items() if v} <= known
        or not math.isclose(sum(v for k, v in flow if v > 0), -sum(v for k, v in flow if v < 0), rel_tol=1e-7)
        or not flow
    ):
        raise Unsupported("unknown or unbalanced injection")
    props = tuple((l, t_of.get(l, 0.035), films[l], (z or {}).get(l)) for l in layers)
    # A uniform sheet scales exactly with resistivity. Cache only scalar diagnostics.
    uniform = not vs and len({p[1] for p in props}) == 1
    ratio = factor(hz, props[0][1]) if uniform else 1.0
    r = _solve(ts, fs, vs, ps, flow, props, board_h, 0 if uniform else hz, pitch, electrical_only, adaptive).copy()
    for key in ("drop", "power") if electrical_only else ("drop", "power", "rise"):
        r[key] *= ratio
    r["load"] = next(p[0] for p, i in zip(pads, ids) if i == r["load"] and inj.get(p[0]))
    return r


# mm: a mesh vertex this close to a contact is on it, so contacts within twice this touch
TOUCH = 3e-7


def _touching(shapes):
    """Index pairs of the shapes that touch (each with itself too)."""
    return sh.STRtree(shapes).query(shapes, predicate="dwithin", distance=2 * TOUCH).T.tolist() if shapes else []


@lru_cache(maxsize=64)
def _solve(ts, fs, vs, ps, flow, props, height, hz, pitch, electrical_only=False, adaptive=False):
    total = sum(v for k, v in flow if v > 0)
    loads = {k: v / total for k, v in flow}
    nodes = {}
    for k, _, _ in ps:
        nodes.setdefault(k, len(nodes))
    n = len(nodes)
    blocks, barrels, sinks = [], [], []
    same = {}                       # node -> a lower node it is one conductor with

    def find(i):
        while i in same:
            i = same[i]
        return i

    def join(i, j):
        i, j = sorted((find(i), find(j)))
        if i != j:
            same[j] = i

    # pads touching on any layer, also one without other copper of the net
    for i, j in _touching([g for _, g, _ in ps]):
        a, b = ps[i][2], ps[j][2]
        if i < j and ("*.Cu" in a or "*.Cu" in b or not set(a).isdisjoint(b)):
            join(nodes[ps[i][0]], nodes[ps[j][0]])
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
        # A via in a pad shares its ideal contact, but the barrel
        # to the next layer must retain its finite resistance.
        for i, j in _touching([g for _, g in contacts]):
            join(contacts[i][0], contacts[j][0])
        groups = {}
        for i, g in contacts:
            groups.setdefault(find(i), []).append(g)
        contacts = [(i, sh.union_all(gs)) for i, gs in groups.items()]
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
            ix = tree.query(g, predicate="dwithin", distance=TOUCH)
            if np.any(labels[ix] >= 0):
                raise Unsupported("overlapping contacts")
            labels[ix] = i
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
        base = (grad @ grad.transpose(0, 2, 1)) * area[:, None, None]
        blocks.append((ix, base, area, grad, None if electrical_only else tri.mean(axis=1), layer, t, h))
        del tri, d, ids, labels, pts, tree
    # a later layer can join nodes that an earlier one kept apart
    one = np.arange(n)
    for i in same:
        one[i] = find(i)
    nodes = {k: int(one[i]) for k, i in nodes.items()}
    blocks = [(one[ix], *tail) for ix, *tail in blocks]
    sinks = [(int(one[i]), h) for i, h in sinks]
    barrels = [(int(one[a]), int(one[b]), *tail) for a, b, *tail in barrels]
    if not blocks or n > 100000:
        raise Unsupported("empty or oversized mesh")
    rows, cols, elec, therm = [], [], [], []
    film = np.zeros(n)

    def add(ix, base, ge, gt):
        ix = ix.astype(np.int32, copy=False)  # n <= 100000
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
    dissipated = 0.
    density = 0.0
    for ix, base, area, grad, pts, l, t, h in blocks:
        field = np.linalg.norm(np.einsum("ni,nij->nj", V[ix], grad), axis=1)
        J = field / (mat.RHO_CU_OHM_MM * factor(hz, t))
        watts = area * t * field * J
        if electrical_only:
            dissipated += float(watts.sum())
            continue
        np.add.at(heat, ix, (watts / 3)[:, None])
        # A sharp corner can have a singular point peak. Look for the
        # strongest *sustained* RMS density, including the straight neck
        # next to the corner. Stop once the remaining upper bound is low.
        tree = cKDTree(pts)
        for k in np.argsort(-J)[:128]:
            if J[k] <= density * (1 + 1e-8):
                break
            near = tree.query_ball_point(pts[k], 0.1)
            local = math.sqrt(np.average(J[near] ** 2, weights=area[near]))
            if local > density:
                density = local
                where = (*pts[k], l)
    currents = []
    for (a, b, A, L, x, y, l), amp in zip(barrels, branch):
        if electrical_only:
            dissipated += abs(amp)**2 * rho * L / A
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
    if electrical_only:
        power = float((I @ V).real)
        if power <= 0 or not math.isclose(dissipated, power, rel_tol=1e-5):
            raise Unsupported("power balance")
        return dict(drop=float(drop), power=power, load=load, nodes=int(active.sum()))
    if not math.isclose(float(heat.sum()), float((I @ V).real), rel_tol=1e-5) or density <= 0:
        raise Unsupported("power balance")
    K = matrix(therm) + sparse.diags(film)
    temp = np.zeros(n)
    temp[active] = spsolve(K[active][:, active], heat[active])
    if not np.isfinite(temp).all():
        raise Unsupported("thermal solve")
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
