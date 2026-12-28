# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent Cartesian finite-volume DC check for selected *refilled* boards.

The adapter reads the same KiCad file and physical constants as the checker.
Numerical assembly here uses clipped orthogonal face apertures and nodal KCL.
It neither calls the triangulation solver nor accepts its mesh or estimates.

  python fv8.py board.kicad_pcb loads.json --net VCC --pitch .08 --pitch .04 \
      --shifted --output fv.json
  python fv8.py board.kicad_pcb loads.json --net GND --sense U1.2 C2.2 \
      --pitch .08 --pitch .04 --shifted --output transfer.json

All inputs are in mm, A, V, ohms and W. Use multiple pitches and grid phases.
Spread measures discretization sensitivity only. Saved fills require a prior
independent native refill. No inference about AC loss, EMI or thermal limits.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
import json
import math
from pathlib import Path
from time import perf_counter

import numpy as np
from scipy import sparse
from scipy.sparse import csgraph, linalg
import shapely as sh

RHO = 1.72e-5  # ohm mm, copper at 20 C
PLATING = .020  # mm, finished barrel wall
PHASES = ((.319, .617), (.786, .181))
MAX_CELLS = 360_000


@dataclass(frozen=True)
class Contact:
    name: str
    shape: sh.Geometry


@dataclass(frozen=True)
class Sheet:
    thickness: float
    metal: sh.Geometry
    contacts: tuple[Contact, ...]


@dataclass(frozen=True)
class Link:
    a: str
    b: str
    ohm: float


def barrel(a, b, drill, length):
    if not 0 < drill < math.inf or not 0 < length < math.inf:
        raise ValueError("invalid barrel")
    return Link(a, b, RHO * length / (math.pi * (drill + PLATING) * PLATING))


def _apertures(poly, origin, shape, pitch, axis, budget):
    """Intersect a whole family of grid lines once, then bin open intervals.

    For an x-directed branch the shared face is a vertical line. Integrating
    its intersection with copper retains subcell widths and diagonal edges.
    """
    across = 1 - axis
    n = shape[axis] - 1
    if n > 4 * budget:
        raise ValueError("scanline limit")
    lines = np.empty((n, 2, 2))
    lines[:, :, axis] = (origin[axis] + (np.arange(n) + .5) * pitch)[:, None]
    lines[:, :, across] = (origin[across], origin[across] + shape[across] * pitch)
    hits = sh.intersection(sh.linestrings(lines), poly)
    parts, ids = sh.get_parts(hits, return_index=True)
    parts, back = sh.get_parts(parts, return_index=True)
    ids = ids[back]
    bounds = sh.bounds(parts)
    valid = sh.length(parts) > 1e-10 * pitch
    ids = ids[valid]
    low, high = (bounds[valid][:, [across, across + 2]].T - origin[across]) / pitch + .5
    first = np.floor(low).astype(np.int64)
    count = np.ceil(high).astype(np.int64) - first
    total = count.sum()
    if total > 4 * budget:
        raise ValueError("face limit")
    which = np.repeat(np.arange(len(ids)), count)
    bins = np.arange(total) + (first - count.cumsum() + count)[which]
    left = np.maximum(low[which] - bins, 0.)
    right = np.minimum(high[which] - bins, 1.)
    fraction = right - left
    ok = fraction > 1e-10
    steps = (1, shape[0])
    src = ids[which] * steps[axis] + bins * steps[across]
    crossings = (left > 1e-10).astype(np.int8) + (right < 1. - 1e-10)
    offset = (left + right - 1.) * (pitch / 2)
    return src[ok], src[ok] + steps[axis], fraction[ok], crossings[ok], offset[ok]


