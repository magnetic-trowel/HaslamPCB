# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Integrate the solved DC field over exclusive track footprints."""
import math

import numpy as np
import shapely as sh


def _flux(tri, density, axis, origin, thickness):
    """Sum element currents across the cut using the assembled FEM weak form.

    For each element interpolate the binary far-side indicator H at its
    vertices. Integrating J dot grad(H) gives the negative sum of the
    far-side nodal injections by the weak form. Interior nodal residuals
    cancel. Thus a complete cut separating a passive stub has zero net
    current even on a coarse mesh. Raw normal J is discontinuous there.
    """
    # If the cut passes through a vertex, use a displaced cut instead of
    # assigning the vertex to both sides of a partial section.
    dots = (tri-origin) @ axis
    if np.any(np.abs(dots)<1e-10):
        return None
    h = (dots>0).astype(float)
    u,v = tri[:,1]-tri[:,0], tri[:,2]-tri[:,0]
    orient = np.sign(u[:,0]*v[:,1]-u[:,1]*v[:,0])
    if not orient.all():
        return None
    # Twice the signed area times grad H, using the two edge vectors.
    w = (h[:,1]-h[:,0])[:,None]*v - (h[:,2]-h[:,0])[:,None]*u
    return thickness*.5*math.fsum(orient*(density[:,0]*w[:,1]-density[:,1]*w[:,0]))


def _sections(track, cells, tree, obstacles, index, triangles, density, thickness):
    """Use only complete transverse cuts outside pads, vias and shared metal."""
    line = sh.LineString((track.start,track.end))
    if track.mid or not line.length or track.width <= 0:
        return dict(section_status="arc or degenerate")
    tangent = (np.asarray(track.end)-track.start)/line.length
    offset = tangent[::-1]*[-1.,1.]*track.width/2
    samples = []
    for x in (.2113248654,.5,.7886751346):
        for shift in (0.,1e-5,-1e-5):
            point = np.asarray(track.start) + (x+shift)*line.length*tangent
            cut = sh.LineString([point-offset,point+offset])
            hits = obstacles.query(cut, predicate="intersects")
            if (hits!=index).any():
                break
            ids = tree.query(cut, predicate="intersects")
            lengths = sh.length(sh.intersection(cells[ids],cut))
            if not math.isclose(float(lengths.sum()),track.width,abs_tol=3e-7,rel_tol=1e-6):
                continue
            current = _flux(triangles[ids],density[ids],tangent,point,thickness)
            if current is None or not math.isfinite(current):
                continue
            samples.append(dict(fraction=x+shift,current_A=current))
            break
    return dict(sections=samples,section_status="sampled" if len(samples)==3 else
                "partial" if samples else "shared copper, contacts or incomplete cuts")


def attribute(strokes, pours, triangles, watts, *, density=None, thickness=None, contacts=()):
    """Linear FEM has uniform dissipation per element. Clip boundary elements
    to each stroke. Never count an overlap as two independent losses.
    """
    total = float(watts.sum())
    if not strokes:
        return dict(tracks=[], shared_or_pour_W=total)
    tracks, shapes = zip(*strokes)
    obstacles = sh.STRtree([*shapes, *pours])
    sections = sh.STRtree([*shapes, *pours, *contacts]) if density is not None else None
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
        if density is not None:
            rows[-1].update(_sections(track,cells,tree,sections,i,triangles,density,thickness))
    residual = total - math.fsum(r["exclusive_loss_W"] for r in rows)
    if residual < -max(1e-14, total*1e-7):
        raise ValueError("track attribution exceeded sheet loss")
    rows.sort(key=lambda r: -r["exclusive_loss_W"])
    return dict(tracks=rows, shared_or_pour_W=max(0., residual))
