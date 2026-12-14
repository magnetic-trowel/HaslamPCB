# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reserve and verify a grouped stage's external connections on its actual copper."""
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import shutil

from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from haslam import settings as _settings
from haslam.board import transform
from haslam.board.kicad_file import load
from haslam.board.model import poly_to_rings
from haslam.route import critical_write, drc
from haslam.route.critical_recheck import RoutedBoard, fills_of, pad_poly

from . import alone, escape
from .copper import _track_geom, net_clearance, stage_info


class InterfaceChecks:
    """Reuse KiCad results within a converter search, for identical board and project inputs."""

    def __init__(self):
        self._original = None
        self._cores = {}
        self._fills = {}
        self._repairs = {}

    def contract(self, full, cells):
        """Keep the original circuit alive throughout one search, independent of the extracted board."""
        if self._original is not full:
            from haslam.circuit.brief import build
            self._cells = {c["id"]: c for c in build(full, facts=False)["structures"]
                           if c["kind"] == "commutation_cell"}
            self._original = full
        ids = {c["id"] for c in cells}
        if ids - self._cells.keys():
            raise ValueError(f"unrecognized source cells: {sorted(ids - self._cells.keys())}")
        return Contract(full, {fp.uuid for cid in ids for fp in stage_info(full, self._cells[cid])["fps"]})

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

    def repair_core(self, board, report, before, inputs):
        """Share an identical pre-exit repair across approach and pour policies.

        Only the core before any policy-dependent edits is reusable. Every
        assembled variant is checked again after adding the actual exits.
        """
        key = (inputs, hashlib.sha256(board.read_bytes()).hexdigest())
        if key not in self._repairs:
            with critical_write.seeded_uuids(critical_write.uuid_seed("repair", key[1])):
                verdict = _reconnect(board, report, before)
            self._repairs[key] = board.read_bytes(), json.loads(report.read_text()), verdict
            return verdict
        copper, cached, verdict = self._repairs[key]
        board.write_bytes(copper)
        report.write_text(json.dumps(dict(cached, source=board.name), indent=2))
        return dict(verdict)

    def fills(self, board):
        key = self._key(board)
        if key not in self._fills:
            self._fills[key] = fills_of(str(board))
        return self._fills[key]


class CoreFailure(ValueError):
    """No downstream port direction, corridor or pour policy can fix this core."""


def check_references(footprints, members):
    """A reference-keyed pose cannot distinguish duplicate references.

    Check the source as well as the isolated board. A same-named part outside
    the group is just as ambiguous to the whole-board importer.
    """
    counts = Counter(f.ref for f in footprints)
    if duplicate := sorted({ref for ref in members if counts[ref] != 1}):
        raise ValueError(f"missing or nonunique source references: {duplicate}")


class Contract:
    """Immutable electrical requirements of a group before extraction or pose changes."""

    def __init__(self, full, members):
        from .assembly import permissions
        self.allow_vip = permissions(full)
        self.baseline = full     # vias the design already has are not the stage's to judge (assembly.check_board)
        self.parts = Counter((f.uuid, f.ref) for f in full.footprints if f.uuid in members)
        self.pads = self._pads(f for f in full.footprints if f.uuid in members)
        outside = {p.net for f in full.footprints if f.uuid not in members for p in f.pads if p.net}
        self.external = outside & {key[-1] for key in self.pads}

    @staticmethod
    def _pads(fps):
        # Duplicate pad numbers (including exposed pads) are distinct physical terminals.
        return Counter((f.uuid, p.uuid, p.number, p.net) for f in fps for p in f.pads)

    def check(self, board):
        actual = Counter((f.uuid, f.ref) for f in board.footprints)
        if actual != self.parts:
            raise ValueError(f"stage membership differs from original circuit, "
                             f"missing {sorted(r for _, r in self.parts - actual)}, "
                             f"unexpected {sorted(r for _, r in actual - self.parts)}")
        if self._pads(board.footprints) != self.pads:
            raise ValueError("stage pad identity, multiplicity or net differs from original circuit")
        from .assembly import check_board
        if bad := check_board(board, self.allow_vip, self.baseline, complete=False):
            raise ValueError(f"unauthorized via-in-pad on stage copper: {bad[:6]}")


