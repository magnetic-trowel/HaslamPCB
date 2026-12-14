# SPDX-License-Identifier: GPL-3.0-or-later
"""Explicit annular face contact scenarios for Stage 08's two-layer stack."""
from math import isfinite

import shapely as sh

from haslam.route.arcs import track_coords
from haslam.route.critical_recheck import RoutedBoard, pad_poly


def feed_stack(board, fills, net, *, faces, plating_mm, inset_mm, pitch_mm, diagnostic=None):
    """Return (ContactStack, ordered (physical pad UUID, layer) pairs).

    faces maps every through pad UUID to the wetted copper layers. Drive
    faces of one pin from one node. The copper barrel is always present.
    No solder inside the hole or parallel axial pin path is inferred.
    Assumes straight, round, concentric plated holes and intact annuli.
    A caller-supplied diagnostic list opts into an explicit loss of wetting
    area around intruding drills. Its records require assembly review.
    """
    from .contact_stack import Barrel, ContactStack

    rb = RoutedBoard(board, fills, brief={})
    if (len(rb.cu) != 2 or not net or fills is None or not faces
            or not 0 < inset_mm < float("inf") or not 0 < plating_mm < float("inf")):
        raise ValueError("expected two layers and explicit wetting")
    top, bottom = rb.cu
    metal = {l: list(fills.get(net, {}).get(l, ())) for l in rb.cu}
    for t in board.tracks:
        if t.net == net:
            metal[t.layer].append(sh.LineString(track_coords(t)).buffer(t.width/2, quad_segs=12))
    masks, holes, seen = {}, {}, set()
    for fp, p, _ in rb.pads(net):
        if not p.uuid or p.uuid in seen:
            raise ValueError("ambiguous pad identity")
        seen.add(p.uuid)
        layers = [l for l in rb.cu if l in p.layers]
        if p.kind == "thru_hole":
            wet = tuple(faces.get(p.uuid, ()))
            if (len(layers) != 2 or not wet or not set(wet) <= set(layers)
                    or len(set(wet)) != len(wet) or p.slot or any(p.offset)
                    or not p.drill or not isfinite(p.drill) or p.drill <= 0):
                raise ValueError("unsupported pin geometry or unknown wetting")
            holes[p.uuid] = ((p.x, p.y), p.drill)
        elif p.kind == "smd" and len(layers) == 1 and not p.drill:
            wet = layers
        else:
            raise ValueError("unsupported land")
        for layer in layers:
            poly = pad_poly(fp, p, layer)
            metal[layer].append(poly)
            mask = poly.buffer(-inset_mm)
            if p.drill:
                keepout = sh.Point(p.x, p.y).buffer(p.drill/2 + inset_mm, quad_segs=32)
                if not sh.contains_properly(mask, keepout):
                    raise ValueError("unresolved annulus")
                mask = mask - keepout
            if layer in wet:
                if mask.is_empty:
                    raise ValueError("empty contact")
                masks[p.uuid, layer] = mask
    if set(faces) != holes.keys():
        raise ValueError("unmatched pin")
    for v in board.vias:
        if v.net != net:
            continue
        if (not v.uuid or v.uuid in holes or v.uuid in seen or v.type != "through"
                or not 0 < v.drill < v.size):
            raise ValueError("unsupported via")
        holes[v.uuid] = ((v.x, v.y), v.drill)
        for layer in rb.cu:
            metal[layer].append(sh.Point(v.x, v.y).buffer(v.size/2))
    # Some return vias intrude into wetting masks. Never assume
    # solderability. Only an explicitly logged diagnostic may trim them.
    if diagnostic is not None:
        for key, mask in masks.items():
            for uid, (xy, drill) in holes.items():
                if key[0] == uid:
                    continue
                void = sh.Point(xy).buffer(drill/2 + inset_mm, quad_segs=32)
                if mask.intersects(void):
                    left = mask - void
                    diagnostic.append(dict(contact=key, hole=uid, removed_mm2=mask.area-left.area))
                    if left.is_empty or left.geom_type != "Polygon":
                        raise ValueError("lost or split contact")
                    mask = left
            masks[key] = mask
    sheets = {}
    for layer, thickness in zip(rb.cu, board.stackup.cu_thickness, strict=True):
        copper = sh.union_all(metal[layer])
        for i, poly in enumerate(sh.get_parts(copper)):
            sheets[f"{layer}:{i}"] = (poly, thickness)

    def site(layer, geom):
        key, = (k for k, (p, _) in sheets.items() if k.startswith(layer+":") and p.covers(geom))
        return key

    contacts = {f"{uid}@{l}": (site(l, mask), mask) for (uid, l), mask in masks.items()}
    barrels = [Barrel(uid, xy, drill, plating_mm, rb.z[bottom]-rb.z[top],
                      site(top, sh.Point(xy)), site(bottom, sh.Point(xy)))
               for uid, (xy, drill) in holes.items()]
    return ContactStack(sheets, contacts, barrels, pitch_mm=pitch_mm), tuple(masks)


def pulse_window(model, tags, *, source, bypass, sink, winding, feed, ripple,
                 specific, leads, limits):
    """Two-state CCM input sensitivity on an explicit finite-contact feed.

    Supply three distinct physical UUIDs on the same net. Independently
    verify that bypass is a real input capacitor with the right return.
    One local capacitor or the source supplies the zero-mean switching
    pulse. All other pins float. limits specifies routing via UUIDs to
    check in A RMS. Pin power remains in the reported network loss.
    """
    import numpy as np
    from .barrel_audit import sharing_window

    pins = list(dict.fromkeys(p for p, _ in tags))
    if (not 0 < feed < winding < np.inf or not 0 <= ripple < 2*winding
            or len({source, bypass, sink}) != 3 or not {source, bypass, sink} <= set(pins)
            or set(limits).intersection(pins) or not limits
            or [k for _, k in model.tags] != [f"{p}@{l}" for p, l in tags]):
        raise ValueError("invalid pulse scenario")
    duty = feed/winding
    weights = np.repeat([1-duty, duty], 2)/2
    drive = []
    for supplier in (bypass, source):
        for state in (0, 1):
            for i in (winding-ripple/np.sqrt(12), winding+ripple/np.sqrt(12)):
                pulse = state*i-feed
                drive.append([feed*(int(p == source)-int(p == sink))
                              + pulse*(int(p == supplier)-int(p == sink)) for p in pins])
    result = model.solve(drive, specific, groups=[pins.index(p) for p, _ in tags],
                         lead_ohm=leads)
    rows = {key: amps for key, (amps, _) in result.spans.items() if key[0] in limits}
    if {key[0] for key in rows} != set(limits):
        raise ValueError("missing monitored routing via")
    cap = {k: limits[k[0]] for k in rows}
    a, b = ({k: x[i:i+4] for k, x in rows.items()} for i in (0, 4))
    window = sharing_window(a, b, weights, cap)

    def diagnostics(values, power):
        util = {k: float(np.sqrt(weights @ x**2)/cap[k]) for k, x in values.items()}
        return dict(peak_util=max(util.values()), utilization=util,
                    loss_W=float(weights @ power))

    return dict(remote_fraction=window, local=diagnostics(a, result.total_W[:4]),
                remote=diagnostics(b, result.total_W[4:]))
