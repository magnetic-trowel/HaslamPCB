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


class ConditioningError(Unsupported):
    """A geometric solve failed the algebraic checks. No result is usable."""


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


GRID_CELLS = 12000


def grid_floor(width, height, cells):
    """Nominal grid pitch floor, including the long thin rectangle case."""
    return max(math.sqrt(width * height / cells), width / cells, height / cells)


@lru_cache(maxsize=16)
def _triangles(poly, pitch, adaptive=False, grid=None):
    """Clip to a common grid before triangulation so narrow features survive."""
    if not hasattr(sh, "constrained_delaunay_triangles") or sh.geos_version < (3, 10):
        raise Unsupported("requires Shapely >=2.1 with GEOS >=3.10")
    x, y, u, v = poly.bounds
    cells = GRID_CELLS
    if grid:
        # Interactive sheets may use a bounded reserve. Beyond the regular
        # budget, doubling requested linear resolution doubles cell work
        # until the reserve is spent. Retain the hard mesh limits below.
        # Repeated grids are still reported by the caller, never compared.
        demand = max(math.sqrt(u-x)*math.sqrt(v-y)/pitch,
                     math.sqrt((u-x)/pitch), math.sqrt((v-y)/pitch))
        cells = max(cells, min(2*cells, math.sqrt(cells)*demand))
    pitch = max(pitch, grid_floor(u - x, v - y, cells))
    # A tensor grid keeps shared edges conforming. Bound the fully split
    # mesh by the same cell budget as the uniform solver.
    if adaptive:
        pitch = max(pitch, 2 * math.sqrt((u-x)*(v-y)/12000), (u-x)/6000, (v-y)/6000)
        fx, fy = sh.get_coordinates(poly).T
    else:
        fx = fy = None
    if grid == "shifted":
        # Offset only the slicing grid. The exact domain and contacts stay
        # fixed. Include the complete first strip, including negative X/Y.
        x -= pitch / 2
        y -= pitch / 2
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


