# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Board-space inventory, declared operating points and planar assembly screens."""
from collections import Counter
import math
import re

import shapely as sh
from shapely.geometry import mapping

from haslam.board.transform import courtyard, pad_angle, place_geom
from haslam.place.legalize import pad_shape, hole_shape
from .neutral import _fields, _num, _ring
from .summary import digest


def approach(f, body, bounds):
    """Nearest bounding edge is only a hypothesis for a side-entry part."""
    name = f.lib_id+" "+f.value
    if body is None or re.search(r"vertical|top.entry", name, re.I) or not re.search(
            r"horizontal|terminalblock|right.angle|xt[0-9]+|fpc|ffc|connector|\bcon_", name, re.I):
        return None
    a, b, c, d = bounds
    x, y, X, Y = body.bounds
    gap, coords = min([(x-a, (a,y,x,Y)), (y-b, (x,b,X,y)), (c-X, (X,y,c,Y)), (d-Y, (x,Y,X,d))])
    return sh.box(*coords) if gap > 0 else None


def overlaps(regions):
    """Yield distinct same-side pairs and positive-area intersection geometry."""
    geoms = [r[-1] for r in regions]
    if geoms:
        for i, j in sh.STRtree(geoms).query(geoms, predicate="intersects").T:
            a, s, k, g = regions[i]
            b, t, h, p = regions[j]
            if i < j and s == t and a != b:
                hit = g.intersection(p)
                if hit.area > 1e-5:
                    yield dict(pair=[a,b], side=s, kind=[k,h], mm2=round(hit.area, 6)), hit


def _evidence(row, required, optional=""):
    _fields(row, "source confidence "+required, optional)
    if (not isinstance(row["source"], str) or not row["source"].strip()
            or row["confidence"] not in ("declared", "inferred")):
        raise ValueError("provide source and declared or inferred confidence")


def _scenarios(snapshot, scenarios):
    if not isinstance(scenarios, dict):
        raise ValueError("expected named scenarios")
    counts = Counter((net, key) for net, pads in snapshot.pads.items() for key, _, _ in pads)
    for name, data in scenarios.items():
        _evidence(data, "loads", "duty frequency_Hz di_dt_A_per_s")
        if not name.strip() or not isinstance(data["loads"], dict) or not data["loads"]:
            raise ValueError("provide named simultaneous loads")
        if not 0 <= _num(data.get("duty", 1)) <= 1:
            raise ValueError("expected duty in [0,1]")
        _num(data.get("frequency_Hz", 1), True)
        _num(data.get("di_dt_A_per_s", 0))
        for net, currents in data["loads"].items():
            if not net or not isinstance(currents, dict):
                raise ValueError("expected currents by terminal")
            for key, current in currents.items():
                if counts[net, key] != 1:
                    raise ValueError(f"{name} unknown or ambiguous terminal {key} on {net}")
                _num(current)
            amps = sum(a for a in currents.values() if a > 0)
            if not amps or not math.isfinite(amps) or not math.isclose(
                    amps, -sum(a for a in currents.values() if a < 0), rel_tol=1e-10):
                raise ValueError(f"{name} currents must balance on {net}")
    return scenarios