def _split_cells(poly, xy, pitch, u, v, cuts, offset):
    """Keep separate unknowns when a slot divides copper inside one cell.

    Face midpoints identify which clipped piece a flux belongs to.
    Disconnected pieces get their own interior contact evaluation point.
    """
    count = len(xy)
    crossings = np.bincount(u, cuts, count) + np.bincount(v, cuts, count)
    extra, interior = [], []
    for i in np.flatnonzero(crossings > 2):
        x, y = xy[i]
        r = pitch / 2
        cell = poly.intersection(sh.box(x-r, y-r, x+r, y+r))
        parts = [g for g in sh.get_parts(cell) if g.area > 0]
        if len(parts) <= 1:
            continue
        parts.sort(key=lambda p: p.distance(sh.Point(x, y)))
        ids = [i] + list(range(count + len(extra), count + len(extra) + len(parts) - 1))
        extra.extend([xy[i]] * (len(parts) - 1))
        interior.extend(g.representative_point().coords[0] for g in parts[1:])
        for ends, other in ((u, v), (v, u)):
            for j in np.flatnonzero(ends == i):
                peer = xy[other[j]] if other[j] < count else extra[other[j]-count]
                middle = (xy[i] + peer) / 2
                middle[int(peer[0] != x)] += offset[j]
                distance = sh.distance(parts, sh.Point(middle))
                if np.count_nonzero(distance < pitch * 1e-8) != 1:
                    raise ValueError("ambiguous split cell, refine")
                ends[j] = ids[int(np.argmin(distance))]
    return np.vstack((xy, interior)) if interior else xy


