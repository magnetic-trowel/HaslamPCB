# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""M2 conforming surface mesh. Input and output in metres, no electrical grid."""
from dataclasses import dataclass
from itertools import combinations
import numpy as np
import shapely as sh
from shapely.geometry import Polygon, LineString, Point
from scipy.sparse import coo_matrix
from scipy.spatial import Delaunay


@dataclass(frozen=True)
class Copper:
    net: str
    z: float
    shape: object                         # Polygon or MultiPolygon
    thickness: float = 35e-6
    rho: float = 1.72e-8


@dataclass(frozen=True)
class Contact:
    name: str
    net: str
    z: float
    shape: object                         # boundary line or equipotential pad face


@dataclass(frozen=True)
class Barrel:
    net: str
    xy: tuple
    bottom: float
    top: float
    radius: float                         # centre of the plated wall
    plating: float = 20e-6
    sides: int = 12
    rho: float = 1.72e-8
    outline: tuple = ()


@dataclass(frozen=True)
class Mesh:
    xyz: np.ndarray                       # (faces, 3, 3)
    sheet: np.ndarray                     # DC ohms/square
    thickness: np.ndarray
    electrodes: tuple                     # (name, net, z, geometry)
    pads: tuple                           # contact index per face or -1
    nets: tuple

    def refine(self, marked, *, longest=False, project=False):
        """Split all sides of marked faces, applying green templates to neighbors."""
        if project and (not longest or len(marked)!=1):
            raise ValueError('project a single longest edge')
        edges = {}
        for k in marked:
            sides = _edges(self.xyz[k])
            if longest:
                sides = [max(sides, key=lambda ab: np.linalg.norm(ab[0]-ab[1]))]
            for a, b in sides:
                if project:
                    c = next(x for x in self.xyz[k] if not np.array_equal(a,x) and not np.array_equal(b,x))
                    fraction = (c-a)@(b-a)/((b-a)@(b-a))
                    if not 0<fraction<1:
                        raise ArithmeticError('outside projection')
                    edges[_key(a,b)] = a+fraction*(b-a)
                else:
                    edges[_key(a, b)] = (a+b)/2
        if not edges:
            raise ValueError("no marked faces")
        faces, parents = [], []
        for k, tri in enumerate(self.xyz):
            mids = [edges.get(_key(a, b)) for a, b in _edges(tri)]
            count = sum(p is not None for p in mids)
            if count == 0:
                children = [tri]
            elif count == 3:
                x, y, z = mids
                a, b, c = tri
                children = [(a, z, y), (z, b, x), (y, x, c), (x, y, z)]
            else:
                i = next(i for i, m in enumerate(mids) if (m is None) == (count == 2))
                a, b, c = np.roll(tri, -i, axis=0)
                x, y, z = mids[i:]+mids[:i]
                if count == 1:
                    children = [(a, b, x), (a, x, c)]
                elif np.linalg.norm(b-y) < np.linalg.norm(c-z):
                    children = [(a, z, y), (z, b, y), (b, c, y)]
                else:
                    children = [(a, z, y), (z, b, c), (y, z, c)]
            parents.extend([k]*len(children))
            faces.extend(children)
        return Mesh(np.asarray(faces), self.sheet[parents], self.thickness[parents], self.electrodes,
                    tuple(self.pads[k] for k in parents), tuple(self.nets[k] for k in parents))


def _edges(tri):
    return ((tri[1], tri[2]), (tri[2], tri[0]), (tri[0], tri[1]))


def _key(a, b):
    return tuple(sorted((tuple(a), tuple(b))))


def _subdivide(ring, span, protected):
    """Identical coordinates along oppositely traversed pad edges."""
    points = list(ring.coords)
    output = []
    for a, b in zip(points, points[1:]):
        output.append(a)
        lo, hi = _key(a, b)
        if (lo, hi) in protected:
            continue
        n = int(np.ceil(np.linalg.norm(np.subtract(lo, hi))/span-1e-12))
        if n > 1:
            interior = np.linspace(lo, hi, n+1)[1:-1]
            output.extend(interior if a == lo else interior[::-1])
    return output


