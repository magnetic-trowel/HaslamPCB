# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Continuous-space escape evidence for a placed stage and its surrounding host.

Check connectivity of legal track centre regions, including layer changes.
Refillable pours may retract. A pass indicates space to try, not a routed
connection. Competing nets are tested separately, so their paths may conflict.
"""
from collections import defaultdict
import math

import shapely as sh

from haslam.board.transform import place_geom
from haslam.place.legalize import pad_shape
from haslam.route.copper import arc_points
from haslam.route.legal_via import BoardVias
from .copper import footprint_copper, margin_edges, net_clearance
from .escape import _spec, inside
from .resources import _pad_layers, _span, copper_layers


def _pieces(g):
    if g.is_empty:
        return
    if g.geom_type=="Polygon":
        yield g
    elif hasattr(g,"geoms"):
        for part in g.geoms:
            yield from _pieces(part)


def _regions(board, cu):
    """Fixed conductors and drill sites in the current board frame."""
    for f in board.footprints:
        for p in f.pads:
            layers=_pad_layers(board,p)
            if not layers and p.drill:
                layers=cu
            gap=net_clearance(board,p.net,p.clearance)
            hole=sh.Point(p.x,p.y).buffer(max(p.slot or [p.drill])/2) if p.drill else None
            for layer in layers:
                g=place_geom(pad_shape(p,layer),f.x,f.y,f.rot,f.side)
                yield layer,p.net,g,gap,hole,(f.ref,p.number),p.kind=="thru_hole"
    for t in board.tracks:
        pts=arc_points(t.start,t.mid,t.end) if t.mid else [t.start,t.end]
        yield t.layer,t.net,sh.LineString(pts).buffer(t.width/2),net_clearance(board,t.net),None,None,False
    for v in board.vias:
        pt=sh.Point(v.x,v.y)
        for layer in _span(board,v.layers):
            yield layer,v.net,pt.buffer(v.size/2),net_clearance(board,v.net),pt.buffer(v.drill/2),None,True
    for net,layers in (board.copper or {}).items():
        for layer,polygons in layers.items():
            for g in polygons:
                yield layer,net,g,net_clearance(board,net),None,None,False
    for layer in cu:
        for g in footprint_copper(board,layer):
            yield layer,"",g,0.,None,None,False


def _reachable(edges, seeds):
    found=set(seeds)
    todo=list(found)
    while todo:
        for node in edges[todo.pop()]:
            if node not in found:
                found.add(node)
                todo.append(node)
    return found


def _net(board, outline, copper, cu, members, net, width, clearance, via):
    rules=board.rules
    resolver=BoardVias.of(board)
    gap=max(net_clearance(board,net),clearance or 0.)
    preferred,diameter,drill=_spec(board,net)
    if via is not None:
        diameter,drill=via
        if (not math.isfinite(diameter+drill) or not diameter>drill>0 or
                drill<rules.via_drill_min or diameter<max(rules.via_min,drill+2*rules.annular_min)):
            raise ValueError("via outside board drill, diameter or annular ring limits")
    radius=diameter/2
    centre=outline.buffer(-radius)
    forbid=[]
    parts={}
    widths={}
    edges=defaultdict(set)
    portals=defaultdict(set)
    bridges=defaultdict(set)
    obstructions=defaultdict(set)
    for layer in cu:
        _,minimum,maximum=resolver.track(net,layer)
        w=max(minimum or 0.,width or minimum or preferred or 0.)
        if w<=0 or not math.isfinite(w) or maximum is not None and w>maximum:
            raise ValueError(f"no usable track width on {layer}")
        widths[layer]=w
        own=[]
        blocked=[]
        for k in board.keepouts:
            if k.layers and layer not in k.layers and "*.Cu" not in k.layers and not (
                    layer in (cu[0],cu[-1]) and "F&B.Cu" in k.layers):
                continue
            if k.tracks:
                blocked.append((k.outline.buffer(w/2),None))
            if k.vias:
                forbid.append(k.outline.buffer(radius))
        for n,g,local,hole,pin,bridge in copper[layer]:
            if hole is not None:
                forbid.append(hole.buffer(drill/2+rules.hole_to_hole))
            if n==net:
                own.append((g,pin,bridge))
                if pin:
                    forbid.append(g.buffer(radius))  # no via-in-pad assumption
                continue
            dist=max(gap,local)
            blocked.append((g.buffer(w/2+dist),pin))
            forbid.append(g.buffer(max(radius+dist,drill/2+rules.hole_clearance)))
            if hole is not None:
                blocked.append((hole.buffer(w/2+rules.hole_clearance),pin))
                forbid.append(hole.buffer(radius+rules.hole_clearance))
        free=outline.buffer(-w/2).difference(sh.union_all([g for g,_ in blocked]))
        # Existing copper can bridge regions too narrow for a new trace.
        for i,region in enumerate(_pieces(sh.union_all([free]+[g for g,_,_ in own]))):
            key=(layer,i)
            parts[key]=region
            sh.prepare(region)
            for g,pin,bridge in own:
                if not region.intersects(g):
                    continue
                if pin:
                    portals[pin].add(key)
                if bridge:
                    bridges[pin or g.bounds].add(key)
            for g,pin in blocked:
                if pin and pin[0] not in members and region.intersects(g):
                    obstructions[key].add(pin[0])
    for keys in bridges.values():
        for key in keys:
            edges[key].update(keys)
    targets=set().union(*(ks for pin,ks in portals.items() if pin[0] not in members))
    planar=_reachable(edges,targets)
    inside={pin:ks for pin,ks in portals.items() if pin[0] in members}
    # Only compute through-via landing regions for disconnected terminals.
    if len(cu)>1 and diameter>drill>0 and any(not ks & planar for ks in inside.values()):
        sites=centre.difference(sh.union_all(forbid))
        if not sites.is_empty:
            # A connected set of via centres may cross a track keepout on an
            # intermediate layer. Join only regions sharing the same site.
            for a,g in parts.items():
                land=sites.intersection(g)
                if land.area<=0:
                    continue
                for b,h in parts.items():
                    if a[0]<b[0] and land.intersection(h).area>0:
                        edges[a].add(b)
                        edges[b].add(a)
    reachable=_reachable(edges,targets)
    for (ref,num),keys in sorted(inside.items()):
        status="planar" if keys & planar else "via" if keys & reachable else "trapped"
        blockers=set().union(*(obstructions[k] for k in _reachable(edges,keys))) if status=="trapped" else set()
        yield dict(ref=ref,number=num,net=net,layers=sorted({k[0] for k in keys}),
                   width_mm=widths,clearance_mm=gap,via_mm=[diameter,drill],status=status,
                   blockers=sorted(blockers))


def inspect(board, members, *, clearance=None, width=None, via=None):
    """Check every module pad whose net also has a terminal outside the module.

    Members may be footprint references or UUIDs. Optional dimensions in mm,
    via=(diameter, drill). No change to the board or its routing.
    """
    if isinstance(members,str):
        members=[members]
    ids=set(members)
    members={f.ref for f in board.footprints if f.uuid in ids or f.ref in ids}
    report=dict(clear=False,trapped=[],ports=[],unknown=[])
    if not members or not board.outline or not board.rules:
        report["unknown"].append("missing module members, outline or rules")
        return report
    if ids-{i for f in board.footprints for i in (f.ref,f.uuid)}:
        report["unknown"].append("unknown module member")
    if any(x is not None and (not math.isfinite(x) or x<0) for x in (width,clearance)):
        raise ValueError("invalid escape dimensions")
    outline=inside(board,sh.union_all(board.outline))
    margin=margin_edges(board)
    if margin is not None:
        outline=outline.difference(margin)
    cu=copper_layers(board)
    copper=defaultdict(list)
    internal,external=set(),set()
    for f in board.footprints:
        for p in f.pads:
            if p.net and not p.layers and not p.drill:
                report["unknown"].append(f"{f.ref}.{p.number}: missing copper layers")
    for layer,*row in _regions(board,cu):
        copper[layer].append(row)
        n,_,_,_,pin,_=row
        if n and pin:
            (internal if pin[0] in members else external).add(n)
    for n in sorted(internal & external):
        try:
            report["ports"].extend(_net(board,outline,copper,cu,members,n,width,clearance,via))
        except (ValueError,sh.errors.GEOSException) as exc:
            report["unknown"].append(f"{n}: {exc}")
    report["trapped"]=[p for p in report["ports"] if p["status"]=="trapped"]
    report["clear"]=not report["trapped"] and not report["unknown"]
    return report


def _translations(board, trapped, fixed):
    """Open a track-width passage where two expanded obstacles meet.

    Move one free footprint along the shortest separating segment between
    neighbouring copper shapes. Try the nearest bottlenecks first. The
    remaining constraints get checked on the serialized candidate.
    """
    from shapely.ops import nearest_points
    parts={f.ref:f for f in board.footprints}
    copper=list(_regions(board,copper_layers(board)))
    proposals={}
    for row in trapped:
        origin=parts[row["ref"]]
        source=next(p for p in origin.pads if p.number==row["number"] and p.net==row["net"])
        start=sh.Point(source.x,source.y)
        for ref in row["blockers"]:
            part=parts[ref]
            if part.locked or ref in fixed or part.uuid in fixed or "@uuid:"+part.uuid in fixed:
                continue
            pads=[x for x in copper if x[5] and x[5][0]==ref]
            # Never pull a pad off pre-existing traces or vias.
            if any(l==m and n==other and p.intersects(g)
                   for l,n,p,*_ in pads for m,other,g,_,_,pin,_ in copper if not pin):
                continue
            for layer,n,g,gap,_,pin,_ in pads:
                if n==row["net"]:
                    continue
                for l,n2,h,gap2,_,pin2,_ in copper:
                    if l!=layer or n2==row["net"] or (pin2 and pin2[0]==ref):
                        continue
                    width=row["width_mm"][l]
                    required=width+max(row["clearance_mm"],gap)+max(row["clearance_mm"],gap2)
                    distance=g.distance(h)
                    if not 0<distance<=required:
                        continue
                    a,b=nearest_points(g,h)
                    # Leave routing slack of half a track. A tangent path
                    # alone cannot tolerate snapping at the router grid.
                    stretch=(required-distance+width/2)/distance
                    dx,dy=(a.x-b.x)*stretch,(a.y-b.y)*stretch
                    pose=(round(part.x+dx,6),round(part.y+dy,6),part.rot,part.side)
                    priority=(start.distance(sh.LineString([a,b])),math.hypot(dx,dy))
                    key=(ref,pose)
                    proposals[key]=min(priority,proposals.get(key,priority))
    return sorted(proposals,key=lambda k:(proposals[k],k))


def _error_objects(check):
    from collections import Counter
    return Counter((v["type"],v["description"],tuple(sorted(i.get("uuid","") for i in v["items"])))
                   for v in check["violations"] if v["severity"]=="error")


def _touches_routing(board,ref):
    layers=copper_layers(board)
    shapes=list(_regions(board,layers))
    return any(l==m and p.intersects(g) for l,_,p,_,_,pad,_ in shapes if pad and pad[0]==ref
               for m,_,g,_,_,pin,_ in shapes if not pin)


def together(reports):
    """Keep inter-module connections external to each specialist."""
    return dict(cells=reports, clear=all(r["clear"] for r in reports.values()),
                **{key:[item for r in reports.values() for item in r[key]]
                   for key in ("trapped","unknown","ports")})


def _planar(report):
    cells=report.get("cells",{None:report})
    return {(cell,p["ref"],p["number"],p["net"]) for cell,r in cells.items()
            for p in r["ports"] if p["status"]=="planar"}


def relieve(src, dst, members, *, immovable=(), report=None, max_trials=6, stop=None, groups=None):
    """Propose one blocker translation and verify the complete held board.

    No write to the destination until a legal candidate opens every trapped
    port and two fresh KiCad checks find no new errors or additional opens.
    This runs before routing, so the baseline may contain unconnected nets.
    """
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from haslam.board.kicad_file import load
    from haslam.place.writer import write_sexpr
    from haslam.route import drc
    from . import integrate, legal, mechanics, production

    src,dst=Path(src),Path(dst)
    if src.resolve()==dst.resolve():
        raise ValueError("escape trial needs a separate destination")
    board=load(src)
    members={members} if isinstance(members,str) else set(members)
    if groups:
        members.update(ref for refs in groups.values() for ref in refs)
    def evidence(b):
        if groups:
            return together({cell:inspect(b,refs) for cell,refs in groups.items()})
        return inspect(b,members)
    before=report if report is not None else evidence(board)
    result=dict(accepted=False,attempts=[],before=before,after=None,moved={},reason="no trapped pads")
    if not before["trapped"]:
        return result
    if before["unknown"]:
        return dict(result,reason="incomplete escape evidence")
    def expired():
        if stop is not None and stop():
            result["reason"]="route reserve"
            return True
        return False
    if expired():
        return result
    anchors=mechanics.anchor_parts(board,mechanics.interfaces(board))
    fixed=members|set(immovable)|set(anchors)
    parts={f.ref:f for f in board.footprints}
    proposals=_translations(board,before["trapped"],fixed)
    result["reason"]="no movable bottleneck" if not proposals else "no verified translation"
    baseline=None
    with TemporaryDirectory(dir=src.parent) as tmp:
        def check_copy(path):
            # Work-mode DRC can canonicalize copper order in place. Judge
            # a disposable copy, with the original project and board name.
            with TemporaryDirectory(dir=tmp) as folder:
                disposable=Path(folder)/src.name
                production.copy_board(path,disposable)
                return drc.run(str(disposable),str(disposable.with_suffix(".json")),cache=False)
        candidate=Path(tmp)/src.name
        for ref,pose in proposals[:max_trials]:
            if expired():
                break
            attempt=dict(ref=ref,pose=list(pose))
            result["attempts"].append(attempt)
            production.copy_board(src,candidate)
            write_sexpr(src,candidate,{parts[ref].uuid:pose})
            trial=load(candidate)
            poses={f.uuid:(f.x,f.y,f.rot,f.side) for f in trial.footprints}
            expected={f.uuid:(f.x,f.y,f.rot,f.side) for f in board.footprints}
            expected[parts[ref].uuid]=pose
            if poses!=expected:
                attempt["reason"]="pose mismatch"
                continue
            mechanical=mechanics.inspect(trial,anchors)
            if not mechanical["clear"]:
                attempt.update(reason="mechanics",mechanical=mechanical)
                continue
            collision=next(integrate.pad_clearance_failures(trial,poses),None)
            if collision:
                attempt.update(reason="pad clearance",collision=collision)
                continue
            if _touches_routing(trial,ref):
                attempt["reason"]="new pad contact with existing routing"
                continue
            after=evidence(trial)
            if not after["clear"]:
                attempt.update(reason="escape",trapped=after["trapped"],unknown=after["unknown"])
                continue
            if _planar(before)-_planar(after):
                attempt["reason"]="lost planar access"
                continue
            try:
                if expired():
                    attempt["reason"]=result["reason"]
                    break
                if baseline is None:
                    baseline=check_copy(src)
                if expired():
                    attempt["reason"]=result["reason"]
                    break
                check=check_copy(candidate)
            except drc.DrcError as exc:
                attempt["reason"]=result["reason"]=f"DRC unavailable ({type(exc).__name__})"
                break
            delta=legal.compare(check,baseline)
            opens=[r.get("unconnected_count",len(r["unconnected_items"])) for r in (baseline,check)]
            new=_error_objects(check)-_error_objects(baseline)
            attempt.update(opens=opens,new_errors=sorted(k[0] for k in new),
                           new_open_nets=delta["unconnected_nets"])
            if new or not delta["ok"] or opens[1]>opens[0]:
                attempt["reason"]="KiCad regression"
                continue
            if expired():
                attempt["reason"]=result["reason"]
                break
            production.copy_board(candidate,dst)
            attempt["reason"]="verified"
            result.update(accepted=True,after=after,moved={ref:list(pose)},reason="verified")
            break
    return result
