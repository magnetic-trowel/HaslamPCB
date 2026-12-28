# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only topology experiments on the existing DC sheet model.

Only foreign saved zone polygons can yield to new copper. Model the clearance
cuts explicitly, then solve affected nets with all layers and barrels present.
A native refill may change islands and thermal spokes beyond these cuts.
"""
from collections import Counter, defaultdict
from copy import copy
from dataclasses import replace
import math

import shapely as sh

from haslam.board.model import Track, Via
from .edits import _measure, _offset, _parallel, _ranked, _via_screen
from .fills import _areas
from .probe import _change, _clearance, _screen
from .summary import digest


KINDS = ("offset", "chord", "side_bypass", "layer_bypass", "parallel_via", "via_array", "pour")


def _screening_copy(snapshot, net, fixed):
    view = copy(snapshot)
    locked = {z.net for z in snapshot.board.zones if z.locked}
    movable = {id(g) for row in snapshot.saved.layers
               if row.net and row.net != net and row.net not in fixed and row.net not in locked
               and row.status == "saved_unverified" for g in row.polygons}
    view._shapes = defaultdict(list, {
        layer: [r for r in rows if id(r[1]) not in movable]
        for layer, rows in snapshot._shapes.items()})
    # A zone may require more space than either net class. Reserve the
    # difference on protected planes, including for an adjacent new pour.
    b = snapshot.board
    guarded = locked.union(fixed) - {net}
    for zone in b.zones:
        if zone.net not in guarded:
            continue
        clearance = max(_clearance(b, net), _clearance(b, zone.net))
        extra = max(zone.clearance, .01) - clearance
        for layer in zone.layers:
            if layer not in snapshot.z:
                continue
            rows = [r for r in snapshot.saved.layers if r.net == zone.net and r.layer == layer]
            if not rows or any(r.status != "saved_unverified" for r in rows):
                # An outline is only a conservative obstacle, never a claim
                # that the missing fill conducts current.
                view._shapes[layer].append((zone.net, zone.outline.buffer(max(0, extra)), None))
            elif extra > 0:
                for r in rows:
                    for polygon in r.polygons:
                        view._shapes[layer].append((zone.net, polygon.buffer(extra), None))
    return view, movable


def _point(p, dx, dy):
    return round(p[0]+dx, 6), round(p[1]+dy, 6)


def _segments(t, points, layer=None):
    return [replace(t, uuid="", layer=layer or t.layer, start=a, end=b)
            for a, b in zip(points, points[1:])]


def _chords(t, adjacent):
    for corner, start in ((t.start, t.end), (t.end, t.start)):
        for u in adjacent[t.layer, corner]:
            if u is t:
                continue
            end = u.start if u.end == corner else u.end
            length = math.dist(start, end)
            if 0 < length < .99*(math.dist(start, corner)+math.dist(corner, end)):
                yield _segments(replace(t, width=min(t.width, u.width)), [start, end]), [], None


def _bridge(b, net, layer, points, width):
    layers = b.stackup.copper
    other = layers[-1] if layer == layers[0] else layers[0]
    drill = max(.3, b.rules.via_drill_min)
    size = max(.6, b.rules.via_min, drill+2*max(.15, b.rules.annular_min))
    vias = [Via("", net, *p, size, drill, layers) for p in points]
    return [Track("", net, other, width, *points)], vias, None


def _slot_bridges(view, net, base):
    """Cross a foreign trace separating the loaded terminals on a poured layer.

    Rank potential slots by proximity to a straight source-to-sink path. The
    shortcut must land in actual saved copper on both sides of the slot.
    """
    b = view.board
    loads = base["injection_A"]
    centers = {key: g.centroid for key, g, _ in view.pads[net] if key in loads}
    pairs = [(sh.LineString([centers[a], centers[c]]), min(i, -j))
             for a, i in loads.items() for c, j in loads.items() if i > 0 > j]
    for layer, watts in sorted(base["sheet_loss_W"].items(), key=lambda p: -p[1]):
        polygons = view.fills.get(net, {}).get(layer)
        if not polygons or watts < .1*base["loss_W"]:
            continue
        plane = sh.union_all(polygons)
        sh.prepare(plane)
        slots = []
        for t in b.tracks:
            if t.layer != layer or t.net == net or t.mid or t.start == t.end:
                continue
            line = sh.LineString([t.start, t.end])
            for fraction in (.5, .25, .75, .1, .9):
                p = line.interpolate(fraction, normalized=True)
                slots.append((min(path.distance(p)/amps for path, amps in pairs), p, t))
        for _, p, t in sorted(slots, key=lambda s: s[0])[:100]:
            length = math.dist(t.start, t.end)
            x, y = (t.start[1]-t.end[1])/length, (t.end[0]-t.start[0])/length
            for reach in (.65, 1.2, 2., 3.):
                d = reach+t.width/2
                points = [_point((p.x, p.y), s*x*d, s*y*d) for s in (1, -1)]
                for width in (.6, .3):
                    proposal = _bridge(b, net, layer, points, max(width, b.rules.track_min))
                    if all(plane.covers(sh.Point(v.x, v.y).buffer(v.size/2)) for v in proposal[1]):
                        yield proposal


def _alternatives(view, kind, strokes, net, base):
    b = view.board
    shared = sum(t["shared_or_pour_W"] for t in base["attribution"].values())
    if kind == "layer_bypass" and shared > .5*base["loss_W"]:
        yield from _slot_bridges(view, net, base)
    adjacent = defaultdict(list)
    if kind == "chord":
        for t in strokes:
            for p in (t.start, t.end):
                adjacent[t.layer, p].append(t)
    for t in strokes:
        a, c = t.start, t.end
        length = math.dist(a, c)
        x, y = (c[0]-a[0])/length, (c[1]-a[1])/length
        if kind == "chord":
            yield from _chords(t, adjacent)
        elif kind == "side_bypass":
            for side in (1, -1):
                d = side*(t.width+max(.15, b.rules.clearance))
                p, q = [_point(k, -d*y, d*x) for k in (a, c)]
                yield _segments(t, [a, p, q, c]), [], None
        elif kind == "pour":
            # An inset solid strip avoids changing pad thermal relief by default.
            for scale in (2, 1):
                w = scale*t.width
                if length <= 2*w:
                    continue
                p, q = _point(a, w*x, w*y), _point(c, -w*x, -w*y)
                ring = [_point(k, -s*w*y, s*w*x) for k, s in ((p, 1),(q, 1),(q, -1),(p, -1))]
                yield [], [], dict(net=t.net, layer=t.layer, ring=ring)
        elif kind == "layer_bypass" and t.layer in (b.stackup.copper[0], b.stackup.copper[-1]):
            for inset in (.9, length/4, 1.8):
                if length-2*inset <= 0:
                    continue
                points = [_point(a, inset*x, inset*y), _point(c, -inset*x, -inset*y)]
                yield _bridge(b, net, t.layer, points, t.width)


def _pour_screen(view, pour):
    b = view.board
    shape = sh.Polygon(pour["ring"])
    layer, net = pour["layer"], pour["net"]
    if not shape.is_valid or not shape.area:
        return "invalid_pour"
    if b.outline:
        outline = sh.union_all(b.outline)
        if not outline.covers(shape) or outline.boundary.distance(shape) < b.rules.edge_clearance:
            return "board_edge"
    if any(k.copperpour and layer in k.layers and shape.intersects(k.outline) for k in b.keepouts):
        return "keepout"
    if any(shape.intersects(h) or shape.distance(h) < b.rules.hole_clearance for h in view._holes):
        return "hole"
    for n, g, _ in view._shapes[layer]:
        if n != net and (shape.intersects(g) or shape.distance(g) < max(_clearance(b, net), _clearance(b, n))):
            return "foreign_copper_or_clearance"


def _candidate(view, base, net, kind, skipped):
    b = view.board
    if kind in ("offset", "parallel_via", "via_array"):
        choose = _offset if kind == "offset" else _parallel
        trial = copy(view)
        for _ in range(2 if kind == "via_array" else 1):
            choice = choose(trial, base, net, None, skipped)
            if not choice:
                return
            trial.board, _ = choice
        return trial.board.tracks[len(b.tracks):], trial.board.vias[len(b.vias):], None

    strokes = [t for loss, t in _ranked(view, base, net)
               if loss > base["loss_W"]*1e-12 and not t.mid and not t.locked and t.start != t.end]
    for tracks, vias, pour in _alternatives(view, kind, strokes, net, base):
        if any(t.width < b.rules.track_min or t.start == t.end for t in tracks):
            skipped["track_min_or_degenerate"] += 1
            continue
        checks = [_screen(view, t, t.width) for t in tracks]
        if pour:
            checks.append(_pour_screen(view, pour))
        trial = copy(view)
        for v in vias:
            # The outer faces meet the source stroke and proposed bridge.
            checks.append(_via_screen(trial, v, require_contacts=False))
            trial.board = replace(trial.board, vias=[*trial.board.vias, v])
        reason = next((r for r in checks if isinstance(r, str)), None)
        if not reason:
            return tracks, vias, pour
        skipped[reason] += 1


def _overlay(snapshot, net, candidate, movable):
    tracks, vias, pour = candidate
    b = snapshot.board
    overlay = copy(snapshot)
    overlay.board = replace(b, tracks=[*b.tracks, *tracks], vias=[*b.vias, *vias])
    overlay.fills = {n: dict(layers) for n, layers in snapshot.fills.items()}
    shapes = defaultdict(list)
    for t in tracks:
        shapes[t.layer].append(sh.LineString([t.start, t.end]).buffer(t.width/2))
    for v in vias:
        for layer in v.layers:
            shapes[layer].append(sh.Point(v.x, v.y).buffer(v.size/2))
    if pour:
        layer = pour["layer"]
        polygon = sh.Polygon(pour["ring"])
        shapes[layer].append(polygon)
        by_layer = overlay.fills.setdefault(net, {})
        by_layer[layer] = [*by_layer.get(layer, []), polygon]
    cuts = defaultdict(dict)
    for n, layers in snapshot.fills.items():
        if n == net:
            continue
        for layer in sorted(shapes.keys() & layers.keys()):
            if not any(id(g) in movable for g in layers[layer]):
                continue
            gap = max(_clearance(b, n), _clearance(b, net),
                      *(z.clearance for z in b.zones if z.net == n and layer in z.layers))
            # A small provisional margin prevents touching when design rules
            # are absent. Do not infer a fabrication limit from that margin.
            halo = sh.union_all(shapes[layer]).buffer(max(gap, .01))
            for v in vias:
                if layer in v.layers:
                    halo = halo.union(sh.Point(v.x, v.y).buffer(v.drill/2+b.rules.hole_clearance))
            affected = [g for g in layers[layer] if id(g) in movable and g.intersects(halo)]
            if not affected:
                continue
            removed = sh.union_all(affected).intersection(halo)
            cuts[n][layer] = dict(area_mm2=removed.area, bounds_mm=removed.bounds)
            overlay.fills[n][layer] = [part for g in layers[layer]
                                      for part in (_areas(g.difference(halo)) if id(g) in movable else [g])]
    pending = ["native DRC", "refill and recheck connectivity, plane cuts, victim pickup, voltage and thermal",
               "impedance and intentional transitions"]
    if not b.outline:
        pending.append("missing board outline")
    if not _clearance(b, net):
        pending.append("missing minimum clearance")
    if b.rules.custom or b.rules.dru_rejected:
        pending.append("custom rules")
    if vias:
        pending.append("drill and mask process")
    geometry = dict(tracks=[dict(net=net, layer=t.layer, start=t.start, end=t.end, width=t.width)
                            for t in tracks],
                    vias=[dict(net=net, at=[v.x, v.y], size=v.size, drill=v.drill,
                               layers=[v.layers[0], v.layers[-1]]) for v in vias],
                    pours=[pour] if pour else [], pending=pending)
    return overlay, geometry, cuts


def _price(snapshot, overlay, loads, cuts, pitch, film):
    costs = {}
    for n, layers in cuts.items():
        row = costs[n] = dict(cuts=layers)
        if n not in loads:
            row["unavailable"] = "no declared load"
            continue
        for p, target in ((pitch, row), (pitch/2, row.setdefault("refined", {}))):
            before = snapshot.solve(n, loads[n], pitch=p, film=film)
            after = overlay.solve(n, loads[n], pitch=p, film=film)
            target.update(_change(before, after))
            target.update(nodes_before=before.get("nodes"), nodes_after=after.get("nodes"))
    return costs


def propose(snapshot, loads, *, pitch, film, fixed, limit, targets, compact=()):
    from .checks import probe_restrictions
    if not isinstance(loads, dict) or not loads:
        raise ValueError("copper proposals require explicit loads by net")
    if type(pitch) not in (int, float) or not math.isfinite(pitch) or pitch <= 0:
        raise ValueError("pitch must be positive and finite")
    for label, nets in (("fixed", fixed), ("compact", compact)):
        if (not isinstance(nets, (list, tuple, set, frozenset))
                or not all(isinstance(n, str) and n for n in nets)):
            raise ValueError(f"{label} must list protected net names")
    if limit is not None and (type(limit) is not int or limit < 1):
        raise ValueError("limit must be a positive integer")
    if targets is None:
        targets = list(loads)
    if (not isinstance(targets, (list, tuple, set, frozenset)) or not targets
            or not all(isinstance(n, str) and n and n in loads for n in targets)):
        raise ValueError("targets must list loaded nets")
    trials, ready = [], []
    restrictions = probe_restrictions(snapshot, fixed, compact)
    report = dict(model="Independent additive DC trials with local clearance cuts in saved planes "
                        "(0.01 mm minimum model gap), solid pours, pending native refill and verification",
                  board_sha256=snapshot.saved.board_sha256, loads_sha256=digest(loads),
                  fill_inputs_sha256=digest(snapshot.saved.inputs), trials=trials,
                  limit=limit, measured=0, targets=sorted(set(targets)), preserve_nets=sorted(set(fixed)))
    for net in sorted(set(targets)):
        injection = loads[net]
        request = dict(net=net, pitch_mm=pitch, injection_A=injection, film=film)
        if net in fixed:
            trials.append(dict(request=request, unavailable="preserve_nets"))
            continue
        if net in restrictions:
            # Older callers index these trials by kind, including locked tracks.
            trials.extend(dict(request=dict(request, kind=kind), unavailable=restrictions[net])
                          for kind in KINDS)
            continue

        def solve(board, p, tracks=False, net=net, injection=injection):
            return board.solve(net, injection, pitch=p, film=film, tracks=tracks)

        try:
            base = solve(snapshot, pitch, tracks=True)
        except (ValueError, OverflowError, sh.errors.GEOSException) as exc:
            base = dict(error=str(exc))
        if "error" in base:
            trials.append(dict(request=request, error=base["error"]))
            continue
        ready.append((net, request, solve, base))
    for net, request, solve, base in sorted(ready, key=lambda item: -item[3]["loss_W"]):
        view, movable = _screening_copy(snapshot, net, restrictions)
        for kind in KINDS:
            skipped = Counter()
            trial = dict(request=dict(request, kind=kind), skipped=skipped)
            trials.append(trial)
            if limit is not None and report["measured"] >= limit:
                trial["unavailable"] = "measurement budget exhausted"
                continue
            try:
                candidate = _candidate(view, base, net, kind, skipped)
                if not candidate:
                    trial["unavailable"] = "no eligible addition at this geometry"
                    continue
                overlay, geometry, cuts = _overlay(snapshot, net, candidate, movable)
                report["measured"] += 1
                trial.update(_measure(snapshot, overlay, base, solve, pitch, geometry, skipped))
                trial["collateral"] = _price(snapshot, overlay, loads, cuts, pitch, film)
                if any("error" in row or "error" in row.get("refined", {})
                       for row in trial["collateral"].values()):
                    trial["error"] = "affected plane solve failed"
                    trial["loss_direction"] = "unavailable"
            except (ValueError, OverflowError, sh.errors.GEOSException) as exc:
                trial["error"] = str(exc)
    return report
