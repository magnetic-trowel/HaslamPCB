# SPDX-License-Identifier: GPL-3.0-or-later
"""Names and short, coordinate-only evidence for fixed copper on a blank board."""


NEXT = ("Preserve fixed copper artwork. Use --sketch, then --layout with route_trials enabled "
        "and --stage a placement copy. Route it in CAD and recheck the saved copper.")


def shapes(artwork):
    for layer, polygons in artwork.items():
        for i, polygon in enumerate(polygons,1):
            yield f"art:{layer}:{i}", layer, polygon


def _mm(point):
    return [round(float(v),6) for v in point]


def inventory(artwork):
    """Do not mistake a bounding box for a keepout or fill."""
    rows=[]
    for key,layer,g in shapes(artwork):
        if g.is_empty or not g.is_valid:
            rows.append(dict(key=key,layer=layer,unresolved=True))
            continue
        record=dict(key=key,layer=layer,bounds_mm=_mm(g.bounds),area_mm2=round(g.area,6))
        if g.interiors:
            record.update(holes_mm=[_mm(h.bounds) for h in g.interiors])
        rows.append(record)
    return dict(regions=rows,scope="Fixed copper without a net. Boxes bound the shape and any holes, "
                "not clearance zones. Exact geometry is checked in --layout with route_trials. "
                "Check text, artwork and final routes in CAD.")


def contact(pin,face,g,other,layer,h,gap):
    import shapely as sh
    detail = dict(pin=pin,blocker=other,reason="copper or drill spacing",
                  required_mm=gap,actual_mm=round(g.distance(h),6),
                  feature="drill" if face=="*" else "pad",
                  obstacle="drill" if layer=="*" else "copper",
                  layer=face if layer=="*" and face!="*" else layer,
                  obstacle_bounds_mm=_mm(h.bounds))
    line = sh.shortest_line(g,h)
    if line is not None and not line.is_empty:
        detail["nearest_mm"]=[_mm(p) for p in line.coords]
    return detail
