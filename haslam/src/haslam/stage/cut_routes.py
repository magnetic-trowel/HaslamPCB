# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixed-pose alternatives for forced via cuts. Every edit requires full replay."""
from collections import defaultdict
from math import isfinite

from haslam.route.critical_physics import via_current


def _side(edges, excluded, start):
    graph = defaultdict(set)
    for s in edges:
        if s.key not in excluded:
            graph[s.a].add(s.b)
            graph[s.b].add(s.a)
    seen, todo = {start}, [start]
    while todo:
        for node in graph[todo.pop()] - seen:
            seen.add(node)
            todo.append(node)
    return seen


def inspect(board, fills, net, corners, *, audit, bundle_flows, bound, rise=10.):
    """Stage 03 physical graph and Stage 07 joint DC rejection witness.

    Island identities are sets of physical contacts, independent of enumeration.
    Orient each bundle by its lexicographically first barrel from start to end.
    """
    if not 0 < rise < float("inf"):
        raise ValueError("invalid rise")
    corners = tuple(dict(case) for case in corners)
    columns, edges = [], None
    for case in corners:
        routed, pads, _, shapes, loads, spans, _ = audit._inputs(board, fills, net, case)
        spans = sorted(spans, key=lambda s: s.key)
        if edges is not None and edges != spans:
            raise ValueError("changed physical basis")
        columns.append(loads)
        edges = spans
    if not columns:
        raise ValueError("no scenarios")
    by_key = {s.key: s for s in edges}
    if len(by_key) != len(edges):
        raise ValueError("duplicate span")
    members = defaultdict(set)
    for s in edges:
        members[s.a].add(("via", s.uid, s.start))
        members[s.b].add(("via", s.uid, s.end))
    # Unit bookkeeping probes use the peer's exact island numbering.
    # They are not physical excitations. Keep the same active pads in every probe.
    sites = routed.pads(net)
    seen = set()
    for (token, _, _), (fp, p, _) in zip(pads, sites, strict=True):
        if not p.uuid or not fp.uuid or (fp.uuid, p.uuid) in seen:
            raise ValueError("missing physical pad identity")
        seen.add((fp.uuid, p.uuid))
        charges, check = audit.topology(net, board.tracks, board.vias, shapes, pads,
                                        {**dict.fromkeys((item[0] for item in pads), 0.), token: 1.}, routed.z)
        if sorted(check, key=lambda s: s.key) != edges:
            raise ValueError("changed island graph")
        members[charges.index(1.)].add(("pad", fp.uuid, p.uuid))
    islands = sorted(sorted(v) for v in members.values())
    flows = bundle_flows(columns, edges)
    rows = []
    for group, amps in flows.items():
        s = by_key[group[0]]
        left, right = (_side(edges, group, v) for v in (s.a, s.b))
        if left & right:
            raise ValueError("not a separating cut")
        def contacts(side):
            return sorted(item for node in side for item in members[node])
        cap = sum(via_current(by_key[k].drill, dT=rise) for k in group)
        rows.append(dict(spans=group, positive=contacts(left), negative=contacts(right),
                         transfer_A=list(map(float, amps)), capacity_A=cap))
    joint = bound([r["transfer_A"] for r in rows], [r["capacity_A"] for r in rows]) if rows else None
    for row, weight in zip(rows, joint["weights"] if joint else [], strict=True):
        row["weight"] = weight
    return dict(net=net, corners=corners, rise_K=rise, islands=islands, groups=rows, joint=joint,
                reject=bool(joint and joint["reject"]), verified=False)


def drills(board, report, group, sizes):
    """Try one authorized (diameter, drill) pair on the complete parallel group."""
    ids = {s[0] for s in group["spans"]}
    vias = [v for v in board.vias if v.uuid in ids]
    if len(vias) != len(ids) or any(v.locked or v.type != "through" or
                                     v.net != report["net"] for v in vias):
        return
    rules = board.rules
    peak = max(map(abs, group["transfer_A"]))
    for size, drill in sorted(set(sizes), key=lambda pair: (pair[1], pair[0])):
        if not (isfinite(size) and size > drill > 0 and size >= rules.via_min
                and drill >= rules.via_drill_min and size-drill >= 2*rules.annular_min-1e-9):
            continue
        if not any(drill > v.drill for v in vias) or any(drill < v.drill or size < v.size for v in vias):
            continue
        if len(vias)*via_current(drill, dT=report["rise_K"]) < peak:
            continue
        yield dict(kind="drill", vias=[(v.net, v.x, v.y, size, drill, v.uuid, False) for v in vias],
                   tracks=[], verified=False)


