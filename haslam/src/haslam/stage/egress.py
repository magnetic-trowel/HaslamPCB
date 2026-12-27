# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reserve the first stretch of a host connection inside a moving stage.

Only a lone pad leading outside the module is unambiguously host-routed.
Re-use the continuous track and via reachability model on the local canvas
with a free perimeter. This detects self-enclosure. The placed host must
still pass the independent escape check against its actual terminals.
"""
from collections import defaultdict
from copy import copy, deepcopy
from types import SimpleNamespace

import shapely as sh

from haslam.board.transform import to_board
from haslam.place.legalize import pad_shape
from . import escape, port_escape


def inspect(host, local, drive, attached=()):
    members={f.ref for f in local.footprints}
    outside={p.net for f in host.footprints if f.ref not in members for p in f.pads if p.net}
    signals=escape.signal_pads(local,dict(fps=local.footprints,nets=drive))
    names=sorted(n for n,pads in signals.items() if n in outside and len(pads)==1)
    result=dict(ports=[],trapped=[],unknown=[])
    if not names:
        return result
    # The source board's fixed copper is in host coordinates. Refillable
    # zones on the stage can withdraw around future host traces.
    local=copy(local)
    local.copper={}
    if host.stackup:
        local.stackup=host.stackup
    local.keepouts=list(local.keepouts)
    for rule,polygon in attached:
        k=copy(rule)
        k.outline=polygon
        local.keepouts.append(k)
    layers=local.stackup.copper
    copper=defaultdict(list)
    for layer,*row in port_escape._regions(local,layers):
        copper[layer].append(row)
    hull=sh.box(*sh.total_bounds([local.outline[0]]+[row[1] for rows in copper.values() for row in rows]))
    for n in names:
        try:
            w,d,_=escape._spec(local,n)
            margin=max(d,w,local.rules.track_min,local.rules.clearance)
            ring=hull.buffer(margin).boundary
            data={l:copper[l]+[[n,ring,0.,None,("", ""),False]] for l in layers}
            row,=port_escape._net(local,hull.buffer(2*margin),data,layers,members,n,None,None,None)
            result["ports"].append(row)
            if row["status"]=="trapped":
                result["trapped"].append(row)
        except (ValueError,sh.errors.GEOSException) as exc:
            result["unknown"].append(dict(net=n,error=str(exc)))
    return result


def reservations(local, trapped, wire, diam):
    """Leave short channels normal to the nearest edge of the pin array.

    A full path to the host can block the controller's internal routes.
    Protect a lead-out and two potential via pitches instead. The maze
    can cross on the opposite layer. No vias or tracks are pre-committed.
    """
    by_pin={(p["ref"],p["number"],p["net"]):p for p in trapped}
    for f in local.footprints:
        pins={id(p):pad_shape(p) for p in f.pads}
        if not pins:
            continue
        x0,y0,x1,y1=sh.union_all(list(pins.values())).bounds
        for p in f.pads:
            row=by_pin.get((f.ref,p.number,p.net))
            if not row:
                continue
            a,b,c,d=pins[id(p)].bounds
            # For a corner lead prefer its long axis.
            _,dx,dy,length=min((a-x0,-1,0,p.lx-a),(x1-c,1,0,c-p.lx),
                               (b-y0,0,-1,p.ly-b),(y1-d,0,1,d-p.ly),
                               key=lambda edge:(edge[0],-edge[3]))
            gap=row["clearance_mm"]
            length+=2*(row["via_mm"][0]+gap)
            end=to_board(p.lx+length*dx,p.ly+length*dy,f.x,f.y,f.rot,f.side)
            path=sh.LineString([(p.x,p.y),end])
            for layer in row["layers"]:
                rule=SimpleNamespace(tracks=True,vias=True,layers=[layer])
                yield rule,path.buffer(row["width_mm"][layer]/2+gap),wire,diam


def _sites(board, pin, pad, shapes, drills, custom):
    """Candidate escapes into open drill sites beside an SMD.

    Restrict the search to two via pitches beyond the land, with centers
    derived from the legal region and the pad. Refillable pours withdraw
    around the extra copper. All existing traces and barrels stay fixed.
    """
    from .integrate import pair_gap
    net=pin["net"]
    layer=pin["layers"][0]
    diameter,drill=pin["via_mm"]
    gap=pin["clearance_mm"]
    width,_,_=escape._spec(board,net)
    if not diameter>drill>0:
        return []
    start=pad.centroid if pad.covers(pad.centroid) else pad.representative_point()
    extent=2*(diameter+gap)
    land=pad.buffer(extent)
    near=land.buffer(max(diameter,custom,board.rules.hole_clearance))
    # Account for chordal error on circular buffers and nm output rounding.
    margin=diameter*.003+1e-5
    avoid=[]
    track=[]
    for n,l,clr,kind,g in shapes:
        if not near.intersects(g):
            continue
        if n==net:
            if kind=="pad":
                avoid.append(g.buffer(diameter/2+margin))
            continue
        clearance=max(clr,gap)
        vgap=max(clearance,pair_gap(board,net,n,l,"via",kind)) if custom else clearance
        # module.plan also checks a 0.2 mm landing margin at other pads.
        avoid.append(g.buffer(max(diameter/2+max(vgap,.2 if kind=="pad" else 0.),
                                  drill/2+board.rules.hole_clearance)+margin))
        if layer==l:
            limit=max(clearance,pair_gap(board,net,n,l,"track",kind)) if custom else clearance
            track.append((g,limit))
    for hole in drills:
        avoid.append(hole.buffer(max(diameter/2+board.rules.hole_clearance,
                                     drill/2+board.rules.hole_to_hole)+margin))
        track.append((hole,board.rules.hole_clearance))
    legal=land.difference(sh.union_all(avoid))
    for w in sorted({width,pin["width_mm"][layer]},reverse=True):
        center=land.difference(sh.union_all([g.buffer(w/2+c+margin) for g,c in track]))
        reach=legal.intersection(center)
        center=center.buffer(1e-8)
        sh.prepare(center)
        sites=[]
        for region in port_escape._pieces(reach):
            # Include the nearest point and points along the whole inner
            # boundary. Nearby pins may compete for the closest via.
            points=[sh.Point(sh.shortest_line(start,region).coords[-1]),region.representative_point()]
            boundary=region.exterior
            for i in range(int(boundary.length/(diameter/2))+1):
                points.append(boundary.interpolate(i*diameter/2))
            for pt in points:
                dx=pt.x-start.x
                dy=pt.y-start.y
                if not dx and not dy:
                    continue
                direct=sh.LineString([start,pt])
                if center.covers(direct):
                    sites.append((direct.length,direct,w,diameter,drill))
                    continue
                # Leave a fine-pitch pin squarely before bending around
                # the corner of its neighbour.
                scale=min(abs(dx),abs(dy))
                sx=scale if dx>0 else -scale
                sy=scale if dy>0 else -scale
                for bend in ((pt.x-sx,pt.y-sy),(pt.x,start.y),(start.x,pt.y)):
                    if bend in (start.coords[0],pt.coords[0]):
                        continue
                    path=sh.LineString([start,bend,pt])
                    if center.covers(path):
                        sites.append((path.length,path,w,diameter,drill))
                        break
        if sites:
            # Prefer a full copper gap between the SMD and the via annulus
            # even on the same net. The escape segment spans this gap.
            return sorted(sites,key=lambda x:(max(0.,diameter/2+gap-pad.distance(
                sh.Point(x[1].coords[-1]))),x[0]))
    return []


def _guard(local, plan, exclusions, ports):
    """Check remaining terminal exits against each proposed launch.

    Track clearance alone can leave a legal but sealed pad. Use the same
    free perimeter model as inspect(), adding the candidate's drill on
    all layers and its stub on the launch face. Keep prior launches in
    the geometry, including their annuli as inter-layer connections.
    """
    from .copper import net_clearance
    protected=[p for p in ports if p.get("status")!="trapped"]
    if len(protected)<2:
        return lambda *args: True
    cu=local.stackup.copper
    members={f.ref for f in local.footprints}
    local.keepouts=[]
    for rule,polygon in exclusions:
        k=copy(rule)
        k.outline=polygon
        local.keepouts.append(k)
    local.copper={}
    local.tracks=[SimpleNamespace(net=t["net"],start=t["a"],end=t["b"],width=t["width"],
                                  layer=t["layer"],mid=None) for t in plan["tracks"]]
    local.vias=[SimpleNamespace(net=v["net"],x=v["x"],y=v["y"],size=v["size"],
                                drill=v["drill"],layers=cu) for v in plan["vias"]]
    copper=defaultdict(list)
    for layer,*row in port_escape._regions(local,cu):
        copper[layer].append(row)
    bounds=sh.box(*sh.total_bounds([row[1] for rows in copper.values() for row in rows]))
    margin=max(max(p["via_mm"][0],p["clearance_mm"],max(p["width_mm"].values())) for p in protected)
    outline=bounds.buffer(2*margin)
    ring=bounds.buffer(margin).boundary

    def accept(net,path,width,diameter,drill):
        gap=net_clearance(local,net)
        tip=sh.Point(path.coords[-1])
        via=[net,tip.buffer(diameter/2),gap,tip.buffer(drill/2),None,True]
        trial={l:copper[l]+[via] for l in cu}
        trial["F.Cu"].append([net,path.buffer(width/2),gap,None,None,False])
        for port in protected:
            other=port["net"]
            if other==net:
                continue
            data={l:trial[l]+[[other,ring,0.,None,("", ""),False]] for l in cu}
            rows=port_escape._net(local,outline,data,cu,members,other,None,None,None)
            if not any(r["ref"]==port["ref"] and r["number"]==port["number"]
                       and r["status"]!="trapped" for r in rows):
                return False
        copper.update(trial)
        return True
    return accept


def fanout(board, module, pins, *, ports=None):
    """An optional module variant carrying the signal through the stack.

    Keep module coordinates, so both the stub and the via rotate with the
    held parts. Neither a hole in a pad nor a blind via is assumed legal.
    """
    from haslam.module import plan
    from haslam.board.transform import place_geom
    from . import integrate
    if not pins or len(board.stackup.copper)<2:
        return None
    anchor=module["anchor"]["ref"]
    p=plan(board,module,anchor,at=(0.,0.,0.))
    if p["unmatched"] or p["vias_dropped"] or p["clipped_tracks"]:
        return None
    cu=board.stackup.copper
    custom=integrate._custom_reach(board)
    shapes=list(integrate._rigid_shapes(board,p,cu))
    from .switching import attached
    local=copy(board)
    local.footprints=[]
    pads={}
    drills=[sh.Point(v["x"],v["y"]).buffer(v["drill"]/2) for v in p["vias"]]
    for f in board.footprints:
        if f.uuid not in p["moves"]:
            continue
        if f.side!="F":
            return None
        pose=p["moves"][f.uuid]
        moved=copy(f)
        moved.x,moved.y,moved.rot,moved.side=pose
        moved.pads=[copy(q) for q in f.pads]
        for q in moved.pads:
            q.x,q.y=to_board(q.lx,q.ly,*pose)
        local.footprints.append(moved)
        for q in f.pads:
            if q.drill:
                drills.append(place_geom(sh.Point(q.lx,q.ly).buffer(max(q.slot or (q.drill,))/2),*pose))
            if q.kind=="smd" and "F.Cu" in q.layers:
                pads[f.ref,q.number,q.net]=place_geom(pad_shape(q,"F.Cu"),*pose)
    exclusions=list(attached(board,local))
    accept=_guard(local,p,exclusions,ports if ports is not None else pins)
    choices=[]
    for pin in pins:
        pad=pads.get((pin["ref"],pin["number"],pin["net"]))
        if pad is None or pin["layers"]!=["F.Cu"]:
            continue
        choices.append((pin,_sites(board,pin,pad,shapes,drills,custom)))
    alt=deepcopy(module)
    taken=[]
    for pin,options in sorted(choices,key=lambda row:len(row[1])):
        net=pin["net"]
        for length,path,w,d,h in options:
            end=path.coords[-1]
            tip=sh.Point(end)
            if any((k.vias and g.distance(tip)<=d/2) or
                   (k.tracks and (not k.layers or any(l in ("F.Cu","*.Cu","F&B.Cu") for l in k.layers))
                    and g.distance(path)<=w/2) for k,g in exclusions):
                continue
            if any(min(tip.distance(other)-d/2-ow/2,path.distance(point)-w/2-od/2,
                       path.distance(other)-w/2-ow/2,tip.distance(point)-d/2-od/2)
                   <max(pin["clearance_mm"],gap) or
                   tip.distance(point)<board.rules.hole_to_hole+(h+oh)/2
                   for point,other,ow,od,oh,gap in taken):
                continue
            if not accept(net,path,w,d,h):
                continue
            taken.append((tip,path,w,d,h,pin["clearance_mm"]))
            for a,b in zip(path.coords,path.coords[1:]):
                alt["tracks"].append(dict(net=net,_board_net=True,layer="F.Cu",a=list(a),b=list(b),width=w))
            alt["vias"].append(dict(net=net,_board_net=True,x=end[0],y=end[1],size=d,drill=h))
            alt["source"].setdefault("fanout",[]).append(dict(net=net,ref=pin["ref"],number=pin["number"],
                                                              length_mm=length,width_mm=w))
            break
    if not taken:
        return None
    trial=plan(board,alt,anchor,at=(0.,0.,0.))
    if (trial["unmatched"] or trial["vias_dropped"] or trial["clipped_tracks"] or
            len(trial["vias"])!=len(p["vias"])+len(taken) or
            len(trial["tracks"])!=len(alt["tracks"]) or
            integrate.internal_conflicts(board,trial)):
        return None
    alt["screen"]["unlaunched_ports"]=len(pins)-len(taken)
    return alt
