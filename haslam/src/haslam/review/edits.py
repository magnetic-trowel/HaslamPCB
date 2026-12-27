# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent additive copper experiments on fixed saved geometry."""
from collections import Counter
from copy import copy
from dataclasses import replace
import json
import math

import shapely as sh

from .probe import _change, _clearance, _direction, _screen


def resolved_weight(watts, total):
    """Retain raw losses in reports. Avoid routing on floating-point dust.

    A contribution below one unit in the last place of the rail total
    cannot reliably inform its allocation. Scale this test with that
    rail alone so an entire microampere circuit stays eligible.
    """
    return watts if watts >= math.ulp(total) else 0.


def _ranked(snapshot, base, net):
    strokes = []
    for layer, data in base["attribution"].items():
        if "error" in data:
            raise ValueError("incomplete track attribution")
        lookup = {(t.uuid, t.start, t.mid, t.end, t.width): t
                  for t, _ in snapshot._strokes.get((net, layer), ())}
        for row in data["tracks"]:
            mid = tuple(row["mid_mm"]) if row["mid_mm"] else None
            t = lookup[row["uuid"], tuple(row["start_mm"]), mid, tuple(row["end_mm"]), row["width_mm"]]
            strokes.append((resolved_weight(row["exclusive_loss_W"],base["loss_W"]), t))
    return sorted(strokes, key=lambda p: -p[0])


def _offset(snapshot, base, net, width, skipped):
    # Keep the original stroke and its endpoint contacts. Overlap half the
    # original width so the two capsules have a conducting interface even
    # when a diagonal is snapped to the editor grid.
    for loss, t in _ranked(snapshot, base, net):
        dx, dy = t.end[0]-t.start[0], t.end[1]-t.start[1]
        length = math.hypot(dx, dy)
        target = width if width is not None else 2*t.width
        extra = target-t.width/2
        if t.locked or t.mid or not length or loss <= base["loss_W"]*1e-12 or target <= t.width:
            skipped["locked_arc_unloaded_or_not_wider"] += 1
            continue
        if extra < snapshot.board.rules.track_min:
            skipped["track_min"] += 1
            continue
        choices = []
        for sign in (1, -1):
            scale = sign*extra/(2*length)
            start, end = [(round(x-dy*scale, 6), round(y+dx*scale, 6)) for x, y in (t.start, t.end)]
            add = replace(t, width=extra, start=start, end=end, uuid="")
            screen = _screen(snapshot, add, extra)
            if isinstance(screen, str):
                skipped[screen] += 1
                continue
            choices.append((add, screen))
        if choices:
            add, screen = max(choices, key=lambda p: p[1]["nearest_foreign_mm"] or math.inf)
            return replace(snapshot.board, tracks=[*snapshot.board.tracks, add]), dict(
                original_uuid=t.uuid, original_start_mm=t.start, original_end_mm=t.end,
                layer=t.layer, add_start_mm=add.start, add_end_mm=add.end, add_width_mm=extra,
                original_width_mm=t.width, **screen)


