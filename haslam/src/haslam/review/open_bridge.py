# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only preliminary route around one pad-to-track disconnect."""
import heapq
import math

import shapely as sh

from .dc import Snapshot,track_coords
from .probe import _clearance


def shortest(a,b,free):
    """Euclidean shortest path in a polygon using a visibility graph."""
    for region in sh.get_parts(free):
        if region.area<=0 or not region.covers(sh.MultiPoint([a,b])):
            continue
        if region.covers(sh.LineString([a,b])):
            return [a,b]
        nodes=list(dict.fromkeys([a,b,*map(tuple,sh.get_coordinates(region))]))
        sh.prepare(region)
        queue=[(math.dist(a,b),0.,0)]
        best={0:0.}
        visited=set()
        parent={}
        while queue:
            _,length,i=heapq.heappop(queue)
            if i in visited:
                continue
            if i==1:
                chain=[b]
                while i:
                    i=parent[i]
                    chain.append(nodes[i])
                return chain[::-1]
            visited.add(i)
            options=[(j,t,length+math.dist(nodes[i],t)) for j,t in enumerate(nodes) if j not in visited]
            choices=[z for z in options if z[2]<best.get(z[0],math.inf)]
            if choices:
                edges=sh.linestrings([[nodes[i],t] for _,t,_ in choices])
                for (j,t,cost),ok in zip(choices,sh.covers(region,edges)):
                    if ok:
                        best[j],parent[j]=cost,i
                        heapq.heappush(queue,(cost+math.dist(t,b),cost,j))


def redundant(track,pieces):
    """Conservative planar witness. Require every neighboring conductor to
    remain joined by explicit other copper, without assuming a future fill.
    """
    body=pieces[track.uuid]
    rest=[g for uid,g in pieces.items() if uid!=track.uuid]
    touches=[g for g in rest if g.intersects(body)]
    if len(touches)<2:
        return False
    return any(g.covers(sh.MultiPoint([track.start,track.end]))
               and all(g.intersection(t).area>0 for t in touches)
               for g in sh.get_parts(sh.union_all(rest)))


def endpoints(s,drc):
    """Use object IDs, not coordinates from a rounded or stale report."""
    if not isinstance(drc,dict) or drc.get("coordinate_units")!="mm":
        raise ValueError("supply native KiCad DRC JSON in millimetres")
    opens=drc.get("unconnected_items")
    if not isinstance(opens,list) or len(opens)!=1:
        return
    items=opens[0].get("items",[])
    if not isinstance(items,list) or len(items)!=2:
        return
    positions={x["uuid"]:(float(x["pos"]["x"]),float(x["pos"]["y"])) for x in items}
    tracks=[t for t in s.board.tracks if t.uuid in positions]
    pads=[(f,p) for f in s.board.footprints for p in f.pads if p.uuid in positions]
    if len(positions)!=2 or len(tracks)!=1 or len(pads)!=1:
        return
    track=tracks[0]
    f,p=pads[0]
    if not p.net or track.net!=p.net or track.layer not in ("F.Cu","B.Cu"):
        return
    lands=[g for pin,g,ll in s.pads[p.net] if pin==f.ref+"."+p.number and track.layer in ll]
    if len(lands)!=1 or not track.width or track.width<s.board.rules.track_min:
        return
    pt=positions[track.uuid]
    end=min((track.start,track.end),key=lambda x:math.dist(pt,x))
    a=tuple(lands[0].representative_point().coords[0])
    # Native JSON rounds positions. Match against the actual contact area.
    if (not all(math.isfinite(c) for xy in positions.values() for c in xy)
            or math.dist(pt,end)>.001 or lands[0].distance(sh.Point(positions[p.uuid]))>.001
            or lands[0].covers(sh.Point(end))):
        return
    return a,end,track


def retained_branches(t,pieces):
    """A replacement spanning both endpoints must not orphan a tee or pad."""
    body=pieces[t.uuid]
    ends=sh.MultiPoint([t.start,t.end]).buffer(t.width/2,quad_segs=16)
    return all(uid==t.uuid or not body.intersects(q) or ends.intersection(q).area>0
               for uid,q in pieces.items())