def _physical(c):
    if not (c.net and np.isfinite([c.z, c.thickness, c.rho]).all() and min(c.thickness, c.rho) > 0
            and c.shape.geom_type in ("Polygon", "MultiPolygon") and c.shape.is_valid
            and c.shape.area > 0 and not c.shape.has_z):
        raise ValueError("invalid planar copper")


def _fill(poly, span, limit):
    """Seed interior vertices for wide polygons. Require exact constrained edges.

    A bounding-box lattice only supplies candidate points. Reject its Delaunay
    triangulation if even one boundary segment is missing or replaced.
    """
    x0, y0, x1, y1 = poly.bounds
    if (x1-x0)*(y1-y0) < limit*span**2:
        x, y = np.meshgrid(np.arange(x0+.5*span, x1, span),
                           np.arange(y0+.5*span, y1, span))
        points = np.column_stack([x.ravel(), y.ravel()])
        points = points[sh.contains_xy(poly, points[:,0], points[:,1])]
        interior = points[sh.distance(sh.points(points), poly.boundary) > .35*span]
        if len(interior):
            rings = [np.asarray(r.coords)[:-1] for r in (poly.exterior, *poly.interiors)]
            vertices = np.vstack([*rings, interior])
            idx = Delaunay(vertices).simplices
            mid = vertices[idx].mean(axis=1)
            idx = idx[sh.contains_xy(poly, mid[:,0], mid[:,1])]
            edges = np.sort(np.stack((idx, np.roll(idx, 1, axis=1)), axis=2).reshape(-1, 2))
            unique, counts = np.unique(edges, axis=0, return_counts=True)
            expected = set()
            start = 0
            for ring in rings:
                end = start+len(ring)
                expected.update((i, i+1) for i in range(start,end-1))
                expected.add((start,end-1))
                start = end
            if set(map(tuple, unique[counts == 1])) == expected:
                return vertices[idx]
    return np.array([list(t.exterior.coords)[:3]
                     for t in sh.get_parts(sh.constrained_delaunay_triangles(poly))])


def _seam_fill(poly, span, limit):
    """Recover a zero-area spur created while noding a land/copper seam.

    This only runs after normal triangulation failed. Input copper must
    already have passed _physical. Do not split an island, bridge a gap,
    alter the area, or accept a crossing with two different interiors.
    """
    try:
        return _fill(poly, span, limit)
    except sh.errors.GEOSException:
        if poly.is_valid:
            raise
        fixed = sh.make_valid(poly)
        pieces = sh.get_parts(fixed)
        regions = [g for g in pieces if g.geom_type == "Polygon"]
        if (len(regions) != 1 or not any(g.geom_type in ("LineString", "MultiLineString") for g in pieces)
                or not np.isclose(poly.area, fixed.area, rtol=1e-12, atol=1e-24)
                or not regions[0].equals(poly.buffer(0))):
            raise
        return _fill(regions[0], span, limit)


