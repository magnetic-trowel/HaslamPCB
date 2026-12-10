# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reserve and verify a grouped stage's external connections on its actual copper."""
from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
import shutil

from shapely.geometry import LineString, MultiPoint, Point
from shapely.ops import unary_union

from haslam.board import transform
from haslam.board.kicad_file import load
from haslam.board.model import poly_to_rings
from haslam.route import critical_write, drc
from haslam.route.critical_recheck import RoutedBoard, fills_of

from . import alone, escape
from .copper import _track_geom, net_clearance, stage_info


class InterfaceChecks:
    """Reuse KiCad results within a converter search, for identical board and project inputs."""

    def __init__(self):
        self._cores = {}
        self._fills = {}

    @staticmethod
    def _key(board):
        from haslam.route.stepcache import kicad_inputs

        # Include project and library inputs, even when the board was copied to another work directory.
        board = Path(board)
        inputs = [*kicad_inputs(board), board.with_suffix(".kicad_prl"), board.parent / "sym-lib-table"]
        # Relative library references resolve in the project's directory.
        parent = board.parent.resolve() if any((board.parent / name).is_file()
                                                for name in ("fp-lib-table", "sym-lib-table")) else None
        return (parent, *(hashlib.sha256(p.read_bytes()).digest() if p.is_file() else None for p in inputs))

    def core_drc(self, board, report):
        from haslam import budget

        if budget.work_mode():
            drc.canonical_copper_order(board)
        key = self._key(board)
        if key not in self._cores:
            self._cores[key] = drc.run(board, report)
        else:
            cached = dict(self._cores[key])
            if cached.get("source"):
                cached["source"] = Path(board).name
            Path(report).write_text(json.dumps(cached, indent=2))
        return drc.summary(self._cores[key])

    def fills(self, board):
        key = self._key(board)
        if key not in self._fills:
            self._fills[key] = fills_of(str(board))
        return self._fills[key]


