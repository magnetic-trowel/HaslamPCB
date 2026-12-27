# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Experimental power edits with switch, receiver and return-path alternatives.

These are hypotheses on copies of the source board. The projection is not an
electrostatic solution. A smaller signed loop moment need not imply smaller
inductance, near-field pickup, or common-mode current.
"""
from collections import defaultdict
from copy import copy
import math

import numpy as np
import shapely as sh

from . import distribute as D
from .fills import _areas
from .summary import digest


def _detour(snapshot, net, src, dst, a, pitch):
    fields = snapshot.solve(net, {src: 1., dst: -1.}, pitch=pitch, _closed=True)
    if "error" in fields:
        raise ValueError(f"{net} {src} to {dst} — {fields['error']}")
    m = fields["moments"].real
    # The straight chord from a to b has zero moment about a, isolating
    # the existing detour. Endpoints stay fixed for every trial.
    area = float(((m[:, 0]-a.x)*m[:, 4] - (m[:, 1]-a.y)*m[:, 3]).sum())/2
    return area, m[:, 3:5].sum(axis=0)


def _project(snapshot, legs, pitch):
    """Solve the signed XY projection, even for ambiguous PTH contact depth.

    Package closures run straight between contact centers, as in review.loops.
    Vertical contact currents have zero projection. This does not infer the
    missing third dimension for multilayer lands.
    """
    if not isinstance(legs, list) or not legs:
        raise ValueError("expected ordered drive legs")
    segments, seen = [], set()
    flow = np.zeros(2)
    area = 0.
    for leg in legs:
        if not isinstance(leg, list) or len(leg) != 3 or not all(isinstance(v, str) and v for v in leg):
            raise ValueError("expected [net, source pad, sink pad]")
        net, src, dst = leg
        if net in seen or src == dst:
            raise ValueError("ambiguous drive leg")
        seen.add(net)
        pins = {k: (land, layers) for k, land, layers in snapshot.pads.get(net, ()) if k in (src, dst)}
        if len(pins) != 2:
            raise ValueError(f"missing contact on {net}")
        (p, pl), (q, ql) = pins[src], pins[dst]
        a, b = p.centroid, q.centroid
        if not segments:
            origin = a
        detour, current = _detour(snapshot, net, src, dst, a, pitch)
        flow += current - (b.x-a.x, b.y-a.y)
        area += detour
        segments.append((net, p, q, sorted(set(pl) & set(ql)), detour))
    if not math.hypot(*flow) <= 1.e-4:
        raise ValueError("projected current moments do not close")
    path = [g.centroid for _, p, q, _, _ in segments for g in (p, q)]
    area += math.fsum((a.x-origin.x)*(b.y-origin.y) - (b.x-origin.x)*(a.y-origin.y)
                      for a, b in zip(path, path[1:]+path[:1]))/2
    if not math.isfinite(area):
        raise ValueError("invalid projected area")
    return area, segments


def _bridges(area, segments):
    """Offer each drive leg a path toward the inside of the solved loop.

    Translating a straight leg length L a distance d left changes signed
    area by -d*L. Split the available moment among all legs by length, count
    existing detours and limit lateral travel by the contact dimensions.
    This is a construction direction, never a prediction of actual sharing.
    """
    length = math.fsum(p.centroid.distance(q.centroid) for _, p, q, _, _ in segments)
    if not area or not length:
        return
    sign = math.copysign(1., area)
    for net, p, q, layers, detour in segments:
        a, b = p.centroid, q.centroid
        span = a.distance(b)
        if not layers or not span:
            continue
        radius = min(math.sqrt(p.area), math.sqrt(q.area), span)/2
        offset = min(radius, abs(area)/length - sign*detour/span)
        if offset <= 0. and sign*detour <= 0.:
            continue
        # When the old detour already accounts for more than its share,
        # stop at the direct chord. Reject overshooting through zero.
        offset = max(0., offset)
        if abs(area - detour - sign*offset*span) >= abs(area):
            continue
        step = sign * offset/span
        dx, dy = step*(a.y-b.y), step*(b.x-a.x)
        spine = sh.LineString([(a.x+dx, a.y+dy), (b.x+dx, b.y+dy)])
        corridor = spine.buffer(radius, quad_segs=4)
        for layer in layers:
            yield net, layer, corridor


def _masks(snapshot, names, room):
    """Project protected metal onto all layers and reserve one stack gap.

    Same-face fringing and broadside overlaps both load a high-slew node.
    The local interlayer spacing sets a geometric search scale, not a limit
    on coupling or an inferred return assignment.
    """
    shadows = defaultdict(list)
    for layer, z in snapshot.z.items():
        metal = sh.union_all([g for n, g, _ in snapshot._shapes.get(layer, ()) if n in names])
        if metal.is_empty:
            continue
        gap = min((abs(v-z) for l, v in snapshot.z.items() if l != layer), default=0.)
        for other, depth in snapshot.z.items():
            radius = math.sqrt(max(0., gap**2-(depth-z)**2))
            shadows[other].append(D._halo(metal, radius+2*room.tol))
    return {layer: sh.union_all(parts) for layer, parts in shadows.items()}


def _land_masks(snapshot, room):
    """Leave both local attachment regions unchanged in one alternative."""
    pairs = {f.ref for f in snapshot.board.footprints if len(f.pads) == 2 and
             all(p.kind == "smd" for p in f.pads)}
    masks = defaultdict(list)
    for net, pads in snapshot.pads.items():
        for key, g, layers in pads:
            if key.rsplit(".", 1)[0] in pairs:
                for layer in layers:
                    masks[net, layer].append(D._halo(g, math.sqrt(g.area)/4 + 2*room.tol))
    return {k: sh.union_all(v) for k, v in masks.items()}


def _inside(snapshot, trial, drives, pitch):
    """Re-solve current sharing before retaining an inward displacement.

    A donor pour can outweigh the inward chord. With no plane cuts, the
    pre-refill sheet perturbations on distinct nets are independent. Reject
    an adverse displacement on any declared loop, without a fixed area target.
    Keep unconstrained alternatives separate for the final objective trade.
    """
    candidate = copy(snapshot)
    candidate.fills = dict(snapshot.fills)
    pours = trial["geometry"]["pours"]
    for n in trial["nets"]:
        layers = {layer: list(shapes) for layer, shapes in snapshot.fills.get(n, {}).items()}
        candidate.fills[n] = layers
    for p in pours:
        candidate.fills[p["net"]].setdefault(p["layer"], []).append(sh.Polygon(p["ring"]))
    totals = {name: area for name, (area, _, _) in drives.items()}
    reject = []
    for n in trial["nets"]:
        preview = dict(totals)
        for name, (_, legs, pieces) in drives.items():
            for (net, src, dst), (_, p, q, _, old) in zip(legs, pieces):
                if net != n:
                    continue
                a, b = p.centroid, q.centroid
                new, flow = _detour(candidate, net, src, dst, a, pitch)
                if not math.hypot(*(flow-(b.x-a.x, b.y-a.y))) <= 1.e-4 or not math.isfinite(new):
                    raise ValueError(f"projected trial current does not close on {n}")
                preview[name] += new-old
        if any(abs(preview[k]) > abs(totals[k]) for k in totals):
            reject.append(n)
        else:
            totals = preview
    trial["estimated_xy_mm2"] = totals
    trial["omitted_for_projection"] = reject
    trial["geometry"]["pours"] = [p for p in pours if p["net"] not in reject]
    for n in reject:
        trial["nets"].remove(n)
        del trial["added_area_mm2"][n]
    if trial["nets"]:
        return trial


def _trial(kind, room, allowed, base, bridges, compact, guard, quiet, lands, strokes):
    by_net, areas, claimed = defaultdict(list), defaultdict(float), defaultdict(dict)
    for (net, layer), shape in base.items():
        if net not in compact:
            by_net[net, layer].append(shape)
        elif kind == "spine":
            # Widen live, loaded switch branches by up to one local track
            # width. The original area-limited donor still caps the envelope.
            for t, copper in strokes.get((net, layer), ()):
                by_net[net, layer].append(copper.buffer(t.width/2, quad_segs=3))
    if kind != "guarded":
        for net, layer, g in bridges:
            if net in allowed and (net not in compact or kind == "spine"):
                by_net[net, layer].append(g)
    pours = []
    # Give a bridge first access to unused room, preserving the other
    # rails' original copper and every saved plane. Never cut a return.
    order = list(dict.fromkeys([(n, l) for n, l, _ in bridges if (n, l) in by_net] + list(by_net)))
    for net, layer in order:
        desired = sh.union_all(by_net[net, layer])
        if net in compact:
            # Only the part within the source's compact proposal is eligible.
            if (net, layer) not in base:
                continue
            desired = desired.intersection(base[net, layer])
        shadow = (quiet if net in compact else guard).get(layer)
        if shadow is not None:
            desired = desired.difference(shadow)
        if kind != "spine" and (net, layer) in lands:
            desired = desired.difference(lands[net, layer])
        free = room.free(net, layer, desired, claimed[layer], False)
        if not free:
            continue
        clear, own, _ = free
        pieces = []
        core = clear.buffer(-D._ZONE_WEB/2, quad_segs=2)
        for g in _areas(core.buffer(D._ZONE_WEB/2, quad_segs=2).simplify(room.tol)):
            if g.intersection(own).area < D._ZONE_WEB**2:
                continue
            parts, _ = D._zone_parts(g)
            for part in parts:
                fresh = part.difference(own).area
                if fresh <= D._ZONE_WEB**2:
                    continue
                areas[net] += fresh
                ring = [list(p) for p in part.exterior.coords[:-1]]
                pours.append(dict(net=net, layer=layer, ring=ring))
                pieces.append(part)
        if pieces:
            claimed[layer][net] = sh.union_all(pieces)
    if pours:
        return dict(kind=kind, nets=sorted(areas), added_area_mm2=dict(areas), exposed_planes=[],
                    geometry=dict(tracks=[], vias=[], pours=pours, pending=[
                        "native refill, connectivity, land balance and DRC",
                        "loop area, loss, capacitance and pickup after refill"]))


def propose(snapshot, loads, *, pitch=.5, fixed=(), compact=(), targets=None, limit=3,
            loops=None, sensitive=(), trials=None):
    """Prepare independent guarded variants of the distribution proposal.

    Provide the actual checks['loops'] mapping, including the return path.
    Optional trials are the current snapshot's distribute.propose trials.
    No switching, return or receiver net is inferred from its name.
    """
    D._controls(loads, pitch, fixed, compact, targets, limit)
    D._controls(loads, pitch, sensitive, compact, None, limit)
    if loops is not None and not isinstance(loops, dict):
        raise ValueError("provide a mapping of loop IDs to drive requests")
    targets = set(loads if targets is None else targets)
    fixed, compact, sensitive = set(fixed), set(compact), set(sensitive)
    b = snapshot.board
    locked = {obj.net for objs in (b.tracks, b.vias, b.zones) for obj in objs if obj.locked}
    protected = locked | fixed | sensitive
    skipped = {n: "locked geometry" if n in locked else "preserve_nets" if n in fixed else "sensitive"
               for n in sorted(targets & protected)}
    report = dict(board_sha256=snapshot.saved.board_sha256, fill_inputs_sha256=digest(snapshot.saved.inputs),
                  loads_sha256=digest(loads), targets=sorted(targets), compact=sorted(compact),
                  preserve_nets=sorted(fixed), sensitive=sorted(sensitive), skipped=skipped, trials=[],
                  projections={}, warnings=[])
    if not b.outline:
        report["warnings"].append("board edge not screened")
    if b.rules.custom or b.rules.dru_rejected:
        report["warnings"].append("custom rules require native checks")
    known = {n for items in snapshot._shapes.values() for n, _, _ in items}
    for n in sorted(sensitive | compact):
        if n not in known or snapshot.zones.get(n, set()) - {"saved_unverified"}:
            report["warnings"].append(f"unresolved protected copper on {n}")
            return report
    allowed = targets-protected
    for n in sorted(allowed):
        try:
            result = snapshot.solve(n, loads[n], pitch=pitch)
            if "error" in result:
                skipped[n] = result["error"]
        except (ValueError, OverflowError, sh.errors.GEOSException) as exc:
            skipped[n] = str(exc)
    allowed -= skipped.keys()
    if not allowed:
        report["warnings"].append("no editable loaded nets")
        return report
    if trials is None:
        trials = D.propose(snapshot, loads, pitch=pitch, fixed=protected, compact=compact,
                           targets=allowed, limit=1)["trials"]
    donor = next((t for t in trials if t["kind"] == "distribution"), None)
    grouped = defaultdict(list)
    if donor:
        for p in donor["geometry"]["pours"]:
            if p["net"] in allowed and p["layer"] in snapshot.z:
                grouped[p["net"], p["layer"]].append(sh.Polygon(p["ring"]))
    base = {k: sh.union_all(v) for k, v in grouped.items()}
    bridges, drives = [], {}
    from .loops import external_links
    for name, request in (loops or {}).items():
        try:
            if not isinstance(request, dict) or "drive" not in request:
                raise ValueError("missing drive")
            if external_links(snapshot,request).get("drive"):
                raise ValueError("verify drive leg order or declare external_links before using its projection")
            area, segments = _project(snapshot, request["drive"], pitch)
            drives[name] = area, request["drive"], segments
            bridges.extend(_bridges(area, segments))
            report["projections"][name] = dict(signed_xy_mm2=area, pitch_mm=pitch,
                                               closure="straight links between pad centroids, XY only")
        except (ValueError, OverflowError, sh.errors.GEOSException) as exc:
            report["projections"][name] = dict(error=str(exc))
    room = D._Room(snapshot, set())
    guard = _masks(snapshot, compact | sensitive, room)
    quiet = _masks(snapshot, sensitive, room)
    lands = _land_masks(snapshot, room)
    seen = set()
    for kind in ("guarded", "inside", "spine"):
        if (kind == "inside" and not drives) or (kind == "spine" and not compact.intersection(allowed)):
            continue
        try:
            trial = _trial(kind, room, allowed, base, bridges, compact, guard, quiet, lands, snapshot._strokes)
            if trial and kind == "inside":
                trial = _inside(snapshot, trial, drives, pitch)
            if trial and kind == "spine" and not compact.intersection(trial["nets"]):
                continue
        except (ValueError, OverflowError, sh.errors.GEOSException) as exc:
            report.setdefault("errors", {})[kind] = str(exc)
            continue
        if trial:
            key = digest(trial["geometry"])
            if key not in seen:
                report["trials"].append(trial)
                seen.add(key)
                if len(seen) == limit:
                    break
    if not report["trials"]:
        report["warnings"].append("no screened additive corridor survived")
    return report
