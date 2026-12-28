# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded copper search in the post-route power pass (power_copper.optimization; default "auto": objective efficiency
on every rail and return with a known current and voltage, auto_policy). Every policy, the default included, may add
rows of parallel vias and plane-stitch vias; each is priced by the net's sheet solve plus the holes it cuts (_Holes).

The caller supplies the objective and electrical envelope. The original
geometry competes with every plan. Only change the live Space after scoring.
"""

import json
import math
from pathlib import Path
from dataclasses import replace

import numpy as np
from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from haslam.physics import width, operating_copper, incremental
from haslam import materials
from . import arcs


GAP = 0.1              # mm: raster of the search for single sites between obstacles
LINK_VIAS = 4          # vias offered from a pad to a parallel plane when the current alone asks for fewer


def _positive(value, field, zero=False):
    if type(value) not in (float, int) or not math.isfinite(value) or value < 0 or (not zero and value == 0):
        raise ValueError(f"Invalid {field}: {value!r}")
    return value


def parse_policy(config, known):
    if isinstance(config, (str, Path)):
        config = json.loads(Path(config).read_text())
    if not isinstance(config, dict) or set(config) - {
        "objective",
        "nets",
        "budget",
        "price_per_mm2",
        "price_per_mm",
        "price_per_via",
        "price_per_via_in_pad",
        "via_in_pad",
        "plane_stitching",
    }:
        raise ValueError("Invalid copper optimization settings")
    config = dict(config)
    config.setdefault("objective", "efficiency")
    if config["objective"] not in ("cheapest", "efficiency"):
        raise ValueError("Objective must be cheapest or efficiency")
    if type(config.get("budget", 6)) is not int or not 1 <= config.get("budget", 6) <= 32:
        raise ValueError("Copper budget must be 1 to 32 candidates per net")
    for k in ("price_per_mm2", "price_per_mm", "price_per_via", "price_per_via_in_pad"):
        if k in config:
            _positive(config[k], k, True)
    nets = config.get("nets")
    if not isinstance(nets, dict) or not nets:
        raise ValueError("Provide per-net copper limits")
    for n, s in nets.items():
        if (
            n not in known
            or not isinstance(s, dict)
            or set(s) - {"amps", "drop_mv", "rise_c", "hz", "harmonics", "ambient_c", "adaptive_mesh", "max_width_mm", "injections", "detour_mm", "max_parallel_vias", "via_in_pad", "plane_stitching"}
        ):
            raise ValueError(f"Unknown rail, return or limit for {n}")
        operating_copper.validate(s)
        count = s.get("max_parallel_vias", 4)
        if type(count) is not int or not 1 <= count <= 16:
            raise ValueError("max_parallel_vias must be 1 to 16 including the existing via")
        for k in ("amps", "drop_mv", "rise_c", "max_width_mm"):
            _positive(s.get(k), k)
        for k in ("hz", "detour_mm"):
            _positive(s.get(k, 0), k, True)
    for item in [config, *nets.values()]:
        for flag in ("via_in_pad", "plane_stitching"):
            if flag in item and type(item[flag]) is not bool:
                raise ValueError(f"{flag} requires a JSON boolean")
        if config.get("via_in_pad") is False and item.get("via_in_pad"):
            raise ValueError("via_in_pad is disallowed by the board policy")
    return config


def _profile(pc, t, it, points, cap):
    """Sample once, including actual bends. Exact clearance checks follow sampling."""
    from .power_copper import runs

    steps = sorted({w for w in pc.o["ladder"] if t.width < w <= cap} | {cap, t.width}, reverse=True)
    result = []
    for start, end in zip(points, points[1:]):
        length = math.dist(start, end)
        if length < 1e-6:
            continue
        seg = LineString([start, end])
        xs = np.linspace(0, length, 1 + math.ceil(length / pc.o["sample"]))
        pts = np.linspace(start, end, len(xs))
        reach = cap / 2 + pc.o["victim_gap_max"] + pc.o["antenna_gap"] + pc.sp.max_need
        cons = pc._constraints(t.net, t.layer, seg, reach, {it})
        half = pc._allowed_half(pts, cons, t.net, t.layer, t.width / 2)
        if min(half) < t.width / 2 - 1e-6 and len(points) > 2:
            return None
        ws = [next((w for w in steps if w / 2 <= h), t.width) for h in half]
        for x, y, w in runs(ws, xs, t.width, min(pc.o["min_run"], 0.2)):
            a, b = [tuple(round(v, 6) for v in seg.interpolate(d).coords[0]) for d in (x, y)]
            if a == b:
                continue
            # the track's own width is kept as the normal pass keeps it (an existing violation is not this pass's)
            legal = next((u for u in steps if u <= w and (u <= t.width + 1e-9 or pc._legal(t.net, t.layer, u, a, b, {it}))),
                         t.width)
            side = _sided(pc, t, it, a, b, legal, steps) if legal < cap - 1e-9 else None
            result.extend(side or [replace(t, start=a, end=b, width=legal)])
    return result


# mm: the one-sided strip's blocked edge stands this far inside the original's, which may already sit at clearance
SIDED_GAP_MM = 0.01


def _sided(pc, t, it, a, b, legal, steps):
    """A run that a neighbour on one side keeps narrow, widened to the other: strips of width u that keep the
    original's edge on the blocked side (centre offset (u - w)/2 + SIDED_GAP_MM; flush ends, else pulled in as far),
    joined to the run by jogs of the run's symmetric width (inside it and the strip, but checked). The strips are the
    sub-runs (power_copper.runs, at least min_run long) where a side has room, sampled along the run: a neighbour
    further along does not keep the whole run narrow. A soft gap (power_copper._constraints: this pass's crosstalk
    spacing beyond the board's clearance) is held at the routed copper's own gap where that is closer, so a rail the
    router laid beside a signal still grows away from it. The sampled room shares contested room with other rails
    (_allowed_half), so one strip over the whole run (the widest the exact check passes) is a candidate too. Of these,
    the one with the fewest squares along the run (the lowest resistance) is taken. None when none gains."""
    from .power_copper import runs

    if not pc.o.get("sided", True) or math.dist(a, b) < pc.o["min_run"]:
        return None
    wider = sorted(u for u in steps if u > legal + 1e-9)
    if not wider:
        return None
    pa, pb = np.array(a, dtype=float), np.array(b, dtype=float)
    L = math.dist(a, b)
    ax = (pb - pa) / L
    n = np.array([-ax[1], ax[0]])
    xs = np.linspace(0, L, 1 + math.ceil(L / pc.o["sample"]))
    centre = pa + np.outer(xs, ax)
    reach = wider[-1] + pc.o["victim_gap_max"] + pc.o["antenna_gap"] + pc.sp.max_need
    cons = pc._constraints(t.net, t.layer, LineString([a, b]), reach, {it})

    def at(x):
        return pa + ax * x

    def rnd(q):
        return tuple(round(float(v), 6) for v in q)

    def side(sign):
        ws = np.full(len(xs), legal)
        for u in wider:                      # ascending: each sample keeps the widest strip that fits there
            o = n * sign * ((u - t.width) / 2 + SIDED_GAP_MM)
            half = pc._allowed_half(centre + o, cons, t.net, t.layer, t.width / 2, orig=centre)
            ws[half >= u / 2] = u
        pieces, x_prev, gained = [], 0.0, False
        for x0, x1, w in runs(list(ws), xs, legal, pc.o["min_run"]):
            if w <= legal + 1e-9 or x1 - x0 < pc.o["min_run"]:
                continue
            got = None
            for u in [v for v in reversed(wider) if v <= w + 1e-9]:
                e = (u - t.width) / 2
                o = n * sign * (e + SIDED_GAP_MM)
                for k in (0.0, e):           # flush ends first, then pulled in by e (the strip's caps inside the run)
                    if x1 - x0 - 2 * k < pc.o["min_run"] / 2:
                        continue
                    p0, p1 = rnd(at(x0)), rnd(at(x1))
                    a2, b2 = rnd(at(x0 + k) + o), rnd(at(x1 - k) + o)
                    if pc._legal(t.net, t.layer, u, a2, b2, {it}) and all(
                            pc._legal(t.net, t.layer, legal, q, q2, {it}) for q, q2 in ((p0, a2), (b2, p1))):
                        got = (u, p0, p1, a2, b2)
                        break
                if got:
                    break
            if not got:
                continue
            u, p0, p1, a2, b2 = got
            start = tuple(a) if x_prev == 0.0 else rnd(at(x_prev))
            if x0 > 1e-9:
                pieces.append(replace(t, start=start, end=p0, width=legal))
            else:
                p0 = tuple(a)
            pieces += [replace(t, start=p0, end=a2, width=legal), replace(t, start=a2, end=b2, width=u)]
            if x1 >= L - 1e-9:
                pieces.append(replace(t, start=b2, end=tuple(b), width=legal))
            else:
                pieces.append(replace(t, start=b2, end=p1, width=legal))
            x_prev, gained = x1, True
        if not gained:
            return None
        if x_prev < L - 1e-9:
            pieces.append(replace(t, start=rnd(at(x_prev)), end=tuple(b), width=legal))
        return [p for p in pieces if p.start != p.end]

    def whole(sign):
        """One strip over the whole run, the widest that the exact check passes (the sampled sides share contested
        room with other rails, so this can be wider where only exact clearance binds)."""
        for u in reversed(wider):
            e = (u - t.width) / 2
            o = n * sign * (e + SIDED_GAP_MM)
            for k in (0.0, e):
                if L - 2 * k < pc.o["min_run"] / 2:
                    continue
                a2, b2 = rnd(pa + ax * k + o), rnd(pb - ax * k + o)
                if pc._legal(t.net, t.layer, u, a2, b2, {it}) and all(
                        pc._legal(t.net, t.layer, legal, q, q2, {it}) for q, q2 in ((tuple(a), a2), (b2, tuple(b)))):
                    return [replace(t, start=tuple(a), end=a2, width=legal), replace(t, start=a2, end=b2, width=u),
                            replace(t, start=b2, end=tuple(b), width=legal)]
        return None

    best, best_sq = None, math.dist(a, b) / legal
    for got in (side(1), side(-1), whole(1), whole(-1)):
        if got:
            # squares along the run: a jog crosses from the run's centreline to the strip inside both, so only its
            # length along the run counts (a flush jog's is 0)
            sq = sum(abs(float(np.dot(np.subtract(p.end, p.start), ax))) / p.width for p in got)
            if sq < best_sq - 1e-12:
                best, best_sq = got, sq
    return best


def _profiles(pc, ts, items, pads, s):
    profiles = []
    for t in ts:
        if t.locked or t.mid is not None or t.uuid not in items or math.dist(t.start, t.end) < 1e-6:
            profiles.append([t])
            continue
        pc._entering = pc._entered(t)
        cap = min(s["max_width_mm"], pc.sp.clamp_width(t.net, t.layer, s["max_width_mm"]))
        if cap <= t.width:
            profiles.append([t])
            continue
        profiles.append(_profile(pc, t, items[t.uuid], [t.start, t.end], cap) or [t])
    yield "straight", profiles
    # A bypass must not disconnect a branch, a via or a pad along a track.
    dmax = s.get("detour_mm", 0)
    if (
        not dmax
        or len(pads) != 2
        or any(v.net == ts[0].net for v in pc.board.vias)
        or pc.fills.get(ts[0].net)
    ):
        return
    yield from _bypass(pc, ts, items, pads, s, profiles, dmax)


def _bypass(pc, ts, items, pads, s, profiles, dmax):
    j = max(range(len(ts)), key=lambda k: math.dist(ts[k].start, ts[k].end))
    t = ts[j]
    if t.locked or any(u.mid is not None or u.layer != t.layer for u in ts) or t.uuid not in items:
        return
    a, b = np.array(t.start), np.array(t.end)
    L = math.dist(a, b)
    if (
        dmax < 0.001
        or L < 2 * dmax + 0.1
        or not all(
            abs(np.dot(np.array(p) - a, [-(b - a)[1], (b - a)[0]])) < 1e-6
            for u in ts
            for p in (u.start, u.end)
        )
    ):
        return
    axis = (b - a) / L
    for u in ts:
        if u is not t:
            lo, hi = sorted(np.dot(np.array(p) - a, axis) for p in (u.start, u.end))
            if hi > 1e-6 and lo < L - 1e-6:
                return
    if any(
        g.intersects(LineString([a, b])) and not (g.covers(Point(a)) or g.covers(Point(b)))
        for _, g, _ in pads
    ):
        return
    pc._entering = pc._entered(t)
    normal = np.array([-axis[1], axis[0]])
    cap = min(s["max_width_mm"], pc.sp.clamp_width(t.net, t.layer, s["max_width_mm"]))
    if cap <= t.width:
        return
    # Bypass an interior choke only. A land-limited entry is unavoidable.
    if all(
        p.width >= cap - 1e-6
        or any(
            g.distance(LineString([p.start, p.end]).interpolate(0.5, normalized=True))
            < pc.o["neck_len"] + cap / 2
            for _, g, _ in pads
        )
        for p in profiles[j]
    ):
        return
    branches = []
    for sign in (-1, 1):
        offset = normal * sign * dmax
        path = [a, a + axis * dmax + offset, b - axis * dmax + offset, b]
        detour = _profile(pc, t, items[t.uuid], path, cap)
        if detour:
            branches.append(detour)
            yield f"offset {sign*dmax:g}", profiles[:j] + [detour] + profiles[j + 1 :]

    if len(branches) == 2:
        yield "parallel", profiles[:j] + [branches[0] + branches[1]] + profiles[j + 1 :]


def _candidate(pc, ts, groups, cap, cfg):
    routes = []
    for t, group in zip(ts, groups):
        merged = []
        for p in group:
            w = min(p.width, max(t.width, cap))
            if (
                merged
                and merged[-1].width == w
                and merged[-1].end == p.start
                and abs(
                    math.dist(merged[-1].start, p.end)
                    - math.dist(merged[-1].start, p.start)
                    - math.dist(p.start, p.end)
                )
                < 1e-9
            ):
                merged[-1] = replace(merged[-1], end=p.end)
            else:
                merged.append(replace(p, width=w))
        routes.append(merged)
    pieces = [p for group in routes for p in group]
    area = length = squares = 0.0
    for layer in sorted({p.layer for p in pieces}):
        shapes = []
        for p in pieces:
            if p.layer != layer:
                continue
            line = LineString(arcs.track_coords(p))
            shapes.append(line.buffer(p.width / 2))
            length += line.length
            squares += line.length / p.width
        area += unary_union(shapes).area
    priced = any(k.startswith("price_per_") for k in cfg)
    cost = area * cfg.get("price_per_mm2", 0) + length * cfg.get("price_per_mm", 0) if priced else area
    return routes, pieces, dict(area_mm2=area, length_mm=length, cost=cost, estimate_squares=squares)


def validate_injections(net, inj, pads):
    if (
        not isinstance(inj, dict)
        or not set(inj) <= set(pads)
        or not all(type(v) in (int, float) and math.isfinite(v) for v in inj.values())
        or not any(v > 0 for v in inj.values())
        or not any(v < 0 for v in inj.values())
        or abs(sum(inj.values())) > 1e-8
    ):
        raise ValueError(f"Unbalanced or unknown pad injections for {net}")


def _direct(pc, ts, items, pads, spec, vias):
    """One alternative for an unlocked, two-land via detour. Keep it atomic through DRC rollback."""
    if (not vias or len(pads) != 2 or pc.board.zones or pc.fills.get(ts[0].net)
            or any(v.locked or v.type != "through" for v in vias)
            or any(t.locked or t.mid is not None or t.uuid not in items for t in ts)
            or any(len(layers) != 1 for _, _, layers in pads)):
        return
    # Leave stitching, branched routes and via-in-pad structures alone. A simple chain has
    # two endpoints, and exactly two incident segments at each intermediate node.
    from collections import Counter
    degree = Counter(p for t in ts for p in (t.start, t.end))
    if (sum(v == 1 for v in degree.values()) != 2 or max(degree.values()) > 2
            or any(degree[v.x, v.y] != 2 for v in vias)):
        return
    a, b = [tuple(round(x, 6) for x in g.centroid.coords[0]) for _, g, _ in pads]
    if math.dist(a, b) < 1e-5 or not all(g.covers(Point(p)) for p, (_, g, _) in zip((a, b), pads)):
        return
    for i, t in enumerate(ts):
        if not all(t.layer in layers for _, _, layers in pads):
            continue
        cap = min(spec["max_width_mm"], pc.sp.clamp_width(t.net, t.layer, spec["max_width_mm"]))
        if t.width > cap:
            continue
        seed = replace(t, start=a, end=b)
        pc._entering = pc._entered(seed)
        profile = _profile(pc, seed, items[t.uuid], [a, b], cap)
        if profile:
            def groups(pieces):
                return [pieces if j == i else [] for j in range(len(ts))]

            yield "direct", groups(profile)
            for path, detour in _bypass(pc, [seed], items, pads, spec, [profile], spec.get("detour_mm", 0)):
                yield "direct " + path, groups(detour[0])
            return


def barrels_for(amps, drill, spec, least=1):
    """Through vias to offer a current of `amps` between two layers, the existing one included: the policy's own
    max_parallel_vias, else the count the current needs (critical_physics.vias_needed) and at least `least`. An
    offer, not a verdict: the sheet solve prices every row with the holes it cuts, and keeps the cheapest."""
    from .critical_physics import vias_needed
    return spec.get("max_parallel_vias") or max(least, vias_needed(amps, drill))


def doubling(rows, legal):
    """Merge rows of sites round by round and yield the merged list after 1, 2, 4 ... rounds and after the last: a
    few clearly different counts for a finite budget of solves. legal(site, chosen): may the site join the chosen?"""
    added, sent = [], 0
    longest = max(map(len, rows), default=0)
    for i in range(longest):
        for row in rows:
            if i < len(row) and legal(row[i], added):
                added.append(row[i])
        if len(added) > sent and (i + 1 == longest or (i + 1) & i == 0):
            sent = len(added)
            yield list(added)


def _arrays(pc, own, pieces, vias, flows, spec):
    """Rows of through vias beside the *existing* ones, in the copper both ends of each already share.

    own: {layer: the net's copper} of the candidate; flows: {(x, y): A} each via carries. A new via's whole land lies
    in the same pieces of copper as the via it relieves, on at least two of the layers that via joins, so it needs no
    stub, whatever meets there: two track ends, several, or one and a pour. No via-in-pad assumption.
    Spacing is tested on all layers and between the prospective holes. A via that carries no more than one barrel
    may asks for none: neither a board's many lightly loaded vias nor a second pass over a row grows more."""
    from .stage_fill import HeldFill
    if any(v.locked for v in vias):
        return
    held = HeldFill(pc.sp, pc.fills)
    ends = {}
    for p in pieces:
        if p.mid is None:
            for a, b in ((p.start, p.end), (p.end, p.start)):
                ends.setdefault(a, []).append(math.atan2(b[1] - a[1], b[0] - a[0]))

    def site(v, joined, dx, dy):
        """May a copy of v stand (dx, dy) off it: its land in the joined copper, nothing else in the way?"""
        x, y = round(v.x + dx, 6), round(v.y + dy, 6)
        land = Point(x, y).buffer(v.size / 2)
        return (sum(g.covers(land) for g in joined) >= 2
                and not pc.sp.via_violations(v.net, x, y, size=v.size, drill=v.drill, first=True)
                and not held.blocks(v.net, x, y, v.size))

    parts = {l: list(getattr(g, "geoms", [g])) for l, g in own.items()}
    rows, steps = [], {}
    for v in sorted(vias, key=lambda v: (-flows.get((v.x, v.y), 0.0), v.x, v.y)):
        want = barrels_for(flows.get((v.x, v.y), 0.0), v.drill, spec) - 1
        if v.type != "through" or want < 1 or flows.get((v.x, v.y), 0.0) <= 0:
            continue
        here = Point(v.x, v.y)
        joined = [g for l in sorted(parts) for g in parts[l] if g.covers(here)]
        if len(joined) < 2:
            continue
        step = max(v.size, pc.sp.same_net_via_pitch(v.net),
                   v.drill + (pc.sp.settings.get("hole_to_hole") or .25)) + .01
        # Close-packed rings around the via. Across a trace a row spreads the current instead of shadowing the
        # first barrel, so the lattice is laid across each leg that ends here, and along the axes.
        best = []
        for lean in sorted({round(a + math.pi / 2, 9) % (math.pi / 3) for a in ends.get((v.x, v.y), [0.0])}):
            row = []
            ring = 0
            while len(row) < want and ring * (ring + 1) * 3 < 4 * want:
                ring += 1
                sites = []
                for side in range(6):
                    a0, a1 = lean + side * math.pi / 3, lean + (side + 2) * math.pi / 3
                    for k in range(ring):
                        sites.append((step * (ring * math.cos(a0) + k * math.cos(a1)),
                                      step * (ring * math.sin(a0) + k * math.sin(a1))))
                legs = ends.get((v.x, v.y), [0.0])
                sites.sort(key=lambda s: (round(min(abs(math.cos(math.atan2(s[1], s[0]) - a)) for a in legs), 6),
                                          round(math.hypot(*s), 6), s))
                for dx, dy in sites:
                    if not site(v, joined, dx, dy):
                        continue
                    row.append(replace(v, x=round(v.x + dx, 6), y=round(v.y + dy, 6), uuid=""))
                    if len(row) == want:
                        break
            if len(row) > len(best):
                best = row
        # Where pads and foreign tracks break the lattice up, the gaps between them may still take a via.
        reach = math.ceil(math.sqrt(4 * want / 3)) * step
        near = [(math.hypot(dx, dy), dx, dy) for i in range(-int(reach / GAP), int(reach / GAP) + 1)
                for j in range(-int(reach / GAP), int(reach / GAP) + 1) for dx, dy in [(i * GAP, j * GAP)]]
        for r, dx, dy in sorted(q for q in near if step <= q[0] <= reach):
            if len(best) >= want:
                break
            if all(math.hypot(v.x + dx - u.x, v.y + dy - u.y) >= step for u in best) and site(v, joined, dx, dy):
                best.append(replace(v, x=round(v.x + dx, 6), y=round(v.y + dy, 6), uuid=""))
        if best:
            rows.append(best)
            steps.update((id(u), step) for u in best)

    def legal(via, chosen):
        return all(math.hypot(via.x - u.x, via.y - u.y) >= max(steps[id(via)], steps[id(u)]) - 2e-6 for u in chosen)

    yield from doubling(rows, legal)


def _net_pads(pc, net):
    return [(f"{p.owner[0]}.{p.owner[1]}", p.geom, p.layers) for fp in pc.sp.pads_by_fp.values() for p in fp
            if p.kind == "pad" and p.net == net and isinstance(p.owner, tuple)]


def _own(pc, net, pieces, pads):
    """{layer: the net's copper} of a candidate: its tracks, the net's fills and its pads."""
    shapes = {}
    for t in pieces:
        shapes.setdefault(t.layer, []).append(LineString(arcs.track_coords(t)).buffer(t.width / 2))
    for layer, gs in (pc.fills.get(net) or {}).items():
        shapes.setdefault(layer, []).extend(gs)
    for _, g, layers in pads:
        for layer in layers:
            shapes.setdefault(layer, []).append(g)
    return {layer: unary_union(gs) for layer, gs in shapes.items()}


class _Holes:
    """What an added through via does outside its own net's sheet solve, priced in the objective's currency (mW of
    copper loss), or refused where it cannot be priced.

    A through via crosses every copper layer. Where another net's fill covers the via's antipad (the via's radius
    plus the larger of that net's zone clearance and the board's via clearance), the refill cuts a hole in it:
    - a loaded net's loss rises by the difference of two sheet solves of that net under its own current and DC plan,
      with and without the candidate's holes (merged antipads make a slot, and the solve sees it). Removing copper
      cannot lower a sheet's loss (Thomson's principle), so a negative difference is the mesh's and counts zero;
    - a net with no current (a shield or signal fill) loses nothing in DC; a power or ground net whose current or DC
      plan is unknown cannot be priced, and holes that leave a net open sever it: such sites are refused;
    - a track of a third net on a layer next to the cut copper loses its reference plane over the hole (its return
      current detours around it). The default objective prices no signal's return path, so the site is refused.
    Own copper: the drill removes a disc of the net's own copper on every layer where it lands in that copper. An
    insulating disc of area A in a sheet dissipating p per unit area adds 2 A p (dilute 2-D inclusion, sigma_eff =
    sigma (1 - f) / (1 + f)); p is bounded by the candidate's peak density, rho J^2 t: an upper bound.
    """

    def __init__(self, pc, net, cfg):
        self.pc, self.net, self.cfg = pc, net, cfg
        self.sites = {}
        self.base = {}

    def _radius(self, other, layer, size):
        zc = max((z.clearance or 0.0 for z in getattr(self.pc.board, "zones", None) or []
                  if z.net == other and layer in (z.layers or [])), default=0.0)
        return size / 2 + max(zc, self.pc.sp._generic_need(self.net, "via", layer))

    def cuts(self, v, own):
        """{(other net, layer): antipad disc} the via cuts, or None when a cut cannot be priced. own: {layer: the
        net's copper}; where it holds the via's land, other nets' fills already keep their clearance from it."""
        p = Point(v.x, v.y)
        land = p.buffer(v.size / 2)
        held = frozenset(l for l, g in own.items() if g.covers(land))
        key = (round(v.x, 6), round(v.y, 6), v.size, held)
        if key not in self.sites:
            self.sites[key] = self._cuts(v, held)
        return self.sites[key]

    def _cuts(self, v, held):
        pc, sp = self.pc, self.pc.sp
        p = Point(v.x, v.y)
        out = {}
        for n, byl in pc.fills.items():
            if n == self.net:
                continue
            for layer, gs in (byl or {}).items():
                if layer not in sp.cu or layer in held or not gs:
                    continue
                r = self._radius(n, layer, v.size)
                disc = p.buffer(r)
                if not any(g.intersects(disc) for g in gs):
                    continue
                if (n in pc.power or n in pc.ground) and self._base(n) is None:
                    return None
                for adj in (getattr(pc, "adj", None) or {}).get(layer, []):
                    if any(it.kind == "track" and it.net not in (n, self.net) and sp._dist(it, p) < r
                           for it in sp.query(adj, disc.bounds)):
                        return None
                out[n, layer] = disc
        return out

    def _solve(self, n, fills):
        pc = self.pc
        amps, inj = self.base[n][:2]
        r = width.physics_net(n, [t for t in pc.board.tracks if t.net == n], [v for v in pc.board.vias if v.net == n],
                              _net_pads(pc, n), fills, inj, amps, AUTO_RISE_C, outer={pc.sp.cu[0], pc.sp.cu[-1]},
                              t_of=pc.sp.tcu, z=pc.sp.z, board_h=pc.sp.thickness)
        return r["loss_w"] * 1e3 if r.get("resistance_model") == "sheet" else None

    def _base(self, n):
        """(amps, injections, loss mW) of a loaded net; None when it carries no current or cannot be solved."""
        if n not in self.base:
            pc = self.pc
            amps = pc.current.get(n) or 0.0
            inj = ((self.cfg.get("nets") or {}).get(n) or {}).get("injections") or plan_injections(pc, n)
            pads = _net_pads(pc, n)
            if inj is None and len(pads) == 2:
                inj = {pads[0][0]: 1.0, pads[1][0]: -1.0}
            self.base[n] = None
            if amps > 0 and inj:
                self.base[n] = (amps, inj, None)
                loss = self._solve(n, pc.fills.get(n) or {})
                self.base[n] = (amps, inj, loss) if loss is not None else None
        return self.base[n]

    def price(self, added, own, density):
        """mW the added vias cost outside the net's own solve (None: they sever another net)."""
        pc = self.pc
        holes = {}
        for v in added:
            for k, disc in self.cuts(v, own).items():
                holes.setdefault(k, []).append(disc)
        mw = 0.0
        for n in sorted({n for n, _ in holes}):
            if not self._base(n):
                continue                      # no current: no DC loss (a loaded net without a plan was refused)
            fills = {}
            for layer, gs in (pc.fills.get(n) or {}).items():
                cut = unary_union(holes.get((n, layer), []))
                fills[layer] = gs if cut.is_empty else [
                    x for g in gs for x in getattr(g.difference(cut), "geoms", [g.difference(cut)]) if not x.is_empty]
            loss = self._solve(n, fills)
            if loss is None:
                return None
            mw += max(0.0, loss - self.base[n][2])
        for v in added:
            p = Point(v.x, v.y)
            for layer, g in own.items():
                if g.covers(p):
                    mw += (2 * math.pi * (v.drill / 2) ** 2 * materials.RHO_CU_OHM_MM * density ** 2
                           * pc.sp.tcu[layer] * 1e3)
        return mw


def _search(pc, net, s, cfg, items):
    ts = [t for t in pc.board.tracks if t.net == net]
    pads = [
        (f"{p.owner[0]}.{p.owner[1]}", p.geom, p.layers)
        for fp in pc.sp.pads_by_fp.values()
        for p in fp
        if p.kind == "pad" and p.net == net and isinstance(p.owner, tuple)
    ]
    inj = s.get("injections")
    if inj is None and len(pads) == 2:
        inj = {pads[0][0]: 1.0, pads[1][0]: -1.0}
    if (not ts and not pc.fills.get(net)) or inj is None:
        return None, dict(status="no tracks or missing injections")
    validate_injections(net, inj, {k for k, g, l in pads})

    vias = [v for v in pc.board.vias if v.net == net]

    via_price = cfg.get("price_per_via", 0.)
    seen = set()
    holes = _Holes(pc, net, cfg)
    owns = {}

    def own(pieces):
        if id(pieces) not in owns:
            owns[id(pieces)] = (pieces, _own(pc, net, pieces, pads))     # the list held: its id stays unique
        return owns[id(pieces)][1]

    def priceable(pieces, added):
        """The added vias whose holes in other nets can be priced (_Holes), in their order."""
        return [v for v in added if holes.cuts(v, own(pieces)) is not None]

    def measure(candidate):
        _, pieces, info = candidate[:3]
        r = operating_copper.evaluate(
            s, net,
            pieces,
            [] if info.get("remove_vias") else vias + (candidate[3] if len(candidate) > 3 else []),
            pads,
            pc.fills.get(net, {}),
            inj,
            outer={pc.sp.cu[0], pc.sp.cu[-1]},
            t_of=pc.sp.tcu,
            z=pc.sp.z,
            board_h=pc.sp.thickness,
        )
        if r.get("resistance_model") != "sheet":
            info.update(fail=[r.get("resistance_note", "unresolved")])
            if r.get("resistance_model") == "open":
                info["open"] = True
            return False
        info.update(
            loss_mw=r["loss_w"] * 1000,
            drop_mv=r["drop_mv"],
            rise_c=r.get("hot_rise_c", 0),
            density=r["j_a_mm2"],
            fail=r["physics_fail"],
        )
        for field in ("mesh_nodes", "iterations", "spectrum", "copper_c"):
            if field in r:
                info[field] = r[field]
        if "barrel_currents" in r:
            info["barrel_currents"] = r["barrel_currents"]
            info["via_partial_nh"] = r.get("via_partial_nh", 0.)
            info["via_mutual_nh"] = r.get("via_mutual_nh", 0.)
        info["stress"] = (
            max(info["drop_mv"] / s["drop_mv"], info["rise_c"] / s["rise_c"], info["density"] / width.J_MAX)
            / width.MARGIN
        )
        if len(candidate) > 3 and candidate[3]:
            side = holes.price(candidate[3], own(pieces), info["density"])
            if side is None:
                info.update(fail=info["fail"] + ["severs_other_net"])
                return False                  # unpriceable: never ranked, even against a failing original
            info["side_mw"] = side
        return True

    cheapest = cfg["objective"] == "cheapest"

    def rank(info):
        if info.get("open"):
            return (2,)
        loss = info["loss_mw"] + info.get("side_mw", 0.)
        if info["fail"]:
            return (1, info["stress"], loss)
        if cheapest:
            # With no rates a plane has zero track area. Prefer fewer holes on equal area.
            count = info.get("added_vias", 0) if not ts and not any(k.startswith("price_per_") for k in cfg) else 0
            return (0, info["cost"], count, loss)
        return (0, loss, info["cost"])

    base = _candidate(pc, ts, [[t] for t in ts], 0, cfg)
    base[2]["path"] = "original"
    base[2]["cost"] += via_price * len(vias)
    if not measure(base) and not (base[2].get("open") and pc.fills.get(net)):
        return None, dict(status="unresolved", original=base[2])
    best = base
    tested = [base[2]]
    cap = s["max_width_mm"]
    tm = min((pc.sp.tcu[t.layer] for t in ts), default=min(pc.sp.tcu.values()))
    # Uniform straight path estimate for ordering, never a gate.
    need = operating_copper.target(s, s["amps"], tm, base[2]["length_mm"])
    limits = {cap, min(cap, math.ceil(need * 4) / 4)}
    limits.update(w for w in pc.o["ladder"] if 0.6 * need <= w < cap)
    choices = {}
    array_calls = 0
    carried = {}
    for b in base[2].get("barrel_currents") or []:
        carried[b["x"], b["y"]] = max(carried.get((b["x"], b["y"]), 0.0), b["amps"])
    profiles = list(_profiles(pc, ts, items, pads, s)) if ts else []
    if vias and ts and not cfg.get("auto"):
        for path, direct in _direct(pc, ts, items, pads, s, vias):
            profiles.append((path, direct))
            if path != "direct":
                continue
            length = sum(math.dist(p.start, p.end) for group in direct for p in group)
            direct_need = operating_copper.target(s, s["amps"], tm, length)
            limits.add(min(cap, math.ceil(direct_need * 4) / 4))
    for path, groups in profiles:
        widths = limits if cheapest else {cap}
        if path.endswith("parallel") and cheapest:
            widths = limits | {min(cap, math.ceil(need * 2) / 4)}
        for w in sorted(widths):
            opt = _candidate(pc, ts, groups, w, cfg)
            key = tuple((p.layer, p.start, p.end, p.width) for p in opt[1])
            if key in seen or (opt[1] == ts and not vias):
                continue
            seen.add(key)
            if path.startswith("direct"):
                opt[2]["remove_vias"] = True
            elif vias:
                opt[2]["cost"] += via_price * len(vias)
                # Price series barrels in equivalent squares when prioritizing the bounded solve budget.
                opt[2]["estimate_squares"] += sum(
                    pc.sp.thickness * tm / materials.barrel_area_mm2(v.drill) for v in vias
                )
            if path.endswith("parallel"):
                # The two arms conduct in parallel, common stubs are in series.
                squares = 0.0
                for group in opt[0]:
                    first = None
                    arm = 0.0
                    for i, t in enumerate(group):
                        if i and t.start != group[i - 1].end:
                            first = arm
                            arm = 0.0
                        arm += math.dist(t.start, t.end) / t.width
                    squares += 1 / (1 / first + 1 / arm) if first else arm
                opt[2]["estimate_squares"] = squares
            opt[2].update(path=path, cap_mm=w)
            if opt[1] != ts:
                choices[key] = opt
            # rows of parallel vias, every policy: each priced by the sheet solve and its holes (_Holes)
            if vias and path == "straight" and pc.o["vias"] and not any(t.locked for t in ts):
                rows = set()
                array_calls += 1
                for added in _arrays(pc, own(opt[1]), opt[1], vias, carried, s):
                    added = priceable(opt[1], added)
                    if not added or len(added) in rows:
                        continue
                    rows.add(len(added))
                    q = dict(opt[2], added_vias=len(added), path="via array")
                    # A lower-cost ordering estimate only. The sheet solve determines current sharing.
                    barrel = sum(pc.sp.thickness * tm / materials.barrel_area_mm2(v.drill) for v in vias)
                    q["estimate_squares"] -= barrel * len(added) / (len(vias) + len(added))
                    q["cost"] += via_price * len(added)
                    choices[key, len(added)] = (opt[0], opt[1], q, added)
    # A two-terminal, single-layer conductor spanning gap d costs at
    # least d²/area squares, including both arms of a bypass.
    min_area = 0.0
    if (
        len(pads) == 2
        and not pc.fills.get(net)
        and not any(v.net == net for v in pc.board.vias)
        and len({t.layer for t in ts}) == 1
    ):
        min_area = (
            materials.RHO_CU_OHM_MM
            * pads[0][1].distance(pads[1][1]) ** 2
            * s["amps"]
            / (tm * s["drop_mv"] * 0.001 * width.MARGIN)
        )

    def order(opt):
        q = opt[2]
        if cheapest:
            return (
                q["area_mm2"] < min_area,
                q["estimate_squares"] * need > 1.2 * base[2]["length_mm"],
                q["cost"],
                q["estimate_squares"],
            )
        return (q["estimate_squares"], q["cost"])

    trials = sorted(choices.values(), key=order)
    if ((pc.fills.get(net) and s.get("plane_stitching", cfg.get("plane_stitching", True)))
            or s.get("via_in_pad", cfg.get("via_in_pad", False))):
        from .plane_links import links
        # Evaluate links on the widest legal profile. Retain the unmodified route and
        # the best non-link alternatives in the same finite solve budget.
        host = _candidate(pc, ts, profiles[0][1], cap, cfg) if profiles else _candidate(pc, [], [], cap, cfg)
        by_path = {}
        for path, added in links(pc, net, pads, host[1], s, cfg, inj):
            added = priceable(host[1], added)
            if not added or any(len(t[3]) == len(added) for t in by_path.get(path, [])):
                continue
            q = dict(host[2], path=path, added_vias=len(added))
            q.pop("open", None)
            q["cost"] += via_price * (len(added) + len(vias))
            if path == "via-in-pad":
                q["cost"] += cfg.get("price_per_via_in_pad", 0.) * len(added)
            by_path.setdefault(path, []).append((host[0], host[1], q, added))
        from itertools import zip_longest
        options = [sorted(group, key=lambda t: t[2]["added_vias"], reverse=not cheapest)
                   for group in by_path.values()]
        trials = [t for row in zip_longest(*options, trials) for t in row if t]
    for trial in trials:
        if len(tested) > cfg.get("budget", 6):
            break
        if (
            cheapest
            and not best[2]["fail"]
            and (trial[2]["cost"] > best[2]["cost"] or trial[2]["area_mm2"] < min_area)
        ):
            continue
        tested.append(trial[2])
        if measure(trial) and rank(trial[2]) < rank(best[2]):
            best = trial
    report = dict(
        objective=cfg["objective"],
        status="unmet" if best[2]["fail"] else "pass",
        cost_basis=(
            "supplied rates" if any(k.startswith("price_per_") for k in cfg) else "track area proxy"
        ),
        selected=best[2],
        coverage=dict(profiles=sorted({path for path,_ in profiles}),
                      array_calls=array_calls,
                      proposed_arrays=sum(t[2]["path"]=="via array" for t in choices.values()),
                      evaluated_arrays=sum(t["path"]=="via array" for t in tested),
                      selected_array=best[2]["path"]=="via array"),
        trials=tested,
    )
    if best[2].get("open"):
        return None, report
    if len(best) > 3:
        report["via_sites"] = [(v.x, v.y, v.size, v.drill) for v in best[3]]
    return list(zip(ts, best[0])), report


AUTO_RISE_C = 10.0     # power_copper's own IPC sizing rise (ipc_width)


def rail_volts(pc):
    """{rail: |V|} of the power nets, by the best source: the intent's stated nets.<name>.V_V (the LLM's facts), then
    the circuit brief's volts (resolved through the converters and paths), then the voltage in the net's name."""
    from haslam.intent.facts import facts_of, for_board
    from haslam.physics.build import _volts

    try:
        stated = facts_of(for_board(getattr(pc, "path", None))[0]).get("nets") or {}
    except Exception:  # noqa: BLE001 - an unreadable intent: the brief and the names
        stated = {}
    brief = (getattr(pc, "brief", None) or {}).get("nets") or {}
    out = {}
    for n in pc.power:
        for v in ((stated.get(n) or {}).get("V_V"), (brief.get(n) or {}).get("volts"), _volts(n)):
            if isinstance(v, (int, float)) and math.isfinite(v) and v:
                out[n] = abs(float(v))
                break
    return out


def plan_injections(pc, net):
    """{"REF.NUM": weight} of `net`'s pads under the evaluator's DC plan (power_copper.plan_inj), sources scaled to sum
    1 and loads to -1 (physics_net scales them to the net's current), or None without a source and a load on it."""
    plan = getattr(pc, "plan_inj", None) or {}
    if not plan:
        return None
    toks = {f"{p.owner[0]}.{p.owner[1]}" for fp in pc.sp.pads_by_fp.values() for p in fp
            if p.kind == "pad" and p.net == net and isinstance(p.owner, tuple)}
    inj = {k: float(v) for k, v in plan.items() if k in toks and v}
    pos = sum(v for v in inj.values() if v > 0)
    neg = -sum(v for v in inj.values() if v < 0)
    if pos <= 0 or neg <= 0:
        return None
    return {k: v / pos if v > 0 else v / neg for k, v in inj.items()}


def auto_policy(pc):
    """The default policy: objective efficiency on every rail and return with a current (operating facts) and a voltage
    (rail_volts). A return's drop is in series with every load that returns through it, so it takes
    the lowest rail among the parts with a pad on it (the most sensitive load; the board's lowest rail when none is
    known). Limits: drop DROP_SHARE x DROP_SPLIT of that voltage, AUTO_RISE_C rise, the normal pass's width cap. None
    when no net qualifies: the normal pass alone."""
    from .power_copper import width_cap

    volts = rail_volts(pc)
    low = {}
    for f in pc.board.footprints:
        nets = {p.net for p in f.pads if p.net}
        rails = [volts[n] for n in nets if n in volts]
        for g in nets & set(pc.ground):
            if rails:
                low[g] = min(low.get(g, math.inf), *rails)
    lowest = min(volts.values(), default=None)
    nets = {}
    for n in sorted(pc.power | pc.ground):
        amps = pc.current.get(n) or 0.0
        v = volts.get(n) if n in pc.power else low.get(n, lowest)
        if amps <= 0 or not v:
            continue
        nets[n] = dict(amps=float(amps), drop_mv=1e3 * v * width.DROP_SHARE * width.DROP_SPLIT, rise_c=AUTO_RISE_C,
                       max_width_mm=width_cap(pc.o["max_width"], amps))
        inj = plan_injections(pc, n)
        if inj:
            nets[n]["injections"] = inj
    return dict(objective="efficiency", nets=nets, auto=True) if nets else None


def _bearers(pc, net, plan, sites):
    """What each added via stands on, so that a rolled back change takes along only what needs it:
    ({track uuid: group}, [group of each site, or None]). A via whose land the board's own copper (pads, fills and
    tracks as routed) covers on two layers stands alone (None); otherwise it shares a group with the widened tracks
    under its land."""
    changed = {t.uuid: group for t, group in plan if group and group != [t]}
    before = _own(pc, net, [t for t in pc.board.tracks if t.net == net], _net_pads(pc, net))
    wide = {u: [(p.layer, LineString(arcs.track_coords(p)).buffer(p.width / 2)) for p in g] for u, g in changed.items()}
    root = {}

    def find(u):
        while root.setdefault(u, u) != u:
            u = root[u]
        return u

    held = []
    for x, y, size, _drill in sites:
        land = Point(x, y).buffer(size / 2)
        if sum(g.covers(land) for g in before.values()) >= 2:
            held.append(None)
            continue
        under = sorted(u for u, gs in wide.items() if any(g.intersects(land) for _l, g in gs))
        for u in under[1:]:
            root[find(u)] = find(under[0])
        held.append(under[0] if under else None)
    joined = {find(u) for u in held if u}
    return ({u: find(u) for u in list(root) if find(u) in joined}, [find(u) if u else None for u in held])


def optimize(pc, config):
    from .power_copper import W

    cfg = config
    reports = pc.stats["optimization"] = {}
    items = {it.uuid: it for it in pc.sp.existing if it.kind == "track"}
    nets = cfg["nets"]
    unresolved = set()
    for net in sorted(nets, key=lambda n: (-nets[n]["amps"], n in pc.ground, n)):
        try:
            with incremental.revisions() as stats:
                plan, reports[net] = _search(pc, net, nets[net], cfg, items)
            reports[net]["solver"] = stats
        finally:
            pc._entering = None
        if plan is None and cfg.get("auto"):
            unresolved.add(net)           # the default policy leaves what it cannot solve to the normal pass
        if plan and reports[net]["selected"].get("remove_vias"):
            anchor = next(t.uuid for t, group in plan if group)
            removed = [v for v in pc.board.vias if v.net == net]
            reports[net]["removed_vias"] = len(removed)
            pc.replacements.update({t.uuid: anchor for t, _ in plan})
            pc.replacements.update({v.uuid: anchor for v in removed})
            pc.sp.remove([it for it in pc.sp.existing if it.net == net and it.kind == "via"])
        if reports[net].get("via_sites"):
            sites = reports[net]["via_sites"]
            parents, alone = _bearers(pc, net, plan or [], sites)
            pc.replacements.update(parents)
            for (x, y, size, drill), anchor in zip(sites, alone):
                uid = W.new_uuid()
                anchor = anchor or uid
                pc.array_vias.append((net, x, y, size, drill, uid, anchor))
                pc.sp.add_via(net, x, y, owner=("pc-array", anchor), size=size, drill=drill, uuid=uid)
        for t, group in plan or []:
            if group == [t] and t.uuid not in pc.replacements:
                continue
            pc.sp.remove([items[t.uuid]])
            pc.edits[t.uuid] = [
                (p.start, p.end, p.width, t.uuid if k == 0 else W.new_uuid()) for k, p in enumerate(group)
            ]
            for p in group:
                pc.sp.add_track(net, t.layer, p.width, p.start, p.end, owner=("pc-widen", t.uuid))
            pc.stats["widened"] += 1
            pc.stats["widened_mm"] += sum(math.dist(p.start, p.end) for p in group if p.width > t.width)
    return set(nets) - unresolved