def reserve(src, dst, cells, full, currents=None, victims=(), grid=0.1, yield_fill=False, reroute=False,
            protect=0.75, planned=None, price_copper=False, shared_perimeter=False, approach=None, *, checks=None):
    """Add routes to the module boundary without spending the tested stage copper."""
    src, dst = Path(src), Path(dst)
    checks = checks if checks is not None else InterfaceChecks()
    critical_write.stage(src, dst.parent, dst.stem)
    b = load(str(dst))
    infos = [stage_info(b, c) for c in cells]
    member_ids = {fp.uuid for info in infos for fp in info["fps"]}
    refs = {fp.ref for fp in b.footprints if fp.uuid in member_ids}
    if refs != {fp.ref for fp in b.footprints}:
        raise ValueError("interface reservation needs an isolated stage board")
    external = {p.net for fp in full.footprints if fp.ref not in refs for p in fp.pads if p.net}
    before = checks.core_drc(dst, dst.with_suffix(".core-drc.json"))
    if planned and not before["errors"] and before["unconnected"]:
        # Earlier synthesis trials reserve room for channels. Materialize those tracks before checking the
        # complete core. A disconnected core cannot be treated as a source of already connected copper.
        _write_channels(dst, planned)
        before = drc.summary(drc.run(dst, dst.with_suffix(".core-drc.json")))
        b = load(str(dst))
    if reroute and not before["errors"] and before["unconnected"]:
        before = _reconnect(dst, dst.with_suffix(".core-drc.json"), before)
        b = load(str(dst))
    if before["errors"] or before["unconnected"]:
        raise ValueError(f"stage core must be connected and DRC-clean before reserving exits ({before})")
    fills = checks.fills(dst)
    switch = {i["sw"] for i in infos}
    movable = set()
    if reroute:
        movable = {t.uuid for t in b.tracks if t.net not in switch}
        movable.update(v.uuid for v in b.vias if v.net not in switch)
    items = [g for by_layer in fills.values() for polys in by_layer.values() for g in polys]
    items.extend(_track_geom(t) for t in b.tracks)
    items.extend(Point(v.x, v.y).buffer(v.size / 2) for v in b.vias)
    items.extend(transform.place_geom(p, fp.x, fp.y, fp.rot, fp.side) for fp in b.footprints
                 for p in fp.courtyard + fp.courtyard_back + fp.body)
    el = RoutedBoard(b, fills, brief={})
    connected = {}
    for net in sorted(external):
        pads = el.pads(net)
        if not pads:
            continue
        per = defaultdict(list)
        for fp, pad, poly in pads:
            items.append(poly)
            for layer, geom in escape.pad_start(fp, pad, el.cu).items():
                per[layer].append(geom)
        for track in b.tracks:
            if track.net == net and track.uuid not in movable:
                per[track.layer].append(_track_geom(track))
        for v in b.vias:
            if v.net == net and v.uuid not in movable:
                for layer in el.cu if v.type == "through" else v.layers:
                    per[layer].append(Point(v.x, v.y).buffer(v.size / 2))
        for layer, polys in fills.get(net, {}).items():
            per[layer].extend(polys)
        connected[net] = {layer: unary_union(geoms) for layer, geoms in per.items()}
    region = unary_union(items).convex_hull.buffer(0.35)
    room = max((escape.lane_width(b, net, (currents or {}).get(net), layer) + net_clearance(b, net)
                for net in connected for layer in el.cu), default=0)
    alone.set_outline(dst, region.buffer(max(4, room + 2)).bounds)
    b = load(str(dst))
    info = dict(infos[0], fps=b.footprints, nets=sorted({net for i in infos for net in i["nets"]}))
    obstacles = fills
    if yield_fill:
        protected = unary_union([MultiPoint([(p.x, p.y) for _, p in i["terms"]]).convex_hull.buffer(protect)
                                 for i in infos]) if protect is not None else None
        obstacles = {net: {layer: [g.intersection(protected) for g in polygons if g.intersects(protected)]
                           for layer, polygons in layers.items()} for net, layers in fills.items()} if protected else {}
    costs = None
    if price_copper:
        loop_area = unary_union([g for i in infos
                                 if (g := escape.priced_area(b, i, region, grid)) is not None]).buffer(0.5)
        costs = {net: {layer: [(unary_union(polys), 2.0), (unary_union(polys).intersection(loop_area), 12.0)]
                       for layer, polys in layers.items()} for net, layers in fills.items() if net in info["nets"]}
    channels = escape.channels(b, info, region, fills=obstacles, grid=grid, connected=connected, removed=movable,
                               currents=currents, victims=victims, price_nets=switch,
                               soft=info["nets"], copper_price=costs, shared_perimeter=shared_perimeter,
                               approach=approach)
    dst.with_suffix(".channels.json").write_text(json.dumps(channels, indent=1))
    missing = sorted(set(connected) - {e["net"] for e in channels["nets"] if e.get("port")})
    if missing:
        raise ValueError(f"stage interface has no reserved exit for {', '.join(missing)}")
    if movable:
        critical_write.edit(dst, dst, remove=_conflicts(b, channels, movable))
    _write_channels(dst, channels)
    report = dst.with_suffix(".interface-drc.json")
    after = drc.summary(drc.run(dst, report))
    if reroute and not after["errors"] and after["unconnected"]:
        after = _reconnect(dst, report, after)
    if after["errors"] or after["unconnected"]:
        raise ValueError(f"stage interface failed KiCad refill and DRC ({after})")
    _verify_ports(dst, channels["nets"], fills=checks.fills(dst))
    return channels


def _write_channels(board, channels):
    critical_write.append_items(board, board,
                                tracks=[(*t, critical_write.new_uuid(), False) for t in channels.get("tracks", [])],
                                vias=[(*v, critical_write.new_uuid(), False) for v in channels.get("vias", [])])


