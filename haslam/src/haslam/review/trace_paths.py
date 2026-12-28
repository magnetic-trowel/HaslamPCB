# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Supplementary track paths on a saved thermal land. Keep zone counts unchanged."""
import shapely as sh


def trace_paths(land, gap, pad_metal, tracks, pours, holes=(), *, board=None, steps=32):
    """Measure explicit same-net metal, independently of saved thermal spokes.

    Caller supplies just one net, copper layer and observed pad. A local exit can
    be part of the same web as a pour. It is not a second independent current
    path and does not verify a project's required number of resolved spokes.
    """
    from .spokes import _areas, _crossings, _GRID
    if not tracks or pad_metal.is_empty:
        return None
    actual=sh.union_all(tracks,grid_size=_GRID)
    if board is not None:
        actual=actual.intersection(board,grid_size=_GRID)
    if holes:
        actual=actual.difference(sh.union_all(holes),grid_size=_GRID)
    rim=sh.set_precision(land.buffer(gap,quad_segs=steps),_GRID)
    attached=[g for g in _areas(actual) if g.intersection(pad_metal).area>0
              and g.difference(rim).area>0]
    if not attached:
        return None
    result=_crossings(land,gap,attached,steps=steps)
    if result["count"]==0:
        return None
    routes=sh.union_all(attached)
    contact=sh.union_all([p.intersection(routes,grid_size=_GRID) for p in pours if p.intersects(routes)])
    return dict(count=result["count"],widths_mm=result["widths_mm"],state=result["state"],
                overlaps_pour_in_gap=bool(contact.intersection(rim.difference(land)).area>0),
                touches_pour_beyond_gap=bool(contact.difference(rim).area>0))


def explicit(snapshot, key, pin, land, gap, peers, cache, *, steps=32):
    """Use the existing net/layer shape index. Build a drill index only on demand."""
    metal,tree=peers
    net,layer=key
    if key not in cache:
        cache[key]={id(g) for _,g in snapshot._strokes.get(key,())}
    traces=cache[key]
    if not traces:
        return None
    local=[metal[i] for i in tree.query(land,predicate="dwithin",distance=gap)]
    tracks=[g for g,_ in local if id(g) in traces]
    if not tracks:
        return None
    if "board" not in cache:
        cache["board"]=sh.union_all(snapshot.board.outline)
    board=cache["board"]
    if board.is_empty or not board.is_valid:
        return {"state":"unresolved outline"}
    pad=sh.union_all([g for g,node in local if snapshot._electrodes.get(node)==pin
                      and g.intersection(land).area>0])
    if layer not in cache:
        voids=list(snapshot._holes)+[g for _,g in snapshot._plated.get(layer,())]
        cache[layer]=voids,sh.STRtree(voids)
    voids,drills=cache[layer]
    area=sh.union_all(tracks).envelope
    holes=[voids[i] for i in drills.query(area)]
    if "fills" not in cache:
        cache["fills"]={id(g) for r in snapshot.saved.layers if r.status=="saved_unverified"
                        for g in r.polygons}
    fills=[metal[i][0] for i in tree.query(area) if id(metal[i][0]) in cache["fills"]]
    return trace_paths(land,gap,pad,tracks,fills,holes,board=board,steps=steps)


def supplement(obs, snapshot, key, pin, land, gap, peers, cache, *, steps=32):
    """Add context without ever removing or revising a zone-only observation."""
    if obs.get("count") not in (0,1):
        return obs
    try:
        detail=explicit(snapshot,key,pin,land,gap,peers,cache,steps=steps)
    except (ArithmeticError,ValueError,sh.errors.GEOSException):
        detail={"state":"unresolved trace geometry"}
    return dict(obs,explicit_tracks=detail) if detail else obs