def _inventory(board, outline, conflicts, unknown):
    parts, bodies, approaches = [], [], []
    counts = Counter(f.ref for f in board.footprints)
    for f in sorted(board.footprints, key=lambda fp: (fp.ref, fp.uuid)):
        pose_known = "haslam_pose_unknown" not in f.attrs
        if counts[f.ref] > 1:
            unknown.append(dict(ref=f.ref, uuid=f.uuid, kind="duplicate_reference"))
        pads = [dict(pin=p.number, net=p.net, function=p.pinfunction, kind=p.kind,
                     xy_mm=[p.x, p.y], angle_deg=pad_angle(f, p), shape=p.shape, size_mm=p.size,
                     drill_mm=p.drill, slot_mm=p.slot, offset_mm=p.offset, layers=p.layers)
                for p in f.pads]
        extents = {}
        own = courtyard(f, which="extent")
        if not f.courtyard:
            unknown.append(dict(ref=f.ref, kind="fallback_extent" if own else "missing_extent",
                                bounds_mm=list(sh.total_bounds(own)) if own else None))
        if not pose_known:
            unknown.append(dict(ref=f.ref, kind="missing_pose"))
        for side, shapes in ((f.side, own), ("B" if f.side=="F" else "F", courtyard(f, which="opposite"))):
            if not shapes:
                continue
            g = sh.union_all(shapes)
            extents[side] = mapping(g)
            bodies.append((f.uuid, side, "body", g))
            if outline.is_empty:
                continue
            outside = g.difference(outline)
            if outside.area > 1e-5:
                conflicts.append(dict(ref=f.ref, kind="overhang", side=side, bounds_mm=outside.bounds,
                                      mm2=outside.area, confidence="inferred"))
            if f.side == side and counts[f.ref] == 1:
                corridor = approach(f, g, outline.bounds)
                if corridor is not None:
                    approaches.append(dict(kind="plug", ref=f.ref, side=side, source="nearest bounding edge",
                                           confidence="inferred", ring=[list(p) for p in corridor.exterior.coords]))
        parts.append(dict(ref=f.ref, uuid=f.uuid, value=f.value, lib_id=f.lib_id, locked=f.locked,
                          pose=[f.x, f.y, f.rot, f.side] if pose_known else None, pads=pads,
                          extent_source="courtyard" if f.courtyard else "fallback" if own else "missing",
                          envelopes=extents))
    refs = {f.uuid:f.ref for f in board.footprints}
    for row, hit in overlaps(bodies):
        row["uuids"] = row["pair"]
        row["pair"] = [refs[key] for key in row["uuids"]]
        conflicts.append(dict(row, bounds_mm=hit.bounds, confidence="inferred"))
    return parts, bodies, approaches


def _obstacles(snapshot, bodies, kinds):
    board = snapshot.board
    refs = {f.uuid:f.ref for f in board.footprints}
    if "footprints" in kinds:
        for uuid, side, _, g in bodies:
            yield side+".Cu", "footprints", uuid, refs[uuid], g
    if "pads" in kinds:
        for f in board.footprints:
            for p in f.pads:
                for layer in p.layers:
                    if layer in snapshot.z:
                        shape = hole_shape(p) if p.kind == "np_thru_hole" else pad_shape(p, layer)
                        if shape is not None:
                            yield (layer, "pads", f.uuid, f"{f.ref}.{p.number}",
                                   place_geom(shape, f.x, f.y, f.rot, f.side))
    if "tracks" in kinds:
        for (_, layer), rows in snapshot._strokes.items():
            for t, g in rows:
                yield layer, "tracks", "", t.uuid, g
    if "vias" in kinds:
        for v in board.vias:
            for layer in v.layers:
                yield layer, "vias", "", v.uuid, sh.Point(v.x, v.y).buffer(v.size/2)
    if "copperpour" in kinds:
        for net, layers in snapshot.fills.items():
            for layer, polys in layers.items():
                for g in polys:
                    yield layer, "copperpour", "", net, g

