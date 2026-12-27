# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Project signal strokes onto an explicitly nominated return conductor."""
from collections import Counter, defaultdict
from itertools import combinations
from math import dist


def concerns(row):
    """Separate a measured gap from a projection with unverified continuity."""
    trouble = Counter(t["status"] for t in row.get("transitions", ())
                      if t["status"] in ("no_direct_contact", "unmapped_contact"))
    flags = {}
    if "error" in row:
        flags["error"] = row["error"]
    if row.get("warnings"):
        flags["warnings"] = row["warnings"][:3]
    if trouble:
        flags["transitions"] = dict(trouble)
    if flags or "uncovered_mm" not in row:
        flags["unverified"] = True
    if flags or row.get("uncovered_mm"):
        flags.update({k: row[k] for k in ("reference", "uncovered_mm") if k in row})
    return flags


def _bridges(board, net, root):
    """Find vertical contacts with copper *other than their own land* on each face."""
    import shapely as sh
    contacts = defaultdict(list)
    spans = Counter(node for items in board._shapes.values() for n, _, node in items if n == net)
    if not any(count > 1 for count in spans.values()):
        return
    for layer in board.z:
        items = [(g, node) for n, g, node in board._shapes.get(layer, ())
                 if n == net and (root is None or board._root(node) == root)]
        if not items:
            continue
        shapes = [g for g, _ in items]
        tree = sh.STRtree(shapes)
        for geom, node in items:
            if spans[node] < 2:
                continue
            if any(items[i][1] != node and geom.intersection(shapes[i]).area > 0
                   for i in tree.query(geom)):
                contacts[node].append((layer, geom))
    # Snapshot uses one node per plated contact, shared by all lands in
    # the actual span. Ordinary traces and zones have single-layer nodes.
    for faces in contacts.values():
        if len(faces) >= 2:
            p = faces[0][1].centroid
            yield (p.x, p.y), [layer for layer, _ in faces]


def _screen(board, signal, reference, layers, anchor):
    import shapely as sh
    from haslam.route.arcs import track_coords
    if reference == signal:
        return dict(error="signal and reference must be different nets")
    if any(a == b or a not in board.z or b not in board.z for a, b in layers.items()):
        return dict(error="choose distinct existing copper layers for each projection")
    fills = {}
    for net in (signal, reference):
        states = board.zones.get(net, set())
        if states - {"saved_unverified"}:
            return dict(error=f"{net} needs a native refill or has unsupported fill", fills=sorted(states))
        if board.issues.get(net):
            return dict(error=f"{net} has unresolved copper contacts", issues=sorted(board.issues[net]))
        if states:
            fills[net] = sorted(states)
    strokes = [t for t in board.board.tracks if t.net == signal]
    if not strokes:
        return dict(error="no signal strokes to project")
    missing = {t.layer for t in strokes} - layers.keys()
    if missing:
        return dict(error="missing return assignment for routed layers", missing_layers=sorted(missing))
    warnings = []
    if fills:
        warnings.append("conditional on saved fills, verify with native refill")
    if signal in board.connectivity["split_nets"]:
        warnings.append("signal terminals disconnected, projection covers existing strokes only")
    terminals = board._terminals.get(reference, ())
    chosen = [node for pad, node in terminals if anchor is None or pad == anchor]
    if anchor is not None and len(chosen) != 1:
        return dict(error="unknown or ambiguous reference anchor")
    roots = {board._root(node) for node in chosen}
    if len(roots) > 1:
        return dict(error="reference terminals disconnected, specify an anchor")
    if not roots:
        warnings.append("no reference pad, copper projection cannot establish a connected return")
    if reference in board.connectivity["split_nets"]:
        warnings.append("reference terminals disconnected, only the anchor component counts")
    root = next(iter(roots), None)
    islands = [(l, g, board._root(node)) for l, items in board._shapes.items()
               for n, g, node in items if n == reference]
    if not islands:
        return dict(error="no copper on reference net")
    if root is not None and any(k != root for _, _, k in islands):
        warnings.append("excluded reference copper disconnected from anchor component")
    planes = {}
    for layer in set(layers.values()):
        copper = sh.union_all([g for l, g, k in islands if layer == l and (root is None or k == root)])
        # A fill may include solid metal where the connected land will be drilled.
        holes = [sh.Point(v.x, v.y).buffer(v.drill/2) for v in board.board.vias
                 if v.net == reference and layer in v.layers and v.drill > 0]
        planes[layer] = copper.difference(sh.union_all(holes)) if holes else copper
    gaps = []
    length = 0.
    for t in strokes:
        layer = layers[t.layer]
        line = sh.LineString(track_coords(t))
        length += line.length
        for gap in sh.get_parts(line.difference(planes[layer])):
            if gap.length > 0:
                gaps.append(dict(signal_layer=t.layer, reference_layer=layer, stroke=t.uuid,
                                 start_mm=list(gap.coords[0]), end_mm=list(gap.coords[-1]),
                                 length_mm=gap.length))
    if not length:
        return dict(error="zero-length signal strokes")
    changes = list(_bridges(board, signal, None))
    bridges = list(_bridges(board, reference, root)) if changes else []
    transitions = []
    for xy, contacts in changes:
        for a, b in combinations(contacts, 2):
            row = dict(xy_mm=list(xy), signal_layers=[a, b])
            transitions.append(row)
            if a not in layers or b not in layers:
                row["status"] = "unmapped_contact"
                continue
            ra, rb = layers[a], layers[b]
            row["reference_layers"] = [ra, rb]
            if ra == rb:
                row["status"] = "same_reference_layer"
                continue
            choices = [(dist(xy, p), p) for p, faces in bridges if ra in faces and rb in faces]
            if choices:
                distance, point = min(choices)
                row.update(status="direct_contact_candidate", nearest_mm=distance, contact_mm=list(point))
            else:
                row["status"] = "no_direct_contact"
    return dict(reference=reference, layers=layers, anchor=anchor, fills=fills, warnings=warnings,
                coverage="saved stroke centerlines and direct plated contacts only, no field or path solve",
                projected_mm=length, uncovered_mm=sum(g["length_mm"] for g in gaps),
                gaps=gaps, transitions=transitions)


def analyze(snapshot, requests):
    """Return one screen per signal. Unknown geometry is never an empty success."""
    import shapely as sh
    if not isinstance(requests, dict) or not requests:
        raise ValueError("expected a nonempty return request keyed by signal")
    result = {}
    for signal, spec in requests.items():
        if not isinstance(spec, dict) or spec.keys() - {"reference", "layers", "anchor"}:
            raise ValueError("use reference, layers and optional anchor for each signal")
        layers = spec.get("layers")
        if not isinstance(layers, dict) or not layers:
            raise ValueError("map signal layers to return layers")
        names = [signal, spec.get("reference"), *layers, *layers.values()]
        if "anchor" in spec:
            names.append(spec["anchor"])
        if not all(isinstance(s, str) and s.strip() for s in names):
            raise ValueError("use nonempty net, layer and pad names")
        try:
            result[signal] = _screen(snapshot, signal, spec["reference"], layers, spec.get("anchor"))
        except sh.errors.GEOSException:
            result[signal] = dict(error="could not resolve saved copper geometry")
    return result
