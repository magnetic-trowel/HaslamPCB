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
from . import pad_edges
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


def obstacle_labels(board):
    """Give each fixed, padless item its own local label in file order.

    Artwork can have empty or repeated references. Do not overwrite another
    instance or disclose board IDs. Populated references stay unchanged and
    must pass the caller's ordinary uniqueness checks.
    """
    refs = Counter(f.ref for f in board.footprints)
    index = 0
    for f in board.footprints:
        label = f.ref
        if not f.pads and (not label or refs[label]!=1):
            while True:
                index += 1
                label = f"fixed-art-{index}"
                if label not in refs:
                    break
        yield label, f


def with_fixed_objects(board, anchors):
    """Preserve the host's electrical keys and include every passive obstacle."""
    result = dict(anchors)
    for name,f in obstacle_labels(board):
        if not f.pads:
            if name in result and result[name] is not f:
                raise ValueError("ambiguous fixed object")
            result[name] = f
    return result


def obstacle_inventory(board):
    """Separate declared envelopes from estimates and unknown artwork."""
    items = {}
    for label,f in obstacle_labels(board):
        if f.pads:
            continue
        kinds = {}
        if f.courtyard or f.body:
            kinds[f.side] = "courtyard" if f.courtyard else "estimated_body"
        if f.courtyard_back:
            kinds["B" if f.side=="F" else "F"] = "courtyard"
        items[label] = kinds
    return items


def fixed_geometry(anchors, approvals=()):
    """Shared inherited assembly screen. A project DRC suppression is not mating evidence.

    Fixed pairs with two explicit courtyards need a scoped approval. Body
    estimates remain advisory. This checks planar envelopes, not 3-D collision.
    """
    from haslam.board.transform import KICAD_COURTYARD_DEFLATE
    if not isinstance(approvals, (list, tuple)):
        raise ValueError("fixed_overlaps must list approved pairs")
    regions, identity = [], {}
    for name, f in sorted(anchors.items()):
        opposite = "F" if f.side == "B" else "B"
        for face, which in ((f.side, "extent"), (opposite, "opposite")):
            explicit = which == "opposite" or bool(f.courtyard)
            polygons = courtyard(f, which=which, deflate=KICAD_COURTYARD_DEFLATE if explicit else 0.)
            if polygons:
                g = sh.union_all(polygons)
                regions.append((name, face, "courtyard" if explicit else "estimated_body", g))
                identity[name, face] = (f.lib_id, f.side, f.x, f.y, f.rot, g)
    result = []
    for row, _ in overlaps(regions):
        if "estimated_body" in row["kind"]:
            row["status"] = "advisory"
        else:
            row["status"] = "approval_required"
            items = []
            for name in row["pair"]:
                *pose, g = identity[name, row["side"]]
                items.append([name, *pose, sh.normalize(sh.set_precision(g, 1e-6)).wkb_hex])
            row["witness"] = digest([row["side"], items])
        result.append(row)
    for entry in approvals:
        if (not isinstance(entry, dict) or set(entry) != {"pair", "side", "witness", "source"}
                or not isinstance(entry["source"], str) or not entry["source"].strip()):
            raise ValueError("fixed_overlaps requires pair, side, witness and documented source")
        for row in result:
            if row["status"] == "approval_required" and all(
                    entry[k] == row[k] for k in ("pair", "side", "witness")):
                row.update(status="approved", source=entry["source"])
                break
        else:
            raise ValueError("stale, ambiguous or redundant fixed_overlaps approval")
    return sorted(result, key=lambda r: (r["pair"], r["side"]))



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


def _pad_obstacles(f, pose, copper):
    for p in f.pads:
        for layer in p.layers:
            if layer in copper:
                shape = hole_shape(p) if p.kind == "np_thru_hole" else pad_shape(p, layer)
                if shape is not None:
                    yield (layer, "pads", f.uuid, f"{f.ref}.{p.number}", place_geom(shape, *pose, f.side))