def reserve(src, dst, cells, full, currents=None, victims=(), grid=0.1, yield_fill=False, reroute=False,
            protect=True, planned=None, price_copper=False, shared_perimeter=False, approach=None, *, checks=None):
    """Add routes to the module boundary without spending the tested stage copper.

    yield_fill: the stage's fills yield to the lanes (KiCad refills around them), except, with `protect`, inside
    each cell's hot loop and switch-node tree (escape.priced_area), which stay obstacles."""
    src, dst = Path(src), Path(dst)
    checks = checks if checks is not None else InterfaceChecks()
    critical_write.stage(src, dst.parent, dst.stem)
    b = load(str(dst))
    contract = checks.contract(full, cells)
    contract.check(b)
    infos = [stage_info(b, c) for c in cells]
    member_ids = {fp.uuid for info in infos for fp in info["fps"]}
    refs = {fp.ref for fp in b.footprints if fp.uuid in member_ids}
    if refs != {fp.ref for fp in b.footprints}:
        raise ValueError("interface reservation needs an isolated stage board")
    external = contract.external
    inputs = checks._key(dst) if reroute else None
    before = checks.core_drc(dst, dst.with_suffix(".core-drc.json"))
    if planned and (planned.get("tracks") or planned.get("vias")) and not before["errors"] and before["unconnected"]:
        # Earlier synthesis trials reserve room for channels. Materialize those tracks before checking the
        # complete core. A disconnected core cannot be treated as a source of already connected copper.
        # These routes precede any policy-specific choice. Give them stable identities
        # so that the refill cache can recognize genuinely identical KiCad inputs.
        with critical_write.seeded_uuids(critical_write.uuid_seed(Path(src).read_bytes().hex(), planned)):
            _write_channels(dst, planned)
        before = checks.core_drc(dst, dst.with_suffix(".core-drc.json"))
        b = load(str(dst))
    if reroute and not before["errors"] and before["unconnected"]:
        before = checks.repair_core(dst, dst.with_suffix(".core-drc.json"), before, inputs)
        b = load(str(dst))
    if before["errors"] or before["unconnected"]:
        error = CoreFailure if reroute or before["errors"] else ValueError
        raise error(f"stage core must be connected and DRC-clean before reserving exits ({before})")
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
    # the stage's extent; an exit lies beyond it by the lane's clearance and half width (escape.channels)
    region = unary_union(items).convex_hull
    alone.set_outline(dst, region.buffer(outline_margin(b, connected, currents, grid)).bounds)
    b = load(str(dst))
    info = dict(infos[0], fps=b.footprints, nets=sorted({net for i in infos for net in i["nets"]}))
    obstacles = fills
    if yield_fill:
        hot = [g for i in infos if (g := escape.priced_area(b, i, region, grid)) is not None] if protect else []
        protected = unary_union(hot) if hot else None
        obstacles = {net: {layer: [g.intersection(protected) for g in polygons if g.intersects(protected)]
                           for layer, polygons in layers.items()} for net, layers in fills.items()} if protected else {}
    costs = loops = None
    if price_copper:
        # the stage's own pours: a lane through one costs the copper it cuts (escape.channels' currency); every
        # cell's hot loop and switch node is taken only where there is no other way (priced_area, PST4)
        loops = [g for i in infos if (g := escape.priced_area(b, i, region, grid)) is not None]
        loops = unary_union(loops) if loops else None
        costs = {net: {layer: [unary_union(polys)] for layer, polys in layers.items()}
                 for net, layers in fills.items() if net in info["nets"]}
    channels = escape.channels(b, info, region, fills=obstacles, grid=grid, connected=connected, removed=movable,
                               currents=currents, victims=victims, price_nets=switch,
                               soft=info["nets"], copper_price=costs, priced=loops, shared_perimeter=shared_perimeter,
                               approach=approach, allow_vip=contract.allow_vip)
    dst.with_suffix(".channels.json").write_text(json.dumps(channels, indent=1))
    missing = sorted(external - {e["net"] for e in channels["nets"] if e.get("port")})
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
    contract.check(load(str(dst)))
    from .wire import movable_ports
    movable_ports(dst, cells, full, checks, channels["nets"], approach=approach)
    return channels


def outline_margin(board, nets, currents=None, grid=0.05, min_widths=None):
    """Room an isolated stage board's outline leaves around the stage's extent so that it never limits a lane search:
    a channels window with its shared perimeter (escape.window_margin) for the reserved lanes, and one more around
    the copper they leave for a relocation of their ports (wire.movable_ports searches from there, at its own raster
    pitch), plus the board's edge clearance."""
    lanes = escape.window_margin(board, nets, currents, grid, min_widths)
    pitch = max([escape.raster_pitch(board, [n]) for n in nets] or [escape.raster_pitch(board, ())])  # its coarsest
    relocation = escape.window_margin(board, nets, currents, pitch, min_widths)
    return lanes + relocation + float(getattr(board.rules, "edge_clearance", 0.0) or 0.0)


def _write_channels(board, channels):
    critical_write.append_items(board, board,
                                tracks=[(*t, critical_write.new_uuid(), False) for t in channels.get("tracks", [])],
                                vias=[(*v, critical_write.new_uuid(), False) for v in channels.get("vias", [])])


class WalledPorts(ValueError):
    """A connected tree can still need another approach after the pours move."""

    def __init__(self, nets):
        self.nets = frozenset(nets)
        super().__init__(f"stage ports walled after refill: {', '.join(sorted(nets))}")


def port_load(port):
    """The maximum independent path demand, even if the board plan is clipped."""
    return max(abs(port.get("current_A") or 0.), abs(port.get("design_current_A") or 0.))


