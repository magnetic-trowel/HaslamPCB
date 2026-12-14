# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Recognize single contacts drawn with multiple KiCad pads.

An exposed pad sometimes includes plated thermal barrels and a back landing,
all sharing the same number. Inject at the component side only. Preserve the
barrels as finite resistors and the opposite landing as ordinary sheet metal.
This models existing footprint geometry. It never authorizes drilling.
"""

from collections import defaultdict
from types import SimpleNamespace

from shapely.geometry import Point
from shapely.ops import unary_union


def _contact(group, layers):
    fp, p, _ = group[0]
    if not p.number or len({id(f) for f, _, _ in group}) != 1:
        return
    top, back = (layers[-1], layers[0]) if fp.side == "B" else (layers[0], layers[-1])
    surfaces = {top: [], back: []}
    holes = []
    for _, pad, geom in group:
        copper = set(pad.layers).intersection(layers)
        if pad.kind == "smd" and not pad.drill and len(copper) == 1 and copper <= surfaces.keys():
            surfaces[copper.pop()].append((pad, geom))
        elif (
            pad.kind == "thru_hole"
            and pad.shape == "circle"
            and not pad.slot
            and 0 < pad.drill < pad.size[0] == pad.size[1]
            and not any(pad.offset)
            and not pad.layer_shapes
            and (copper == set(layers) or "*.Cu" in pad.layers)
        ):
            holes.append((pad, geom))
        else:
            return
    if not surfaces[top] or (surfaces[back] and not holes):
        return
    shape = unary_union([g for _, g in surfaces[top]])
    if shape.geom_type != "Polygon" or shape.is_empty or not shape.is_valid:
        return
    if not all(shape.covers(Point(q.x, q.y).buffer(q.drill / 2)) for q, _ in holes):
        return
    vias = [
        SimpleNamespace(x=q.x, y=q.y, drill=q.drill, size=q.size[0], layers=layers, type="through", net=q.net)
        for q, _ in holes
    ]
    # The sheet solver discovers active layers from traces and metal, not
    # contacts. A package may be fed entirely from its opposite side. Keep
    # the component land as real metal even if no track touches that side.
    # The solver subtracts ideal contacts before meshing the sheet.
    lands = {back: [g for _, g in surfaces[back]]}
    if vias:
        lands[top] = [shape]
    return (fp, surfaces[top][0][0], shape), vias, lands


def normalize(pads, vias, fills, layers):
    """Keep ambiguous groups unchanged so the DC gate rejects unknown splits."""
    by = defaultdict(list)
    for row in pads:
        fp, pad, _ = row
        by[fp.ref, pad.number].append(row)
    extra, sites = [], []
    sheets = {k: list(gs) for k, gs in fills.items()}
    for group in by.values():
        model = _contact(group, layers) if len(group) > 1 else None
        if model is None:
            sites.extend(group)
            continue
        site, barrels, lands = model
        sites.append(site)
        extra.extend(barrels)
        for layer, geoms in lands.items():
            if geoms:
                sheets.setdefault(layer, []).extend(geoms)
    return sites, [*vias, *extra], sheets
