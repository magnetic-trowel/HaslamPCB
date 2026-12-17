# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Route the complete terminal forest before committing the power copper."""
from haslam.stage import stage_anchor
from collections import Counter
from pathlib import Path
import json
import re

from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from haslam.board import transform
from haslam.board.kicad_file import load
from haslam.board.model import poly_to_rings
from haslam.route import critical_write, drc
from haslam.route.critical_recheck import pad_poly
from . import alone, escape, interface
from .copper import stage_info, net_clearance


def envelope(board, layers):
    shapes = [transform.place_geom(p, f.x, f.y, f.rot, f.side) for f in board.footprints
              for p in f.courtyard + f.courtyard_back + f.body]
    shapes.extend(pad_poly(f, p, layer) for f in board.footprints for p in f.pads
                  for layer in layers if escape._on(p, layer))
    return unary_union(shapes).convex_hull


def split_ports(channels):
    """A shortest exit can hit an interior pixel on an already routed straight run."""
    for row in channels["nets"]:
        port = row.get("port")
        if not port:
            continue
        point = Point(port["x"], port["y"])
        for i, (net, layer, w, a, b) in enumerate(channels["tracks"]):
            if net != row["net"] or layer != port["layer"]:
                continue
            line = LineString([a, b])
            if line.distance(point) > .0001:
                continue
            t = line.project(point)
            if .0001 < t < line.length - .0001:
                joint = line.interpolate(t).coords[0]
                channels["tracks"][i:i+1] = [(net, layer, w, a, joint), (net, layer, w, joint, b)]
            break


def spread(board, channels, infos, region, *, copper_limit=None):
    """Grow copper only around routed power trees. KiCad clips against foreign tracks and pads."""
    nets = {n for i in infos for n in i["nets"]}
    switches = {i["sw"] for i in infos}
    layers = board.stackup.copper
    zones = []
    priority = max([z.priority or 0 for z in board.zones] + [0])
    if copper_limit is not None:
        region = region.intersection(copper_limit)
    for n in sorted(nets - switches):
        clearance = net_clearance(board, n)
        for layer in layers:
            traces = [LineString([a, b]).buffer(w) for net, lay, w, a, b in channels["tracks"]
                      if n == net and lay == layer]
            if not traces:
                continue
            # Include pad copper in the spreading area, with each tree restricted to its own side.
            traces.extend(pad_poly(f, p, layer) for f in board.footprints for p in f.pads
                          if p.net == n and escape._on(p, layer))
            g = unary_union(traces).intersection(region)
            for part in getattr(g, "geoms", [g]):
                if part.geom_type == "Polygon" and part.area:
                    zones.append((n, layer, poly_to_rings(part), "stage-tree", priority+len(zones)+1,
                                  board.rules.track_min, {"clearance": clearance}))
    # A copper landing gives the downstream trace an overlap area even on projects
    # that classify dangling track ends as errors. No pad, drill or mask opening.
    for rec in channels["nets"]:
        if port := rec.get("port"):
            disk = Point(port["x"], port["y"]).buffer(max(port["w_mm"], board.rules.track_min))
            if copper_limit is not None:
                disk = disk.intersection(copper_limit)
            zones.append((rec["net"], port["layer"], poly_to_rings(disk), "stage-port", priority+len(zones)+1,
                          board.rules.track_min, {"clearance": net_clearance(board, rec["net"])}))
    return zones


def clearance_feedback(board, report):
    """Learn local track/via pair constraints from KiCad, including conditional DRU rules."""
    nets = {t.uuid: t.net for t in [*board.tracks, *board.vias]}
    gaps = {}
    for v in report["violations"]:
        if v["type"] != "clearance" or v["severity"] != "error":
            continue
        pair = frozenset(nets.get(item["uuid"]) for item in v["items"])
        match = re.search(r"clearance ([0-9.]+) mm", v["description"])
        if match and len(pair) == 2 and None not in pair:
            gaps[pair] = max(gaps.get(pair, 0.), float(match[1]) + .002)
    return gaps