def _preflight(snapshot, request, bodies, approaches, conflicts, unknown):
    board = snapshot.board
    counts = Counter(f.ref for f in board.footprints)
    parts = {f.ref:f for f in board.footprints if counts[f.ref] == 1}
    orientation, access = request.get("orientation", {}), request.get("access", [])
    if not isinstance(orientation, dict) or not isinstance(access, list):
        raise ValueError("expected orientations by reference and access array")
    for ref, spec in orientation.items():
        _evidence(spec, "angle_deg side")
        if ref not in parts or spec["side"] not in ("F", "B"):
            raise ValueError("unknown component or side")
        f = parts[ref]
        angle = _num(spec["angle_deg"])
        if "haslam_pose_unknown" in f.attrs:
            unknown.append(dict(kind="orientation", ref=ref, expected=spec))
        elif f.side != spec["side"] or abs((f.rot-angle+180)%360-180) > 1e-5:
            conflicts.append(dict(kind="orientation", ref=ref, actual=[f.side, f.rot],
                                  expected=spec, confidence=spec["confidence"]))
    all_kinds = {"footprints", "pads", "tracks", "vias", "copperpour"}
    areas = []
    for i, ko in enumerate(board.keepouts):
        forbid = {k for k in all_kinds if getattr(ko, k)}
        for layer in ko.layers:
            areas.append((ko.outline, layer, forbid, ko.footprint,
                          dict(kind="keepout", id=ko.uuid or i, owner=ko.footprint, confidence="declared")))
    for spec in access:
        _evidence(spec, "kind ref side ring")
        if (spec["kind"] not in ("fingers", "plug", "hardware", "thermal", "antenna")
                or spec["side"] not in ("F", "B") or not isinstance(spec["ref"], str) or spec["ref"] not in parts):
            raise ValueError("invalid access kind, reference or side")
        _ring(spec["ring"])
    specified = {s["ref"] for s in access if s["kind"] == "plug"}
    regions = access + [s for s in approaches if s["ref"] not in specified]
    for spec in regions:
        owner = parts[spec["ref"]].uuid
        forbid = all_kinds if spec["kind"] in ("fingers", "antenna") else {"footprints"}
        areas.append((sh.Polygon(spec["ring"]), spec["side"]+".Cu", forbid, owner,
                      {k:v for k,v in spec.items() if k != "ring"}))
    if areas:
        tree = sh.STRtree([a[0] for a in areas])
        kinds = set.union(*(a[2] for a in areas))
        for layer, kind, owner, key, g in _obstacles(snapshot, bodies, kinds):
            for idx in tree.query(g, predicate="intersects"):
                region, target, forbid, exempt, detail = areas[idx]
                if layer != target or kind not in forbid or (owner and owner == exempt):
                    continue
                hit = g.intersection(region)
                if hit.area > 1e-5:
                    conflicts.append(dict(detail, layer=layer, blocker=key, obstacle=kind,
                                          bounds_mm=hit.bounds, mm2=hit.area))
    return dict(conflicts=conflicts, unresolved=unknown, access=regions, orientation=orientation,
                scope="Planar screen only. Verify body heights, insertion, contact finish, thermal performance "
                      "and rule applicability in the editor. Inferred conflicts are advisory.")


def inspect(snapshot, request=None, *, loads=None):
    """Validate supplied currents against complete cases. Never select or apply a load."""
    from .suggest import analyze
    request = {} if request is None else request
    _fields(request, "", "survey scenarios access orientation")
    survey = analyze(snapshot, {"intent": request.get("survey", {})})["intent"]
    if "error" in survey:
        raise ValueError(survey["error"])
    scenarios = _scenarios(snapshot, request.get("scenarios", {}))
    matched = []
    if scenarios and loads is not None:
        # JSON true equals 1 in Python. Compare only numeric currents, accepting
        # equivalent representations such as 1 and 1.0 and any object order.
        if isinstance(loads, dict) and all(isinstance(pins, dict) and
                all(type(v) in (int, float) for v in pins.values()) for pins in loads.values()):
            matched = sorted(name for name, spec in scenarios.items() if spec["loads"] == loads)
        if not matched:
            raise ValueError("--loads must match one complete --intent scenario's loads, including returns")
    board = snapshot.board
    conflicts, unknown = [], []
    outline = sh.union_all(board.outline)
    if outline.is_empty:
        unknown.append(dict(kind="missing_outline"))
    if not board.rules.source:
        unknown.append(dict(kind="missing_rules"))
    parts, bodies, approaches = _inventory(board, outline, conflicts, unknown)
    preflight = _preflight(snapshot, request, bodies, approaches, conflicts, unknown)
    overview = dict(parts=len(parts), pads=sum(len(f.pads) for f in board.footprints),
                    nets=len(board.nets), locked=[f.ref for f in board.footprints if f.locked],
                    layers=board.stackup.copper, bounds_mm=None if outline.is_empty else outline.bounds,
                    keepouts=len(board.keepouts), no_pads=[f.ref for f in board.footprints if not f.pads])
    result = dict(schema="haslam.review.inspect/1", board_sha256=snapshot.saved.board_sha256,
                  intent_sha256=digest(request), overview=overview, parts=parts, preflight=preflight,
                  outline=mapping(outline), keepouts=[k.to_dict() for k in board.keepouts],
                  rules=board.rules.to_dict(), stackup=board.stackup.to_dict(),
                  locked_copper={key:[item.uuid for item in getattr(board, key) if item.locked]
                                 for key in ("tracks", "vias", "zones")},
                  survey=survey, scenarios=scenarios)
    if scenarios:
        result["matching_scenarios"] = matched
    return result
