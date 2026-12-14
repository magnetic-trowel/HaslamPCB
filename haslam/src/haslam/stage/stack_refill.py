# SPDX-License-Identifier: GPL-3.0-or-later
"""Explicit two-layer reconstruction for finite-contact diagnostic replay."""

import shapely as sh

from haslam.route import arcs
from haslam.route.critical_recheck import RoutedBoard

from .contact_stack import Barrel, ContactStack


def from_refill(board, fills, net, *, pitch_mm, plating_mm, inset_mm):
    """Use actual fills, SMD pad UUIDs and through vias. No implicit ties.

    Sheet IDs are layer:index. A floating copper island stops the replay.
    The caller must check DRC, assembly and physical contact evidence.
    """
    rb = RoutedBoard(board, fills, brief={})
    if len(rb.cu) != 2 or not net or fills is None or not 0 <= inset_mm < float("inf"):
        raise ValueError("expected two layers and explicit fills")
    top, bottom = rb.cu
    shapes = {l: list(fills.get(net, {}).get(l, ())) for l in rb.cu}
    for t in board.tracks:
        if t.net != net:
            continue
        if t.width <= 0:
            raise ValueError("invalid width")
        path = (
            arcs.arc_coords(*arcs.sme_to_csa(t.start, t.mid, t.end))
            if t.mid
            else [t.start, t.end]
        )
        shapes[t.layer].append(sh.LineString(path).buffer(t.width / 2, quad_segs=12))
    masks = {}
    for _, p, poly in rb.pads(net):
        layers = set(p.layers) & set(rb.cu)
        if (
            p.kind != "smd"
            or len(layers) != 1
            or not p.uuid
            or p.uuid in masks
            or p.drill
        ):
            raise ValueError("requires unique SMD contacts")
        l = layers.pop()
        shapes[l].append(poly)
        masks[p.uuid] = (l, poly.buffer(-inset_mm))
    vias = [v for v in board.vias if v.net == net]
    for v in vias:
        if v.type not in ("through", "", None) or v.size <= v.drill:
            raise ValueError("unsupported via")
        for l in rb.cu:
            shapes[l].append(sh.Point(v.x, v.y).buffer(v.size / 2))
    sheets = {}
    for l, t in zip(rb.cu, board.stackup.cu_thickness, strict=True):
        for j, part in enumerate(sh.get_parts(sh.union_all(shapes[l]))):
            sheets[f"{l}:{j}"] = (part, t)

    def site(layer, g):
        hits = [
            k
            for k, (p, _) in sheets.items()
            if k.startswith(layer + ":") and p.covers(g)
        ]
        if len(hits) != 1:
            raise ValueError("ambiguous site")
        return hits[0]

    contacts = {key: (site(l, g), g) for key, (l, g) in masks.items()}
    barrels = [
        Barrel(
            v.uuid,
            (v.x, v.y),
            v.drill,
            plating_mm,
            rb.thickness,
            site(top, sh.Point(v.x, v.y)),
            site(bottom, sh.Point(v.x, v.y)),
        )
        for v in vias
    ]
    return ContactStack(sheets, contacts, barrels, pitch_mm=pitch_mm)