def _obstacles(snapshot, bodies, kinds):
    board = snapshot.board
    refs = {f.uuid:f.ref for f in board.footprints}
    if "footprints" in kinds:
        for uuid, side, _, g in bodies:
            yield side+".Cu", "footprints", uuid, refs[uuid], g
    if "pads" in kinds:
        for f in board.footprints:
            yield from _pad_obstacles(f, (f.x, f.y, f.rot), snapshot.z)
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


_KINDS = {"footprints", "pads", "tracks", "vias", "copperpour"}


def _access_area(spec, parts):
    owner = parts[spec["ref"]].uuid
    forbid = _KINDS if spec["kind"] in ("fingers", "antenna") else {"footprints"}
    return (sh.Polygon(spec["ring"]), spec["side"]+".Cu", forbid, owner,
            {k:v for k,v in spec.items() if k != "ring"})


def _area_hits(areas, tree, obstacles):
    for layer, kind, owner, key, g in obstacles:
        for idx in tree.query(g, predicate="intersects"):
            region, target, forbid, exempt, detail = areas[idx]
            if layer != target or kind not in forbid or (owner and owner == exempt):
                continue
            hit = g.intersection(region)
            if hit.area > 1e-5:
                yield dict(detail, layer=layer, blocker=key, obstacle=kind,
                           bounds_mm=hit.bounds, mm2=hit.area)


def _wrong_orientation(side, angle, spec):
    return side != spec["side"] or abs((angle-spec["angle_deg"]+180)%360-180) > 1e-5


def placement_checker(snapshot, request):
    """Return the same exact pose check for generation and final screening."""
    from functools import lru_cache

    parts = {f.ref:f for f in snapshot.board.footprints}
    orient = {n:s for n,s in request.get("orientation", {}).items() if s["confidence"] == "declared"}
    areas = [_access_area(s, parts) for s in request.get("access", ()) if s["confidence"] == "declared"]
    if not orient and not areas:
        return
    tree = sh.STRtree([r[0] for r in areas])
    pads = any("pads" in row[2] for row in areas)

    def obstacles(f, pose):
        other = "B" if f.side == "F" else "F"
        for side, which in ((f.side, "extent"), (other, "opposite")):
            shapes = courtyard(f, *pose, which=which)
            if shapes:
                yield side+".Cu", "footprints", f.uuid, f.ref, sh.union_all(shapes)
        if pads:
            yield from _pad_obstacles(f, pose, snapshot.z)

    @lru_cache(8192)
    def conflicts(ref, pose):
        f = parts[ref]
        found = []
        if ref in orient and _wrong_orientation(f.side, pose[2], orient[ref]):
            found.append(dict(kind="orientation", ref=ref, actual=[f.side, pose[2]],
                              expected=orient[ref], reason="declared orientation"))
        if areas:
            for hit in _area_hits(areas, tree, obstacles(f, pose)):
                found.append(dict(hit, moved=ref, reason="declared " + hit["kind"] + " access"))
        return found

    return conflicts