def route(src, dst, cells, full, currents, checks, *, grid=.1, approach=None, victims=(), pours=True,
          pair_gaps=None, perimeter=False, min_widths=None, planar=(), adaptive=False, compact=False, copper_limit=None):
    """An alternative to a poured core. The source must be a blank, isolated pose."""
    dst = Path(dst)
    critical_write.stage(src, dst.parent, dst.stem)
    b = load(str(dst))
    if b.tracks or b.vias or any(not z.footprint for z in b.zones):
        raise ValueError("wire-first requires a blank pose")
    contract = checks.contract(full, cells)
    contract.check(b)
    infos = [stage_info(b, c) for c in cells]
    counts = Counter(p.net for f in b.footprints for p in f.pads if p.net)
    external = contract.external
    internal = set(counts) - external
    skip = {n for n in internal if counts[n] == 1}
    layers = b.stackup.copper
    region = envelope(b, layers).buffer(max(net_clearance(b, n) for n in counts))
    alone.set_outline(dst, region.buffer(interface.outline_margin(b, counts, currents, grid, min_widths)).bounds)
    b = load(str(dst))
    from .launch import terminal_faces
    info = dict(infos[0], fps=terminal_faces(b, b.footprints), nets=[])
    ch = escape.channels(b, info, region, internal=internal, skip=skip, grid=grid, currents={} if adaptive else currents,
                         victims=victims, approach=approach, allow_vip=contract.allow_vip,
                         soft={i["gnd"] for i in infos}, joint=True, pair_gaps=pair_gaps, shared_perimeter=perimeter,
                         min_widths=min_widths, planar=planar, compact=compact, copper_limit=copper_limit)
    split_ports(ch)
    dst.with_suffix(".channels.json").write_text(json.dumps(ch))
    missing = (external - {r["net"] for r in ch["nets"] if r.get("port")})
    missing.update(r["net"] for r in ch["nets"] if r["walled"])
    if missing:
        raise ValueError(f"wire-first blocked {sorted(missing)}")
    with critical_write.seeded_uuids(critical_write.uuid_seed(Path(src).read_bytes().hex(), ch)):
        interface._write_channels(dst, ch)
        if pours and (zones := spread(b, ch, infos, region, copper_limit=copper_limit)):
            critical_write.append_items(dst, dst, zones=zones)
    report = dst.with_suffix(".interface-drc.json")
    result = drc.run(dst, report)
    verdict = drc.summary(result)
    if "footprint_type_mismatch" in verdict["by_type"]:
        from .heatsinks import tag_mismatches
        if tag_mismatches(dst, result):
            report.replace(dst.with_suffix(".legacy-drc.json"))
            verdict = drc.summary(drc.run(dst, report))
    if verdict["errors"] or verdict["unconnected"]:
        if pair_gaps is None and "clearance" in verdict["by_type"]:
            report = dst.with_suffix(".interface-drc.json")
            gaps = clearance_feedback(load(str(dst)), json.loads(report.read_text()))
            if gaps:
                report.rename(dst.with_suffix(".initial-drc.json"))
                return route(src, dst, cells, full, currents, checks, grid=grid, approach=approach,
                             victims=victims, pours=pours, pair_gaps=gaps, perimeter=perimeter, min_widths=min_widths, planar=planar, adaptive=adaptive, compact=compact, copper_limit=copper_limit)
        raise ValueError(f"wire-first refill failed {verdict}")
    contract.check(load(str(dst)))
    ch["nets"] = [r for r in ch["nets"] if r["net"] in external]
    relocate = set()
    if adaptive:
        # This route is only a pilot. Restore the real load *before* export,
        # give narrow launches full-sized contacts and require a sheet solve.
        ch["constricted"] = sorted({n for n,l,w,*_ in ch["tracks"]
                                     if w + 1e-4 < escape._current_width(b, currents.get(n), l)})
        for e in ch["nets"]:
            port = e["port"]
            e["current_A"] = port["current_A"] = currents.get(e["net"])
            if port["w_mm"] + 1e-4 < escape._current_width(b, e["current_A"], port["layer"]):
                relocate.add(e["net"])
    movable_ports(dst, cells, full, checks, ch["nets"], approach=approach, relocate=relocate, copper_limit=copper_limit)
    return ch