def approach_widths(board, net, port):
    """A virtual continuation must obey the destination layer too."""
    layers = board.stackup.copper
    floors, _ = escape.layer_floors(board, [net], layers)
    return {l: max(port["w_mm"], floors[net, l], escape._current_width(board, port_load(port), l))
            for l in layers}


def landing_supports(board, net, port):
    """Require physical track copper at the declared width on the promised layer."""
    layer, width = port["layer"], port["w_mm"]
    xy = port["x"], port["y"]
    current_min = escape._current_width(board, port_load(port), layer)
    return width + .0002 >= current_min and any(
        t.net == net and t.layer == layer and t.width + .0002 >= max(width, current_min)
        and min(math.dist(xy, t.start), math.dist(xy, t.end)) <= .0002 for t in board.tracks)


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
        if not landing_supports(b, net, port):
            walled.append(net)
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
        from haslam.route.critical_modules import DT_MAX_K
        from haslam.route.critical_physics import via_current
        widths = approach_widths(b, net, port)
        via = (size, drill)
        if port_load(port) > via_current(drill, dT=DT_MAX_K):
            # This reach graph can only demonstrate one barrel per transition.
            via = None
        reached = escape.reach(obstacles, {layer: origin.buffer(0.04)}, widths, window, via=via,
                               grid=0.05, bounds=limits, hole_clearance=b.rules.hole_clearance or 0.)
        outside_by_layer = {l: window.difference(footprint.buffer(w/2 + net_clearance(b, net)))
                            for l, w in widths.items()}
        if not escape.reaches(reached, outside_by_layer):
            walled.append(net)
    if missing:
        raise ValueError(f"stage ports disconnected after refill: {', '.join(missing)}")
    if walled:
        raise WalledPorts(walled)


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


def recover_copper(core, closed, dst, cells, channels, currents, *, checks=None, full=None, approach=None):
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
        # the hot loop: the hull of its terminal pads' copper
        hull = unary_union([pad_poly(fp, p, layer) for fp, p in i["terms"] if escape._on(p, layer)]).convex_hull
        hot[layer].append(hull)
        if len(layers) > 2 and i["gnd"]:
            # its image return on the reference plane spreads about the dielectric height h beyond the loop's
            # projection (the image current density falls as 1 / (1 + (x/h)^2))
            reference = layers[1] if layer == layers[0] else layers[-2]
            returns[i["gnd"], reference].append(hull.buffer(escape.layer_height(b, layer)))
        feeds.update(p.net for _, p in i["terms"] if p.net in (i["vin"], i["vout"]) and p.net)

    zones = []
    bounds = unary_union(b.outline).buffer(-float(getattr(b.rules, "edge_clearance", 0) or 0))
    min_width = b.rules.track_min        # the zone's minimum width: the board's, as wire.spread's zones

    def add(net, layer, geom, purpose, priority=0):
        geom = geom.intersection(bounds)
        for p in getattr(geom, "geoms", [geom]):
            # a piece narrower everywhere than the minimum width would not fill
            if p.geom_type == "Polygon" and not p.buffer(-min_width / 2).is_empty:
                zones.append((net, layer, poly_to_rings(p), f"haslam-interface:{purpose}:{layer}", priority,
                              min_width, {"clearance": net_clearance(b, net)}))

    for (net, layer), geoms in sorted(returns.items()):
        add(net, layer, unary_union(geoms).convex_hull, "return")
    loop_area = unary_union([p for geoms in hot.values() for p in geoms]).convex_hull
    for net in sorted(feeds):
        target = {layer: escape.lane_width(b, net, currents.get(net), layer) for layer in layers}
        spread = {layer: w / 2 for layer, w in target.items()}     # a band of the lane width its current needs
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
    if full is None:
        _verify_ports(dst, channels["nets"], fills=None if checks is None else checks.fills(dst))
    else:
        from .wire import movable_ports
        checks = checks or InterfaceChecks()
        checks.contract(full, cells).check(load(str(dst)))
        movable_ports(dst, cells, full, checks, channels["nets"], approach=approach)
    return report


def _reconnect(board, report, best):
    """Restore any connections displaced by the reserved lanes without ripping them up."""
    from haslam.board import pcbnew_io
    from haslam.route import bridge, constraints, lastmile

    trial = board.with_suffix(".repair.kicad_pcb")
    for suffix in (".kicad_pro", ".kicad_dru"):
        src = board.with_suffix(suffix)
        if src.exists():
            shutil.copy2(src, trial.with_suffix(suffix))
    while best["unconnected"]:
        dsn = pcbnew_io.export_dsn(board, board.with_suffix(".interface.dsn"), fill_zones=True)
        fills = dsn.pop("repair_fills")
        plan = constraints.plan(dsn, board, _settings.merge("bridge", bridge.DEFAULT_OPTS, dict(neckdown=True)))
        result = lastmile.close(board, dsn, plan, fills, trial, rip=False)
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
