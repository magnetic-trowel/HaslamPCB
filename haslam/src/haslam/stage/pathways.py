# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Interface-aware placement of routed cells with external current paths."""
from collections import defaultdict
import math
import numpy as np
from haslam.board.transform import courtyard
from .integrate import StagePose
from .mechanics import access


def corridors(board,power):
    """Demand between immovable signal terminals on distinct parts.
    Accumulate a unit of track demand along each straight connection.
    """
    groups=defaultdict(list)
    for f in board.footprints:
        if f.locked:
            for p in f.pads:
                if p.net and p.net not in power:
                    groups[p.net].append((f.ref,p.x,p.y))
    result=[]
    for pins in groups.values():
        if len({p[0] for p in pins})<2:
            continue
        # Deterministic Euclidean spanning tree, independent of file order.
        remaining=set(pins)
        start=min(remaining)
        remaining.remove(start)
        nearest={}
        while remaining:
            for pt in remaining:
                edge=(math.dist(pt[1:],start[1:]),start)
                if pt not in nearest or edge<nearest[pt]:
                    nearest[pt]=edge
            pt=min(remaining,key=lambda q:(nearest[q],q))
            _,(_,u,v)=nearest.pop(pt)
            result.append((*pt[1:],u,v))
            remaining.remove(pt)
            start=pt
    return result


def blocked_length(pts,rect,links):
    """Liang-Barsky clipping of through routes by every trial envelope."""
    a,b,c,d=rect
    loss=np.zeros(len(pts))
    for x,y,u,v in links:
        lo,hi=np.zeros(len(pts)),np.ones(len(pts))
        for dim,coord,delta,low,high in ((0,x,u-x,a,c),(1,y,v-y,b,d)):
            z=pts[:,dim]-coord
            if not delta:
                hi[(z+low>0)|(z+high<0)]=-1
            else:
                s,t=(low,high) if delta>0 else (high,low)
                lo=np.maximum(lo,(z+s)/delta)
                hi=np.minimum(hi,(z+t)/delta)
        loss+=np.maximum(hi-lo,0)*math.hypot(x-u,y-v)
    return loss


def pressure(pts,rect,links,pitch):
    """Estimate cut demand along the two axes of an occupied rectangle.
    Count intersections with the direct corridor and its one-track halo.
    Shared corridor occupancy raises the marginal cost of another detour.
    """
    if not links:
        return np.zeros(len(pts))
    a,b,c,d=rect
    base=blocked_length(pts,rect,links)
    near=blocked_length(pts,(a-pitch,b-pitch,c+pitch,d+pitch),links)
    capacity=max(2*(c-a)*(d-b)/pitch,pitch)
    return near*(1+base/capacity)


def feasible_order(sp,at,pts,score):
    """Skip only poses with a certified disk of courtyard or keepout overlap.

    The disk area exceeds the exact check's 0.001 mm² tolerance. A negative
    result is inconclusive, so the regular legality checks always follow.
    """
    import shapely as sh
    order=np.argsort(score,kind="stable")
    yield from order[:8]
    if len(order)<=8:
        return
    radius=math.sqrt(.001/math.pi)
    probes=[]
    for side,g in sp.cy.items():
        for obstacle in (sp._icy_g.get(side),sp._ko_fp.get(side)):
            if obstacle is None:
                continue
            fixed=getattr(obstacle,"context",obstacle)
            for poly in sh.get_parts(sp.at(at,g)):
                point=poly.representative_point()
                if poly.contains(point) and poly.boundary.distance(point)>radius:
                    probes.append((fixed,fixed.boundary,point.x,point.y))
    for pos in range(8,len(order),256):
        ids=order[pos:pos+256]
        for fixed,edge,x,y in probes:
            if not len(ids):
                break
            u,v=pts[ids,0]+x,pts[ids,1]+y
            bad=sh.contains_xy(fixed,u,v)
            if bad.any():
                bad[bad]=sh.distance(edge,sh.points(u[bad],v[bad]))>radius
                ids=ids[~bad]
        yield from ids


def feed_penalty(origins,goal,obstacles,width,spread):
    """Extra equivalent track length where an asymmetrically grown feed is pinched.

    Project foreign pad envelopes onto each proposed straight feed. Bound
    obstruction by a single feed length even if several pad shadows overlap.
    This prices placement only. Neither the layer nor the route is committed.
    """
    vectors=origins-np.asarray(goal)
    length=np.hypot(*vectors.T)
    directions=vectors/np.maximum(length[:,None],1e-12)
    penalty=np.zeros(len(origins))
    for x,y,radius in obstacles:
        dx,dy=x-goal[0],y-goal[1]
        along=dx*directions[:,0]+dy*directions[:,1]
        distance=np.abs(dx*directions[:,1]-dy*directions[:,0])
        overlap=np.maximum(0.,np.minimum(length,along+radius)-np.maximum(0.,along-radius))
        # Full clearance on one side can still carry half a spread strip.
        remaining=np.clip(distance-radius,0.,spread)
        usable=np.maximum(width,spread+remaining)
        penalty+=overlap*(2*spread/usable-1).clip(min=0.)
    return np.minimum(length,penalty)


