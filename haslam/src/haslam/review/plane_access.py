# SPDX-License-Identifier: GPL-3.0-or-later
"""Optimistic reachability on a serialized drawing before zone refill.

This is a one-way test. Assume every same-net zone can occupy its entire
envelope, even through clearances, cutouts, disconnected hatching or other
nets. No cross-layer jump is possible without an explicit pad or a via.
A route that survives this relaxation still needs a real refill and DRC.
"""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

import shapely as sh

from haslam.board import kicad_file as cad
from haslam.board.geom import ARC_TOL


def _obstacle(s, net, zones):
    # A draft can retain stale fill or generated copper. Its saved triangles
    # must never be evidence of a future electrical bridge.
    if s.zones.get(net,set())-{"absent"}:
        return "requires a fresh draft without saved or legacy fills"
    if any(z.teardrop or z.footprint for z in zones):
        return "generated or footprint zones require native verification"
    if net in (s.saved.teardrops or {}).get("enabled_nets",()):
        return "teardrops can regenerate on refill"
    if any("unknown copper layers" in w or "footprint zone" in w for w in s.saved.warnings):
        return "incomplete board-zone inventory"
    layers = Counter(l for z in zones for l in z.layers)
    declared = Counter(r.layer for r in s.saved.layers if r.net==net)
    if (not layers or layers!=declared or not set(layers)<=s.z.keys()
            or any(not z.layers or z.outline.is_empty or not z.outline.is_valid for z in zones)):
        return "missing or ambiguous plane geometry"
    if s.issues.get(net):
        return ", ".join(sorted(s.issues[net]))
    if any(c["net"]==net and not c["alternate_path"] for c in s.connectivity.get("contact_limits",())):
        return "explicit contact at or below sheet resolution"
    pins = [key for key,_ in s._terminals.get(net,())]
    if len(pins)<2 or len(pins)!=len(set(pins)):
        return "ambiguous terminal identity"


def _forecast(s,net,zones):
    # Start with an independent copy of the explicit contact graph. Pads
    # and barrels have one node shared only across their declared layers.
    parent = s._parent.copy()

    def root(i):
        while i!=parent[i]:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    shapes = defaultdict(list)
    for layer,items in s._shapes.items():
        shapes[layer].extend((g,i) for name,g,i in items if name==net)
    sheets = {}
    for zone in zones:
        for layer in zone.layers:
            i = len(parent)
            parent.append(i)
            shapes[layer].append((zone.outline,i))
            sheets[i] = layer

    # Query bounding boxes deliberately. A hit may be simply a concavity,
    # a corner, or a drill hole. Crediting it only weakens our rejection.
    for layer,items in shapes.items():
        if not items:
            continue
        if layer not in s.z or any(g.is_empty or not g.is_valid for g,_ in items):
            raise ValueError("unsupported explicit geometry")
        tree = sh.STRtree([g for g,_ in items])
        for g,i in items:
            if i not in sheets:
                continue
            x,y,u,v = g.bounds
            gap = 2*max(ARC_TOL,s.board.rules.max_error)
            for k in tree.query(sh.box(x-gap,y-gap,u+gap,v+gap)):
                parent[root(items[k][1])] = root(i)

    pins,faces,planes = defaultdict(list),defaultdict(set),defaultdict(set)
    for label,i in s._terminals[net]:
        pins[root(i)].append(label)
    if len(pins)<2:
        return None
    for layer,items in shapes.items():
        for _,i in items:
            faces[root(i)].add(layer)
    for i,layer in sheets.items():
        planes[root(i)].add(layer)
    witness = sorted((dict(terminals=sorted(group),layers=sorted(faces[i]),
                           planes=sorted(planes[i])) for i,group in pins.items()),
                     key=lambda row:row["terminals"])
    reason = "No same-net path even with full plane envelopes. Connect the separated groups."
    if any(not set(row["layers"]).intersection(sheets.values()) for row in witness):
        reason = ("A terminal group cannot reach any plane layer. Route to a same-net "
                  "plated transition or connect directly to the remaining terminals.")
    return dict(net=net,groups=[row["terminals"] for row in witness],
                plane_layers=sorted(set(sheets.values())),witness=witness,reason=reason)


def _uncertain_outlines(s):
    """Check for broken or multi-ring sources simplified by the placement loader."""
    path = Path(s.board.path)
    if path.suffix.lower()!=".kicad_pcb":
        return set(s.zones)
    raw = path.read_bytes()
    if sha256(raw).hexdigest()!=s.saved.board_sha256:
        return set(s.zones)
    tree = cad.parse_board(raw.decode("utf-8"))
    uncertain = set()
    for i,z in enumerate(cad.kids(tree,"zone")):
        if cad.first(z,"keepout") is not None:
            continue
        rings = list(cad.kids(z,"polygon"))
        pts = cad._pts(cad.first(rings[0],"pts"),ARC_TOL) if len(rings)==1 else []
        if len(pts)<3 or not sh.Polygon(pts).is_valid:
            uncertain.add(cad.value(z,"uuid") or cad.value(z,"tstamp") or f"zone-{i}")
    return {row.net for row in s.saved.layers if row.zone in uncertain}


def predict(snapshot):
    """Classify physically split nets named by a zone, leaving all others alone."""
    result = dict(unreachable=[],conditional=[],unsupported=[],
                  scope="Optimistic envelopes only. Refill and check native connectivity.")
    by_net = defaultdict(list)
    for zone in snapshot.board.zones:
        if zone.net:
            by_net[zone.net].append(zone)
    for row in snapshot.saved.layers:
        if row.net:
            by_net.setdefault(row.net,[])
    uncertain = None
    for net in sorted(set(snapshot.connectivity["split_nets"]) & by_net.keys()):
        zones = by_net[net]
        try:
            reason = _obstacle(snapshot,net,zones)
            if not reason:
                failure = _forecast(snapshot,net,zones)
                if failure:
                    if uncertain is None:
                        uncertain = _uncertain_outlines(snapshot)
                    if net in uncertain:
                        reason = "verify original rings and layer extent natively"
        except (sh.errors.GEOSException, OSError, TypeError, ValueError):
            reason = "could not bound draft geometry"
        if reason:
            result["unsupported"].append(dict(net=net,reason=reason))
        elif failure:
            result["unreachable"].append(failure)
        else:
            result["conditional"].append(net)
    return result