def build(copper, contacts=(), barrels=(), *, span, max_faces=20000, repair_seams=False, mesh_type=Mesh, region_fill=None):
    """Union touching same-net features before triangulating. Do not weld by net label."""
    if not np.isfinite(span) or span <= 0 or not copper:
        raise ValueError("invalid mesh request")
    groups = {}
    for c in copper:
        _physical(c)
        groups.setdefault((c.net, c.z), []).append(c)
    layers = {}
    for key, group in groups.items():
        first = group[0]
        if any((x.thickness, x.rho) != (first.thickness, first.rho) for x in group):
            raise ValueError("conflicting sheet material")
        layers[key] = sh.simplify(sh.union_all([x.shape for x in group]), 0.)
    for a, b in combinations(groups, 2):
        if a[1] == b[1] and layers[a].intersects(layers[b]):
            raise ValueError("physical short")
        if a[1] != b[1] and abs(a[1]-b[1]) <= (groups[a][0].thickness+groups[b][0].thickness)/2:
            raise ValueError("overlapping stack levels")
    if len({p.name for p in contacts}) != len(contacts):
        raise ValueError("duplicate terminal")
    faces, sheet, thick, pads, nets = [], [], [], [], []

    def emit(tri, net, t, rho, pad=-1):
        if len(faces) >= max_faces:
            raise MemoryError("mesh face limit")
        faces.append(tri)
        sheet.append(rho/t)
        thick.append(t)
        pads.append(pad)
        nets.append(net)

    holes, protected = [], set()
    for v in barrels:
        if not (6 <= v.sides <= 256 and 0 < v.plating < v.radius and v.bottom < v.top and v.rho > 0
                and np.isfinite([*v.xy, v.bottom, v.top, v.radius, v.plating, v.rho]).all()):
            raise ValueError("invalid barrel")
        # Identical polygon vertices on every pierced sheet and the shell.
        angle = np.arange(v.sides)*(2*np.pi/v.sides)
        ring = (np.asarray(v.outline) if v.outline else
                np.array(v.xy) + v.radius*np.column_stack((np.cos(angle), np.sin(angle))))
        hole = Polygon(ring)
        if v.outline and (not hole.is_valid or not hole.contains(Point(v.xy))):
            raise ValueError("invalid plated outline")
        protected.update(_key(a, b) for a, b in zip(ring, np.roll(ring, -1, axis=0)))
        if any(v.bottom <= u.top and u.bottom <= v.top and hole.intersects(h) for u, h in holes):
            raise ValueError("overlapping barrels")
        holes.append((v, hole))
        levels = []
        for key, shape in layers.items():
            net, z = key
            if not v.bottom <= z <= v.top or not shape.intersects(hole):
                continue
            if net != v.net or not sh.contains_properly(shape, hole):
                raise ValueError("barrel short or incomplete annulus")
            layers[key] = shape.difference(hole)
            levels.append(z)
        levels.sort()
        if not levels or levels[0] != v.bottom or levels[-1] != v.top:
            raise ValueError("open via landing")
        for lo, hi in zip(levels, levels[1:]):
            for a, b in zip(ring, np.roll(ring, -1, axis=0)):
                emit([(*a, lo), (*b, lo), (*b, hi)], v.net, v.plating, v.rho)
                emit([(*a, lo), (*b, hi), (*a, hi)], v.net, v.plating, v.rho)

    electrodes = tuple(contacts)
    for i, p in enumerate(electrodes):
        area = layers.get((p.net, p.z))
        if (not p.name or area is None or p.shape.is_empty or not p.shape.is_valid
                or not isinstance(p.shape, (Polygon, sh.MultiPolygon, LineString)) or p.shape.has_z):
            raise ValueError("invalid terminal")
        if isinstance(p.shape, LineString):
            if not area.boundary.covers(p.shape):
                raise ValueError("line terminal must lie on a boundary")
        elif not area.covers(p.shape):
            raise ValueError("pad outside copper")
        for q in electrodes[:i]:
            if q.z == p.z and q.shape.intersects(p.shape):
                raise ValueError("contacts overlap")

    for (net, z), shape in layers.items():
        c = groups[net, z][0]
        pieces = []
        for i, p in enumerate(electrodes):
            if (p.net, p.z) == (net, z) and isinstance(p.shape, (Polygon, sh.MultiPolygon)):
                shape = shape.difference(p.shape)
                # A narrower trace can intersect the middle of a land edge.
                # Node both sides of that seam before subdividing the rings.
                pieces.append((sh.snap(p.shape,shape,1e-14), i))
        pieces.append((shape, -1))
        for region, pad in pieces:
            if region.is_empty:
                continue
            # Insert endpoints of partial edge contacts. Avoid subdividing via
            # rings independently of their shells. Refinement splits both.
            for p in electrodes:
                if (p.net, p.z) == (net, z) and isinstance(p.shape, LineString):
                    region = sh.snap(region, p.shape, 1e-14)
            if region.length/span > max_faces:
                raise MemoryError("initial edge budget")
            polygons = [Polygon(_subdivide(poly.exterior, span, protected),
                                [_subdivide(h, span, protected) for h in poly.interiors])
                        for poly in sh.get_parts(region)]
            fill = region_fill or (_seam_fill if repair_seams else _fill)
            tris = np.concatenate([fill(poly, span, max_faces) for poly in polygons])
            u, v = tris[:,1]-tris[:,0], tris[:,2]-tris[:,0]
            area = abs(u[:,0]*v[:,1]-u[:,1]*v[:,0]).sum()/2
            if not np.isclose(area, region.area, rtol=1e-10, atol=1e-24):
                raise ArithmeticError("triangulation lost area")
            for tri in tris:
                emit([(*xy, z) for xy in tri], net, c.thickness, c.rho, pad)
    mesh = mesh_type(np.array(faces), np.array(sheet), np.array(thick), electrodes, tuple(pads), tuple(nets))
    # Limit long interior diagonals in wide pours as well as boundary edges.
    for _ in range(40):
        lengths = np.linalg.norm(mesh.xyz-np.roll(mesh.xyz, 1, axis=1), axis=2)
        marked = np.flatnonzero(lengths.max(axis=1) > 1.5*span)
        if not len(marked):
            return mesh
        if len(mesh.xyz)+len(marked) > max_faces:
            raise MemoryError("mesh face limit")
        mesh = mesh.refine(marked, longest=True)
        if len(mesh.xyz) > max_faces:
            raise MemoryError("mesh face limit")
    raise ArithmeticError("mesh size could not be resolved")


