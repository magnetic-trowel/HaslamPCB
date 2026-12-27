# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Additive thermal relief trial on a host with held power copper.

Try centered spokes first, then off-center pad exits where the normal
ray cannot reach copper. If a spoke ends on an isolated piece, try a
through-stitch into existing same-net fill. KiCad judges each pass.
"""
from collections import Counter
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import shapely as sh

from haslam.board import pcbnew_io
from haslam.board.kicad_file import load
from haslam.budget import now
from haslam.intent.facts import for_board
from . import constraints as C, critical_space, critical_write as W, drc, pour_stitch, repair
from .critical import intent_opts
from .host_close import core_zones, lost_core, open_counts


def _hazards(report):
    # Keep the identity of both items, including the particular GND pad.
    # KiCad can report the pair in either order.
    return Counter((v["severity"], v["type"], v.get("description"),
                    tuple(sorted(i.get("uuid") or str(i.get("pos")) for i in v.get("items", ()))))
                   for v in report["violations"] if v["severity"] in ("error", "warning"))


def _improved(before, after, *, partial=False):
    return ((partial or not open_counts(before)) and open_counts(after) <= open_counts(before) and
            len(drc.errors(after)) < len(drc.errors(before)) and _hazards(after) <= _hazards(before))


def _thermal(report, info, fills):
    pads = {p["uuid"]: p for p in info["pads"]}
    zones = {z["uuid"]: z for z in fills if not (z.get("name") or "").startswith("haslam-pst:")}
    for v in drc.errors(report):
        if v["type"] != "starved_thermal":
            continue
        ids = [i.get("uuid") for i in v.get("items", ())]
        pad = next((pads[u] for u in ids if u in pads), None)
        zone = next((zones[u] for u in ids if u in zones), None)
        match = repair._DRC_LAYER.search(v["description"])
        layer = match.group(1).strip() if match else None
        if not pad or not zone or not pad.get("net") or zone["net"] != pad["net"]:
            continue
        if layer not in zone["layers"]:
            continue
        cop = C._pad_shapes(pad)[1].get(layer)
        if cop is not None and not cop.is_empty:
            yield pad, zone, layer, cop, v["description"]


def _zone_rules(zone, layer, cop, info):
    # pcbnew's zone-fills export carries UUIDs. The rules export uses
    # names and outlines. Do not guess between differing matching rules.
    choices = {(z.get("spoke_width"), z.get("thermal_gap"), z.get("min_thickness"))
               for z in info["zones"] if z.get("net") == zone["net"] and
               z.get("name") == zone.get("name") and layer in z["layers"] and
               z.get("priority", 0) == zone.get("priority", 0) and
               any(g is not None and g.intersects(cop) for g in map(C._poly, z["rings"]))}
    return next(iter(choices)) if len(choices) == 1 else (None, None, None)


def _permitted(width, limits, need, web, opts, net):
    lower, _, upper = limits
    return (width and width >= max(lower or 0., need or 0., web or 0.,
                                   (opts.get("width_min_mm") or {}).get(net) or 0.)
            and all(width <= top for top in (upper, (opts.get("width_max_mm") or {}).get(net))
                    if top is not None))


def _offsets(cop, fill, width, gap, web):
    """Straight connections between a full-width pad landing and a real fill web.

    A pour neck can be narrower than a manual spoke. Its center must still
    accommodate the minimum web, and the track must span the relief gap.
    """
    if not gap or not web or gap <= 0 or web <= 0:
        return
    tol = critical_space.TOL
    land = cop.buffer(-width/2 - tol)
    if land.is_empty:
        return
    reach = cop.area**.5 + gap + 2.0  # same local search as repair.spoke_tracks
    core = fill.buffer(-web/2 - tol).difference(cop.buffer(gap))
    starts = sorted(set(map(tuple, sh.get_coordinates(land.simplify(tol)))))
    for piece in sh.get_parts(core):
        if piece.is_empty or piece.distance(cop) > reach:
            continue
        ends = sorted(set(map(tuple, sh.get_coordinates(piece.simplify(tol)))))
        for start in starts:
            near = sh.get_coordinates(sh.shortest_line(sh.Point(start), piece))[-1]
            for end in (near, *ends):
                a, b = (tuple(round(float(v), 6) for v in pt) for pt in (start, end))
                if sh.LineString([a, b]).length <= reach:
                    yield dict(a=a, b=b)


def _connected_copper(board, fills, net, layer, pad):
    """Same-net copper already reachable from this pad before adding a spoke.

    Only cross layers through existing through barrels with positive annular
    overlap. Omit unsupported arcs and blind vias rather than infer a link.
    """
    from .critical_recheck import pad_poly
    layers = board.stackup.copper
    shapes = {face: [] for face in layers}
    for zone in fills:
        if zone["net"] == net:
            for face in layers:
                shapes[face].extend(C._poly(r) for r in zone["layers"].get(face, ()))
    for t in board.tracks:
        if t.net == net and not t.mid:
            shapes[t.layer].append(sh.LineString([t.start,t.end]).buffer(t.width/2))
    for fp in board.footprints:
        for p in fp.pads:
            if p.net == net:
                for face in layers:
                    if face in p.layers or "*.Cu" in p.layers:
                        shapes[face].append(pad_poly(fp,p,face))
    rings = []
    for v in board.vias:
        if v.net == net and v.type == "through" and v.size > v.drill > 0:
            point = sh.Point(v.x,v.y)
            rings.append(point.buffer(v.size/2).difference(point.buffer(v.drill/2)))
    pieces = []
    reached = set()
    for face, items in shapes.items():
        for piece in sh.get_parts(sh.union_all(items)):
            if face == layer and piece.intersection(pad).area > 0:
                reached.add(len(pieces))
            pieces.append((face, piece))
    # Rays ending on a separate polygon can still be parallel paths if
    # tracks or a stitched plane connect both ends without this addition.
    tree = sh.STRtree([p for _,p in pieces])
    groups = [{i for i in tree.query(ring) if pieces[i][1].intersection(ring).area > 0}
              for ring in rings]
    while True:
        count = len(reached)
        for group in groups:
            if group & reached:
                reached.update(group)
        if count == len(reached):
            return sh.union_all([p for i,(face,p) in enumerate(pieces) if face == layer and i in reached])


def _parallel_spoke(pad, fill, a, b, width, connected=None):
    """A spoke below trunk width must close an existing conductive path.

    During placement require a single fill island. A routed board can also
    prove continuity across islands through existing copper on other layers.
    A new feed still needs the rail's full width.
    """
    if not pad.covers(sh.Point(a).buffer(width / 2)):
        return False
    end = sh.Point(b)
    copper = sh.LineString([a, b]).buffer(width / 2)
    touched = [p for p in sh.get_parts(fill) if p.intersects(copper)]
    if not any(p.contains(end) for p in touched):
        return False
    if len(touched) == 1 and touched[0].intersection(pad).area > 0:
        return True
    return (connected is not None and any(p.intersection(pad).area > 0 for p in touched)
            and all(connected.covers(p.representative_point()) for p in touched))


def _spokes(report, info, fills, board, plan, sp, listing, stop, *, offset=False, held=False, routed=False):
    rough = None if offset else repair._Space({t["uuid"]: t for t in listing}, info, plan)
    tracks = []
    for pad, zone, layer, cop, description in _thermal(report, info, fills):
        if stop():
            break
        match = repair._SPOKES.search(description)
        if not match or int(match[1]) <= int(match[2]):
            continue
        net = zone["net"]
        width, gap, web = _zone_rules(zone, layer, cop, info)
        gap = pad.get("thermal_gap") or gap
        width = pad.get("spoke_width") or width
        need = C.pad_share_width(plan, pad, plan.current_nets.get(net))
        parallel = held and int(match[2]) > 0 and need and width and width < need
        if not _permitted(width, sp.width_limits(net, layer), None if parallel else need, web, sp.opts, net):
            continue
        fill = sh.union_all([C._poly(rs) for rs in zone["layers"][layer]])
        islands = fill
        existing = sh.union_all([fill] + [sh.LineString([t.start, t.end]).buffer(t.width/2)
                                         for t in board.tracks if t.layer == layer and t.net == net and not t.mid])
        if offset:
            if not gap or not web:
                continue
            # Keep repeated line differences local even on a board-wide pour.
            window = cop.envelope.buffer(cop.area**.5 + gap + 2.0 + width)
            fill, existing = fill.intersection(window), existing.intersection(window)
            choices = _offsets(cop, fill, width, gap, web)
        else:
            choices = repair.spoke_tracks(pad, zone, layer, 8, plan, rough, width=width)
        # The shortest ray is often the spoke already present. Prefer a
        # direction actually crossing a missing part of the relief gap.
        ranked = []
        for t in choices:
            if stop():
                return tracks
            line = sh.LineString([t["a"], t["b"]])
            outside = line.difference(cop)
            fresh = outside.difference(existing).length
            if offset:
                if outside.difference(fill).length + critical_space.TOL >= gap and fresh > critical_space.TOL:
                    ranked.append((line.length, -fresh, t["a"], t["b"]))
            elif fresh > critical_space.TOL:
                ranked.append((-fresh, line.length, t["a"], t["b"]))
        connected = None
        for _, _, a, b in sorted(ranked):
            if stop():
                return tracks
            if parallel and not _parallel_spoke(cop, islands, a, b, width):
                if not routed:
                    continue
                if connected is None:
                    connected = _connected_copper(board, fills, net, layer, cop)
                if not _parallel_spoke(cop, islands, a, b, width, connected):
                    continue
            if sp.track_violations(net, layer, width, a, b, first=True):
                continue
            sp.add_track(net, layer, width, tuple(a), tuple(b))
            tracks.append((net, layer, width, a, b, W.new_uuid(), False))
            break
    return tracks


def _site(region, net, size, drill, sp, stop, *, island=None):
    area = region.buffer(-size/2 - critical_space.TOL)
    if island is not None:
        # A narrow island can accept a via whose annulus extends past its
        # outline. Keep the full drill in copper and the entire opposite
        # annulus on the receiving plane. Check the complete barrel below.
        area = area.intersection(island.buffer(-drill/2 - critical_space.TOL))
    if area.is_empty:
        return None
    # Limit grid size even on long narrow islands. Select the point
    # furthest from both fill boundaries among the legal sites.
    x0, y0, x1, y1 = area.bounds
    step = max(min(size/4, area.area**.5/4), (x1-x0)/32, (y1-y0)/32)
    pts = [area.representative_point(), *(sh.Point(p) for p in pour_stitch._grid(area, step))]
    for pt in sorted(pts, key=region.boundary.distance, reverse=True)[:pour_stitch.MAX_CHECKS]:
        if stop():
            return None
        x, y = round(pt.x, 6), round(pt.y, 6)
        if not sp.via_violations(net, x, y, size=size, drill=drill, first=True):
            return x, y
    return None


def _stitches(report, info, fills, board, plan, sp, stop):
    vias = []
    for pad, zone, layer, cop, description in _thermal(report, info, fills):
        if "isolated island" not in description or stop():
            continue
        width, gap, web = _zone_rules(zone, layer, cop, info)
        gap = pad.get("thermal_gap") or gap
        if not gap:
            continue
        net = zone["net"]
        other = sh.union_all([C._poly(r) for z in fills if z["net"] == net
                              for l, rings in z["layers"].items() if l != layer for r in rings])
        if other.is_empty:
            continue
        # A through-via must land on both actual pours. Try the class
        # via first, then only through-stitch sizes already on this net.
        default = sp.via_size(net)
        sizes = {(v.size, v.drill) for v in board.vias if v.net == net and v.type == "through"}
        D, d, ring = C.via_choice(info, plan.rule_board, net, smallest=True)
        placed = False
        for r in zone["layers"][layer]:
            piece = C._poly(r)
            if piece is None or piece.distance(cop) > gap + critical_space.TOL:
                continue
            overlap = piece.intersection(other)
            for size, drill in [default] + sorted(sizes - {default}, reverse=True):
                if size < D or drill < d or size < drill + 2*ring - 1e-9:
                    continue
                pt = _site(overlap, net, size, drill, sp, stop)
                if not pt and not stop():
                    pt = _site(other, net, size, drill, sp, stop, island=piece)
                if pt:
                    sp.add_via(net, *pt, size=size, drill=drill)
                    vias.append((net, *pt, size, drill, W.new_uuid(), False))
                    placed = True
                    break
            if placed:
                break
    return vias


def _plane_link(cop, plane, net, layer, width, gap, size, drill, sp, stop, *, landing=None):
    """Find a full-width landing and an off-pad via into a real return plane."""
    tol = critical_space.TOL
    land = cop.buffer(-width/2-tol)
    reach = cop.area**.5 + gap + 2.
    region = plane.intersection(cop.buffer(reach+size)).buffer(-size/2-tol)
    # Put the center half a ring-width beyond the gap to provide
    # overlap with a web instead of aiming tangent to its edge.
    setback = max(gap + (size-drill)/4, size/2) + tol
    region = region.intersection(cop.buffer(reach)).difference(cop.buffer(setback))
    if land.is_empty or region.is_empty:
        return None
    points = sh.points(pour_stitch._grid(region, max(drill/4, reach/64)))
    distances = sh.distance(points, land)
    if landing is not None:
        # Prefer closing a real thermal fragment over a blind fanout
        # whose annulus may never meet the same-face zone.
        distances += (sh.distance(points,landing) > size/2-tol) * (reach+size)
    for j in distances.argsort()[:pour_stitch.MAX_CHECKS]:
        if stop():
            break
        a,b = [tuple(round(v,6) for v in pt) for pt in sh.shortest_line(land,points[j]).coords]
        if sp.track_violations(net,layer,width,a,b,first=True):
            continue
        if not sp.via_violations(net,*b,size=size,drill=drill,first=True):
            return a,b


def _plane_links(report, info, fills, board, plan, sp, stop):
    tracks, vias = [], []
    planes = {}
    for pad, zone, layer, cop, _ in _thermal(report, info, fills):
        if stop():
            break
        net = zone["net"]
        landing = sh.union_all([C._poly(r) for r in zone["layers"][layer]])
        width, gap, web = _zone_rules(zone, layer, cop, info)
        width = pad.get("spoke_width") or width
        gap = pad.get("thermal_gap") or gap
        if not gap or not _permitted(width, sp.width_limits(net, layer),
                                      C.pad_share_width(plan, pad, plan.current_nets.get(net)), web, sp.opts, net):
            continue
        D, d, ring = C.via_choice(info, plan.rule_board, net, smallest=True)
        sizes = {(v.size,v.drill) for v in board.vias if v.net==net and v.type=="through"}
        sizes.add(sp.via_size(net))
        for size, drill in sorted(sizes):
            if size < max(width,D,drill+2*ring-1e-9) or drill < d:
                continue
            for face in board.stackup.copper:
                if face == layer:
                    continue
                if (net,face) not in planes:
                    planes[net,face] = sh.union_all([C._poly(r) for z in fills if z["net"]==net
                                                    for r in z["layers"].get(face,())])
                link = _plane_link(cop,planes[net,face],net,layer,width,gap,size,drill,sp,stop,
                                   landing=landing.intersection(cop.buffer(cop.area**.5+gap+3.)))
                if link:
                    a,b = link
                    sp.add_track(net,layer,width,a,b)
                    sp.add_via(net,*b,size=size,drill=drill)
                    tracks.append((net,layer,width,a,b,W.new_uuid(),False))
                    vias.append((net,*b,size,drill,W.new_uuid(),False))
                    break
            else:
                continue
            break
    return tracks,vias


def _preserved(old, new, additions):
    def objects(b):
        return {t.uuid: t for t in b.tracks + b.vias}
    before, after = objects(old), objects(new)
    return (len(after) == len(new.tracks) + len(new.vias) == len(before) + len(additions)
            and after.keys() == before.keys() | additions
            and all(after[u] == obj for u, obj in before.items())
            and old.zones == new.zones and old.footprints == new.footprints)


def held_spokes(source, wd, introduced):
    """Yield additive repairs for new host relief failures before signal routing.

    Reuse the full-board width, spacing and fill tests. Only the named new
    errors are in scope. The caller checks the result against the bare host.
    """
    board = load(source)
    info = pcbnew_io.export_dsn(source, wd / "held.dsn")
    zones = pcbnew_io.zone_fills(source)["zones"]
    opts = intent_opts(for_board(source)[0])
    plan = C.plan(info, source, dict(opts, crit_zones=core_zones(zones)))
    listing = pcbnew_io.edit_routing(source, wd / "listing.kicad_pcb")["routing"]
    report = dict(violations=[dict(v, severity="error") for v in introduced])
    for phase in ("spokes", "offsets"):
        space = critical_space.Space(board, info, plan=plan, opts=opts)
        with W.seeded_uuids(W.uuid_seed("held_spokes", phase, source.read_bytes())):
            tracks = _spokes(report, info, zones, board, plan, space, listing,
                             lambda: False, offset=phase == "offsets", held=True)
        if not tracks:
            continue
        path = drc.stage_board(source, source, wd / phase)
        # These are part of the held connection. Keep them through routing.
        W.append_items(source, path, tracks=[(*t[:6], True) for t in tracks])
        ids = {t[5] for t in tracks}
        if not _preserved(board, load(path), ids):
            raise ValueError("relief trial changed existing geometry")
        yield phase, path, sorted(ids), zones


def challenge(source, target, wd, *, deadline=None, phase_seconds=None, log=print, partial=False):
    """Try at most four independent refill checks after the baseline.

    Inputs and sidecars are read only. Write only the accepted board to
    target, for the caller to publish with the same project. During routing,
    partial=True permits existing opens without increasing any net's count.
    """
    result = dict(kept=False, spokes=0, stitches=0, trials=[])
    stop = lambda: deadline is not None and now() >= deadline
    source, target, wd = Path(source), Path(target), Path(wd)
    if source.resolve() == target.resolve() or stop():
        return dict(result, reason="no separate output or no time")
    wd.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="thermal-", dir=wd) as folder:
        try:
            return _challenge(source, target, Path(folder), result, stop, log, phase_seconds, partial)
        except (OSError, ValueError, KeyError, pcbnew_io.PcbnewError, drc.DrcError, sh.errors.GEOSException) as e:
            return dict(result, reason=f"{type(e).__name__}: {e}")


def _challenge(source, target, wd, result, stop, log, phase_seconds=None, partial=False):
    base = drc.stage_board(source, source, wd/"base")
    before = drc.run(base, wd/"before.json", cache=False)
    result["before"] = drc.summary(before)
    existing = open_counts(before)
    if existing and not partial:
        return dict(result, reason="requires connected host with thermal failures")
    if not result["before"]["by_type"].get("starved_thermal"):
        return dict(result, reason="no thermal failures")
    original = load(base)
    if not any((z.name or "").startswith("haslam-pst:") for z in original.zones):
        return dict(result, reason="no held module")
    info = pcbnew_io.export_dsn(base, wd/"base.dsn")
    zones = pcbnew_io.zone_fills(base)["zones"]
    held = core_zones(zones)
    if not held or stop():
        return dict(result, reason="no held core or out of time")
    opts = intent_opts(for_board(base)[0])
    plan = C.plan(info, base, dict(opts, crit_zones=held))
    sp = critical_space.Space(original, info, plan=plan, opts=opts)
    listing = pcbnew_io.edit_routing(base, wd/"listing.kicad_pcb")["routing"]
    with W.seeded_uuids(W.uuid_seed("thermal_close", base.read_bytes())):
        tracks = []
        vias = []
        best = None
        trial, fills, path = before, zones, base
        best_state = before, zones, [], []
        for phase in ("spokes", "offsets", "stitches", "plane_links"):
            if stop():
                result["deadline_reached"] = phase
                break
            # Bound each geometry search independently. Refill/DRC are
            # charged work, but must not consume the next search's budget.
            end = None if phase_seconds is None else now() + phase_seconds
            def expired():
                if stop() or (end is not None and now() >= end):
                    result["deadline_reached"] = phase
                    return True
                return False
            if phase == "spokes":
                # Use the same redundant-contact test as the initial hold.
                # Only a second contact to the same connected island can
                # use the zone's spoke width below the trunk requirement.
                tracks = _spokes(before, info, zones, original, plan, sp, listing, expired, held=True)
            if phase == "offsets":
                added = _spokes(trial, info, fills, load(path) if tracks else original, plan, sp,
                                listing, expired, offset=True, held=True, routed=True)
                if not added:
                    continue
                tracks.extend(added)
            elif phase == "stitches":
                vias = _stitches(trial, info, fills, original, plan, sp, expired)
            elif phase == "plane_links":
                # Discard rejected stitches before searching for a joint
                # track and via. Replay only committed additions.
                trial, fills, tracks, vias = best_state
                sp = critical_space.Space(original, info, plan=plan, opts=opts)
                for net,l,w,a,b,*_ in tracks:
                    sp.add_track(net,l,w,a,b)
                for net,x,y,size,drill,*_ in vias:
                    sp.add_via(net,x,y,size=size,drill=drill)
                links,holes = _plane_links(trial,info,fills,original,plan,sp,expired)
                if not links:
                    continue
                tracks, vias = tracks+links, vias+holes
            if stop() or not (vias if phase == "stitches" else tracks):
                continue
            path = drc.stage_board(source, source, wd/phase)
            W.append_items(source, path, tracks=tracks, vias=vias)
            if not _preserved(original, load(path), {x[5] for x in tracks+vias}):
                return dict(result, reason="protected geometry changed")
            trial = drc.run(path, wd/f"{phase}.json", cache=False)
            status = drc.summary(trial)
            result["trials"].append(dict(phase=phase, **status))
            log(f"thermal {phase}: {len(tracks)} tracks, {len(vias)} vias, "
                f"{status['errors']} errors, {status['unconnected']} opens")
            if open_counts(trial) - existing:
                break
            fills = pcbnew_io.zone_fills(path)["zones"]
            if _improved(before, trial, partial=partial) and not lost_core(zones, fills):
                if best is None or status["errors"] < result["after"]["errors"]:
                    best = path
                    best_state = trial, fills, list(tracks), list(vias)
                    result.update(after=status, spokes=len(tracks), stitches=len(vias))
            if not status["by_type"].get("starved_thermal"):
                break
        if best is None:
            return dict(result, reason="no verified improvement")
        shutil.copy2(best, target)
        return dict(result, kept=True, reason="reduced thermal errors")
