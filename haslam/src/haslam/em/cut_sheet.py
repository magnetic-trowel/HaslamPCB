# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Opt-in DC diagnostic on one polygonal conducting sheet, lengths in mm.

Unlike the filament mesh this tests only in-plane resistance. Each connected
piece of a clipped square is a separate control volume. One potential per
positive-length shared face ensures continuity and opposite fluxes. Small
pieces can join a neighbour across such a face, retaining area and the full
external boundary. No minimum occupancy, snapped contacts or diagonal links.

The two electrodes must be complete boundary segments. The source is held
at 1 V and the sink at 0 V. Other boundaries are insulating. This is a
diagnostic for translated coupons, without vias or internal contacts.
"""
import math
from collections import defaultdict

import numpy as np
import shapely as sh
from scipy import sparse
from scipy.sparse.linalg import spsolve
from shapely.geometry.polygon import orient


def _partition(sheet, pitch, origin, fraction):
    """Return oriented external faces for each aggregate and a topology ledger."""
    if not (math.isfinite(pitch) and pitch > 0 and 0 <= fraction < 1):
        raise ValueError("invalid pitch or aggregation fraction")
    if sheet.geom_type != "Polygon" or not sheet.is_valid or sheet.area <= 0:
        raise ValueError("expected a single connected sheet")
    origin = np.asarray(origin, dtype=float)
    if origin.shape != (2,) or not np.isfinite(origin).all():
        raise ValueError("invalid grid origin")
    x, y, u, v = sheet.bounds
    i, j = np.floor(([x, y] - origin) / pitch)
    k, l = np.ceil(([u, v] - origin) / pitch)
    if (k - i) * (l - j) > 20000:
        raise ValueError("diagnostic grid too large")
    xs = origin[0] + np.arange(i, k + 1) * pitch
    ys = origin[1] + np.arange(j, l + 1) * pitch
    boxes = sh.box(xs[:-1], ys[:-1, None], xs[1:], ys[1:, None]).ravel()
    # A box intersection can be a collection with both lines and polygons.
    pieces = [p for p in sh.get_parts(sh.get_parts(sh.intersection(boxes, sheet))) if p.area > 0]
    area = [p.area for p in pieces]
    if not math.isclose(math.fsum(area), sheet.area, rel_tol=1e-10):
        raise ValueError("clipping changed area")
    edges = defaultdict(list)
    for idx, piece in enumerate(pieces):
        pg = orient(piece, sign=1.)
        for ring in [pg.exterior, *pg.interiors]:
            for a, b in zip(ring.coords, list(ring.coords)[1:]):
                if a != b:
                    edges[tuple(sorted((a, b)))].append((idx, a, b))
    # Matching exact endpoints prevents a near miss from joining conductors.
    # Unpaired interior edges must fail the exterior perimeter check.
    adjacent = [defaultdict(float) for _ in area]
    perimeter = 0.
    for (a, b), uses in edges.items():
        if len(uses) == 1:
            perimeter += math.dist(a, b)
        elif len(uses) == 2 and uses[0][1:] == uses[1][1:][::-1]:
            first, second = (entry[0] for entry in uses)
            adjacent[first][second] += math.dist(a, b)
            adjacent[second][first] += math.dist(a, b)
        else:
            raise ValueError("ambiguous shared face")
    if not math.isclose(perimeter, sheet.length, rel_tol=1e-10):
        raise ValueError("unmatched internal face")

    def connected(graph):
        todo = [next(iter(graph))]
        seen = set(todo)
        while todo:
            for node in graph[todo.pop()]:
                if node not in seen:
                    seen.add(node)
                    todo.append(node)
        if len(seen) != len(graph):
            raise ValueError("disconnected copper fragments")

    connected(dict(enumerate(adjacent)))
    owner = list(range(len(area)))
    members = {a: [a] for a in owner}
    for a in sorted(members, key=area.__getitem__):
        if a not in members or area[a] >= fraction * pitch**2 or len(members) == 1:
            continue
        # Prefer the broadest physical connection. Never jump a corner,
        # bridge a slit or discard a small but current-carrying piece.
        interfaces = defaultdict(float)
        for m in members[a]:
            for n, width in adjacent[m].items():
                if owner[n] != a:
                    interfaces[owner[n]] += width
        b = max(interfaces, key=lambda n: (interfaces[n], area[n]))
        for m in members.pop(a):
            members[b].append(m)
            owner[m] = b
        area[b] += area[a]
    groups = {a: [] for a in members}
    graph = {a: set() for a in members}
    boundary = {}
    count = 0
    for face, uses in edges.items():
        if len(uses) == 2:
            a, b = (owner[e[0]] for e in uses)
            if a == b:
                continue
            graph[a].add(b)
            graph[b].add(a)
        else:
            boundary[count] = face
        for m, a, b in uses:
            groups[owner[m]].append((count, a, b))
        count += 1
    connected(graph)
    total = math.fsum(area[a] for a in members)
    if not math.isclose(total, sheet.area, rel_tol=1e-10):
        raise ValueError("aggregation changed area")
    info = dict(area_mm2=total, perimeter_mm=perimeter, fragments=len(area), volumes=len(groups),
                internal_faces=count - len(boundary), components_before=1, components_after=1)
    return [(area[a], faces) for a, faces in groups.items()], boundary, count, info


def _local(area, faces):
    """Hybrid finite-volume energy. Exact for affine potentials on any polygon.

    Green's formula gives the cell gradient from each oriented normal times
    the corresponding face length. Stabilize only departures from that affine
    field, so a uniform strip retains its analytic resistance at all angles.
    """
    ids, start, end = zip(*faces)
    start, end = np.asarray(start), np.asarray(end)
    delta = end - start
    gradient = np.array([delta[:, 1], -delta[:, 0]]) / area
    width = np.linalg.norm(delta, axis=1)
    w = width / width.sum()
    mid = (start + end) / 2
    residual = np.eye(len(ids)) - w - (mid - w @ mid) @ gradient
    stiffness = area * (gradient.T @ gradient) + residual.T @ ((width[:, None]/math.sqrt(area)) * residual)
    return np.asarray(ids), stiffness


def solve(sheet, source, sink, *, pitch, origin=(0., 0.), merge_fraction=0., ohm_per_square=1.):
    """Solve a two-contact coupon. Return resistance and conservation diagnostics."""
    if not math.isfinite(ohm_per_square) or ohm_per_square <= 0:
        raise ValueError("invalid sheet resistance")
    volumes, boundary, count, info = _partition(sheet, pitch, origin, merge_fraction)
    tol = pitch * 1e-9
    terminals = []
    for contact in (source, sink):
        if contact.geom_type != "LineString" or contact.length <= tol:
            raise ValueError("expected a boundary electrode")
        strip = contact.buffer(tol)
        nodes = [i for i, face in boundary.items() if strip.covers(sh.LineString(face))]
        if not nodes or not math.isclose(sum(math.dist(*boundary[i]) for i in nodes), contact.length,
                                         rel_tol=1e-9, abs_tol=tol):
            raise ValueError("electrode must cover complete boundary faces")
        terminals.append(nodes)
    if set(terminals[0]).intersection(terminals[1]):
        raise ValueError("overlapping electrodes")
    ii, jj, values = [], [], []
    for area, faces in volumes:
        ids, local = _local(area, faces)
        ii.extend(np.repeat(ids, len(ids)))
        jj.extend(np.tile(ids, len(ids)))
        values.extend(local.ravel())
    matrix = sparse.coo_matrix((values, (ii, jj)), shape=(count, count)).tocsr()
    voltage = np.zeros(count)
    voltage[terminals[0]] = 1.
    free = np.ones(count, dtype=bool)
    free[terminals[0] + terminals[1]] = False
    voltage[free] = spsolve(matrix[free][:, free], -(matrix @ voltage)[free])
    flux = matrix @ voltage
    current = flux[terminals[0]].sum()
    if not np.isfinite(flux).all() or current <= 0:
        raise ValueError("invalid sheet solve")
    residual = max(abs(current + flux[terminals[1]].sum()), np.max(abs(flux[free]), initial=0.)) / current
    if residual > 1e-7:
        raise ValueError("sheet current imbalance")
    return dict(info, resistance_ohm=float(ohm_per_square / current), relative_residual=float(residual))