def _anchors(board, net, side, layer):
    from haslam.route.critical_recheck import pad_poly
    from .escape import _on
    for f in board.footprints:
        for p in f.pads:
            if p.net == net and ("pad", f.uuid, p.uuid) in side and _on(p, layer):
                yield pad_poly(f, p, layer).representative_point().coords[0]
    for v in board.vias:
        if v.net == net and ("via", v.uuid, layer) in side:
            yield v.x, v.y


def _path(free, starts, ends, step):
    """Shorten a multi-source lattice path only with clear line of sight."""
    import numpy as np
    import shapely as sh
    from scipy.sparse.csgraph import dijkstra
    from .copper import _graph
    from .escape import Raster

    if free.is_empty or not starts or not ends:
        return []
    sh.prepare(free)
    direct = [(sh.distance(sh.Point(a), sh.Point(b)), a, b) for a in starts for b in ends]
    for _, a, b in sorted(direct):
        if a != b and free.covers(sh.LineString([a, b])):
            return [a, b]
    grid = Raster(free, step)
    xs = grid.x0 + (np.arange(grid.nx)+.5)*step
    ys = grid.y0 + (np.arange(grid.ny)+.5)*step
    ok = sh.contains_xy(free.buffer(-step*.71), xs[None, :], ys[:, None])
    graph, flat, index = _graph(ok)

    def attach(points):
        result = {}
        for point in points:
            i, j = int((point[0]-grid.x0)/step), int((point[1]-grid.y0)/step)
            for x in range(max(i-1, 0), min(i+2, grid.nx)):
                for y in range(max(j-1, 0), min(j+2, grid.ny)):
                    if ok[y, x] and free.covers(sh.LineString([point, (xs[x], ys[y])])):
                        result[index[y, x]] = point
        return result

    src, dst = attach(starts), attach(ends)
    if not src or not dst:
        return []
    dist, pred, _ = dijkstra(graph, indices=list(src), min_only=True, return_predecessors=True)
    j = min(dst, key=lambda k: dist[k])
    if not isfinite(dist[j]):
        return []
    pts = [dst[j]]
    while j not in src:
        y, x = divmod(flat[j], grid.nx)
        pts.append((float(xs[x]), float(ys[y])))
        j = pred[j]
    y, x = divmod(flat[j], grid.nx)
    pts.extend([(float(xs[x]), float(ys[y])), src[j]])
    path = [pts[0]]
    i = 0
    while i < len(pts)-1:
        j = next((k for k in range(len(pts)-1, i, -1)
                  if free.covers(sh.LineString([pts[i], pts[k]]))), None)
        if j is None:
            return []
        path.append(pts[j])
        i = j
    return path


def bypasses(board, fills, report, group, *, step, min_width=0., preserve_fill=True):
    """Connect actual opposite-side contacts, leaving all existing tracks in place."""
    import math
    import shapely as sh
    from . import escape
    if not (0 < step < math.inf and 0 <= min_width < math.inf and board.outline):
        raise ValueError("invalid resolution, width or outline")
    net = report["net"]
    amps = max(map(abs, group["transfer_A"]))
    window = sh.union_all(board.outline)
    inside = escape.inside(board, window)
    obs = escape.obstacles(board, fills if preserve_fill else {}, net, window)
    floors, gaps = escape.layer_floors(board, [net], list(obs))
    for layer, obstacles in obs.items():
        a = list(_anchors(board, net, set(map(tuple, group["positive"])), layer))
        b = list(_anchors(board, net, set(map(tuple, group["negative"])), layer))
        if not a or not b:
            continue
        width = math.ceil(max(min_width, escape.lane_width(board, net, amps, layer),
                              floors[net, layer])*1e4)/1e4
        radius = width/2
        by_gap = defaultdict(list)
        for kind, _, clearance, shape in obstacles:
            if kind != "via_keepout":
                by_gap[max(clearance, gaps[net, layer])].append(shape)
        mask = sh.union_all([sh.union_all(parts).buffer((gap+radius)/math.cos(math.pi/64)+.001)
                             for gap, parts in by_gap.items()])
        free = inside.buffer(-radius-.002) - mask
        path = _path(free, a, b, step)
        if path:
            yield dict(kind="bypass", layer=layer, width_mm=width,
                       length_mm=sh.LineString(path).length, vias=[], verified=False,
                       tracks=[(net, layer, width, x, y) for x, y in zip(path, path[1:])])


