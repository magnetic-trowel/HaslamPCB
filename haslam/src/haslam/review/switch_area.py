# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep a feed/return edit fixed and vary only its compact-node pours.

These are independent editor requests. The area model chooses where to
sample, never where to accept a board. Full and no-addition controls
remain available. Only saved, refilled copies support a comparison.
"""
from collections import defaultdict
import math

import shapely as sh

from . import distribute as D
from .fills import _areas
from .reinforce import _contacts, _view
from .summary import digest


def _target(initial, extra):
    """For an isolated stripe, split the normalized DC gain/area trade.

    With R proportional to 1/A, the largest separation of the trade curve
    from the chord connecting its endpoints occurs at A=sqrt(A0*A1).
    Use the rationalized expression for small increments.
    """
    if initial<=0 or extra<=0:
        return 0.
    a = math.sqrt(initial)
    return extra*a/(a+math.sqrt(initial+extra))


def _occupied(snapshot, net, layer):
    shapes = [g for n,g,_ in snapshot._shapes.get(layer,()) if n==net]
    shapes.extend(snapshot.fills.get(net,{}).get(layer,()))
    holes = list(snapshot._holes)+[g for _,g in snapshot._plated.get(layer,())]
    return sh.union_all(shapes),sh.union_all(holes)


def _clip(donor, occupied, lanes, budget):
    """Bisect shared current-per-width, measuring overlap and one-sided space.

    On separate strips minimize sum(I² L / w) at fixed sum(w L).
    The optimum widths are proportional to absolute branch current.
    Geometry clipping and intersections break this idealization, so
    measure actual new union area for every step. Re-solve each result.
    """
    active = [(line,w,i) for line,w,i in lanes if i>0 and line.length and line.intersects(donor)]
    if not active or budget<=0:
        return
    x0,y0,x1,y1 = donor.bounds
    bound = 2*math.hypot(x1-x0,y1-y0)
    def copper(scale):
        parts = [line.buffer(min(bound,max(w,scale*i))/2,quad_segs=4)
                 for line,w,i in active if max(w,scale*i)>0]
        g = donor.intersection(sh.union_all(parts))
        return g,g.difference(occupied).area
    best = None
    lo,hi = 0.,bound
    # Very small currents never warrant an unbounded geometric offset.
    while hi-lo>D._GRID:
        mid = (lo+hi)/2
        g,cost = copper(mid)
        if cost>budget:
            hi = mid
        else:
            lo = mid
            best = g
    return best


def _paths(snapshot, net, row, profile, mode):
    if mode=="follow":
        return profile["paths"]
    paths = defaultdict(list)
    for layer,p,q,share in _contacts(snapshot,net,row):
        if share>0:
            paths[layer].append((sh.LineString([p.centroid,q.centroid]),0.,share))
    return paths


def _shapes(snapshot, net, row, profile, layers, mode):
    paths = _paths(snapshot,net,row,profile,mode)
    for layer,donor in sorted(layers.items()):
        lanes = paths.get(layer,())
        old,holes = _occupied(snapshot,net,layer)
        occupied = old.union(holes)
        active = [line.buffer(w/2,quad_segs=4) for line,w,i in profile["paths"].get(layer,()) if i>0]
        if not active or not lanes:
            continue
        area = sh.union_all(active).intersection(old).difference(holes).area
        extra = donor.difference(occupied).area
        shape = _clip(donor,occupied,lanes,_target(area,extra))
        if shape is None:
            continue
        for g in _areas(shape):
            # Avoid outlines which would disappear in the editor. Every
            # additive strip needs printable contact with its own copper.
            if g.intersection(old).area<D._ZONE_WEB**2:
                continue
            for part in D._zone_parts(g)[0]:
                if part.difference(occupied).area>D._ZONE_WEB**2:
                    yield layer,part


def alternatives(snapshot,report,loads,source,compact,pitch):
    """Re-use the unmodified non-switch forecast. Price only changed nodes."""
    geometry = source["edit"].get("geometry",{})
    donors = defaultdict(lambda:defaultdict(list))
    rest = []
    for p in geometry.get("pours",()):
        if p["net"] in compact:
            donors[p["net"]][p["layer"]].append(sh.Polygon(p["ring"]))
        else:
            rest.append(p)
    if not donors:
        return
    targets = {}
    for net,by_layer in sorted(donors.items()):
        row = report["results"][net]
        profile = D._profile(snapshot,net,loads[net],pitch,row)
        if "error" in profile:
            raise ValueError(profile["error"])
        targets[net] = row,profile,{l:sh.union_all(gg) for l,gg in by_layer.items()}

    seen = {digest(source["edit"])}
    for mode in ("held","follow","bridge"):
        view = _view(snapshot)
        pours = list(rest)
        delta = dict(source["estimated_delta_W"])
        drop = dict(source["estimated_drop_V"])
        area = dict.fromkeys(sorted(compact),0.)
        nets = set(source["nets"])-set(targets)
        for net,(row,profile,layers) in targets.items():
            delta.pop(net,None)
            drop.pop(net,None)
            if mode=="held":
                continue
            pieces = defaultdict(list)
            for layer,part in _shapes(snapshot,net,row,profile,layers,mode):
                pieces[layer].append(part)
                pours.append(dict(net=net,layer=layer,ring=[list(p) for p in part.exterior.coords[:-1]]))
            if not pieces:
                continue
            for layer,parts in pieces.items():
                union = sh.union_all(parts)
                old,holes = _occupied(snapshot,net,layer)
                area[net] += union.difference(old.union(holes)).area
                view.fills.setdefault(net,{}).setdefault(layer,[]).extend(_areas(union))
            nets.add(net)
            result = view.solve(net,loads[net],pitch=pitch)
            if "error" in result:
                raise ValueError(result["error"])
            delta[net] = result["loss_W"]-row["loss_W"]
            drop[net] = result["drop_V"]
        edit = dict(source["edit"],geometry=dict(geometry,pours=pours))
        if not any(edit["geometry"].get(k) for k in ("tracks","vias","pours")):
            edit.pop("geometry")
        if not edit or not nets or digest(edit) in seen:
            continue
        seen.add(digest(edit))
        yield dict(kind="switch-"+mode,edit=edit,nets=sorted(nets),
                   exposed_planes=source.get("exposed_planes",[]),estimated_delta_W=delta,
                   estimated_drop_V=drop,estimated_compact_added_mm2=area,
                   model=source.get("model","preview"),derived_from=source["kind"])
