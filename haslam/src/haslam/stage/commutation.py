# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Terminal cycles for the difference between the two conduction states."""
from itertools import product
import math
import numpy as np
import shapely as sh


def switch_nodes(cell):
    return tuple(cell["nets"][key] for key in ("sw","sw_out") if key in cell["nets"])


def bank_path(cell,side,high,bank):
    """Paired terminals on each stretch from the upper device to its bank."""
    rail=cell["nets"]["v"+side]
    key=side+"_series"
    if key not in cell.get("links",{}):
        return [(rail,high,bank)]
    bridge=cell["roles"][key]
    return [(rail,high,bridge),(cell["links"][key],bridge,bank)]


def return_path(cell,side,bank,low):
    key=side+"_shunt"
    ground=cell["nets"]["gnd"]
    if key not in cell.get("links",{}):
        return [(ground,bank,low)]
    shunt=cell["roles"][key]
    return [(ground,bank,shunt),(cell["links"][key],shunt,low)]


def switch_legs(board,cell):
    """Power endpoints of a single switching node, excluding driver and sense taps."""
    roles,n=cell["roles"],cell["nets"]
    parts={f.ref:{p.net for p in f.pads} for f in board.footprints}
    controllers=set(roles["controller"])
    switches=set(roles.get("switches",())) | controllers
    def leg(net):
        connected={r for r in switches if {net,n["sw"]}<=parts.get(r,set())}
        return sorted((connected-controllers) or connected)
    return leg(n["vin" if cell["topology"] in ("buck","floating_buck") else "vout"]),leg(n["gnd"])


def cycles(board,cell):
    roles,n=cell["roles"],cell["nets"]
    if cell["topology"]=="buck_boost_4switch":
        if cell.get("devices"):
            out=[]
            for side,key,bank in (("in","sw","input_caps"),("out","sw_out","output_caps")):
                high,low=([cell["devices"][side+"_"+k]] for k in ("high","low"))
                for cap in roles[bank]:
                    segments=bank_path(cell,side,high,[cap])+return_path(cell,side,[cap],low)+[(n[key],low,high)]
                    out.append([(ref,net) for net,a,b in segments for ref in (a[0],b[0])])
            return out
        legs=[cycles(board,dict(cell,topology=kind,nets=dict(n,sw=n[key])))
              for kind,key in (("buck","sw"),("boost","sw_out"))]
        if not all(legs):
            raise ValueError("incomplete four-switch commutation paths")
        return legs[0]+legs[1]
    buck=cell["topology"] in ("buck","floating_buck")
    rail,gnd,sw=n["vin" if buck else "vout"],n["gnd"],n["sw"]
    parts={f.ref:{p.net for p in f.pads} for f in board.footprints}
    high,low=switch_legs(board,cell)
    caps=roles["input_caps" if buck else "output_caps"]
    out=[]
    for a,b,c in product(high,low,caps):
        if {rail,gnd}<=parts[c]:
            row=[(a,rail),(c,rail),(c,gnd),(b,gnd)]
            if a!=b:
                row.extend([(b,sw),(a,sw)])
            out.append(row)
    return out


def cost(points):
    """Perimeter and unsigned fan area. Crossing routes cannot cancel."""
    p=np.asarray(points)
    q=p-p.mean(axis=-2,keepdims=True)
    other=np.roll(q,-1,axis=-2)
    area=np.abs(q[...,0]*other[...,1]-q[...,1]*other[...,0]).sum(axis=-1)/2
    return np.linalg.norm(q-other,axis=-1).sum(axis=-1)+np.sqrt(area)


def screen(board,cell,paths):
    pins={}
    for f in board.footprints:
        for pad in f.pads:
            pins.setdefault((f.ref,pad.net),[]).append((pad.x,pad.y))
    lengths=[cost([np.mean(pins[p],axis=0) for p in path]) for path in paths]
    sw=switch_nodes(cell)
    def metal(track):
        return sh.LineString([track.start,track.end]).buffer(track.width/2)
    source=sh.union_all([metal(t) for t in board.tracks if t.net in sw])
    # Dimensionless exposure surrogate. Actual coupling is checked again
    # on the finished host. Account for both winding and feedback escapes.
    exposure=0.
    if not source.is_empty:
        for t in board.tracks:
            if t.net in cell.get("sensitive",()):
                line=sh.LineString([t.start,t.end])
                exposure+=line.length/(source.distance(metal(t))+t.width)
        for (_,net),pts in pins.items():
            if net in cell.get("sensitive",()):
                for pt in pts:
                    exposure+=1/(1+source.distance(sh.Point(pt)))
    return dict(loop_mm=float(np.mean(lengths)) if lengths else None,
                switch_mm2=float(source.area),exposure=float(exposure))

