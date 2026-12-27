# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Translate a routed specialist and stretch its incident host segments.

Use the exact source locks, module geometry and physical contacts. A host
route may split a module segment. Never infer ownership from a net alone.
"""
from collections import defaultdict
import json
import math
from pathlib import Path
import shapely as sh
from shapely.affinity import translate

from haslam.route.critical_recheck import pad_poly
from . import dispatch, mechanics
from .field_search import widths
from .integrate import board_inside


def motion(board, layout, cell, protected, field=None):
    """Identify the routed group's fixed copper and its movable host ends."""
    parts=[f for f in board.footprints if f.uuid in layout["moves"]]
    if not parts or any(f.locked or f.uuid in protected for f in parts):
        return
    rigid={f.uuid for f in parts}
    shapes=defaultdict(list)
    traces=defaultdict(list)
    for f in parts:
        for p in f.pads:
            for layer in board.stackup.copper:
                if layer in p.layers or "*.Cu" in p.layers:
                    shapes[p.net,layer].append(pad_poly(f,p,layer))
    for t in layout["tracks"]:
        line=sh.LineString((t["a"],t["b"]))
        traces[t["net"],t["layer"]].append(line)
        shapes[t["net"],t["layer"]].append(line.buffer(t["width"]/2))
    for v in layout["vias"]:
        matches=[q for q in board.vias if q.net==v["net"] and
                 math.dist((q.x,q.y),(v["x"],v["y"]))<=1e-5]
        if len(matches)!=1:
            return
        via,=matches
        rigid.add(via.uuid)
        for layer in board.stackup.copper:
            shapes[via.net,layer].append(sh.Point(via.x,via.y).buffer(via.size/2))
    for z in layout["zones"]:
        poly=sh.Polygon(z["outline"],z["holes"])
        matches=[q for q in board.zones if q.net==z["net"] and z["layer"] in q.layers
                 and q.name==z.get("name") and (q.name or "").startswith("haslam-pst:"+cell["cell"]+":")
                 and q.outline is not None and q.outline.buffer(1e-5).covers(poly)
                 and poly.buffer(1e-5).covers(q.outline)]
        if len(matches)!=1:
            return
        rigid.add(matches[0].uuid)
    owned={k:sh.union_all(g).buffer(1e-5) for k,g in traces.items()}
    contacts={k:sh.union_all(g).buffer(1e-5) for k,g in shapes.items()}
    weights=widths(board,field) if field else [1.]*len(board.tracks)
    foil=dict(zip(board.stackup.copper,board.stackup.cu_thickness))
    supply={cell["nets"][k] for k in ("gnd","vin","vout")}
    from .commutation import switch_nodes
    blocked=set(cell.get("sensitive",()))|set(switch_nodes(cell))
    legs={}
    force=[]
    for t,factor in zip(board.tracks,weights):
        key=t.net,t.layer
        if key not in contacts:
            continue
        a,b=[contacts[key].covers(sh.Point(xy)) for xy in (t.start,t.end)]
        if not (a or b):
            continue
        inside=key in owned and not t.mid and owned[key].covers(sh.LineString((t.start,t.end)))
        if t.uuid in protected or (not inside and (t.locked or t.net in blocked or t.mid)):
            return
        if inside or (a and b):
            rigid.add(t.uuid)
        else:
            legs[t.uuid]="start" if a else "end"
            if t.net in supply and t.width>0 and foil.get(t.layer,0)>0:
                start,end=(t.start,t.end) if a else (t.end,t.start)
                force.append((end[0]-start[0],end[1]-start[1],factor**2/(t.width*foil[t.layer])))
    if not force or not all(rigid) or not all(legs) or rigid.intersection(protected):
        return
    return rigid,legs,force


def steps(force):
    """Backtrack the gradient of the incident I²R proxy, in board coordinates."""
    norm=sum(w/math.hypot(x,y) for x,y,w in force if x or y)
    if not norm:
        return
    u=sum(w*x/math.hypot(x,y) for x,y,w in force if x or y)/norm
    v=sum(w*y/math.hypot(x,y) for x,y,w in force if x or y)/norm
    ref=sum(w*math.hypot(x,y) for x,y,w in force)
    seen={(0.,0.)}
    for k in range(9):
        for angle in (0,22.5,-22.5,45,-45):
            c,s=math.cos(math.radians(angle)),math.sin(math.radians(angle))
            dx,dy=(round(q/2**k,6) for q in (u*c-v*s,u*s+v*c))
            if (dx,dy) in seen:
                continue
            seen.add((dx,dy))
            cost=sum(w*math.hypot(x-dx,y-dy) for x,y,w in force)
            if cost<ref and all(math.hypot(x-dx,y-dy)>1e-5 for x,y,_ in force):
                yield ref-cost,dx,dy