def stage(source, directory, option, *, render=None):
    """Write only a new disposable copy. Preserve zone text, UUIDs and rules."""
    from pathlib import Path
    from haslam.route import critical_write as cw
    from haslam.board.kicad_file import load
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    path = cw.stage(source, directory)
    if option["vias"]:
        board = load(str(source))
        old = {v.uuid: v for v in board.vias}
        for n, x, y, _, _, uid, locked in option["vias"]:
            v = old[uid]
            if locked or v.locked or v.type != "through" or (n, x, y) != (v.net, v.x, v.y):
                raise ValueError("stale or protected via")
        if render is None:
            raise ValueError("need Stage 03 barrel_move.render for drill trials")
        edits = {v[5]: dict(size=(v[3],), drill=(v[4],)) for v in option["vias"]}
        if len(edits) != len(option["vias"]):
            raise ValueError("duplicate via")
        _drag(board, option.get("moves", {}), edits)
        text = render(path.read_text(encoding="utf-8"), edits)
        path.write_text(text, encoding="utf-8")
    with cw.seeded_uuids(cw.uuid_seed(path.read_bytes().hex(), option)):
        tracks = [(*row, cw.new_uuid(), False) for row in option["tracks"]]
        added = [(*row, cw.new_uuid(), False) for row in option.get("added", ())]
        if tracks or added:
            cw.append_items(path, path, tracks=tracks, vias=added)
    return path


def alternatives(board, fills, report, *, sizes, step, min_width=0., preserve_fill=True):
    """Offer per-group trials and a coordinated drill trial for serial bottlenecks.

    A nonzero witness is sufficient to prioritize its rows. Independently
    obligatory overloads may have zero dual weight when a bound is tied.
    Retain the unedited control and run inspect again on every refill.
    """
    if not report["reject"]:
        return
    sizes = tuple(sizes)
    coordinated = {}
    active = []
    for group in report["groups"]:
        amps = group["transfer_A"]
        unavoidable = min(amps) > group["capacity_A"] or max(amps) < -group["capacity_A"]
        if not (group["weight"] or unavoidable):
            continue
        active.append(group["spans"])
        choices = list(drills(board, report, group, sizes))
        for trial in choices:
            yield dict(trial, groups=[group["spans"]])
        for trial in bypasses(board, fills, report, group, step=step,
                              min_width=min_width, preserve_fill=preserve_fill):
            yield dict(trial, groups=[group["spans"]])
        if not choices:
            coordinated = None
        elif coordinated is not None:
            for via in choices[0]["vias"]:
                coordinated[via[5]] = via
    if coordinated and len(active) > 1:
        yield dict(kind="coordinated", groups=active, tracks=[],
                   vias=list(coordinated.values()), verified=False)


def slide(board, option, *, travel):
    """Propose the nearest legal via centers before rechecking all affected tracks.

    Use on a disposable drill option only. No component, mask, zone or
    assembly permissions are changed. The geometric screen excludes pours,
    so actual refill deltas and independent return checks are mandatory.
    """
    import math
    import shapely as sh
    from . import escape

    if not 0 < travel < math.inf or not board.outline or not option["vias"]:
        raise ValueError("need a finite travel allowance and a drill option")
    window = sh.union_all(board.outline)
    inside = escape.inside(board, window)
    rules = board.rules
    moves = {}
    for net, x, y, size, drill, uid, _ in option["vias"]:
        obs = escape.obstacles(board, {}, net, window)
        _, gaps = escape.layer_floors(board, [net], list(obs))
        center = sh.Point(x, y)
        region = center.buffer(travel).intersection(inside.buffer(-size/2-.002))
        barriers = []
        for layer, entries in obs.items():
            for kind, _, gap, geom in entries:
                if kind == "wire_keepout":
                    continue
                clearance = max(gap, gaps[net, layer])
                if kind == "hole":
                    clearance = max(clearance, rules.hole_clearance)
                margin = (size/2 + clearance)/math.cos(math.pi/64) + .002
                if center.distance(geom) < travel + margin:
                    barriers.append(geom.buffer(margin))
        for v in board.vias:
            if v.uuid != uid:
                barriers.append(sh.Point(v.x, v.y).buffer(
                    ((drill+v.drill)/2 + rules.hole_to_hole)/math.cos(math.pi/64) + .002))
        free = region - sh.union_all(barriers)
        if free.is_empty:
            raise ValueError("no via site inside travel allowance")
        if not free.covers(center):
            point = sh.shortest_line(center, free).coords[-1]
            moves[uid] = tuple(round(c, 6) for c in point)
    if not moves:
        return None
    return dict(option, kind="slide", moves=moves)