def _sheet(poly, terminals, pitch, phase, budget, offset):
    """Build a separate lattice for every disconnected island.

    A split cut cell could short a narrow slot. A cell with multiple boundary
    traversals is inspected geometrically before assigning current paths.
    """
    lo, hi = np.array(poly.bounds).reshape((2, 2))
    if poly.area > budget * pitch**2:
        raise ValueError("cell limit")
    origin = lo - (1. + np.array(phase)) * pitch
    shape = tuple(np.ceil((hi - origin) / pitch).astype(np.int64) + 2)
    u, v, weight, cuts, middle = (np.concatenate(pair) for pair in zip(*(
        _apertures(poly, origin, shape, pitch, axis, budget) for axis in (0, 1))))
    ids, labels = np.unique(np.r_[u, v], return_inverse=True)
    if not len(ids) or len(ids) > budget:
        raise ValueError("empty grid or cell limit")
    u, v = np.split(labels, 2)
    xy = origin + pitch * np.column_stack((ids % shape[0], ids // shape[0]))
    xy = _split_cells(poly, xy, pitch, u, v, cuts, middle)
    if len(xy) > budget:
        raise ValueError("cell limit")
    port = np.full(len(xy), -1, dtype=np.int64)
    for key, g in terminals:
        x0, y0, x1, y1 = g.bounds
        x, y = xy.T
        ix = np.flatnonzero((x >= x0) & (y >= y0) & (x <= x1) & (y <= y1))
        ix = ix[sh.intersects_xy(g, *xy[ix].T)]
        if not len(ix):
            raise ValueError("unresolved contact, refine")
        if np.any((port[ix] >= 0) & (port[ix] != key)):
            raise ValueError("contact alias")
        port[ix] = key
    free = port < 0
    # Current travels only to the metal/ideal-electrode boundary, even when
    # that boundary cuts a grid edge at a fraction of one pitch.
    keep = free[u] | free[v] | (port[u] != port[v])
    u, v, weight = u[keep], v[keep], weight[keep]
    edge = (~free[u]) | (~free[v])
    if edge.any():
        pair = np.column_stack((u[edge], v[edge]))
        paths = sh.linestrings(xy[pair])
        contacts = sh.union_all([g for _, g in terminals])
        length = sh.length(sh.difference(paths, contacts))
        if np.any(length < pitch * 1e-10):
            raise ValueError("unresolved electrode boundary, refine")
        weight[edge] *= pitch / length
    size = int(free.sum())
    port[free] = offset + np.arange(size)
    return port[u], port[v], weight, size, len(xy)


def _contacts(sheets):
    """Collapse touching ideal lands. A plated via has one land per layer."""
    roots = {c.name: c.name for sheet in sheets for c in sheet.contacts}

    def root(key):
        while roots[key] != key:
            roots[key] = roots[roots[key]]
            key = roots[key]
        return key

    for sheet in sheets:
        cs = sheet.contacts
        geoms = [c.shape for c in cs]
        if not geoms:
            continue
        if any(not g.is_valid or not g.area > 0 for g in geoms):
            raise ValueError("invalid ideal contact")
        i, j = sh.STRtree(geoms).query(geoms, predicate="intersects")
        for a, b in zip(i, j):
            roots[root(cs[b].name)] = root(cs[a].name)
    ids = {k: i for i, k in enumerate(sorted({root(k) for k in roots}))}
    return {k: ids[root(k)] for k in roots}


def _voltage(n, branches, lookup, injection):
    u, v, g = (np.concatenate(q) for q in zip(*branches))
    if not np.all(np.isfinite(g) & (g > 0)):
        raise ValueError("invalid conductance")
    adjacency = sparse.coo_matrix((g, (u, v)), shape=(n, n)).tocsr()
    matrix = adjacency + adjacency.T
    del adjacency
    _, island = csgraph.connected_components(matrix, directed=False)
    sinks = [lookup[k] for k, i in injection.items() if i < 0]
    sources = [lookup[k] for k, i in injection.items() if i > 0]
    if len({island[lookup[k]] for k in injection}) != 1:
        raise ValueError("open circuit")
    current, potential = np.zeros(n), np.zeros(n)
    for k, i in injection.items():
        current[lookup[k]] += i
    active = island == island[sinks[0]]
    active[sinks[0]] = False
    if active.any():
        lap = csgraph.laplacian(matrix)
        reduced = lap.tocsr()[active][:, active]
        potential[active] = linalg.spsolve(reduced.tocsc(), current[active],
                                           permc_spec="MMD_AT_PLUS_A")
    dv = potential[u] - potential[v]
    flow = g * dv
    residual = np.bincount(u, flow, n) - np.bincount(v, flow, n) - current
    drive = sum(x for x in injection.values() if x > 0)
    kcl = float(np.max(np.abs(residual))) / drive
    loss = float(dv @ flow)
    work = float(potential @ current)
    if not (0 < loss < math.inf and kcl < 1e-7
            and math.isclose(loss, work, rel_tol=1e-7)):
        raise ValueError("inconsistent energy or KCL")
    return dict(loss_W=loss, drop_V=float(potential[sources].max() - potential[sinks].min()),
                port_V={k: float(potential[lookup[k]]) for k in injection}, kcl_relative=kcl,
                energy_relative=abs(loss-work)/loss, nodes=int(active.sum()) + 1,
                edges=len(g), active_A=drive)


def solve(sheets, injection, pitch, *, links=(), phase=PHASES[0], max_cells=MAX_CELLS):
    """Solve one balanced drive. Each Sheet has its own Cartesian lattice."""
    t0 = perf_counter()
    if not 0 < pitch < math.inf or len(phase) != 2 or not all(0 < p < 1 for p in phase):
        raise ValueError("invalid grid")
    if not injection or not all(math.isfinite(i) for i in injection.values()):
        raise ValueError("invalid drive")
    current = sum(i for i in injection.values() if i > 0)
    if not current or abs(math.fsum(injection.values())) > 1e-10 * current:
        raise ValueError("unbalanced drive")
    sheets = tuple(sheets)
    lookup = _contacts(sheets)
    if not set(injection) <= set(lookup):
        raise ValueError("missing driven contact")
    branches, n, cells = [], len(set(lookup.values())), 0
    for sheet in sheets:
        if not 0 < sheet.thickness < math.inf or not sheet.metal.is_valid:
            raise ValueError("invalid sheet")
        pads = [(lookup[c.name], c.shape) for c in sheet.contacts]
        metal = sh.union_all([sheet.metal] + [g for _, g in pads])
        for island in sh.get_parts(metal):
            near = [(k, g) for k, g in pads if island.intersection(g).area > 0]
            if len({k for k, _ in near}) < 2:
                continue
            a, b, w, size, count = _sheet(island, near, pitch, phase, max_cells-cells, n)
            cells += count
            n += size
            branches.append((a, b, w * (sheet.thickness / RHO)))
    for edge in links:
        if not 0 < edge.ohm < math.inf or edge.a not in lookup or edge.b not in lookup:
            raise ValueError("invalid link")
        branches.append(([lookup[edge.a]], [lookup[edge.b]], [1/edge.ohm]))
    if not branches:
        raise ValueError("open circuit or coincident ports")
    result = _voltage(n, branches, lookup, injection)
    result.update(pitch_mm=pitch, phase=phase, cells=cells, elapsed_s=perf_counter()-t0)
    return result


def transfer(sheets, injection, sense, pitch, *, links=(), phase=PHASES[0], max_cells=MAX_CELLS):
    """Shared-return resistance from drive to a signed high-impedance pair.

    Verify the reverse experiment before reporting a transfer. DC reciprocity
    is a consistency check and cannot estimate inductive or electric pickup.
    """
    sheets, links = tuple(sheets), tuple(links)
    plus, minus = sense
    if plus == minus:
        raise ValueError("coincident sense pads")
    drive = {plus: 0., minus: 0., **injection}
    reverse = dict.fromkeys(drive, 0.)
    reverse[plus], reverse[minus] = 1., -1.
    args = dict(links=links, phase=phase, max_cells=max_cells)
    forward = solve(sheets, drive, pitch, **args)
    back = solve(sheets, reverse, pitch, **args)
    current = forward["active_A"]
    delta = forward["port_V"][plus] - forward["port_V"][minus]
    xy = delta / current
    yx = math.fsum(i * back["port_V"][k] for k, i in injection.items()) / current
    bound = math.sqrt(forward["loss_W"] * back["loss_W"]) / current
    if not abs(xy-yx) < 1e-7 * bound or abs(xy) > bound * (1 + 1e-7):
        raise ValueError("inconsistent reciprocity or passivity")
    forward.update(sense=list(sense), sense_V=delta, transfer_ohm=xy,
                   reverse_ohm=yx, reciprocity_relative_to_bound=abs(xy-yx)/bound,
                   reverse_kcl_relative=back["kcl_relative"],
                   reverse_energy_relative=back["energy_relative"],
                   reverse_elapsed_s=back["elapsed_s"])
    return forward


def net_model(saved, board, net, drive):
    """Translate the file, independently of DSN and the FEM pad extractor."""
    from haslam.board.transform import place_geom
    from haslam.place.legalize import pad_shape
    from haslam.route.arcs import track_coords

    stack = board.stackup
    thickness = dict(zip(stack.copper, stack.cu_thickness, strict=True))
    layers = list(thickness)
    parts, contacts = defaultdict(list), defaultdict(list)
    for row in saved.layers:
        if row.net == net:
            if row.status != "saved_unverified":
                raise ValueError("missing or invalid saved fill")
            parts[row.layer].extend(row.polygons)
    for layer, shapes in board.copper.get(net, {}).items():
        parts[layer].extend(shapes)
    for segment in board.tracks:
        if segment.net == net:
            if not segment.width > 0:
                raise ValueError("invalid track")
            line = sh.LineString(track_coords(segment))
            parts[segment.layer].append(line.buffer(segment.width/2, quad_segs=24))
    pads = [(f"{f.ref}.{p.number}", f, p) for f in board.footprints for p in f.pads
            if p.net == net and p.kind != "np_thru_hole"]
    counts = Counter(k for k, _, _ in pads)
    if any(counts[k] != 1 for k in drive):
        raise ValueError("unknown or ambiguous driven pad")
    for j, (key, fp, pad) in enumerate(pads):
        if counts[key] > 1:
            key = f"land:{j}:{key}"
        target = [l for l in layers if l in pad.layers]
        if not target or (len(target) > 1 and pad.kind != "thru_hole"):
            raise ValueError("unsupported padstack")
        for layer in target:
            shape = place_geom(pad_shape(pad, layer), fp.x, fp.y, fp.rot, fp.side)
            contacts[layer].append(Contact(key, shape))
    links = []
    for j, v in enumerate(board.vias):
        if v.net != net:
            continue
        if (v.type or "through") != "through" or not v.size > v.drill:
            raise ValueError("only through vias with annulus are supported")
        shape = sh.Point(v.x, v.y).buffer(v.size/2, quad_segs=24)
        names = [f"via:{j}:{layer}" for layer in layers]
        for layer, name in zip(layers, names):
            contacts[layer].append(Contact(name, shape))
        for i in range(len(names)-1):
            dz = stack.gaps[i] + (thickness[layers[i]] + thickness[layers[i+1]]) / 2
            links.append(barrel(names[i], names[i+1], v.drill, dz))
    if not set(parts) <= set(layers):
        raise ValueError("copper outside stack")
    sheets = [Sheet(thickness[l], sh.union_all(parts[l]), tuple(contacts[l])) for l in layers]
    return sheets, links


def study(board_path, loads_path, nets, pitches, shifted=True, max_cells=MAX_CELLS, sense=None):
    from haslam.review.fills import read_saved_copper

    raw = Path(loads_path).read_bytes()
    loads = json.loads(raw)
    saved, board = read_saved_copper(Path(board_path), with_board=True)
    rows = {}
    report = dict(method="cartesian-face-fv", board_sha256=saved.board_sha256,
                  loads_sha256=sha256(raw).hexdigest(), thickness_mm=board.stackup.cu_thickness,
                  stack_source=board.stackup.source, rho_ohm_mm=RHO, plating_mm=PLATING,
                  warnings=list(saved.warnings) + list(board.warnings), nets=rows)
    if saved.warnings:
        raise ValueError("unresolved copper in file")
    if sense and (not nets or len(nets) != 1):
        raise ValueError("select exactly one net for a sense pair")
    for net in nets or sorted(loads):
        samples = []
        drive = loads[net]
        row = rows[net] = dict(injection_A=drive, samples=samples, complete=False)
        try:
            roles = dict.fromkeys(sense or (), 0.)
            sheets, links = net_model(saved, board, net, {**roles, **drive})
        except ValueError as exc:
            row["error"] = str(exc)
            continue
        for pitch in pitches:
            for phase in PHASES if shifted else PHASES[:1]:
                try:
                    kwargs = dict(links=links, phase=phase, max_cells=max_cells)
                    result = (transfer(sheets, drive, sense, pitch, **kwargs) if sense
                              else solve(sheets, drive, pitch, **kwargs))
                except ValueError as exc:
                    result = dict(pitch_mm=pitch, phase=phase, error=str(exc))
                samples.append(result)
        row["complete"] = bool(samples) and all("error" not in r for r in samples)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board", type=Path)
    parser.add_argument("loads", type=Path)
    parser.add_argument("--net", action="append")
    parser.add_argument("--sense", nargs=2, metavar=("PLUS", "MINUS"),
                        help="signed voltage probes for a reciprocal DC transfer check")
    parser.add_argument("--pitch", type=float, action="append")
    parser.add_argument("--shifted", action="store_true", help="also use a second grid origin")
    parser.add_argument("--max-cells", type=int, default=MAX_CELLS)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = study(args.board, args.loads, args.net, args.pitch or [.08, .04],
                   args.shifted, args.max_cells, args.sense)
    raw = json.dumps(result, indent=2, allow_nan=False) + "\n"
    if args.output:
        args.output.write_text(raw)
    else:
        print(raw, end="")
    if not all(r["complete"] for r in result["nets"].values()):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