def proposals(b,m,cell,pitch=.375,feeds=None,avoid=(),capacity=False,*,anticipate=False,
              atlas=None,extra=None,path_context=None,path_extra=None):
    """Screen translations in bulk. Exact legality remains authoritative."""
    sp=StagePose(b,m,feeds=feeds or {})
    if sp.why or sp.inside is None:
        return []
    x,y,X,Y=sp.inside.bounds
    if "F" not in sp.cy:
        return []
    probe=None
    if path_context is not None:
        if path_extra is None:
            raise ValueError("missing current-path proposal output")
        probe=path_context.screen(sp,cell)
    # Keep sampling bounded even on large panels. The continuous host solver
    # still handles cases the coarse screen cannot fit.
    pitch=max(pitch,math.sqrt((X-x)*(Y-y)/100000))
    fixed=[f for f in b.footprints if f.locked and f.pads and f.side=='F']
    blocks=[g.bounds for f in fixed for g in courtyard(f,which="extent")]
    for f in fixed:
        corridor=access(f,sp.inside.bounds)
        if corridor is not None:
            blocks.append(corridor.bounds)
    names=cell["nets"]
    entries=atlas.entries(m,{names[k] for k in ("vin","vout","gnd")}) if atlas is not None else {}
    if entries and extra is None:
        raise ValueError("missing spatial proposal output")
    links=corridors(b,set(names.values()))+list(avoid)
    loads=defaultdict(list)
    for f in b.footprints:
        if not f.locked:
            continue
        for p in f.pads:
            if p.net in (names['vin'],names['vout'],names['gnd']):
                loads[p.net].append(((p.x,p.y),(feeds or {}).get(f"{f.ref}.{p.number}",0.)))
    ends=defaultdict(list)
    for port in m['ports']:
        ends[m['nets'][port['net']]].append((port['x'],port['y']))
    # Some bindings have no exported ground port. Use real ground lands.
    for net,terms in sp.terms.items():
        if not ends[net]:
            ends[net].extend((x,y) for x,y,_ in terms)
    from .copper import _track_spec
    specs=[_track_spec(b,names[k])[:2] for k in ("sw","sw_out") if k in names]
    clearance=max(gap for _,gap in specs)
    track_pitch=max(1e-6,*(sum(spec) for spec in specs))
    impediments={}
    if anticipate:
        for net in loads:
            w,gap=_track_spec(b,net)[:2]
            impediments[net]=(w,[(p.x,p.y,max(p.size)/2+gap) for f in fixed for p in f.pads
                              if p.net!=net and ("F.Cu" in p.layers or "*.Cu" in p.layers)])
    if capacity:
        from . import channels
        model=channels.layers(b,names["gnd"],clearance)
    results=[]
    for angle in range(0,360,90):
        at=(0.,0.,angle)
        l,t,r,d=sp.at(at,sp.cy_all).bounds
        xx=np.arange(x-l+.001,X-r,pitch)
        yy=np.arange(y-t+.001,Y-d,pitch)
        if not len(xx) or not len(yy):
            continue
        u,v=np.meshgrid(xx,yy)
        valid=np.ones_like(u,dtype=bool)
        shape=sp.at(at,sp.cy["F"])
        for part in getattr(shape,"geoms",[shape]):
            a,h,c,k=part.bounds
            for i,j,s,z in blocks:
                valid &= (u+c<=i)|(u+a>=s)|(v+k<=j)|(v+h>=z)
        pts=np.c_[u[valid],v[valid]]
        if not len(pts):
            continue
        if probe is not None and probe.terms:
            prices=probe.costs(pts,angle)
            for j in feasible_order(sp,at,pts,prices):
                pose=(*map(float,pts[j]),angle)
                if sp.legal(pose) and not sp.exact(pose):
                    path_extra.append((float(prices[j]),pose))
                    break
        score=pressure(pts,(l,t,r,d),links,track_pitch)
        if capacity:
            score+=channels.multilayer(pts,(l,t,r,d),sp.inside.bounds,model,links,track_pitch)
        M=sp.mat(*at)
        if entries:
            from .spatial import price
            guided=score+price(entries,pts,M)
            for j in feasible_order(sp,at,pts,guided):
                if not np.isfinite(guided[j]):
                    break
                pose=(*map(float,pts[j]),angle)
                if sp.legal(pose) and not sp.exact(pose):
                    extra.append((float(guided[j]),pose))
                    break
        for net,goals in loads.items():
            if not ends[net]:
                continue
            nodes=np.array(ends[net])@np.array(M[:4]).reshape(2,2).T
            # Each external terminal can connect to the nearest bank land.
            # Use relative currents where known, otherwise equal sharing.
            scale=sum(abs(a) for _,a in goals)
            for goal,amp in goals:
                weight=abs(amp)/scale if scale else 1/len(goals)
                distance=np.full(len(pts),np.inf)
                origins=np.zeros_like(pts) if anticipate else None
                for dx,dy in nodes:
                    candidate=np.hypot(pts[:,0]+dx-goal[0],pts[:,1]+dy-goal[1])
                    if anticipate:
                        closer=candidate<distance
                        origins[closer]=pts[closer]+[dx,dy]
                    distance=np.minimum(distance,candidate)
                if anticipate:
                    w,obstacles=impediments[net]
                    distance+=feed_penalty(origins,goal,obstacles,w,max(w,sum(b.stackup.gaps)))
                score+=distance*weight**2
        for j in feasible_order(sp,at,pts,score):
            pose=(*map(float,pts[j]),angle)
            if sp.legal(pose) and not sp.exact(pose):
                results.append((float(score[j]),pose))
                break
    return sorted(results)


def merge(module,metrics,poses,extra):
    """Add legal feed alternatives without suppressing the regular search."""
    merged=[list(p) for p in poses]
    previous=module.get("spatial_poses",[])
    if extra:
        metrics["spatial_probe_mm"]=min(extra)[0]
    if extra or previous:
        additions=[]
        for pose in [list(p) for _,p in sorted(extra)]+previous:
            if pose not in merged and pose not in additions:
                additions.append(pose)
        module["spatial_poses"]=additions
        metrics["spatial_added"]=len(additions)
        merged.extend(additions)
    if merged:
        module["host_poses"]=merged
