# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only single-stroke experiments. DC benefit and edit feasibility are separate."""
from collections import Counter
import math

import shapely as sh

from haslam.route.arcs import track_coords


def _clearance(board, net):
    name = board.nets[net].netclass if net in board.nets else "Default"
    nc = board.rules.netclasses.get(name)
    return max(board.rules.clearance, (nc.clearance if nc else None) or 0.)


def _screen(snapshot, track, width, index=None):
    b = snapshot.board
    layer = track.layer
    shape = sh.LineString(track_coords(track)).buffer(width/2, quad_segs=12)
    if b.outline:
        outline = sh.union_all(b.outline)
        if not outline.covers(shape) or outline.boundary.distance(shape) < b.rules.edge_clearance:
            return "board_edge"
    if any(k.tracks and layer in k.layers and shape.intersects(k.outline) for k in b.keepouts):
        return "keepout"
    if any(shape.intersects(h) or shape.distance(h) < b.rules.hole_clearance for h in snapshot._holes):
        return "hole"
    if any(net!=track.net and (shape.intersects(h) or shape.distance(h)<b.rules.hole_clearance)
           for net,h in snapshot._plated.get(layer,())):
        return "plated_hole"
    minimum = _clearance(b, track.net)
    nearest = math.inf
    obstacles = snapshot._shapes[layer]
    if index is not None:
        # Within one clearance class the nearest foreign feature gives
        # both the minimum distance and the tightest constraint. A local
        # override is part of the class, even on the same physical net.
        key = track.net, layer
        if key not in index:
            groups = {}
            for row in obstacles:
                net, g, _ = row
                if net != track.net:
                    gap = max(minimum, _clearance(b, net), snapshot._local_gap.get(id(g), 0.))
                    groups.setdefault(gap, []).append(row)
            index[key] = [(rows, sh.STRtree([g for _, g, _ in rows])) for rows in groups.values()]
        obstacles = (rows[i] for rows, tree in index[key] if (i := tree.nearest(shape)) is not None)
    for net, obstacle, _ in obstacles:
        if net == track.net:
            continue
        distance = shape.distance(obstacle)
        if distance <= 0 or distance < max(minimum, _clearance(b, net), snapshot._local_gap.get(id(obstacle),0.)):
            return "foreign_copper_or_clearance"
        nearest = min(distance, nearest)
    checks = ["native DRC", "impedance and intentional width changes"]
    if not b.outline:
        checks.append("missing board outline")
    if not minimum:
        checks.append("missing minimum clearance")
    if b.rules.custom or b.rules.dru_rejected:
        checks.append("custom rules")
    if any(z.layer == layer for z in snapshot.saved.layers):
        checks.append("zone refill and re-solve")
    return dict(nearest_foreign_mm=nearest if math.isfinite(nearest) else None, pending=checks)


def _change(base, after):
    if "error" in after or "error" in base:
        return dict(error=after.get("error") or base.get("error"))
    change = dict(delta_W=after["loss_W"]-base["loss_W"], delta_V=after["drop_V"]-base["drop_V"],
                  loss_W=after["loss_W"], drop_V=after["drop_V"], worst_sink=after["worst_sink"])
    if after.get("mesh_sha256"):
        change.update(mesh_sha256=after["mesh_sha256"], sample_count=after["sample_count"])
    if "rise_K" in base:
        change.update(rise_K=after["rise_K"], delta_K=after["rise_K"]-base["rise_K"])
    return change


def _direction(base, trial):
    """Rayleigh monotonicity applies to total power at fixed injections,
    not to an individual sink's voltage or the loss of one branch.
    """
    if "error" in trial:
        return "unavailable"
    refined = trial.get("refined")
    if trial["delta_W"] > 0 or (refined and refined.get("delta_W", 0) > 0):
        return "unresolved_monotonicity"
    if refined is None:
        return "single_mesh"
    for first,second in ((base,base.get("refinement",{})), (trial,refined)):
        if first.get("mesh_sha256") and first["mesh_sha256"]==second.get("mesh_sha256"):
            return "unresolved_repeated_mesh"
        if first.get("sample_count") and second.get("sample_count",math.inf)<=first["sample_count"]:
            return "unresolved_coarsening"
    if "error" in refined:
        return "unresolved_refinement"
    # Sample ranges are diagnostics, not rigorous error bounds.
    if max(trial["loss_W"], refined["loss_W"]) >= min(base["loss_W"], base["refinement"]["loss_W"]):
        return "unresolved_overlap"
    return "lower_on_both_meshes"


def widths(snapshot, net, loads, base, targets, film=None, *, fixed=(), compact=()):
    """For each tested width choose the largest eligible exclusive-loss contributor.

    All results are individual what-ifs against the same fixed geometry. No
    combination, DRC approval or inferred impedance intent is implied.
    """
    from .checks import probe_restrictions
    reason = probe_restrictions(snapshot, fixed, compact).get(net)
    if reason in ("preserve_nets", "compact_nets"):
        return dict(trials=[dict(width_mm=w, unavailable=reason) for w in targets])
    layers = base["attribution"]
    if any("error" in d for d in layers.values()):
        return {"error": "incomplete track attribution"}
    strokes = []
    for layer, data in layers.items():
        lookup = {(t.uuid, t.start, t.mid, t.end, t.width): t for t, _ in snapshot._strokes[net, layer]}
        for row in data["tracks"]:
            t = lookup[row["uuid"], row["start_mm"], row["mid_mm"], row["end_mm"], row["width_mm"]]
            strokes.append((row["exclusive_loss_W"], t))
    strokes.sort(key=lambda item: -item[0])
    outcomes = []
    for width in dict.fromkeys(targets):
        if not math.isfinite(width) or width <= 0:
            raise ValueError("width must be finite and positive")
        skipped = Counter()
        trial = dict(width_mm=width, skipped=skipped)
        outcomes.append(trial)
        for loss, t in strokes:
            if not reason and (t.width >= width or loss <= 0):
                skipped["not_wider" if t.width >= width else "no_exclusive_loss"] += 1
                continue
            if reason:
                screen = "locked" if t.locked else "locked_net"
            else:
                screen = _screen(snapshot, t, width)
            if isinstance(screen, str):
                skipped[screen] += 1
                trial.setdefault("blocked", []).append(
                    dict(reason=screen, uuid=t.uuid, layer=t.layer, start_mm=t.start, end_mm=t.end,
                         mid_mm=t.mid, from_mm=t.width, exclusive_loss_W=loss))
                continue
            trial.update(uuid=t.uuid, layer=t.layer, start_mm=t.start, end_mm=t.end, mid_mm=t.mid,
                         from_mm=t.width, exclusive_loss_W=loss, **screen)
            solved = snapshot.solve(net, loads, pitch=base["pitch_mm"], film=film, _widen=(t, width))
            trial.update(_change(base, solved))
            if "refinement" in base and "error" not in trial:
                fine = snapshot.solve(net, loads, pitch=base["pitch_mm"]/2, film=film, _widen=(t, width))
                trial["refined"] = _change(base["refinement"], fine)
                if "error" not in trial["refined"]:
                    trial["sign_reversal"] = [k for k in ("delta_W", "delta_V", "delta_K")
                                              if k in trial and trial[k]*trial["refined"][k] < 0]
            trial["loss_direction"] = _direction(base, trial)
            break
        else:
            trial["unavailable"] = reason or "no eligible stroke at this width"
    return dict(model="one widened stroke per trial, other copper fixed", trials=outcomes)