def topology(mesh):
    """Unit outward edge flux per local RT0 basis. Seam nodes enforce KCL at via tees."""
    table = {}
    n = len(mesh.xyz)
    p = len(mesh.electrodes)
    triangles = mesh.xyz.tolist() if getattr(mesh,'compact_edges',False) else mesh.xyz
    for k, tri in enumerate(triangles):
        for i, (a, b) in enumerate(_edges(tri)):
            table.setdefault(_key(a, b), []).append((k, i))
    # Each non-pad triangle has one potential. Pads share terminal potential.
    nodes = np.empty(n, int)
    count = p
    for k, pad in enumerate(mesh.pads):
        nodes[k] = pad if pad >= 0 else count
        count += pad < 0
    local, edges = [], []
    for (a, b), adj in table.items():
        if len({mesh.nets[k] for k, _ in adj}) > 1:
            raise ValueError("mesh short")
        branch = [(k, i) for k, i in adj if mesh.pads[k] < 0]
        targets = {nodes[k] for k, _ in adj if mesh.pads[k] >= 0}
        if len(adj) == 1:
            for j, t in enumerate(mesh.electrodes):
                if (t.z == a[2] == b[2] and isinstance(t.shape, LineString)
                        and t.net == mesh.nets[adj[0][0]]
                        and t.shape.distance(Point(a[:2])) < 1e-13
                        and t.shape.distance(Point(b[:2])) < 1e-13):
                    targets.add(j)
        if not branch:
            continue
        if len(targets) > 1:
            raise ValueError("shorted terminal edge")
        if len(branch) == 2 and not targets:
            (k, i), (l, j) = branch
            local.extend([(3*k+i, len(edges), 1), (3*l+j, len(edges), -1)])
            edges.append((nodes[k], nodes[l]))
        elif targets or len(branch) > 2:
            dest = next(iter(targets)) if targets else count
            count += not targets
            for k, i in branch:
                local.append((3*k+i, len(edges), 1))
                edges.append((nodes[k], dest))
    if not edges or set(range(p)) - {x for edge in edges for x in edge}:
        raise ValueError("unconnected terminal or empty mesh")
    r, col, data = zip(*local)
    B = coo_matrix((data, (r, col)), shape=(3*n, len(edges))).tocsr()
    D = coo_matrix((np.tile([1., -1.], len(edges)), (np.ravel(edges), np.repeat(np.arange(len(edges)), 2))),
                   shape=(count, len(edges))).tocsr()
    return B, D, nodes
