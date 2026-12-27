# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Directional cut probes and replay of complete anchored host nets."""
from collections import defaultdict
import math
import numpy as np


def gaps(lo,hi,blocks):
    for a,b in sorted(blocks):
        if b<=lo:
            continue
        if a>lo:
            yield lo,min(hi,a)
        lo=max(lo,b)
        if lo>=hi:
            return
    if lo<hi:
        yield lo,hi


def pressure(points,rect,outline,blocks,links,pitch):
    """Price incremental overflow at host cuts through demand midpoints.

    Each disjoint gap buys whole tracks. Charge only capacity removed by
    this proposal, so an existing bottleneck is not blamed on every pose.
    This is a front-side estimate. Back-side detours remain available.
    """
    cost=np.zeros(len(points))
    for i in (0,1):
        j=1-i
        # Merge coincident demands into one probe. Cap the number of probes
        # by the number of track pitches in the outline.
        lines=[sorted((p[i],p[i+2])) for p in links if abs(p[i]-p[i+2])>=pitch]
        cuts=sorted({round((a+b)/2/pitch)*pitch for a,b in lines})
        for x in cuts:
            count=sum(a<=x<=b for a,b in lines)
            if not count:
                continue
            active=(points[:,i]+rect[i]<=x)&(points[:,i]+rect[i+2]>=x)
            if not active.any():
                continue
            t=points[active,j]
            start,end=t+rect[j],t+rect[j+2]
            capacity=0
            remain=np.zeros(len(t))
            occupied=[(b[j],b[j+2]) for b in blocks if b[i]<=x<=b[i+2]]
            for a,b in gaps(outline[j],outline[j+2],occupied):
                lanes=math.floor((b-a)/pitch)
                capacity+=lanes
                remain+=np.where((start>=b)|(end<=a),lanes,
                                 np.floor(np.maximum(0,start-a)/pitch)+np.floor(np.maximum(0,b-end)/pitch))
            cost[active]+=pitch*(np.maximum(0,count-remain)-max(0,count-capacity))
    return cost


def anchored(source,previous,exclude):
    """Only fixed-to-fixed nets with identical terminals and no existing copper."""
    def pins(board):
        terms=defaultdict(list)
        for part in board.footprints:
            for pad in part.pads:
                if pad.net:
                    geometry=tuple(repr(getattr(pad,key,None)) for key in
                                   ("kind","shape","size","layers","drill","slot","rratio","offset","lrot","clearance"))
                    outline=getattr(pad,"outline",None)
                    terms[pad.net].append((part.ref,pad.number,pad.x,pad.y,part.side,part.rot,
                                           geometry,outline.wkb if outline is not None else b""))
        return {n:sorted(ps) for n,ps in terms.items()}
    before,after=pins(source),pins(previous)
    blocked=set(exclude)
    blocked.update(p.net for f in source.footprints if not f.locked for p in f.pads)
    blocked.update(t.net for t in (*source.tracks,*source.vias,*source.zones,*previous.zones))
    blocked.update(v.net for v in previous.vias if getattr(v,"type","through")!="through" or tuple(v.layers or ())!=(source.stackup.copper[0],source.stackup.copper[-1]))
    return {n for n,ps in before.items() if n not in blocked and len(ps)>1 and after.get(n)==ps}


def transplant(src,previous,dst,exclude):
    from .dispatch import load
    from haslam.route import critical_write as w
    source,board=load(src),load(previous)
    if source.stackup.copper!=board.stackup.copper:
        return {}
    nets=anchored(source,board,exclude)
    tracks=[(t.net,t.layer,t.width,t.start,t.end,t.uuid,True,t.mid) for t in board.tracks if t.net in nets]
    vias=[(v.net,v.x,v.y,v.size,v.drill,v.uuid) for v in board.vias if v.net in nets]
    if not tracks:
        return {}
    w.append_items(src,dst,tracks,vias)
    return dict(nets=sorted({t[0] for t in tracks}),tracks=len(tracks),vias=len(vias),
                items=[t[5] for t in tracks+vias])