def _via_screen(snapshot, via, *, require_contacts=True):
    b = snapshot.board
    rules = b.rules
    p = sh.Point(via.x, via.y)
    land, hole = via.size/2, via.drill/2
    if (not land>hole>0 or via.size < rules.via_min or via.drill < rules.via_drill_min
            or land-hole < rules.annular_min):
        return "via_dimensions"
    if b.outline:
        outline = sh.union_all(b.outline)
        if not outline.contains(p) or outline.boundary.distance(p) < land+rules.edge_clearance:
            return "board_edge"
    if any(k.vias and set(k.layers).intersection(via.layers) and k.outline.distance(p) <= land
           for k in b.keepouts):
        return "keepout"
    for v in b.vias:
        d = math.hypot(via.x-v.x, via.y-v.y)
        if d <= land+v.size/2 or d < hole+v.drill/2+rules.hole_to_hole:
            return "existing_via"
    if any(h.distance(p) <= max(land+rules.hole_clearance, hole+rules.hole_to_hole)
           for h in snapshot._holes):
        return "hole"
    # Avoid via-in-pad even on this net, and conservatively reserve drill
    # spacing from the pad boundary for plated through holes.
    for pads in snapshot.pads.values():
        for _, g, layers in pads:
            if g.distance(p) <= max(land, hole+rules.hole_to_hole if len(layers) > 1 else 0):
                return "pad"
    minimum = _clearance(b, via.net)
    nearest = math.inf
    faces = set()
    annulus = p.buffer(land).difference(p.buffer(hole))
    for layer in via.layers:
        if any(net!=via.net and p.distance(g)<land+rules.hole_clearance
               for net,g in snapshot._plated.get(layer,())):
            return "plated_hole"
        for net, shape, _ in snapshot._shapes.get(layer, ()):
            if net == via.net:
                if layer not in faces and shape.intersects(annulus) and shape.intersection(annulus).area > 0:
                    faces.add(layer)
                continue
            d = p.distance(shape)
            if (d <= land or d-land < max(minimum, _clearance(b, net), snapshot._local_gap.get(id(shape),0.))
                    or d-hole < rules.hole_clearance):
                return "foreign_copper_or_clearance"
            nearest = min(nearest, d-land)
    if require_contacts and not {via.layers[0], via.layers[-1]}.issubset(faces):
        return "missing_outer_contacts"
    checks = ["native DRC", "drill and mask process", "electrical intent"]
    if not b.outline:
        checks.append("missing board outline")
    if not minimum:
        checks.append("missing minimum clearance")
    if b.rules.custom or b.rules.dru_rejected:
        checks.append("custom rules")
    if snapshot.saved.layers:
        checks.append("zone refill and re-solve")
    return dict(nearest_foreign_mm=nearest if math.isfinite(nearest) else None,
                contacted_layers=sorted(faces), pending=checks)


def _parallel(snapshot, base, net, spacing, skipped):
    losses = Counter()
    for x, y, _, _, w in base["vias"]:
        losses[x, y] += w
    b = snapshot.board
    for v in sorted((v for v in b.vias if v.net == net), key=lambda v: -losses[v.x, v.y]):
        if (v.locked or v.type != "through" or list(v.layers) != list(snapshot.z)
                or not v.size > v.drill > 0 or losses[v.x, v.y] <= base["loss_W"]*1e-12):
            skipped["locked_unsupported_or_unloaded"] += 1
            continue
        # Search in the actual incident track directions first, then sample
        # the circle to cover transitions entirely inside pours.
        angles = []
        for t in b.tracks:
            if t.net == net and not t.mid and (v.x, v.y) in (t.start, t.end):
                a = math.atan2(t.end[1]-t.start[1], t.end[0]-t.start[0])
                angles.extend(a+i*math.pi/2 for i in range(4))
        angles.extend(i*math.pi/8 for i in range(16))
        gap = spacing or max(1.3*v.size, v.drill+b.rules.hole_to_hole+.01)
        points = dict.fromkeys((round(v.x+gap*math.cos(a), 6), round(v.y+gap*math.sin(a), 6))
                               for a in angles)
        for x, y in points:
            add = replace(v, x=x, y=y, uuid="")
            screen = _via_screen(snapshot, add)
            if isinstance(screen, str):
                skipped[screen] += 1
                continue
            return replace(b, vias=[*b.vias, add]), dict(original_uuid=v.uuid,
                original_xy_mm=[v.x, v.y], add_xy_mm=[x, y], size_mm=v.size, drill_mm=v.drill,
                layers=v.layers, **screen)