def _drag(board, moves, edits):
    """Populate Stage 03 render fields for all moved ends including shared tracks."""
    from math import dist
    sites = {}
    for v in board.vias:
        if v.uuid not in moves:
            continue
        if v.locked or v.uuid not in edits or v.type != "through":
            raise ValueError("protected via")
        sites[v.net, v.x, v.y] = v.uuid
        edits[v.uuid]["at"] = moves[v.uuid]
    if len(sites) != len(moves):
        raise ValueError("missing or coincident via")
    attached = set()
    for t in board.tracks:
        ends = {}
        for key in ("start", "end"):
            uid = sites.get((t.net, *getattr(t, key)))
            if uid is not None:
                if not t.uuid or t.locked or t.mid is not None:
                    raise ValueError("protected incident track")
                ends[key] = moves[uid]
                attached.add(uid)
        if ends:
            if t.uuid in edits or dist(ends.get("start", t.start), ends.get("end", t.end)) < .000002:
                raise ValueError("ambiguous or collapsed track")
            edits[t.uuid] = ends
    if attached != set(moves):
        raise ValueError("unverified attachment")


def island_delta(before, after):
    """Compare original contacts after a refill. New barrels may add contacts."""
    if any(before[k] != after[k] for k in ("rise_K", "net")) or list(before["corners"]) != list(after["corners"]):
        raise ValueError("unmatched operating cases")

    def partition(report, keep=None):
        groups = {frozenset(map(tuple, g)) for g in report["islands"]}
        if keep is not None:
            groups = {g & keep for g in groups} - {frozenset()}
        return sorted(sorted(g) for g in groups)

    original = partition(before)
    keys = {item for group in original for item in group}
    current = partition(after, keys)
    return dict(changed=original != current, before=original, after=current,
                reject=after["reject"], verified=False)


def twins(board, fills, report, *, editable, pitch, samples, preserve_fill=True, ranks=None,
          distinct_lands=True):
    """Parallel through transitions using existing sizes, tied on both faces.

    Try equal angular increments at a caller-selected pitch. Rank sites by
    displaced pour area then overlap with existing conductors. This is only
    a site heuristic. Two barrels need not share current equally.
    """
    import math
    import shapely as sh
    from . import escape
    from .copper import _track_geom

    if not 0 < pitch < math.inf or type(samples) is not int or samples < 1:
        raise ValueError("invalid sampling")
    net = report["net"]
    rows = [g for g in report["groups"] if max(map(abs, g["transfer_A"])) > g["capacity_A"]]
    if not rows or not board.outline or list(board.stackup.copper) != ["F.Cu", "B.Cu"]:
        return
    ids = {key[0] for g in rows for key in g["spans"]}
    if not ids <= set(editable):
        return
    vias = sorted((v for v in board.vias if v.uuid in ids), key=lambda v: v.uuid)
    if len(vias) != len(ids):
        raise ValueError("missing barrel")
    rules = board.rules
    outline = sh.union_all(board.outline)
    inside = escape.inside(board, outline)
    obs = escape.obstacles(board, fills, net, outline)
    floors, gaps = escape.layer_floors(board, [net], list(obs))
    tracks, added = [], []
    holes = [(v.x, v.y, v.drill, v.size) for v in board.vias]
    # The sheet solver merges touching ideal terminal lands. Exclude
    # contact shortcuts even when the physical hole rule alone would fit.
    pads = [(p.x, p.y, max(p.slot or (p.drill,))) for f in getattr(board, "footprints", ())
            for p in f.pads if p.drill and p.net == net]
    for v in vias:
        if (v.net != net or v.locked or v.type != "through" or v.size < rules.via_min
                or v.drill < rules.via_drill_min or v.size-v.drill < 2*rules.annular_min-1e-9):
            return
        start = v.x, v.y
        anchor = sh.Point(start)
        widths = {l: max(floors[net, l], escape.lane_width(
            board, net, via_current(v.drill, dT=report["rise_K"]), l)) for l in obs}
        radius = max(v.size, *widths.values())/2
        hard, soft, old = [], [], []
        for layer, entries in obs.items():
            for kind, _, gap, geom in entries:
                margin = (radius + max(gap, gaps[net, layer]))/math.cos(math.pi/64) + .002
                if anchor.distance(geom) <= pitch + margin:
                    target = soft if kind == "fill" and not preserve_fill else hard
                    target.append((kind, geom.buffer(margin)))
            old.extend(_track_geom(t) for t in board.tracks if t.net == net and t.layer == layer
                       and start in (t.start, t.end))
        interior = inside.buffer(-radius-.002)
        choices = []
        for i in range(samples):
            angle = math.tau*i/samples
            end = (round(v.x+pitch*math.cos(angle), 6), round(v.y+pitch*math.sin(angle), 6))
            if any(math.hypot(end[0]-x, end[1]-y) < (d+v.drill)/2+rules.hole_to_hole
                   or (distinct_lands and math.hypot(end[0]-x, end[1]-y) <= (outer+v.size)/2+1e-6)
                   for x, y, d, outer in holes):
                continue
            if any(math.hypot(end[0]-x, end[1]-y) < (d+v.drill)/2+rules.hole_to_hole
                   for x, y, d in pads):
                continue
            line = sh.LineString([start, end])
            if not interior.covers(line) or any(g.intersects(sh.Point(end) if k == "via_keepout" else line)
                                                for k, g in hard):
                continue
            disk = sh.Point(end).buffer(v.size/2)
            choices.append((sum(g.intersection(disk).area for _, g in soft),
                            -sum(g.intersection(disk).area for g in old), end))
        if not choices:
            return
        end = _diverse(choices, (ranks or {}).get(v.uuid, 0))
        if end is None:
            return
        added.append((net, *end, v.size, v.drill))
        holes.append((*end, v.drill, v.size))
        tracks.extend((net, layer, width, start, end) for layer, width in widths.items())
    yield dict(kind="twins", added=added, vias=[], tracks=tracks, verified=False)


