# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Add reference-aware alternatives when the designer supplied actual probes.

Loaded readings are volts. Unit-drive transfer is in ohms, oriented from
source to sink on *each* declared leg. Neither one measures inductive
pickup. Keep them separate and leave the ordinary high-conductance choices
available for the caller to compare after real fill.
"""
from collections import defaultdict
from copy import deepcopy
import math

import numpy as np
import shapely as sh

from . import checks, copper_overlay, copper_transfer, distribute, reinforce
from .branch_vias import place
from .edits import resolved_weight

SOURCE = "contact-reference"


def _trim(snapshot, original, editable, blocked):
    """Subtract from an automatic proposal only. Never narrow saved tracks."""
    from .stage import _widths
    req = deepcopy(original)
    widths = _widths(snapshot.board, req, editable)
    req.pop("width", None)
    req.pop("tracks", None)
    g = req.get("geometry", {})
    affected = {n for n, _ in blocked}
    if any(v["net"] in affected for v in g.get("vias", ())):
        raise ValueError("keep the existing contact array and its access intact")
    for t in snapshot.board.tracks:
        if t.uuid not in widths:
            continue
        guard = blocked.get((t.net, t.layer))
        if guard is None or guard.distance(reinforce._reserve(t)) > (widths[t.uuid]-t.width)/2:
            req.setdefault("tracks", {})[t.uuid] = widths[t.uuid]
    kept = []
    for t in g.get("tracks", ()):
        guard = blocked.get((t["net"],t["layer"]))
        if guard is None or guard.distance(sh.LineString([t["start"],t["end"]])) > t["width"]/2:
            kept.append(t)
    g["tracks"] = kept
    _subtract(g, blocked)
    if not (kept or g["pours"] or g.get("vias")):
        req.pop("geometry", None)
    return req


def _subtract(g, blocked):
    pours = []
    for row in g.get("pours", ()):
        guard = blocked.get((row["net"],row["layer"]))
        zone = sh.Polygon(row["ring"])
        if guard is None or zone.disjoint(guard):
            pours.append(row)
            continue
        parts, _ = distribute._zone_parts(zone.difference(guard))
        pours.extend(dict(row,ring=[list(p) for p in part.exterior.coords[:-1]]) for part in parts)
    g["pours"] = pours


def _clip_and_prune(snapshot, req, editable):
    """Trim proposed islands separated by clipping or a new foreign drill."""
    from .copper_reflow import _unfed
    view, exposed = copper_overlay.build(snapshot, req, editable)
    groups = {(p["net"], p["layer"]) for p in req.get("geometry",{}).get("pours",())}
    blocked = {}
    for key in sorted(groups):
        if islands:=_unfed(view,key):
            blocked[key] = sh.union_all(islands).buffer(distribute._ZONE_WEB/2,quad_segs=4)
    if blocked:
        _subtract(req["geometry"], blocked)
        if not any(req["geometry"].get(key) for key in ("vias","tracks","pours")):
            req.pop("geometry")
        if not req:
            raise ValueError("no supported copper after setback")
        view, exposed = copper_overlay.build(snapshot, req, editable)
        if any(_unfed(view, key) for key in groups):
            raise ValueError("unsupported pour fragment after setback")
    return view, exposed


def _measure(view, net, drive, positive, negative, pitch):
    row = view.solve(net, drive, pitch=pitch)
    return checks.offset(row, dict(net=net, positive=positive, negative=negative))


def _taps(snapshot, view, request, editable, loads, specs, pitch):
    """Reserve the quiet end of an unloaded sense finger on its own face.

    A new ribbon or pour can bypass the point where the sense lead meets
    the power path. Try holding additions away up to the nearest loaded
    electrode center. This is a trial geometry, never a guarantee of a
    Kelvin contact. Test the actual simultaneous loads again afterwards.
    """
    held = defaultdict(list)
    readings = {}
    for name, data in sorted(specs.items()):
        n = data.get("net")
        if n not in editable or "error" in data or "sense_V" not in data:
            continue
        x, y = data["positive"], data["negative"]
        active = {p for p, i in loads[n].items() if i}
        idle = {x,y} - active
        if len(idle) != 1:
            continue
        prior = _measure(view, n, loads[n], x, y, pitch)
        if abs(prior) <= abs(data["sense_V"]):
            continue
        readings[name] = dict(input=data["sense_V"], parent=prior)
        pad, layers = next((g, ll) for k,g,ll in snapshot.pads[n] if k in idle)
        radius = min(pad.distance(g.centroid) for k,g,ll in snapshot.pads[n] if k in active)
        guard = pad.buffer(radius, quad_segs=8)
        for layer in layers:
            held[n,layer].append(guard)
    if not held:
        return
    req = _trim(snapshot, request, editable, {k:sh.union_all(v) for k,v in held.items()})
    if not req or req==request:
        return
    child, exposed = _clip_and_prune(snapshot, req, editable)
    for name,row in readings.items():
        d = specs[name]
        n = d["net"]
        row["trial"] = _measure(child, n, loads[n], d["positive"], d["negative"], pitch)
    if any(abs(d["trial"]) < abs(d["parent"]) for d in readings.values()):
        return req, child, exposed, dict(method="tap-reserve", loaded_sense_V=readings)


def _ports(row):
    """A missing common leg is physical disjointness, not perfect shielding."""
    if "error" in row or row.get("unverified_links") or "shared_ohm" not in row:
        return {}
    ports = {d["net"]:{d["source"]:1., d["sink"]:-1.} for d in row["drive"]["legs"]}
    return {n:(ports[n], d["source"], d["sink"]) for d in row["receiver"]["legs"]
            if (n:=d["net"]) in ports}


def _legs(view, ports, pitch):
    return {n:_measure(view, n, *leg, pitch) for n,leg in ports.items()}


def _drives(leg):
    drive,x,y = leg
    return [(drive,1.), ({x:1., y:-1.},1.)]


def _stitch(snapshot, view, request, editable, ports, values, pitch):
    req = deepcopy(request)
    g = req.setdefault("geometry", {})
    objective = math.fsum(values.values())
    joined = {}
    for n in sorted(ports, key=lambda n:(-abs(values[n]), n)):
        if n not in editable:
            continue
        solid = copper_overlay.solid_access(view)
        links = copper_transfer.contacts(view, n, _drives(ports[n]), pitch, solid=solid, objective=objective)
        if not links:
            continue
        joined[n] = len(links)
        for link, _ in links:
            via = link.via
            place(solid, via, link.arms, defaultdict(list))
            g.setdefault("vias", []).append(dict(net=n,at=[via.x,via.y],size=via.size,
                                                drill=via.drill,layers=[via.layers[0], via.layers[-1]]))
            g.setdefault("tracks", []).extend(dict(net=n,layer=t.layer,width=t.width,start=list(t.start),
                                                   end=list(t.end)) for t in link.arms)
        view, exposed = _clip_and_prune(snapshot, req, editable)
        fresh = _legs(view, ports, pitch)
        objective = math.fsum(fresh.values())
    if joined:
        return req, view, exposed, fresh, joined


def _sensitivity(matrix, voltage):
    """Per-element integrated reciprocal energy, invariant to voltage gauge."""
    u = voltage - voltage[:, :1, :]
    response = np.einsum("ijc,ijk,ikd->icd", u, matrix, u)
    return response[:, 0, 1], np.maximum(0., response[:, 2, 2])


def _adverse(view, net, leg, loads, pitch, objective):
    """Locate adverse new metal with high leverage and little operating loss.

    T = cᵀ G⁻¹ b. Weakening a sheet element K changes T to first order by
    (G⁻¹ c)ᵀ K (G⁻¹ b). Prefer the regions accounting for a larger share of
    the adverse derivative than of loaded I²R. The result is only a search
    direction. Test the rebuilt copper including every common leg.
    """
    drives = [*_drives(leg), (loads[net],1.)]
    mesh, _, _, _, voltage = copper_transfer._states(view, net, drives, pitch)
    fields = []
    for ix, matrix, _, _, tri, layer, t, _ in mesh[2]:
        x, power = _sensitivity(matrix, voltage[ix])
        fields.append((layer, tri, -np.sign(objective)*x*t, power*t))
    gain = math.fsum(x.clip(min=0.).sum() for _,_,x,p in fields)
    loss = math.fsum(p.sum() for _,_,x,p in fields)
    scale = max(distribute._ZONE_WEB, pitch)/2
    for layer, tri, x, p in fields:
        selected = x*loss > p*gain
        if not selected.any():
            continue
        cells = sh.coverage_union_all(sh.polygons(tri[selected]))
        if not cells.is_valid:
            cells = sh.make_valid(cells)
        # Prefer coherent shapes over zigzags or one island per triangle.
        blocks = [g.convex_hull for g in distribute._areas(cells.buffer(scale).buffer(-scale))
                  if not g.buffer(-distribute._ZONE_WEB/2).is_empty]
        if blocks:
            yield (net, layer), sh.union_all(blocks).simplify(view.board.rules.max_error)


def _shared(snapshot, view, request, editable, loads, name, row, ports, pitch):
    values = _legs(view, ports, pitch)
    prior = math.fsum(values.values())
    if not prior:
        return
    result = _stitch(snapshot, view, request, editable, ports, values, pitch)
    if result:
        req, child, exposed, fresh, _ = result
        method = "reciprocal-contact"
    else:
        blocked = dict(item for n,leg in ports.items() if n in editable
                       for item in _adverse(view, n, leg, loads, pitch, prior))
        if not blocked:
            return
        req = _trim(snapshot, request, editable, blocked)
        if not req or req==request:
            return
        child, exposed = _clip_and_prune(snapshot, req, editable)
        fresh = _legs(child, ports, pitch)
        method = "reciprocal-trim"
    after = math.fsum(fresh.values())
    scale = max(row["drive_resistance_ohm"], math.fsum(abs(v) for v in values.values()))
    if not resolved_weight(abs(prior)-abs(after), scale):
        return
    data = dict(input=row["shared_ohm"], parent=prior, trial=after, trial_by_net=fresh)
    return req, child, exposed, dict(method=method, shared_ohm={name:data})


def alternatives(snapshot, report, loads, editable, pitch, first, contact, skipped):
    """Start with the same automatic control. Never rewrite designer edits."""
    checks = report.get("checks", {})
    retain = {name:q for name,q in checks.get("sense", {}).items()
              if q.get("net") in editable and "sense_V" in q and "error" not in q}
    common = {name:(row, ports) for name,row in checks.get("loops", {}).items()
              if editable.intersection(ports:=_ports(row))}
    if not (retain or common):
        return
    if retain or not contact:
        original, _ = copper_overlay.build(snapshot, first, editable)
    if retain:
        try:
            result = _taps(snapshot, original, first, editable, loads, retain, pitch)
            if result:
                yield first, result
        except (ValueError, ArithmeticError, sh.errors.GEOSException) as exc:
            skipped[SOURCE+"/tap"] = str(exc)
    if common:
        req, view = contact if contact else (first, original)
        for name, (row, ports) in sorted(common.items()):
            try:
                result = _shared(snapshot, view, req, editable, loads, name, row, ports, pitch)
                if result:
                    yield req, result
            except (ValueError, ArithmeticError, sh.errors.GEOSException) as exc:
                skipped[SOURCE+"/"+name] = str(exc)