def _trial(snapshot, request, restrictions):
    if not isinstance(request, dict):
        raise ValueError("expected an edit object")
    kind, net = request.get("kind"), request.get("net")
    if kind not in ("parallel_via", "offset") or not isinstance(net, str) or not net:
        raise ValueError("supply kind offset or parallel_via and net")
    key = "width_mm" if kind == "offset" else "spacing_mm"
    if set(request) - {"kind", "net", "film", "injection_A", "pitch_mm", key}:
        raise ValueError("unknown edit option")
    target, pitch = request.get(key), request.get("pitch_mm", .125)
    for name, value in ((key, target), ("pitch_mm", pitch)):
        if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
            raise ValueError(f"positive finite {name} required")
    if net in restrictions:
        return dict(unavailable=restrictions[net])
    def solve(board, pitch, tracks=False):
        return board.solve(net, request.get("injection_A"), pitch=pitch, film=request.get("film"), tracks=tracks)
    base = solve(snapshot, pitch, tracks=kind == "offset")
    if "error" in base:
        return dict(error=base["error"])
    skipped = Counter()
    candidate = (_offset if kind == "offset" else _parallel)(snapshot, base, net, target, skipped)
    if not candidate:
        return dict(unavailable="no eligible addition at this geometry", skipped=skipped)
    # Only add copper. Existing terminal connectivity remains a necessary
    # precondition. All extra contacts are resolved in the new sheet mesh.
    overlay = copy(snapshot)
    overlay.board, geometry = candidate
    return _measure(snapshot, overlay, base, solve, pitch, geometry, skipped)


def _measure(snapshot, overlay, base, solve, pitch, geometry, skipped):
    after = solve(overlay, pitch)
    trial = dict(geometry=geometry, skipped=skipped, fills=base["fills"], **_change(base, after))
    if "error" in trial:
        return trial
    if "refinement" not in base:
        base["refinement"] = solve(snapshot, pitch/2)
    fine = solve(overlay, pitch/2)
    trial["refined"] = _change(base["refinement"], fine)
    if "error" not in trial["refined"]:
        trial["sign_reversal"] = [k for k in ("delta_W", "delta_V", "delta_K")
                                  if k in trial and trial[k]*trial["refined"][k] < 0]
    added = {(v.x, v.y) for v in overlay.board.vias[len(snapshot.board.vias):]}
    if added:
        trial["added_via_sections"] = [v for v in after["vias"] if tuple(v[:2]) in added]
        if added - {tuple(v[:2]) for v in trial["added_via_sections"] if v[3]}:
            trial["error"] = "new barrel inactive"
    trial["loss_direction"] = _direction(base, trial)
    if "error" not in trial["refined"]:
        trial["mesh_nodes"] = dict(before=[base["nodes"], base["refinement"]["nodes"]],
                                   after=[after["nodes"], fine["nodes"]])
        if (trial["loss_direction"] == "lower_on_both_meshes"
                and any(a == b for a, b in trial["mesh_nodes"].values())):
            trial["loss_direction"] = "unresolved_repeated_mesh"
    if "error" in trial:
        trial["loss_direction"] = "unavailable"
    return trial


def propose(snapshot, loads, *, pitch=.125, film=None, fixed=(), compact=(), limit=None, targets=None):
    """Generate independent screened alternatives for explicitly loaded nets."""
    from .copper import propose as generate
    return generate(snapshot, loads, pitch=pitch, film=film, fixed=fixed, compact=compact, limit=limit, targets=targets)


def analyze(snapshot, requests, *, fixed=(), compact=()):
    """One screened experiment per request, with no cumulative changes."""
    if not isinstance(requests, list):
        raise ValueError("expected a list of edits")
    from .checks import probe_restrictions
    restrictions = probe_restrictions(snapshot, fixed, compact)
    trials = []
    for request in requests:
        try:
            json.dumps(request, allow_nan=False)
        except (TypeError, ValueError):
            trials.append(dict(error="expected finite JSON inputs"))
            continue
        try:
            trial = _trial(snapshot, request, restrictions)
        except (ValueError, OverflowError, sh.errors.GEOSException) as exc:
            trial = dict(error=str(exc))
        trials.append(dict(request=request, **trial))
    return dict(model="independent additive DC trials with saved fills held fixed, pending editor verification",
                trials=trials)