def blockers(board,nets,links,pitch):
    """Minimum conflicting inherited nets over direct and orthogonal escapes."""
    import shapely as sh
    if not links or not nets:
        return []
    obstacles=defaultdict(list)
    for t in board.tracks:
        if t.net in nets:
            obstacles[t.layer].append((t.net,sh.LineString([t.start,t.end]).buffer(t.width/2)))
    for v in board.vias:
        if v.net in nets:
            for layer in board.stackup.copper:
                obstacles[layer].append((v.net,sh.Point(v.x,v.y).buffer(v.size/2)))
    release=set()
    for x,y,u,v in links:
        options=[]
        for bend in ([],[(x,v)],[(u,y)]):
            route=sh.LineString([(x,y),*bend,(u,v)]).buffer(pitch)
            for layer in board.stackup.copper:
                hit=sorted({net for net,g in obstacles[layer] if route.intersects(g)})
                if hit:
                    options.append(hit)
        if options:
            release.update(min(options,key=lambda a:(len(a),a)))
    return sorted(release)


def layers(board,ground,gap):
    """Conservative cut obstacles, including via landing and return reservations."""
    from haslam.place.legalize import pad_shape
    import shapely as sh
    from .copper import _via_spec
    size,_,clearance=_via_spec(board,ground)
    result={k:[] for k in board.stackup.copper}
    for f in board.footprints:
        if f.locked:
            for p in f.pads:
                for k in result:
                    if k in p.layers or p.drill or "*.Cu" in p.layers:
                        result[k].append(pad_shape(p).buffer(max(gap,p.clearance or 0)).bounds)
    for t in board.tracks:
        line=[t.start,t.mid,t.end] if t.mid else [t.start,t.end]
        result[t.layer].append(sh.LineString(line).buffer(t.width/2+gap).bounds)
    for k,boxes in list(result.items()):
        for v in board.vias:
            r=v.size/2+gap
            boxes.append((v.x-r,v.y-r,v.x+r,v.y+r))
        boxes.extend(a.outline.buffer(gap).bounds for a in board.keepouts
                     if (a.tracks or a.vias) and k in a.layers and a.outline is not None)
        # Reserve intact reference sheets on bypass layers. A continuous
        # return is valuable even when it could be cut to route a signal.
        if k!=board.stackup.copper[0] and any(z.net==ground and k in z.layers
                and z.outline is not None and z.outline.covers(board.outline[0])
                for z in board.zones):
            del result[k]
    return result,size+2*clearance


def multilayer(points,rect,outline,model,links,pitch):
    """Score lost crossings in lane equivalents, discount detours needing two vias."""
    layers,via=model
    if not links or not layers:
        return np.zeros(len(points))
    fronts,*others=layers.values()
    all_blocks=[b for layer in layers.values() for b in layer]
    cost=pressure(points,rect,outline,fronts,links,pitch)
    if others:
        # A back-layer bypass needs a pair of legal landings through the stack.
        access=pressure(points,rect,outline,all_blocks,links,via)
        bypass=sum(pressure(points,rect,outline,boxes,links,pitch) for boxes in others)/len(others)
        cost=np.minimum(cost,2*access+bypass)
    return cost


def congestion(board,links):
    """Physical corridor fragments relative to each parent land cluster."""
    from .relax_host import envelope
    result={}
    for part in board.footprints:
        if not part.pads:
            continue
        try:
            x,y,u,v=envelope(part)
        except ValueError:
            continue
        local=[]
        for a,b,c,d in links:
            if min(a,c)<=u and max(a,c)>=x and min(b,d)<=v and max(b,d)>=y:
                local.append((a-part.x,b-part.y,c-part.x,d-part.y))
        if local:
            result[part.ref]=local
    return result
