# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Carry declared board-space constraints through copper trials and replay.

The input request is the source of truth. An old preflight result cannot
prove that a new width, drill or refilled island leaves an antenna clear.
Keep this module light so reading a saved decision needs no geometry stack.
"""
from .summary import digest


def bound_intent(report):
    """Reject stale, incomplete or changed intent before expanding an edit."""
    inventory = report.get("inspect")
    if inventory is None and "intent" not in report:
        return None
    request = report.get("intent", {})
    if (not isinstance(request, dict) or not isinstance(inventory, dict)
            or inventory.get("board_sha256") != report.get("board_sha256")
            or inventory.get("intent_sha256") != digest(request)):
        raise ValueError("missing or changed board intent, rerun with the original --intent")
    return report.get("intent")


def declared(preflight):
    """Return explicit conflicts. A guessed approach or body overhang is advisory."""
    issues = []
    for row in preflight["conflicts"]:
        if row.get("confidence") != "declared":
            continue
        parts = ["declared", row["kind"], str(row.get("ref") or row.get("id", ""))]
        if "obstacle" in row:
            parts.extend([row["layer"], row["obstacle"], row["blocker"]])
        issues.append(" ".join(parts).strip())
    for row in preflight["unresolved"]:
        if row.get("kind") == "orientation" and row["expected"]["confidence"] == "declared":
            issues.append("unresolved declared orientation " + row["ref"])
    return issues


def conflicts(snapshot, intent, *, loads=None):
    """Reinspect actual saved copper, including refilled zones and component poses."""
    if intent is None:
        return []
    from .intent import inspect
    return declared(inspect(snapshot, intent, loads=loads)["preflight"])


def require(snapshot, intent, *, loads=None):
    issues = conflicts(snapshot, intent, loads=loads)
    if issues:
        raise ValueError("board intent conflict: " + issues[0])


def regions(intent):
    """User-specified copper exclusions, without inferred access corridors.

    These are the two access kinds that forbid copper in intent._preflight.
    Other kinds restrict bodies only, which a staged copper edit cannot move.
    The full preflight is still required after native refill.
    """
    if not intent:
        return {}
    import shapely as sh
    result = {}
    for item in intent.get("access", ()):
        if item["confidence"] == "declared" and item["kind"] in ("antenna", "fingers"):
            name = f"declared {item['kind']} {item['ref']}"
            result.setdefault(item["side"]+".Cu", []).append((name, sh.Polygon(item["ring"])))
    return result


def constrained(snapshot, areas):
    """Let existing geometry searches find room around user-declared exclusions.

    These temporary rules are for the copper search only. Keep the original
    snapshot for measurements, staging, identity and all saved files.
    """
    if not areas:
        return snapshot
    from copy import copy
    from dataclasses import replace
    from haslam.board.model import Keepout
    view = copy(snapshot)
    rules = list(snapshot.board.keepouts)
    for layer, items in areas.items():
        for name, boundary in items:
            rules.append(Keepout("",name,[layer],boundary,tracks=True,vias=True,copperpour=True))
    view.board = replace(snapshot.board, keepouts=rules)
    return view


def _protected_index(snapshot, keep):
    """Group the evidence used by trade.preserved for explanations only."""
    from collections import defaultdict
    board = snapshot.board
    items = defaultdict(lambda: defaultdict(list))

    def primitive(obj):
        data = obj.to_dict()
        data.pop("uuid", None)
        if hasattr(obj, "outline"):
            data["outline"] = obj.outline.normalize().wkb_hex
        return digest(data)

    for group, kind in ((board.tracks, "solid"), (board.vias, "solid"), (board.zones, "zone")):
        for obj in group:
            if obj.net in keep:
                stamp = primitive(obj)
                for layer in obj.layers if hasattr(obj, "layers") else [obj.layer]:
                    items[obj.net, layer][kind].append(stamp)
    for net in keep:
        for terminal, geom, layers in snapshot.pads.get(net, ()):
            stamp = (terminal, geom.normalize().wkb, sorted(layers))
            for layer in layers:
                items[net, layer]["contact"].append(stamp)
        for layer, shapes in snapshot.fills.get(net, {}).items():
            for geom in shapes:
                items[net, layer]["saved_fill"].append(geom.normalize().wkb)
    for bucket in items.values():
        for stamps in bucket.values():
            stamps.sort()
    other = dict(locked_poses=sorted((f.ref,f.x,f.y,f.rot,f.side) for f in board.footprints if f.locked),
                 board_keepouts=sorted(primitive(k) for k in board.keepouts if not k.footprint))
    return items, other


def _fill_shape(snapshot, net, layer):
    """A known absence of zones is distinct from a zone with missing fill."""
    import shapely as sh
    rows = [r for r in snapshot.saved.layers if r.net == net and r.layer == layer]
    shapes = snapshot.fills.get(net, {}).get(layer, ())
    if (any(r.status != "saved_unverified" for r in rows)
            or not shapes and any(z.net == net and layer in z.layers for z in snapshot.board.zones)):
        return None, None
    if not shapes:
        return sh.GeometryCollection(), dict(regions=0, holes=0)
    if any(not g.is_valid for g in shapes):
        return None, None
    area = sh.union_all(shapes)
    if not area.is_valid or area.geom_type not in ("Polygon", "MultiPolygon"):
        return None, None
    parts = sh.get_parts(area)
    return area, dict(regions=len(parts), holes=sum(len(g.interiors) for g in parts))


def _fill_change(original, revised, net, layer):
    import math
    from shapely.errors import GEOSException
    before = after = delta = None
    try:
        a, before = _fill_shape(original, net, layer)
        b, after = _fill_shape(revised, net, layer)
        if a is not None and b is not None:
            area = a.symmetric_difference(b).area
            if math.isfinite(area):
                delta = area
    except (GEOSException, ValueError, ArithmeticError):
        # A diagnostic must never turn a failed protection check into a pass.
        pass
    return dict(before=before, after=after, fill_symmetric_difference_mm2=delta,
                fill_topology_available=before is not None and after is not None)


def protected_changes(original_snapshot, new_snapshot, fixed):
    """Explain protected differences without changing the exact acceptance rule.

    Union fills only on changed net/layer pairs. Region and hole counts apply
    to saved fill, without tracks, pads or vias. A zero area difference does
    not override a change in the underlying protected polygons.
    """
    import math
    def locked(s):
        b = s.board
        return {v.net for group in (b.tracks, b.vias, b.zones) for v in group if v.locked}
    old, new = locked(original_snapshot), locked(new_snapshot)
    keep = set(fixed) | old | new
    a, p = _protected_index(original_snapshot, keep)
    b, q = _protected_index(new_snapshot, keep)
    other = [key for key in p if p[key] != q[key]]
    from .trade import fixed_drawing
    if fixed_drawing(original_snapshot)!=fixed_drawing(new_snapshot):
        other.append("fixed_copper_drawing")
    if old != new:
        other.append("locked_nets")
    rows = []
    for key in sorted(a.keys() | b.keys()):
        left, right = a.get(key, {}), b.get(key, {})
        changes = sorted(k for k in left.keys() | right.keys() if left.get(k) != right.get(k))
        if changes:
            net, layer = key
            rows.append(dict(net=net, layer=layer, changes=changes,
                             **_fill_change(original_snapshot, new_snapshot, net, layer)))
    if not rows and not other:
        return {}
    deltas = [r["fill_symmetric_difference_mm2"] for r in rows]
    return dict(layers=rows, other=other,
                fill_symmetric_difference_mm2=math.fsum(deltas) if None not in deltas else None,
                scope="Saved-fill changes only for area, regions and holes. Verify connectivity separately. "
                      "Protection remains exact even for tiny changes.")