def _verify_ports(board, ports, *, fills=None):
    """Check connectivity to the actual trace/via endpoint, including every external pad of its net."""
    b = load(str(board))
    if fills is None:
        fills = fills_of(str(board))
    routed = RoutedBoard(b, fills, brief={})
    items = [g for layers in fills.values() for polys in layers.values() for g in polys]
    items.extend(_track_geom(t) for t in b.tracks)
    items.extend(Point(v.x, v.y).buffer(v.size / 2) for v in b.vias)
    items.extend(geom for net in {p.net for fp in b.footprints for p in fp.pads if p.net}
                 for _, _, geom in routed.pads(net))
    footprint = unary_union(items).convex_hull
    window = unary_union(b.outline)
    limits = escape.inside(b, window)
    missing, walled = [], []
    for row in ports:
        net, port = row["net"], row["port"]
        g = routed.graph(net)
        pads = {k for items in g.pad_node.values() for k in items}
        xy = (port["x"], port["y"])
        layer = port["layer"]
        nodes = {i for i, (_, layers, x, y, _) in enumerate(g.nodes)
                 if layer in layers and math.dist(xy, (x, y)) <= 0.0002}
        if not pads or not any(nodes & component and pads <= component for component in g.components()):
            missing.append(net)
            continue
        width = port["w_mm"]
        outside = window.difference(footprint.buffer(width / 2 + net_clearance(b, net)))
        origin = Point(*xy)
        obstacles = escape.obstacles(b, fills, net, window)
        blocked = unary_union([geom.buffer(clearance + width / 2) for kind, _, clearance, geom in obstacles[layer]
                               if kind != "via_keepout"])
        corridors = limits.buffer(-width / 2).difference(blocked)
        if any(p.distance(origin) <= 0.0002 and p.intersects(outside)
               for p in getattr(corridors, "geoms", [corridors])):
            continue
        _, size, drill = escape._spec(b, net)
        reached = escape.reach(obstacles, {layer: origin.buffer(0.04)}, width, window, via=(size, drill),
                               grid=0.05, bounds=limits)
        if not escape.reaches(reached, outside):
            walled.append(net)
    if missing:
        raise ValueError(f"stage ports disconnected after refill: {', '.join(missing)}")
    if walled:
        raise ValueError(f"stage ports walled after refill: {', '.join(walled)}")


def _conflicts(board, channels, movable):
    cut = [(net, layer, LineString([a, z]).buffer(w / 2)) for net, layer, w, a, z in channels["tracks"]]
    cut.extend((net, None, Point(x, y).buffer(size / 2)) for net, x, y, size, _ in channels["vias"])

    def hits(net, layers, geom):
        return any(net != n and (layer is None or not layers or layer in layers)
                   and geom.distance(g) < max(net_clearance(board, net), net_clearance(board, n)) + 0.01
                   for n, layer, g in cut)

    tracks = {t.uuid for t in board.tracks if t.uuid in movable and hits(t.net, (t.layer,), _track_geom(t))}
    vias = {v.uuid for v in board.vias if v.uuid in movable
            and hits(v.net, None if v.type == "through" else v.layers, Point(v.x, v.y).buffer(v.size / 2))}
    return tracks | vias