def candidates(s,a,b,track,release,*,detour=(),added=None):
    board=s.board
    net,layer,width=track.net,track.layer,track.width
    radius=width/2
    clearance=_clearance(board,net)
    # Construct explicitly so horizontal and vertical segments do not
    # produce a degenerate rectangular polygon before buffering.
    reach=2*math.dist(a,b)
    envelope=sh.box(min(a[0],b[0])-reach,min(a[1],b[1])-reach,
                    max(a[0],b[0])+reach,max(a[1],b[1])+reach)
    objects=[]
    pieces={}
    def add(n,g,t=None):
        if n==net:
            return
        margin=max(clearance,_clearance(board,n) if n else clearance)+radius
        if g.distance(envelope)<=margin:
            # Circumscribe round offsets, allowing for the KiCad nm snap.
            area=g.buffer(margin/math.cos(math.pi/32)+2e-6,quad_segs=8)
            objects.append((t,area))
        if (release or detour) and n:
            group=pieces.setdefault(n,{})
            group[t.uuid if t else len(group)]=g
    for n,rows in s.pads.items():
        for _,g,ll in rows:
            if layer in ll:
                add(n,g)
    for t in board.tracks:
        if t.net!=net and t.layer==layer:
            add(t.net,sh.LineString(track_coords(t)).buffer(t.width/2,quad_segs=16),t)
    for v in board.vias:
        if layer in v.layers:
            add(v.net,sh.Point(v.x,v.y).buffer(v.size/2,quad_segs=16))
    if added is not None:
        n,w,path=added
        add(n,sh.LineString(path).buffer(w/2,quad_segs=16))
    free=sh.union_all(board.outline).buffer(-board.rules.edge_clearance-radius).intersection(envelope)
    for hole in s._holes:
        if hole.intersects(envelope):
            free=free.difference(hole.buffer(board.rules.hole_clearance+radius))
    for k in board.keepouts:
        if k.tracks and layer in k.layers and not k.footprint:
            free=free.difference(k.outline.buffer(radius))
    def solve(omit=None):
        return shortest(a,b,free.difference(sh.union_all([g for t,g in objects if not omit or t is not omit])))
    direct=solve()
    if direct:
        yield direct,None
        return
    if release or detour:
        for t,_ in objects:
            if t is None or t.locked or not t.net or not t.uuid or t.mid is not None:
                continue
            if release and redundant(t,pieces[t.net]) and (path:=solve(t)):
                yield path,t
            elif (t.net in detour and t.width>=board.rules.track_min
                  and retained_branches(t,pieces[t.net]) and (path:=solve(t))):
                # Other copper on the moving net is allowed to remain. The
                # complete new bridge occupies its full clearance envelope.
                for replacement,_ in candidates(s,t.start,t.end,t,False,added=(net,width,path)):
                    yield path,(t,replacement)


def propose(file,drc,*,release=False,detour=()):
    """Return a proposed transaction only. No native writes or approval."""
    s=Snapshot(file)
    output=dict(board_sha256=s.saved.board_sha256,status="held",proposal=None,
        scope="Local polygon search at the track width. No custom-rule, net-tie, "
              "fixed artwork, local pad clearance or zone-fill proof.",
        verification="Trial on a copy only. Preserve all constraints. Refill and verify native "
                     "errors and opens, original connectivity, protected nets and physics. "
                     "Never commit a partial transaction or treat a planar witness as proof.")
    pair=endpoints(s,drc)
    if not pair:
        return dict(output,reason="Need one same-net external pad-to-track open with matching object IDs and locations.")
    a,b,t=pair
    if isinstance(detour,str) or any(not n or n not in s.board.nets for n in detour):
        raise ValueError("detour requires explicit known net names")
    def added_squares(item):
        path,change=item
        score=sh.LineString(path).length/t.width
        if isinstance(change,tuple):
            old,new=change
            score+=(sh.LineString(new).length-math.dist(old.start,old.end))/old.width
        return score
    chosen=min(candidates(s,a,b,t,release,detour=detour),key=added_squares,default=None)
    if not chosen:
        return dict(output,reason="No local path at the existing trace width. Reconsider the escape or placement.")
    path,removed=chosen
    points=[tuple(round(float(v),6) for v in q) for q in path]
    points=[q for i,q in enumerate(points) if i==0 or q!=points[i-1]]
    proposal=dict(tracks=[dict(net=t.net,layer=t.layer,start=list(x),end=list(y),width=t.width)
                          for x,y in zip(points,points[1:])])
    if isinstance(removed,tuple):
        removed,rerouted=removed
        q=[tuple(round(float(v),6) for v in p) for p in rerouted]
        replacement=[dict(net=removed.net,layer=removed.layer,start=list(x),end=list(y),
                          width=removed.width) for x,y in zip(q,q[1:]) if x!=y]
        if not replacement or not proposal["tracks"]:
            return dict(output,reason="Empty path after snap")
        proposal["tracks"].extend(replacement)
        proposal["detoured_net"]=removed.net
        proposal["extra_squares"]=(sh.LineString(q).length-math.dist(removed.start,removed.end))/removed.width
    if removed:
        proposal["remove_unlocked_track"]=dict(uuid=removed.uuid,net=removed.net,layer=removed.layer)
    if not proposal["tracks"]:
        return dict(output,reason="Snapped path is empty")
    return dict(output,proposal=proposal,status="requires independent verification")