def covers(board, report, *, editable, sizes, plans, limit):
    """Use Stage 07 all-corner plans, including inventory requiring a larger ring.

    Cost is added drilled area plus added outer area in units of pi/4.
    For each drill keep the least expansive allowed diameter. Feed options
    to slide when a fixed site fails. Rebuild the screen on every trial.
    """
    rows = report["groups"]
    if not rows:
        return
    sizes = sorted(set(map(tuple, sizes)))
    rules = board.rules
    ids = {key[0] for g in rows for key in g["spans"]}
    vias = {v.uuid: v for v in board.vias if v.uuid in ids and v.net == report["net"]}
    if set(vias) != ids:
        raise ValueError("missing physical via")
    screen = dict(spans=[g["spans"] for g in rows], rise_K=report["rise_K"],
                  transfer_A=[g["transfer_A"] for g in rows],
                  capacity_A=[g["capacity_A"] for g in rows],
                  original_mm={uid: v.drill for uid, v in vias.items()})
    options, outer = {}, {}
    for uid in sorted(ids.intersection(editable)):
        v = vias[uid]
        if v.type != "through" or v.locked:
            continue
        menu = []
        for size, drill in sizes:
            if (isfinite(size) and size >= max(v.size, rules.via_min) and size > drill > v.drill
                    and drill >= rules.via_drill_min and size-drill >= 2*rules.annular_min-1e-9
                    and (uid, drill) not in outer):
                outer[uid, drill] = size
                menu.append((drill, drill**2-v.drill**2 + size**2-v.size**2))
        options[uid] = v.drill, menu
    for plan in plans(screen, options, mode="all", rise=report["rise_K"], limit=limit):
        edits = []
        for uid, drill in sorted(plan["drills"].items()):
            v = vias[uid]
            edits.append((v.net, v.x, v.y, outer[uid, drill], drill, uid, False))
        yield dict(kind="cover", vias=edits, tracks=[], cost=plan["cost"], verified=False)


def _diverse(choices, rank):
    """Retry far from earlier choices when a local edit splits a remote pour."""
    from math import dist
    if type(rank) is not int or rank < 0:
        raise ValueError("invalid site rank")
    costs = {point: (area, overlap, point) for area, overlap, point in choices}
    if rank >= len(costs):
        return None
    chosen = min(costs, key=costs.get)
    nearest = dict.fromkeys(costs, float("inf"))
    for _ in range(rank):
        del nearest[chosen]
        for p in nearest:
            nearest[p] = min(nearest[p], dist(p, chosen))
        chosen = min(nearest, key=lambda p: (-nearest[p], costs[p]))
    return chosen