def spread_pose(src, dst, cells, *, original, silk=False, corridor=False):
    """Open routing space with minimum L1 displacement at fixed sidedness and orientation.

    Preserve a separating axis of each footprint pair, choosing the larger signed gap.
    Each axis is a system of difference inequalities. The anchor and locks are fixed.
    """
    import numpy as np
    from scipy.optimize import linprog
    from haslam.board import pcbnew_io

    board = load(str(src))
    parts = board.footprints
    # The trial has temporary pose locks. Only original circuit locks persist.
    locked = {f.uuid for f in original.footprints if f.locked}
    anchor = stage_anchor(cells[0])
    boxes, gaps = [], []
    for f in parts:
        shapes = list(f.courtyard + f.courtyard_back + f.body)
        if silk:
            shapes.extend(p for side in (f.silk, f.silk_text) for polys in side.values() for p in polys)
        geom = [transform.place_geom(p, f.x, f.y, f.rot, f.side) for p in shapes]
        geom.extend(pad_poly(f, p, layer) for p in f.pads for layer in board.stackup.copper if escape._on(p, layer))
        if not geom:
            raise ValueError("missing footprint extent")
        boxes.append(unary_union(geom).bounds)
        gaps.append(max((net_clearance(board, p.net) for p in f.pads if p.net), default=board.rules.clearance))
    # Allocate a through-via escape corridor, including both copper gaps,
    # instead of translating by one minimum trace width at a time.
    via_diameter = max((escape._spec(board, p.net)[1] for f in parts for p in f.pads if p.net),
                       default=0.) if corridor else 0.
    n = len(parts)
    # Displacements d and their absolute-value epigraphs t. Minimize sum(t).
    eye = np.eye(2*n)
    rows = [*np.c_[eye, -eye], *np.c_[-eye, -eye]]
    bounds = [0.] * (4*n)
    for i, f in enumerate(parts):
        for j in range(i):
            other = parts[j]
            if f.side != other.side and not any(p.drill for p in (*f.pads, *other.pads)):
                continue
            gap, left, right, axis = max((boxes[b][k] - boxes[a][k+2], a, b, k)
                                         for a, b in ((i, j), (j, i)) for k in (0, 1))
            clr = max(gaps[i], gaps[j])
            space = clr if silk and not corridor else 2*clr + max(board.rules.track_min, via_diameter)
            row = np.zeros(4*n)
            row[2*left+axis], row[2*right+axis] = 1., -1.
            rows.append(row)
            bounds.append(gap - space)
    fixed = [(0., 0.) if f.uuid == anchor or f.uuid in locked else (None, None) for f in parts for _ in range(2)]
    result = linprog(np.r_[np.zeros(2*n), np.ones(2*n)], A_ub=rows, b_ub=bounds,
                     bounds=fixed + [(0., None)]*(2*n), method="highs")
    if not result.success or result.fun < .0001:
        raise ValueError("no distinct expanded pose with these locks")
    poses = {f.uuid: (f.x + result.x[2*i], f.y + result.x[2*i+1], f.rot, f.side)
             for i, f in enumerate(parts) if f.uuid != anchor and f.uuid not in locked}
    critical_write.stage(src, Path(dst).parent, Path(dst).stem)
    pcbnew_io.write_poses(str(src), str(dst), poses, allow_locked=True)


def reservoir(board, cells, shields=()):
    """Add local feed and return copper while retaining every routed branch and exit.

    A low-priority return fills the body envelope only on layers with a contact.
    Supply zones span the pads and traces on their side, leaving the switch tree
    unchanged. KiCad clips these zones around already reserved signal routes.
    """
    infos = [stage_info(board, cell) for cell in cells]
    layers = board.stackup.copper
    body = envelope(board, layers)
    returns = {i["gnd"] for i in infos} - {None, ""}
    switches = {i["sw"] for i in infos}
    feeds = {i[k] for i in infos for k in ("vin", "vout")} - returns - switches - {None, ""}
    zones = []
    priority = max([z.priority or 0 for z in board.zones] + [0])
    for net in [*sorted(returns - switches), *sorted(feeds)]:
        gap = net_clearance(board, net)
        for layer in layers:
            sites = [pad_poly(fp, p, layer) for fp in board.footprints for p in fp.pads
                     if p.net == net and escape._on(p, layer)]
            sites.extend(LineString([t.start, t.end]).buffer(t.width/2) for t in board.tracks
                         if t.net == net and t.layer == layer)
            sites.extend(Point(v.x, v.y).buffer(v.size/2) for v in board.vias if v.net == net)
            if not sites:
                continue
            # Only grow a feed between conductors, never from a lone via stub.
            if net in feeds and len(sites) < 2:
                continue
            shape = body if net in returns else unary_union(sites).convex_hull.buffer(gap).intersection(body)
            # Keep each foreign port's landing (spread's disk, radius max(w, track min), which also holds the turn of
            # a w wide track leaving it) clear by the clearance between both nets. Any smaller disconnected
            # fragments are unnecessary, retain only the main body.
            if shields:
                guard = [Point(p["x"], p["y"]).buffer(
                    max(gap, net_clearance(board, e["net"])) + max(p["w_mm"], board.rules.track_min))
                    for e in shields if e["net"] != net and (p := e["port"])["layer"] == layer]
                if guard:
                    shape = shape.difference(unary_union(guard))
            if shape.geom_type == "Polygon" and shape.area > 0:
                zones.append((net, layer, poly_to_rings(shape), "stage-reservoir", priority+len(zones)+1,
                              board.rules.track_min, {"clearance": gap}))
    return zones