def clear_tracks(board,minimum,*,blocked=None):
    """Bound growth by the actual swept disk, including reconnected stubs."""
    from haslam.route.critical_recheck import pad_poly
    from .copper import net_clearance
    from .integrate import _custom_reach, pair_gap
    tracks=board.tracks
    custom=_custom_reach(board) if tracks and getattr(board,"rules",None) is not None else 0.
    clear={n:net_clearance(board,n) for n in {t.net for t in tracks}}
    changes=0
    for layer in board.stackup.copper:
        fixed=[(pad_poly(f,p,layer),p.net,0.,"pad",
                net_clearance(board,p.net,getattr(p,"clearance",0.) or getattr(f,"clearance",0.)))
               for f in board.footprints for p in f.pads if layer in p.layers]
        fixed.extend((sh.Point(v.x,v.y),v.net,v.size/2,"via",net_clearance(board,v.net))
                     for v in board.vias)
        moving=[t for t in tracks if t.layer==layer]
        if not moving:
            continue
        lines=[sh.LineString([t.start,t.end]) for t in moving]
        tree=sh.STRtree([obj[0] for obj in fixed]+lines)
        # Wide foreign centre lines and two-net rules can be farther away
        # than the growing track's own diameter plus its class clearance.
        reach=max(max(clear.values()),custom,max((o[4] for o in fixed),default=0.))
        reach+=max(max(t.width for t in moving)/2,max((o[2] for o in fixed),default=0.))
        for i,(t,line) in enumerate(zip(moving,lines)):
            for j in tree.query(line,predicate="dwithin",distance=t.width/2+reach):
                if j<len(fixed):
                    g,net,radius,kind,gap=fixed[j]
                else:
                    other=moving[j-len(fixed)]
                    g,net=lines[j-len(fixed)],other.net
                    radius=other.width/2
                    kind,gap="track",clear[net]
                if net==t.net:
                    continue
                if custom:
                    gap=max(gap,pair_gap(board,t.net,net,layer,other_kind=kind))
                room=line.distance(g)-radius-max(clear[t.net],gap)
                if blocked is not None and custom and room<minimum/2-1e-6:
                    blocked.add(t.net)
                if room<t.width/2-1e-6 and t.width>minimum:
                    t.width=max(minimum,math.floor(2000*room)/1000)
                    changes+=1
    return changes

def return_regions(c):
    """Offer local return copper without cutting an existing reference.
    Project high-current routes onto the opposite surface. Keep separated
    lobes where the routes diverge and exclude existing foreign zones.
    """
    from .integrate import board_inside
    from .opportunities import barrels
    result=dict(zones=[],vias=[])
    if len(c.returns)!=1 or len(c.board.stackup.copper)!=2:
        return result
    net,=c.returns
    inside=board_inside(c.board)
    for layer in c.board.stackup.copper:
        hot=[sh.LineString([t.start,t.end]).buffer(t.width/2+sum(c.board.stackup.gaps))
             for t in c.board.tracks if t.layer!=layer and t.net in c.drive and t.net!=net]
        reserved=[z.outline for z in c.board.zones if z.net!=net and layer in z.layers]
        shape=sh.union_all(hot).intersection(inside).difference(sh.union_all(reserved).buffer(.2))
        for g in sh.get_parts(shape):
            if g.geom_type!="Polygon" or g.buffer(-.125).is_empty:
                continue
            result["zones"].append(dict(layer=layer,net=net,outline=list(g.exterior.coords),
                                        holes=[list(h.coords) for h in g.interiors]))
    if result["zones"]:
        result["vias"]=barrels(c,stitch=True)
    return result
