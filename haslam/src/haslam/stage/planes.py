# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Evolve two-layer supply and reference copper on a completed host."""
from pathlib import Path
import json
import math
import shutil
import shapely as sh
from . import additive, dispatch, opportunities
from .integrate import board_inside
from .commutation import switch_nodes


def regions(board, cells, spread, distribute,*,close_loop=False,field=None):
    """Opposite-side reference under current paths. Grow rails along their own routes."""
    inside=board_inside(board)
    depth=sum(board.stackup.gaps)
    returns={c["nets"]["gnd"] for c in cells}
    rails={c["nets"][k] for c in cells for k in ("vin","vout")} - returns
    switching={n for c in cells for n in switch_nodes(c)}
    if len(returns)!=1 or len(board.stackup.copper)!=2:
        return []
    ground,=returns
    if field:
        from .field_search import widths
        factors=widths(board,field)
    result=[]
    for layer in board.stackup.copper:
        for net in [ground,*sorted(rails if distribute else ())]:
            hot=[]
            if close_loop and net==ground:
                from . import commutation,loop_response
                pins=loop_response.centers(board)
                for cell in cells:
                    for cycle in commutation.cycles(board,cell):
                        ring=[pins[p] for p in cycle]
                        # Overlap both faces along the commutation path, including
                        # package spans where there is no explicit trace.
                        hot.append(sh.LineString(ring+[ring[0]]).buffer(spread*depth))
            for index,t in enumerate(board.tracks):
                if net==ground:
                    if t.layer==layer or t.net not in rails|switching:
                        continue
                    width=spread*depth
                elif t.net==net and layer==t.layer:
                    width=spread*t.width
                else:
                    continue
                if field:
                    width*=factors[index]
                from .spread import centerline
                hot.append(centerline(t).buffer(t.width/2+width))
            reserved=[z.outline for z in board.zones if layer in z.layers and z.net!=net]
            reserved.extend(sh.Polygon(z["outline"],z["holes"]) for z in result if z["layer"]==layer)
            shape=sh.union_all(hot).intersection(inside).difference(sh.union_all(reserved).buffer(.21))
            for g in sh.get_parts(shape.simplify(.015)):
                if g.geom_type=="Polygon" and not g.buffer(-.13).is_empty:
                    result.append(dict(net=net,layer=layer,outline=list(g.exterior.coords),
                                       holes=[list(h.coords) for h in g.interiors]))
    return result


def effective_zones(zones,fills):
    """Exclude provably covered requests, including holes in both inputs."""
    masks={}
    keep=[]
    for z in zones:
        key=z["net"],z["layer"]
        if key not in masks:
            masks[key]=sh.union_all(fills.get(key[0],{}).get(key[1],[]))
            sh.prepare(masks[key])
        if not masks[key].covers(sh.Polygon(z["outline"],z.get("holes",()))):
            keep.append(z)
    return keep


def metal_delta(before,after):
    """Exact net/layer symmetric difference of refills, in square mm."""
    changes={}
    for net in sorted(before.keys()|after.keys()):
        a,b=before.get(net,{}),after.get(net,{})
        for layer in sorted(a.keys()|b.keys()):
            old,new=sh.union_all(a.get(layer,[])),sh.union_all(b.get(layer,[]))
            if not old.equals(new):
                changes.setdefault(net,{})[layer]=old.symmetric_difference(new).area
    return changes


def expand(root,parent,*,spread=1.,distribute=False,via=(.6,.3,.2),close_loop=False,cancellation=None,field=None):
    from haslam.route.critical_recheck import fills_of
    from .population import save,evaluate_member
    src=Path(root)/parent["tag"]
    p=src/"out.kicad_pcb"
    if dispatch.digest(p)!=parent["output"] or not math.isfinite(spread) or spread<=0:
        raise ValueError("invalid plane parent or extent")
    b=dispatch.load(p)
    cells=[c for c in dispatch.recognize(b) if c["cell"] in parent["selected"]]
    if field and (cancellation or field.get("output")!=parent["output"]):
        raise ValueError("incompatible field proposal")
    proof=[]
    if cancellation:
        from .cancellation import proposals
        zones,proof=proposals(b,cells,cancellation)
    else:
        zones=regions(b,cells,spread,distribute,close_loop=close_loop,field=field["field"] if field else None)
    if not zones:
        return None
    before=fills_of(p) if field else None
    requested=len(zones)
    if field:
        zones=effective_zones(zones,before)
    tag=parent["tag"]+f"-r{spread:g}-{int(distribute)}"+("-closed" if close_loop else "")
    if cancellation:
        tag=parent["tag"]+"-"+cancellation+"-adaptive"
    if field:
        tag+="-field"
    d=src.parent/tag
    d.mkdir(exist_ok=True)
    out=d/p.name
    if (d/"member.json").exists():
        r=json.loads((d/"member.json").read_text())
        if r["parent_sha"]!=parent["output"] or tuple(r["process"])!=via:
            raise ValueError("incompatible return variant")
        return evaluate_member(root,tag)
    shutil.copytree(src/"offers",d/"offers",dirs_exist_ok=True)
    for ext in (".kicad_pro",".kicad_dru",".haslam_intent.json"):
        if p.with_suffix(ext).exists():
            shutil.copyfile(p.with_suffix(ext),out.with_suffix(ext))
    text=additive.apply(p.read_text(),dict(zones=zones,vias=[])) if zones else p.read_text()
    out.write_text(text)
    net=cells[0]["nets"]["gnd"]
    after=fills_of(out) if zones else before
    ctx=opportunities.Routing(dispatch.load(out),after,{},dict(loss={}),
                              (net,),(),(),(),via=via)
    vias=[]
    for v in opportunities.barrels(ctx,stitch=True):
        # Exclude conflicts between new drills, too.
        if all(math.hypot(v["x"]-w["x"],v["y"]-w["y"])>=via[0]+via[2] for w in vias):
            vias.append(v)
    if vias:
        out.write_text(additive.apply(text,dict(zones=[],vias=vias)))
    if field:
        delta=metal_delta(before,fills_of(out) if vias else after)
        save(d/"saturation.json",dict(requested=requested,proposed=len(zones),
                                      changed_mm2=delta,stitches=len(vias)))
        if not delta and not vias:
            return None
    r=dict(parent,tag=tag,parent=parent["tag"],parent_sha=parent["output"],process=via,
           plane=True,spread=spread,distribution=distribute,stitches=len(vias),
           field_parent=parent["output"] if field else None,regions=len(zones),cancellation=proof,output=dispatch.digest(out))
    for stale in ("axes","field_hint","field_search"):
        r.pop(stale,None)
    save(d/"member.json",r)
    return evaluate_member(root,tag)