def screen_placement(snapshot, request, result):
    """Check the actual proposed poses against declared board-space exclusions.

    The current board already has its own preflight. Only moved bodies and
    lands change here. Routing and refilled copper still need a new inspection.
    """
    from .placement import _front, _with_corrections

    conflicts = placement_checker(snapshot, request)
    if conflicts is None:
        return
    candidates = {r["id"]:r for r in result["frontier"] + result["alternatives"]}
    rejected = []
    for row in candidates.values():
        issues = [c for n,p in row["place"].items() for c in conflicts(n, tuple(p))]
        if issues:
            rejected.append(dict(id=row["id"], conflicts=issues))
    if not rejected:
        return

    blocked = {row["id"] for row in rejected}
    result["intent_rejections"] = rejected
    for key in ("frontier", "alternatives"):
        result[key] = [r for r in result[key] if r["id"] not in blocked]
    if "exit_plan" in result:
        from .exit_capacity import plan
        result.pop("exit_plan")
        if result["alternatives"]:
            result["exit_plan"] = plan(result["alternatives"])
            if "evolution" in result:
                kept = result["alternatives"]
                if kept[0]["kind"]=="exact" and len(kept)>1:
                    result["exit_plan"]["evolved"] = kept[1]["id"]
    if "frontier_axes" in result:
        # A rejected joint placement may have dominated a surviving one.
        options = result["alternatives"]
        scores = {i:tuple(r["estimates"][k] for k in result["frontier_axes"])
                  for i,r in enumerate(options)}
        result["frontier"] = [options[i] for i,_ in _front(scores)]
    elif "legal" in result:
        # Only returned candidates were screened. A search count cannot
        # certify poses that were never returned.
        result["legal_before_intent"] = result["legal"]
        result["legal"] = len(result["frontier"])
        if not result["alternatives"] and result["frontier"]:
            result["alternatives"] = result["frontier"][:1]
    if not result["alternatives"]:
        result.update(intent_blocked=True, reason="No proposed placement satisfies the declared intent.")
        result["conflicts"] = rejected[0]["conflicts"] + result.get("conflicts", [])
        projection = result.get("projection")
        if projection is not None:
            projection.update(status="rollback", place={}, conflicts=result["conflicts"], reason=result["reason"])
            projection.pop("deviation_mm", None)
            result["coverage"] = projection["coverage"]
        result.setdefault("coverage", dict(checked=["declared orientation and planar access"]))
    if result["request"].get("requested"):
        _with_corrections(result, snapshot.board)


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
        _num(spec["angle_deg"])
        if "haslam_pose_unknown" in f.attrs:
            unknown.append(dict(kind="orientation", ref=ref, expected=spec))
        elif _wrong_orientation(f.side, f.rot, spec):
            conflicts.append(dict(kind="orientation", ref=ref, actual=[f.side, f.rot],
                                  expected=spec, confidence=spec["confidence"]))
    areas = []
    for i, ko in enumerate(board.keepouts):
        forbid = {k for k in _KINDS if getattr(ko, k)}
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
    areas.extend(_access_area(spec, parts) for spec in regions)
    if areas:
        tree = sh.STRtree([a[0] for a in areas])
        kinds = set.union(*(a[2] for a in areas))
        conflicts.extend(_area_hits(areas, tree, _obstacles(snapshot, bodies, kinds)))
    return dict(conflicts=conflicts, unresolved=unknown, access=regions, orientation=orientation,
                scope="Planar screen only. Verify body heights, insertion, contact finish, thermal performance "
                      "and rule applicability in the editor. Inferred conflicts are advisory.")


def inspect(snapshot, request=None, *, loads=None):
    """Validate supplied currents against complete cases. Never select or apply a load."""
    from .suggest import analyze
    request = {} if request is None else request
    _fields(request, "", "survey scenarios access orientation dc_sources")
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
    from .layout_gap import annotate
    annotate(snapshot,preflight)
    preflight["pad_edges"] = pad_edges.inspect(board)
    overview = dict(parts=len(parts), pads=sum(len(f.pads) for f in board.footprints),
                    pad_edges=preflight["pad_edges"]["summary"],
                    nets=len(board.nets), locked=[f.ref for f in board.footprints if f.locked],
                    layers=board.stackup.copper, bounds_mm=None if outline.is_empty else outline.bounds,
                    keepouts=len(board.keepouts), no_pads=[f.ref for f in board.footprints if not f.pads])
    from .dc_paths import survey as circuit
    result = dict(schema="haslam.review.inspect/1", board_sha256=snapshot.saved.board_sha256,
                  circuit=circuit(board, request.get("dc_sources", {}), request.get("survey", {}).get("roles")),
                  intent_sha256=digest(request), overview=overview, parts=parts, preflight=preflight,
                  outline=mapping(outline), keepouts=[k.to_dict() for k in board.keepouts],
                  rules=board.rules.to_dict(), stackup=board.stackup.to_dict(),
                  locked_copper={key:[item.uuid for item in getattr(board, key) if item.locked]
                                 for key in ("tracks", "vias", "zones")},
                  survey=survey, scenarios=scenarios)
    if scenarios:
        result["matching_scenarios"] = matched
    return result