def recover_copper(core, closed, dst, cells, channels, currents, *, checks=None):
    """Offer local rail spreading and a nearby return. Connectivity and loss still decide whether to keep it."""
    b = load(str(closed))
    original = {t.uuid for t in load(str(core)).tracks}
    layers = b.stackup.copper
    info = [stage_info(b, c) for c in cells]
    returns, hot = defaultdict(list), defaultdict(list)
    feeds = set()
    for i in info:
        if not i["terms"]:
            continue
        layer = i["layer"]
        hull = MultiPoint([(p.x, p.y) for _, p in i["terms"]]).convex_hull.buffer(1.25)
        hot[layer].append(hull)
        if len(layers) > 2 and i["gnd"]:
            reference = layers[1] if layer == layers[0] else layers[-2]
            returns[i["gnd"], reference].append(hull)
        feeds.update(p.net for _, p in i["terms"] if p.net in (i["vin"], i["vout"]) and p.net)

    zones = []
    bounds = unary_union(b.outline).buffer(-float(getattr(b.rules, "edge_clearance", 0) or 0))
    min_width = max(0.127, getattr(b.rules, "track_min", 0) or 0)

    def add(net, layer, geom, purpose, priority=0):
        geom = geom.intersection(bounds)
        for p in getattr(geom, "geoms", [geom]):
            if p.geom_type == "Polygon" and p.area > 0.02:
                zones.append((net, layer, poly_to_rings(p), f"haslam-interface:{purpose}:{layer}", priority,
                              min_width, {"clearance": max(net_clearance(b, net), 0.18)}))

    for (net, layer), geoms in sorted(returns.items()):
        add(net, layer, unary_union(geoms).convex_hull.buffer(0.55), "return")
    loop_area = unary_union([p for geoms in hot.values() for p in geoms]).convex_hull
    for net in sorted(feeds):
        target = {layer: escape.lane_width(b, net, currents.get(net), layer) for layer in layers}
        spread = {layer: max(0.75, w / 2) for layer, w in target.items()}
        sources = defaultdict(list)
        for t in b.tracks:
            if t.net == net and t.uuid not in original and t.width < target[t.layer]:
                sources[t.layer].append(_track_geom(t).buffer(spread[t.layer]))
        if not sources:
            continue
        for v in b.vias:
            if v.net == net:
                for layer in layers if v.type == "through" else v.layers:
                    sources[layer].append(Point(v.x, v.y).buffer(v.size / 2 + spread[layer]))
        for layer, geoms in sorted(sources.items()):
            geom = unary_union(geoms)
            if layer not in hot:
                geom = geom.difference(loop_area)
            add(net, layer, geom, "feed", int(layer not in hot))
    if not zones:
        raise ValueError("no local copper recovery candidate")

    dst = Path(dst)
    critical_write.stage(closed, dst.parent, dst.stem)
    critical_write.append_items(dst, dst, zones=zones)
    report = dst.with_suffix(".interface-drc.json")
    verdict = drc.summary(drc.run(dst, report))
    if verdict["errors"] or verdict["unconnected"]:
        raise ValueError(f"local copper recovery failed KiCad refill and DRC ({verdict})")
    _verify_ports(dst, channels["nets"], fills=None if checks is None else checks.fills(dst))
    return report


def _reconnect(board, report, best):
    """Restore any connections displaced by the reserved lanes without ripping them up."""
    from haslam import budget
    from haslam.board import pcbnew_io
    from haslam.route import bridge, constraints, lastmile

    trial = board.with_suffix(".repair.kicad_pcb")
    for suffix in (".kicad_pro", ".kicad_dru"):
        src = board.with_suffix(suffix)
        if src.exists():
            shutil.copy2(src, trial.with_suffix(suffix))
    deadline = budget.now() + 100
    while best["unconnected"] and budget.now() < deadline:
        dsn = pcbnew_io.export_dsn(board, board.with_suffix(".interface.dsn"), fill_zones=True)
        fills = dsn.pop("repair_fills")
        plan = constraints.plan(dsn, board, dict(bridge.DEFAULT_OPTS, neckdown=True))
        result = lastmile.close(board, dsn, plan, fills, trial, rip=False, deadline=deadline)
        if not result["joined"]:
            break
        trial_report = trial.with_suffix(".drc.json")
        verdict = drc.summary(drc.run(trial, trial_report))
        if verdict["errors"] or verdict["unconnected"] >= best["unconnected"]:
            break
        shutil.copy2(trial, board)
        shutil.copy2(trial_report, report)
        best = verdict
    return best
