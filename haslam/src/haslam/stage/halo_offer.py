# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Alternate pour outlines for partial coverage and tight via escapes on thermal planes."""
from copy import deepcopy
import math

from shapely.geometry import Polygon


def _landing(pad, trace, via, margin, width, obstacles):
    """Widen only an existing single-segment escape, preserving a printable path."""
    if (margin <= 0 or width <= 0 or not pad.is_valid or pad.intersects(via)
            or not trace.covers(pad.centroid) or not trace.covers(via.centroid)):
        return None
    # Bound the proposal by the existing trace corridor and its endpoints.
    patch = pad.union(via).convex_hull.buffer(margin)
    for g, clearance in obstacles:
        if patch.distance(g) <= clearance:
            patch = patch.difference(g.buffer(clearance / math.cos(math.pi/64), quad_segs=16))
    if (patch.geom_type != "Polygon" or not patch.is_valid or patch.interiors
            or not patch.covers(pad) or not patch.covers(via.centroid)):
        return None
    core = patch.buffer(-width/2)
    if core.geom_type == "Polygon" and core.covers(pad.centroid) and core.covers(via.centroid):
        return patch
    return None


def _grow(poly, pad, margin, obstacles):
    """Complete intersecting lands without bridging holes or claiming reserved space."""
    if not pad.is_valid or not poly.is_valid or margin <= 0:
        return None
    if not poly.intersects(pad) or not poly.intersection(pad).area:
        return None
    patch = pad.buffer(margin)
    # A pad just inside the drawn outline may still fall on its edge after
    # minimum-width erosion and refill. Include the local clearance margin.
    if poly.covers(patch):
        return None
    holes = [Polygon(ring) for ring in poly.interiors]
    for g in holes:
        patch = patch.difference(g)
    for g, clearance in obstacles:
        if patch.distance(g) <= clearance:
            # Circumscribe each circular end using the buffer's 16 chords per quadrant.
            patch = patch.difference(g.buffer(clearance / math.cos(math.pi/64), quad_segs=16))
    grown = poly.union(patch)
    if (grown.geom_type != "Polygon" or not grown.is_valid or not grown.covers(pad)
            or grown.area - poly.area <= 1e-12  # square nanometre, below board resolution
            or poly.difference(grown).area > 0 or len(grown.interiors) != len(poly.interiors)):
        return None
    return grown