def swept_check(board,rigid,legs,radius):
    """Only pairs within reach can change. Compare analytic stroke radii."""
    from .copper import net_clearance
    from .spread import centerline
    from .integrate import _custom_reach,pair_gap
    rows=defaultdict(list)
    for f in board.footprints:
        for p in f.pads:
            for layer in board.stackup.copper:
                if layer in p.layers or "*.Cu" in p.layers:
                    rows[layer].append((f.uuid,p.net,pad_poly(f,p,layer),0.,"pad"))
    for v in board.vias:
        for layer in board.stackup.copper:
            rows[layer].append((v.uuid,v.net,sh.Point(v.x,v.y),v.size/2,"via"))
    for t in board.tracks:
        rows[t.layer].append((t.uuid,t.net,centerline(t),t.width/2,"track"))
    custom=_custom_reach(board)
    moving=rigid|legs.keys()
    pairs=[]
    taps=[]
    for layer,items in rows.items():
        tree=sh.STRtree([g for _,_,g,_,_ in items])
        clear={n:net_clearance(board,n) for n in {i[1] for i in items}}
        reach=radius+max(custom,max(clear.values()))+max(i[3] for i in items)
        for i,(uid,n,g,w,kind) in enumerate(items):
            if uid not in moving:
                continue
            for j in tree.query(g,predicate="dwithin",distance=reach+w):
                other,m,h,r,k=items[j]
                if other in moving and (j<=i or (uid in rigid and other in rigid)):
                    continue
                if n==m:
                    # Keep existing taps, and forbid a new barrel under a land.
                    if "via" not in (kind,k) or "pad" not in (kind,k):
                        taps.append((uid,g,other,h,w+r+1e-7,g.distance(h)<=w+r+1e-7))
                        continue
                    gap=0.
                else:
                    gap=max(clear[n],clear[m],pair_gap(board,n,m,layer,kind,k) if custom else 0.)
                if g.distance(h)<w+r+gap+radius+1e-6:
                    pairs.append((uid,g,other,h,w+r+gap))
    def check(dx,dy):
        cache={}
        def shape(uid,g):
            if uid not in moving:
                return g
            if id(g) not in cache:
                if uid in legs:
                    path=list(g.coords)
                    i=0 if legs[uid]=="start" else -1
                    path[i]=(path[i][0]+dx,path[i][1]+dy)
                    cache[id(g)]=sh.LineString(path)
                else:
                    cache[id(g)]=translate(g,dx,dy)
            return cache[id(g)]
        return (all(shape(a,g).distance(shape(b,h))>=gap-1e-7 for a,g,b,h,gap in pairs)
                and all((shape(a,g).distance(shape(b,h))<=r)==prior for a,g,b,h,r,prior in taps))
    return check


def proposals(board, source, modules, cells, field=None):
    from haslam.module import plan
    protected={obj.uuid for group in (source.footprints,source.vias,source.tracks,source.zones)
               for obj in group if obj.locked}
    interfaces=mechanics.interfaces(source)
    protected.update(f.uuid for f in source.footprints if f.ref in interfaces)
    inside=board_inside(board)
    result=[]
    for cell in cells:
        module=modules[cell["cell"]]
        if module.get("agreement") is not None:
            continue
        layout=plan(board,module,module["anchor"]["ref"],inside=inside)
        data=motion(board,layout,cell,protected,field)
        if not data:
            continue
        rigid,legs,force=data
        parts=[f for f in board.footprints if f.uuid in rigid]
        body=sh.union_all([g for f in parts for g in mechanics.extents(f).values()])
        sides={p.side for p in parts}
        other=sh.union_all([g for f in board.footprints if f.uuid not in rigid
                            for side,g in mechanics.extents(f).items() if side in sides])
        options=sorted(steps(force),reverse=True)
        if not options:
            continue
        free=swept_check(board,rigid,legs,max(math.hypot(x,y) for _,x,y in options))
        for gain,dx,dy in options:
            if not free(dx,dy):
                continue
            moved=translate(body,dx,dy)
            if not inside.covers(moved) or moved.intersection(other).area>1e-5:
                continue
            result.append(dict(cell=cell["cell"],shift=[dx,dy],score_gain=gain,
                          rigid=sorted(rigid),legs=legs,
                          poses={f.uuid:[round(f.x+dx,6),round(f.y+dy,6)] for f in parts}))
            break
    return sorted(result,key=lambda m:-m["score_gain"])


_MOVE="""
import pcbnew as k,sys,json
src,dest,job=sys.argv[1:]
data=json.loads(job)
b=k.PCB_IO_MGR.Load(k.PCB_IO_MGR.KICAD_SEXP,src)
shift=k.VECTOR2I(*[round(d*1e6) for d in data["shift"]])
rigid=set(data["rigid"])
legs=dict(data["legs"])
for obj in [*b.GetFootprints(),*b.GetTracks(),*b.Zones()]:
    uid=obj.m_Uuid.AsString()
    if uid in rigid:
        obj.Move(shift)
        rigid.remove(uid)
    elif uid in legs:
        if legs.pop(uid)=="start":
            obj.SetStart(obj.GetStart()+shift)
        else:
            obj.SetEnd(obj.GetEnd()+shift)
if rigid or legs:
    raise ValueError("missing member of translated group")
k.PCB_IO_MGR.Save(k.PCB_IO_MGR.KICAD_SEXP,dest,b)
"""


def write(src,out,move):
    from haslam import proc
    from haslam.board.pcbnew_io import kicad_python
    proc.run(None,[*kicad_python(),"-c",_MOVE,str(src),str(out),json.dumps(move)],check=True)
    after=dispatch.load(Path(out))
    poses={f.uuid:(f.x,f.y) for f in after.footprints}
    if any(math.dist(poses[k],xy)>1e-6 for k,xy in move["poses"].items()):
        raise ValueError("rigid translation failed to round trip")
