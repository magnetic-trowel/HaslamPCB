# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Integrate the solved DC field over exclusive track footprints."""
import math

import numpy as np
import shapely as sh


def attribute(strokes, pours, triangles, watts):
    """Linear FEM has uniform dissipation per element. Clip boundary elements
    to each stroke. Never count an overlap as two independent losses.
    """
    total = float(watts.sum())
    if not strokes:
        return dict(tracks=[], shared_or_pour_W=total)
    tracks, shapes = zip(*strokes)
    obstacles = sh.STRtree([*shapes, *pours])
    cells = sh.polygons(triangles)
    tree = sh.STRtree(cells)
    rows = []
    for i, (track, shape) in enumerate(zip(tracks, shapes)):
        ids = obstacles.query(shape, predicate="intersects")
        others = obstacles.geometries[ids[ids != i]]
        region = shape.difference(sh.union_all(others)) if len(others) else shape
        selected = tree.query(region, predicate="intersects")
        pieces = cells[selected]
        within = sh.covers(region, pieces)
        loss = float(watts[selected[within]].sum())
        boundary = pieces[~within]
        if len(boundary):
            frac = sh.area(sh.intersection(boundary, region)) / sh.area(boundary)
            loss += float(watts[selected[~within]] @ np.clip(frac, 0., 1.))
        rows.append(dict(uuid=track.uuid, layer=track.layer, start_mm=track.start, end_mm=track.end,
                         mid_mm=track.mid, width_mm=track.width, locked=track.locked, exclusive_loss_W=loss))
    residual = total - math.fsum(r["exclusive_loss_W"] for r in rows)
    if residual < -max(1e-14, total*1e-7):
        raise ValueError("track attribution exceeded sheet loss")
    rows.sort(key=lambda r: -r["exclusive_loss_W"])
    return dict(tracks=rows, shared_or_pour_W=max(0., residual))
