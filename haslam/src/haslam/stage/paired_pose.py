# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pose proposals for independent exits sharing a movable obstruction."""
from dataclasses import dataclass
from itertools import combinations
import math

from shapely.geometry import LineString
from shapely.ops import unary_union

from .corridor_forces import Proposal, measure


@dataclass(frozen=True)
class Lane:
    net: str
    layer: str
    source: str
    pushes: dict
    trunk: LineString
    ray: LineString
    thin: float
    width: float
    gap: float
    room: float
    hard: list
    hits: tuple


@dataclass(frozen=True)
class Paired(Proposal):
    companion: str = ""
    sweeps: tuple = ()
    return_overlap_mm2: float | None = None


def displacement(constraints):
    """Closest translation satisfying all outward supporting half-planes.

    A minimum-norm point in 2D lies at the origin, on one supporting line,
    or at the intersection of two lines. Normals point away from a lane.
    """
    rows = tuple(constraints)
    candidates = [(0., 0.)]
    for a, b, h in rows:
        d = a*a + b*b
        if d:
            candidates.append((a*h/d, b*h/d))
    for (a, b, h), (c, d, k) in combinations(rows, 2):
        det = a*d - b*c
        if abs(det) > 1e-10:
            candidates.append(((h*d-b*k)/det, (a*k-h*c)/det))
    return min((p for p in candidates if all(a*p[0]+b*p[1] >= h-1e-9 for a, b, h in rows)),
               key=lambda p: (math.hypot(*p), p), default=None)


def pairs(rays, members, legal, repeated, maximum, fills, returns, *, sampling=None):
    """Intersect lane constraints, then remeasure both sweeps at the new pose."""
    samples = tuple(sampling) if sampling is not None else tuple(
        (f, 0.) for f in (1., .5, .25, .125, .0625))
    if any(not 0 < f < math.inf or not math.isfinite(s) for f, s in samples):
        raise ValueError("invalid paired pose sampling")
    proposals = {}
    grounds = {}
    for a, b in combinations(rays, 2):
        if a.net == b.net or a.layer != b.layer or not a.pushes.keys() & b.pushes.keys():
            continue
        ids = sorted(a.pushes.keys() | b.pushes.keys())
        if a.source in ids or b.source in ids:
            continue
        steps = {u: displacement([r.pushes[u] for r in (a, b) if u in r.pushes]) for u in ids}
        if any(p is None for p in steps.values()):
            continue
        # Moving the part must not trade one overlap for two impossible tracks.
        if a.ray.distance(b.ray) < (a.thin + b.thin)/2 + max(a.gap, b.gap):
            continue
        if a.layer not in grounds:
            grounds[a.layer] = unary_union([g for net in returns for g in fills.get(net, {}).get(a.layer, ())])
        ground = grounds[a.layer]
        for fraction, tangent in samples:
            delta = {u: ((dx-dy*tangent)*fraction, (dy+dx*tangent)*fraction) for u, (dx, dy) in steps.items()}
            if any(math.hypot(*p) > maximum for p in delta.values()):
                continue
            options = [delta]
            for u in ids:
                f = members[u]
                dx, dy = delta[u]
                for v, follower in members.items():
                    if v in delta or v in (a.source, b.source) or follower.side != f.side:
                        continue
                    options.append({**delta, v: (dx, dy)})
            for move in options:
                old = {u: (members[u].x, members[u].y, members[u].rot, members[u].side) for u in move}
                new = {u: (x+move[u][0], y+move[u][1], rot, side) for u, (x, y, rot, side) in old.items()}
                if repeated(new) or not legal(new):
                    continue
                widths = [measure(r.trunk, r.hard, r.width, new)[0] for r in (a, b)]
                if any(w <= r.room+.001 or measure(r.ray, r.hard, r.thin, new)[1]
                       for w, r in zip(widths, (a, b))):
                    continue
                if any(r.trunk.distance(other.ray) < (w+other.thin)/2 + max(a.gap, b.gap)
                       for r, other, w in ((a, b, widths[0]), (b, a, widths[1]))):
                    continue
                if a.trunk.distance(b.trunk) < sum(widths)/2 + max(a.gap, b.gap):
                    continue
                sweeps = tuple(dict(net=r.net, segment=tuple(r.trunk.coords), before_mm=r.room,
                                    after_mm=w, demand_mm=r.width) for w, r in zip(widths, (a, b)))
                metal = unary_union([r.trunk.buffer(w/2+r.gap) for w, r in zip(widths, (a, b))])
                overlap = metal.intersection(ground).area
                touched = {p.net for u in move for p in members[u].pads if p.net}
                touched.update(h[1] for r in (a, b) for h in r.hits if h[0] in ("track", "via", "fill"))
                cost = sum(math.hypot(*p) for p in move.values())
                # Reward the worse of the two gains. Exposing a corridor
                # at the expense of the return or a second part is expensive.
                gain = min((w-r.room)/r.width for w, r in zip(widths, (a, b)))
                scale = min(a.width, b.width)
                rank = (gain / (len(move) * (scale/10 + cost + overlap/scale)), -overlap, -cost)
                key = tuple(sorted(new.items())), tuple(sorted((a.net, b.net)))
                if key not in proposals or rank > proposals[key][0]:
                    proposals[key] = rank, Paired(
                        old, new, tuple(sorted(touched | {a.net, b.net})), a.net, a.layer,
                        tuple(a.trunk.coords), a.width, a.room, widths[0]-a.room,
                        a.hits+b.hits, "common displacement for two obstructed exits",
                        companion=b.net, sweeps=sweeps, return_overlap_mm2=overlap)
                if move is delta:
                    break
    return [p for _,p in sorted(proposals.values(), key=lambda item:item[0], reverse=True)]


def check_exits(old_path, old_ports, old_fills, path, ports, fills, requested):
    """Keep all previously accessible exits and require both proposed lanes.

    Only an incomplete diagnostic stage may still have other blocked ports.
    Missing copper or disconnected pads always raise an error.
    """
    from . import interface

    def blocked(source, items, copper):
        try:
            interface._verify_ports(source, items, fills=copper)
        except interface.WalledPorts as exc:
            return exc.nets
        return frozenset()

    targets = set(requested)
    if targets - {p["net"] for p in ports}:
        raise ValueError("missing requested paired exit")
    after = blocked(path, ports, fills)
    if not after:
        return []
    lost = after - blocked(old_path, old_ports, old_fills)
    failed = lost | (after & targets)
    if failed:
        raise interface.WalledPorts(sorted(failed))
    return sorted(after)


def return_delta(before, after, cells):
    """Report removed and added zone area separately on each return layer.

    These are geometric differences in the refills, not a connectivity
    test. Added copper elsewhere does not offset a local loss.
    """
    result = []
    for net in sorted({c["gnd"] for c in cells if c.get("gnd")}):
        old, new = before.get(net, {}), after.get(net, {})
        for layer in sorted(old.keys() | new.keys()):
            a, b = unary_union(old.get(layer, [])), unary_union(new.get(layer, []))
            result.append(dict(net=net, layer=layer, before_mm2=a.area,
                               removed_mm2=a.difference(b).area, added_mm2=b.difference(a).area))
    return result