def alternative(board, module):
    """Return one optional alternative in the original controller frame.

    The host plane's exact overlap depends on placement. This is a proposal,
    subject to the same placement, refill, DRC and retention gates as its parent.
    Sheet loss is the original pre-pour screen. No gain is credited for this edit.
    """
    from haslam.module import plan
    from . import integrate
    from .copper import net_clearance
    from .resources import copper_layers

    # Generate one alternative per base offer. A landing has a separate
    # margin from a full pour and must not become a new growth seed.
    if (module.get("source") or {}).get("alternative") == "complete_thermal_pads":
        return None
    thermal = {}
    for z in board.zones:
        if z.connect == "thermal" and z.net and not (z.name or "").startswith("haslam-pst:"):
            for layer in z.layers:
                key = z.net, layer
                thermal[key] = max(thermal.get(key, 0.), z.clearance or 0., z.min_thickness or 0.)
    if not thermal or not module.get("copper"):
        return None
    anchor = module["anchor"]["ref"]
    if not any(f.ref == anchor and f.side == "F" for f in board.footprints):
        return None
    p = plan(board, module, anchor, at=(0., 0., 0.))
    if p["unmatched"] or len(p["zones"]) != len(module["copper"]):
        return None
    if any(k.footprint in p["moves"] and k.copperpour for k in board.keepouts):
        return None
    shapes = list(integrate._rigid_shapes(board, p, copper_layers(board)))
    zones = [Polygon(z["outline"], z.get("holes") or []) for z in p["zones"]]
    custom = integrate._custom_reach(board)
    changes = []
    landings = []
    templates = {}
    for i, zone in enumerate(p["zones"]):
        if (zone["net"], zone["layer"]) in thermal and zone.get("connect") == "solid":
            templates.setdefault((zone["net"], zone["layer"]), i)

    def obstacles(i):
        zone = p["zones"][i]
        net, layer = zone["net"], zone["layer"]
        gap = max(zone.get("clearance") or 0., net_clearance(board, net))
        def required(n, kind, clearance):
            pair = integrate.pair_gap(board, net, n, layer, "zone", kind) if custom else 0.
            return max(gap, clearance, pair)
        margin = max(zone.get("min_thickness") or 0., zone.get("clearance") or 0., thermal[net, layer])
        other = [(shape, required(n, kind, clr)) for n, l, clr, kind, shape in shapes if n != net and l == layer]
        other.extend((zones[j], required(z["net"], "zone", max(z.get("clearance") or 0., net_clearance(board, z["net"]))))
                     for j, z in enumerate(p["zones"]) if j != i and z["layer"] == layer)
        return margin, gap, other

    for i, zone in enumerate(p["zones"]):
        net, layer = zone["net"], zone["layer"]
        if (net, layer) not in templates or zone.get("connect") != "solid":
            continue
        margin, _, other = obstacles(i)
        for n, l, _, kind, pad in shapes:
            if (n, l, kind) != (net, layer, "pad"):
                continue
            g = _grow(zones[i], pad, margin, other)
            if g is not None:
                reason = "edge_margin" if zones[i].covers(pad) else "complete_pad"
                changes.append(dict(net=net, layer=layer, zone=i, added_mm2=g.area - zones[i].area, reason=reason))
                zones[i] = g
    # An uncovered pad next to foreign copper may lack space for host
    # spokes. Offer local solid copper only along its direct via escape.
    for (net, layer), i in templates.items():
        zone = p["zones"][i]
        margin, gap, other = obstacles(i)
        own = [(k, s) for n, l, _, k, s in shapes if (n, l) == (net, layer)]
        covered = [zones[j] for j, z in enumerate(p["zones"]) if (z["net"], z["layer"]) == (net, layer)]
        width = zone.get("min_thickness") or 0.
        blockers = [(Polygon(g.exterior), c) if g.geom_type == "Polygon" else (g, c)
                    for g, c in other + [(zones[i], gap)]]
        blockers.extend((zones[j], max(gap, p["zones"][src].get("clearance") or 0.))
                        for j, src in enumerate(landings, len(p["zones"])) if p["zones"][src]["layer"] == layer)
        for k, pad in own:
            if k != "pad" or any(g.intersects(pad) for g in covered):
                continue
            if not any(g.distance(pad) < thermal[net, layer] for g, _ in other):
                continue
            exits = [(trace, via) for kind, trace in own if kind == "track" and trace.covers(pad.centroid)
                     for typ, via in own if typ == "via" and trace.covers(via.centroid)]
            for trace, via in exits:
                g = _landing(pad, trace, via, margin/2, width, blockers)
                if g is None:
                    continue
                changes.append(dict(net=net, layer=layer, zone=len(zones), added_mm2=g.area,
                                    reason="direct_via_landing"))
                landings.append(i)
                zones.append(g)
                covered.append(g)
                blockers.append((g, gap))
                break
    if not changes:
        return None
    alt = deepcopy(module)
    alt["copper"].extend(deepcopy(module["copper"][i]) for i in landings)
    for i in {x["zone"] for x in changes}:
        g = zones[i]
        alt["copper"][i].update(outline=[list(xy) for xy in g.exterior.coords],
                                holes=[[list(xy) for xy in r.coords] for r in g.interiors])
    trial = plan(board, alt, anchor, at=(0., 0., 0.))
    if (trial["unmatched"] or trial["vias_dropped"] or trial["clipped_tracks"]
            or any(p[k] != trial[k] for k in ("moves", "tracks", "vias"))
            or len(trial["zones"]) != len(zones) or integrate.internal_conflicts(board, trial)):
        return None
    alt["source"]["alternative"] = "complete_thermal_pads"
    return alt, changes