def evaluate(net, tracks, vias, pads, fills, inj, t_of, board_h, films, hz=0, pitch=0.25, z=None, *, electrical_only=False, adaptive=False, loss_map=False, projection=False, grid=None):
    """Unit RMS response. films is layer -> heat loss W/(mm² K), z in mm."""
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
        if loss_map or any(inj.get(k) for k in repeated):
            raise Unsupported("duplicate pad tokens")
        # An unexcited repeated pad number (e.g. connector shell tabs) does
        # not imply an ideal short between physically disjoint lands. Only
        # actual contact can merge them. Keep these internal IDs out of pad_V.
        ps = tuple((("land", i, k) if k in repeated else k, g, ll)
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
    if grid not in (None,"reserve","shifted"):
        raise ValueError("unsupported sheet grid")
    # Uniform-thickness AC may reuse DC fields with a scalar correction.
    # Never infer unloaded DC branches for such a physical AC request.
    dc_ports = hz==0 and (loss_map in _REVIEW_MAPS or loss_map=="closed")
    r = _solve(ts, fs, vs, ps, flow, props, board_h, 0 if uniform else hz, pitch,
               electrical_only, adaptive, loss_map, grid, dc_ports=dc_ports).copy()
    for key in ("drop", "power") if electrical_only else ("drop", "power", "rise"):
        r[key] *= ratio
    if loss_map == 'closed':
        r['moments']=r['moments'].copy()
        r['conductor_support']=r['conductor_support'].copy()
        r['pad_origins_mm']=r['pad_origins_mm'].copy()
        r['sheet_power']=dict(r['sheet_power'])
        origins = r.pop('contact_origins_mm')
        transport = r.pop('transport_voltage')
        if projection:
            if hz:
                raise ValueError("current projection requires a DC mesh")
            # Only the caller requesting an internal view holds a reference
            # to the large immutable assembly, never the response cache.
            r["projection"] = (origins, _mesh(ts, fs, vs, ps, props, board_h, pitch,
                                              electrical_only, adaptive, loss_map, grid), transport.copy())
    if loss_map == "vectors":
        r["vectors"] = [(l,x.copy(),j.copy()) for l,x,j in r["vectors"]]
    if loss_map in _REVIEW_MAPS:
        r["density"] = [(l, x.copy(), j.copy(), w * ratio) for l, x, j, w in r["density"]]
        r["concentration_W_A2_mm4"] *= ratio
        if not electrical_only:
            r["rise_map"] = {l: v.copy() for l, v in r["rise_map"].items()}
    if loss_map:
        r["pad_V"] = {k:v * ratio for k,v in r["pad_V"].items()}
        if loss_map != "ports" and loss_map not in _REVIEW_MAPS:
            r["loss_map"] = [(layer, xy.copy(), w * ratio) for layer, xy, w in r["loss_map"]]
    return r


def index_vertices(xy, dtype=np.int32):
    """Return sorted unique FEM vertices and a flat inverse map.

    Preserve lexicographic numbering without sorting structured NumPy
    records. Callers supply finite, rounded pairs and cap the mesh size.
    """
    order = np.lexsort((xy[:, 1], xy[:, 0]))
    sorted_xy = xy[order]
    first = np.r_[True, np.any(sorted_xy[1:] != sorted_xy[:-1], axis=1)]
    pts = sorted_xy[first]
    ids = np.empty(len(order), dtype=dtype)
    ids[order] = np.cumsum(first, dtype=dtype) - 1
    return pts, ids


@lru_cache(maxsize=12)
def _mesh(ts, fs, vs, ps, props, height, pitch, electrical_only, adaptive, loss_map, grid=None):
    """One bounded, immutable-by-convention assembly per geometric net.
    Excitations and frequency change conductances, not the mesh topology.
    """
    nodes = {k: i for i, (k, _, _) in enumerate(ps)}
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
        tri = _triangles(domain, pitch, adaptive, grid)
        if not len(tri):
            continue
        pts, ids = index_vertices(tri.reshape(-1, 2))
        labels = np.full(len(pts), -1)
        tree = sh.STRtree(sh.points(pts))
        for i, g in contacts:
            ix = tree.query(g, predicate="dwithin", distance=3e-7)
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
        if loss_map in ('vectors','closed') or loss_map in _REVIEW_MAPS:
            # Rotate opposite edges into signed inward normals.
            sign = np.sign(d[:,0,0]*d[:,1,1] - d[:,0,1]*d[:,1,0])
            grad = grad[:,:,::-1] * [-1.,1.] * sign[:,None,None]
        base = (grad @ grad.transpose(0, 2, 1)) * area[:, None, None]
        geometry = None if electrical_only and not loss_map else (
            tri if loss_map in ('closed', 'review_triangles') else tri.mean(axis=1))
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
            for k, _, _ in ps:
                nodes[k] = merged.get(nodes[k], nodes[k])
    barrels = [(merged.get(a, a), merged.get(b, b), *tail) for a, b, *tail in barrels]
    if not blocks or n > 100000:
        raise Unsupported("empty or oversized mesh")
    return nodes, n, blocks, barrels, sinks, layers, depths


def _one_ports(G, electrodes, driven):
    """Return an ideal boundary for nodes in unloaded DC branches.

    Retain the structural P1 edges, even when their assembled weight is
    zero. For connectivity *only*, contract each free-vertex component
    into one region. This preserves every path after deleting any single
    electrode. A region is never treated as an equipotential boundary.

    Root a low-link traversal at a driven electrode. A child subtree with
    no load and no edge back above its parent attaches through that one
    parent. If the parent is an electrode, the constant boundary voltage
    is the unique DC solution inside by positive sheet and barrel energy.
    """
    if not driven or electrodes<=len(driven):
        return None
    count, free = connected_components(G[electrodes:,electrodes:], directed=False)
    free += electrodes
    adjacency = [set() for _ in range(electrodes+count)]
    for a in range(electrodes):
        for q in G.indices[G.indptr[a]:G.indptr[a+1]]:
            b = int(q) if q<electrodes else int(free[q-electrodes])
            if a!=b:
                adjacency[a].add(b)
                adjacency[b].add(a)

    root = min(driven)
    order = [root]
    rank = {root:0}
    low = rank.copy()
    parent = {}
    loaded = set(driven)
    boundary = {}
    stack = [(root,iter(adjacency[root]))]
    while stack:
        a,children = stack[-1]
        b = next(children,None)
        if b is None:
            stack.pop()
            if a!=root:
                p = parent[a]
                low[p] = min(low[p],low[a])
                if a in loaded:
                    loaded.add(p)
                elif p<electrodes and low[a]>=rank[p]:
                    boundary[a] = p
        elif b not in rank:
            parent[b] = a
            rank[b] = low[b] = len(order)
            order.append(b)
            stack.append((b,iter(adjacency[b])))
        elif b!=parent.get(a):
            low[a] = min(low[a],rank[b])

    if not boundary:
        return None
    # The outermost proven attachment wins on nested passive branches.
    owner = np.full(len(adjacency),-1,dtype=np.int32)
    for a in order[1:]:
        p = parent[a]
        owner[a] = owner[p] if owner[p]>=0 else boundary.get(a,-1)
    return np.concatenate([owner[:electrodes],owner[free]])


def _one_port_pads(owner,ps,nodes,vs):
    """Keep conditional DC equality distinct from an ideal pad short."""
    groups = {}
    for key,_,_ in ps:
        boundary = owner[nodes[key]]
        if boundary>=0:
            groups.setdefault(boundary,[]).append(key)
    witnesses = []
    for boundary,attached in groups.items():
        contacts = tuple(k for k,_,_ in ps if nodes[k]==boundary)
        landings = tuple((*vs[k[0]][:2],k[1]) for k,i in nodes.items()
                         if i==boundary and isinstance(k,tuple) and len(k)==2)
        witnesses.append((tuple(attached),contacts,landings))
    return tuple(witnesses)


@lru_cache(maxsize=64)
def _solve(ts, fs, vs, ps, flow, props, height, hz, pitch, electrical_only=False, adaptive=False, loss_map=False, grid=None, *, dc_ports=False):
    ports_only = loss_map=="ports"
    if ports_only:
        loss_map=False  # Reuse the DC mesh without caching spatial maps for each port.
    total = sum(v for k, v in flow if v > 0)
    loads = {k: v / total for k, v in flow}
    # The review maps and closed-loop moments share the same triangles,
    # ideal electrodes and signed gradients. Reuse that immutable assembly
    # across different load patterns and output representations.
    shape = "closed" if loss_map in _REVIEW_MAPS else loss_map
    nodes, n, blocks, barrels, sinks, layers, depths = _mesh(
        ts,fs,vs,ps,props,height,pitch,electrical_only,adaptive,shape,grid)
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
    attachment = None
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
        if dc_ports and not hz and len(ps)>len(loads):
            attachment = _one_ports(G,len(nodes),{nodes[k] for k in loads})
            if attachment is not None:
                # The structural identity must never hide a failed solve.
                # Apply the same residual guard before and after restoring it.
                if not np.isfinite(V).all() or np.max(abs(G @ V - I)) > 1e-5:
                    raise ConditioningError("ill-conditioned sheet solve")
                attached = attachment>=0
                V[attached] = V[attachment[attached]]
        branch = [(V[a] - V[b]) * A / (L * rho) for a, b, A, L, *_ in barrels]
    if not np.isfinite(V).all() or (not (barrels and hz) and np.max(abs(G @ V - I)) > 1e-5):
        raise ConditioningError("ill-conditioned sheet solve")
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
        # Keep the conductor contribution separate from the auxiliary
        # connections that close ideal lands at a common reference point.
        moments=[]
        conductor_support=[]
        sheet_power = {}
        for i,(k,_,_) in enumerate(ps):
            if nodes[k]!=i and k in loads:
                a,b=origins[i],origins[nodes[k]]
                moments.append(np.r_[(a+b)/2,(b-a)*loads[k]][None,:])
                conductor_support.append([False])
    dissipated = 0.
    # Add Joule-weighted |J|² over the same disjoint elements as the power
    # integral. A sheet and a barrel both use volume current density.
    concentration = 0.
    density = 0.0
    for ix, base, area, grad, pts, l, t, h in blocks:
        local = V[ix]
        if attachment is not None:
            # Every affected element shares its sole boundary voltage.
            # Remove that common offset exactly when evaluating gradients.
            idle = (attachment[ix]>=0).any(axis=1)
            if np.any(local[idle]!=local[idle,:1]):
                raise ConditioningError("inconsistent one-port boundary")
            local[idle] = 0.
        field = np.linalg.norm(np.einsum("ni,nij->nj", local, grad), axis=1)
        J = field / (mat.RHO_CU_OHM_MM * factor(hz, t))
        watts = area * t * field * J
        if electrical_only or loss_map in _REVIEW_MAPS:
            if loss_map:
                if loss_map=='closed':
                    sheet_power[l] = sheet_power.get(l, 0.) + float(watts.sum())
                    tri=pts
                    pts=tri.mean(axis=1)
                    conduct=t/(mat.RHO_CU_OHM_MM*factor(hz,t))
                    current=-np.einsum('ni,nij->nj',local,grad)*(area*conduct)[:,None]
                    moments.append(np.c_[pts,np.full(len(pts),depths[l]),current,np.zeros(len(pts))])
                    conductor_support.append(np.ones(len(pts),bool))
                    rows,cols=np.nonzero(ix<len(nodes))
                    start=origins[ix[rows,cols]]
                    stop=np.c_[tri[rows,cols],np.full(len(rows),depths[l])]
                    net=np.einsum('ij,ij->i',base[rows,cols],local[rows])*conduct
                    moments.append(np.c_[(start+stop)/2,(stop-start)*net[:,None]])
                    conductor_support.append(np.zeros(len(start),bool))
                if loss_map not in _REVIEW_MAPS:
                    samples.append((l, pts, watts))
                if loss_map in _REVIEW_MAPS:
                    if loss_map=="review":
                        pts = pts.mean(axis=1)
                    density_xy = -np.einsum("ni,nij->nj", local, grad) / (mat.RHO_CU_OHM_MM * factor(hz, t))
                    vectors.append((l, pts, density_xy, watts))
                    concentration += float(np.einsum("i,i,i->",watts,J,J))
                if loss_map == 'vectors':
                    current = -np.einsum("ni,nij->nj", local, grad) * (area*t/(mat.RHO_CU_OHM_MM*factor(hz,t)))[:,None]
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
                    conductor_support.append([False,True,False])
                barrel_loss.append((x, y, l, float(abs(amp)**2 * rho * L / A)))
                if loss_map in _REVIEW_MAPS:
                    currents.append((x, y, l, float(amp.real), barrel_loss[-1][-1]))
                    concentration += barrel_loss[-1][-1] * (float(abs(amp)) / A)**2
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
                    **({'moments':np.vstack(moments), 'sheet_power':sheet_power, 'contact_origins_mm':origins,
                        'conductor_support':np.concatenate(conductor_support),
                        'barrel_segments':tuple((x,y,depths[layer],h,
                            A/(2*math.pi*mat.VIA_PLATING_MM), float(amp.real))
                            for (_,_,A,h,x,y,layer),amp in zip(barrels,branch)
                            if amp.real*h != 0.),
                        'transport_voltage':V,
                        'pad_origins_mm':{k:tuple(origins[i]) for i,(k,_,_) in enumerate(ps) if k in loads}}
                       if loss_map=='closed' else {}),
                    **({"vectors":vectors} if loss_map == "vectors" else {}),
                    **({"density": vectors, "via_dc": tuple(currents),
                        "concentration_W_A2_mm4": float(concentration)} if loss_map in _REVIEW_MAPS else {}),
                    **({"barrel_loss": tuple(barrel_loss), "loss_map": samples, "pad_V": {k:complex(V[nodes[k]]) for k,_,_ in ps if active[nodes[k]]}} if loss_map else {}))
        if attachment is not None:
            review["dc_one_ports"] = _one_port_pads(attachment,ps,nodes,vs)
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