def reinforce(board, targets, priority):
    """Clip extra copper to the current path. Avoid growing a switch-node plane."""
    zones = []
    for net, width in sorted(targets.items()):
        for layer in board.stackup.copper:
            lines = [LineString([t.start, t.end]) for t in board.tracks if t.net == net and t.layer == layer]
            if not lines:
                continue
            shape = unary_union(lines).buffer(width/2)
            for poly in getattr(shape, "geoms", [shape]):
                if poly.geom_type == "Polygon" and poly.area > 0:
                    zones.append((net, layer, poly_to_rings(poly), "stage-branch", priority+len(zones)+1,
                                  board.rules.track_min, {"clearance": net_clearance(board, net)}))
    return zones


def overlaid(src, dst, cells, full, checks, exits, *, protect=False, targets=None, approach=None):
    """Recheck the *new* refill even though all tracks and holes are identical."""
    base = load(str(src))
    zones = reservoir(base, cells, exits if protect else ())
    if targets:
        priority = max([z.priority or 0 for z in base.zones]+[0])
        zones.extend(reinforce(base, targets, priority+len(zones)))
    if not zones:
        raise ValueError("no feed or return copper to expand")
    critical_write.stage(src, dst.parent, dst.stem)
    with critical_write.seeded_uuids(critical_write.uuid_seed(Path(src).read_bytes().hex(), zones)):
        critical_write.append_items(dst, dst, zones=zones)
    report = dst.with_suffix(".interface-drc.json")
    verdict = drc.summary(drc.run(dst, report))
    if verdict["errors"] or verdict["unconnected"]:
        raise ValueError(f"expanded copper refill failed {verdict}")
    board = load(str(dst))
    contract = checks.contract(full, cells)
    contract.check(board)
    if Counter(e["net"] for e in exits) != Counter(contract.external):
        raise ValueError("expanded copper exit contract mismatch")
    return movable_ports(dst, cells, full, checks, exits, approach=approach)


def faces(port, center, hint):
    """The requested half of the stage, independent of the landing's copper layer."""
    return (port["x"]-center[0])*hint[0] + (port["y"]-center[1])*hint[1] > 0


