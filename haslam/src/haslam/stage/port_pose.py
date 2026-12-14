# SPDX-License-Identifier: GPL-3.0-or-later
"""Eligibility screen for fixed-metal two-land translations, mm."""
from math import isfinite

import shapely as sh
from shapely.affinity import translate

from haslam.board import transform
from haslam.route.critical_recheck import pad_poly
from . import assembly


def translations(board, fills, fp, offsets, *, permissions):
    """Return each offset's rejection reasons. Empty reasons allow repricing.

    A single filled region on each net must span both versions of its pad.
    Keepouts, actual refill, DRC, mask, unrelated paths and end-to-end
    assembly checks remain mandatory. Does not test electrical equivalence.
    """
    if (fp.locked or not any(other is fp for other in board.footprints)
            or not fp.on_board or len(fp.pads) != 2 or not board.outline
            or not all(p.net and p.kind == "smd" and not p.drill for p in fp.pads)
            or len({p.net for p in fp.pads}) != 2):
        raise ValueError("requires movable two-net SMD")
    layer = fp.side+".Cu"
    shapes = []
    for p in fp.pads:
        if layer not in p.layers:
            raise ValueError("unexpected pad layer")
        geom = pad_poly(fp, p, layer)
        regions = [g for g in fills.get(p.net, {}).get(layer, ()) if g.covers(geom)]
        shapes.append((p, geom, regions))
    outline = sh.union_all(board.outline)
    bodies = []

    def extents(part):
        for side, which in zip(transform.courtyard_layers(part), ("extent", "opposite")):
            for poly in transform.courtyard(part, which=which):
                yield side, poly

    obstacles = {}
    for other in board.footprints:
        if other is fp:
            bodies.extend(extents(fp))
        elif other.on_board:
            for side, poly in extents(other):
                obstacles.setdefault(side, []).append(poly)
    if not bodies:
        raise ValueError("missing moving body")
    trees = {side: sh.STRtree(parts) for side, parts in obstacles.items()}
    out = {}
    for dx, dy in offsets:
        if not isfinite(dx) or not isfinite(dy):
            raise ValueError("nonfinite offset")
        reasons = set()
        for side, body in bodies:
            moved = translate(body, dx, dy)
            if not outline.covers(moved):
                reasons.add("outline")
            if side in trees and trees[side].query(moved, predicate="intersects").size:
                reasons.add("courtyard")
        pads = []
        for p, geom, regions in shapes:
            target = translate(geom, dx, dy)
            if len(regions) != 1 or not regions[0].covers(target):
                reasons.add("not on intact pour")
            pads.append((fp.ref, p.number, p.net, target))
        if assembly.violations(permissions, pads, board.vias):
            reasons.add("assembly")
        out[dx, dy] = tuple(sorted(reasons))
    return out


def refill_review(before, after):
    """Invalidate fixed-metal scores on material fill changes on any net.

    Pass complete fills_of dictionaries, including both affected nets.
    Use the existing displacement threshold of 1 square micrometre per
    net and layer. This checks fill only. Independently verify tracks,
    holes, terminal identity, stack, connectivity, DRC and assembly.
    """
    from .neck_profile import displaced

    def index(fills):
        if not fills or not all(fills):
            raise ValueError("missing refill")
        return {(layer, net): gs for net, layers in fills.items() for layer, gs in layers.items()}

    a, b = index(before), index(after)
    if not a or not b:
        raise ValueError("empty refill")
    removed = displaced(a, b, None)
    added = [dict(layer=x["layer"], net=x["net"], gained_mm2=x["lost_mm2"])
             for x in displaced(b, a, None)]
    return dict(removed=removed, added=added, rebuild=bool(removed or added), verified=False)