def movable_ports(dst, cells, full, checks, exits, *, approach=None, relocate=(), bypass=(), driven_layers=False, copper_limit=None):
    """Keep the net and ampacity fixed, release a blocked endpoint after each refill.

    Seed the frontier with the routed tree on every layer, never a floating fill.
    Try the least additional copper that gets beyond the existing copper envelope.
    Tracks and holes are hard obstacles. Fills can yield to the new route, at a
    cost proportional to the width cut. Recheck the entire interface together.
    Raises WalledPorts where no way out is found, RelocationDRC where the relocated board fails KiCad's DRC;
    on either (and any other failure) `dst` is left as it was.
    """
    from collections import defaultdict
    from .copper import _track_geom
    board = load(str(dst))
    fills = checks.fills(dst)
    try:
        interface._verify_ports(dst, exits, fills=fills)
        if not relocate:
            return board, fills
        blocked = set(relocate)
    except interface.WalledPorts as exc:
        blocked = exc.nets | set(relocate)
    layers = board.stackup.copper
    connected = {}
    currents, widths = {}, {}
    for rec in exits:
        net = rec["net"]
        if net not in blocked:
            continue
        port = rec["port"]
        widths[net] = port["w_mm"]
        currents[net] = port.get("current_A")
        seeds = defaultdict(list)
        for fp in board.footprints:
            for pad in fp.pads:
                pin = f"{fp.ref}.{pad.number}"
                if pad.net == net and (net not in bypass or pin in bypass[net]):
                    for layer, g in escape.pad_start(fp, pad, layers).items():
                        seeds[layer].append(g)
        # A short path from an existing track can force the entire load
        # through one barrel. Retry from driven pads without adding vias.
        # A wide trace need not fit between the original pins. A previously
        # connected narrow neck can be reinforced after landing a trunk on
        # the same layer. The subsequent sheet solve must include the neck.
        if net not in bypass or driven_layers:
            for track in board.tracks:
                if track.net == net and (net not in bypass or track.layer in seeds):
                    seeds[track.layer].append(_track_geom(track))
        connected[net] = {l:unary_union(gs) for l,gs in seeds.items()}
    body = envelope(board, layers)
    items = [body, *(_track_geom(t) for t in board.tracks)]
    items.extend(g for by_layer in fills.values() for polys in by_layer.values() for g in polys)
    region = unary_union(items).convex_hull
    info = dict(stage_info(board, cells[0]), fps=board.footprints, nets=[])
    contract = checks.contract(full, cells)
    # a lane through a fill costs the copper it cuts from it (escape.channels' copper_price)
    prices = {n: {l: [unary_union(gs)] for l, gs in by_layer.items()} for n, by_layer in fills.items()}
    extra = escape.channels(board, info, region, grid=None, joint=True, connected=connected,   # pitch from the rules
                            currents=currents, min_widths=widths, allow_vip=contract.allow_vip,
                            approach=approach, copper_price=prices, shared_perimeter=not relocate, planar=bypass,
                            copper_limit=copper_limit)
    changes = {e["net"]:e for e in extra["nets"] if e.get("port") and not e["walled"]}
    if changes.keys() != blocked:
        raise interface.WalledPorts(blocked)
    # Do not trade away an already useful approach to add copper. The
    # guarded fallback can carve back a pour if relocation loses that side.
    if approach:
        center = body.centroid.coords[0]
        for old in exits:
            net = old["net"]
            hint = approach.get(net)
            if net in changes and hint and faces(old["port"], center, hint):
                if not faces(changes[net]["port"], center, hint):
                    raise interface.WalledPorts([net])
    split_ports(extra)
    dst = Path(dst)
    report = dst.with_suffix(".interface-drc.json")
    # the relocation is a trial: on any failure `dst` and its DRC report are put back as they were
    kept = {f: f.read_bytes() for f in (dst, report) if f.exists()}
    try:
        with critical_write.seeded_uuids(critical_write.uuid_seed(kept[dst].hex(), extra)):
            interface._write_channels(dst, extra)
            options = {} if copper_limit is None else {"copper_limit": copper_limit}
            landings = spread(board, extra, [], region, **options)
            critical_write.append_items(dst, dst, zones=landings)
        verdict = drc.summary(drc.run(dst, report))
        if verdict["errors"] or verdict["unconnected"]:
            raise RelocationDRC(blocked, verdict)
        board = load(str(dst))
        contract.check(board)
        fills = checks.fills(dst)
        updated = []
        for old in exits:
            change = changes.get(old["net"])
            if change is None:
                updated.append(old)
                continue
            new = dict(old, previous_port=old["port"], port=change["port"], w_mm=change["w_mm"])
            for key in ("length_mm", "vias"):
                new[key] = old.get(key, 0) + change[key]
            updated.append(new)
        interface._verify_ports(dst, updated, fills=fills)
    except BaseException:
        if report.exists():
            report.replace(dst.with_suffix(".relocate-drc.json"))      # the failed trial's, for diagnosis
        for f, data in kept.items():
            f.write_bytes(data)
        raise
    exits[:] = updated
    return board, fills


class RelocationDRC(ValueError):
    """Relocated ports were laid, but KiCad's refill and DRC of the result failed: not walled ports (a way out was
    found), a board the relocation would have broken. movable_ports leaves the board as it was."""

    def __init__(self, nets, verdict):
        self.nets = frozenset(nets)
        self.verdict = verdict
        super().__init__(f"relocated ports {', '.join(sorted(self.nets))} failed KiCad refill and DRC ({verdict})")
