# SPDX-License-Identifier: GPL-3.0-or-later
"""Add a single authorized open connection without rerouting the rest of a design.

A terminal pair is an explicit contract. The checker can choose bends, never
another pin, layer, width, part pose or via. Saved planes must be refilled.
"""
from collections import defaultdict
from copy import copy
import math

import shapely as sh

from haslam.board.model import Track
from . import __version__, access_guard, stage
from .checks import protected
from .layout_links import _point
from .path_search import _detour, _space, tidy
from .summary import digest


def _project(s, keep, intent):
    """Only valid unprotected fill caches can yield to new solid strokes."""
    view = copy(s)
    movable = {id(g) for r in s.saved.layers if r.net and r.net not in keep
               and r.status=="saved_unverified" for g in r.polygons}
    view._shapes = defaultdict(list, {l:[row for row in rows if id(row[1]) not in movable]
                                      for l,rows in s._shapes.items()})
    return _space(view,dict(vias=[]),intent)


def _pair(s, net, layer, pins):
    if not all(isinstance(p,str) and p for p in pins) or pins[0]==pins[1]:
        raise ValueError("name two distinct pad endpoints")
    groups = s.connectivity["terminal_groups"].get(net,())
    if not all(sum(key in row for row in groups)==1 for key in pins) or any(
            set(pins)<=set(row) for row in groups):
        raise ValueError("use named pins from separate open groups on the requested net")
    result = []
    for pin in pins:
        hits = [(n,g,ls) for n,entries in s.pads.items() for key,g,ls in entries if key==pin]
        if len(hits)!=1 or hits[0][0]!=net or layer not in hits[0][2]:
            raise ValueError("unknown, ambiguous or off-layer terminal "+pin)
        geom = hits[0][1]
        if geom.is_empty or not geom.contains(sh.Point(_point(geom))):
            raise ValueError("resolve the actual contact on "+pin)
        result.append(_point(geom))
    if result[0]==result[1]:
        raise ValueError("coincident pad centers")
    return result


def _scope(s, net, keep, invited, held):
    if net in held:
        raise ValueError("preserve locked copper")
    if any(z.net==net for z in s.board.zones):
        raise ValueError("resolve plane contacts and refill before connecting a zone net")
    if net in keep:
        if net not in invited:
            raise ValueError("initial sensitive route needs route_sensitive permission")
        if (len(s.pads[net])!=2 or any(r.net==net for r in s.board.tracks+s.board.vias)
                or s.board.copper or s.saved.artwork):
            raise ValueError("route_sensitive requires an untouched two-pad net without artwork")


def _leg(net, layer, width, points):
    return dict(tracks=[dict(net=net,layer=layer,width=width,start=list(x),end=list(y))
                        for x,y in zip(points,points[1:])],vias=[],pours=[])


def _clearance_retry(s, space, net, layer, width, points, keep, initial):
    """Leave a return web at threatened plane pads, then check the whole path."""
    from . import edit_screen
    from .probe import _clearance
    b = s.board
    zones = [z for z in b.zones if z.net and z.net not in keep and layer in z.layers]
    if not zones:
        return points
    planes = {z.net for z in zones}
    missing = {n for n in planes if not s.fills.get(n,{}).get(layer)}
    if missing:
        initial["unverified_planes"] = sorted(missing)

    def forecast(candidate):
        if planes==missing:
            return {}
        report = edit_screen.evaluate(s,{"geometry":_leg(net,layer,width,candidate)},
                                      editable={net}|planes,preview_fill=True)
        return report.get("fill_preview",{})

    old = forecast(points)
    if old:
        initial["fill_preview"] = old
    if not old.get("split_count") and not missing:
        return points
    isolated = {pin for split in old.get("splits",()) for pin in split["examples"][0]}
    wire = sh.LineString(points)
    view = space.snapshot
    # The projected shape list is private but it shares the original gap map.
    view._local_gap = view._local_gap.copy()
    changed = False
    for other,g,_ in view._shapes.get(layer,()):
        pin = space.obstacles[id(g)].get("pin")
        if not pin or other not in planes:
            continue
        if pin not in isolated and other not in missing:
            continue
        gap = max(_clearance(b,net),_clearance(b,other),view._local_gap.get(id(g),0.))
        target = max(max(gap,z.clearance)+z.min_thickness for z in zones if z.net==other)
        if pin in isolated or g.distance(wire)<target+width/2:
            view._local_gap[id(g)] = target
            changed = True
    if changed:
        space.trees.pop((net,layer),None)
        trial = _detour(space,net,layer,width,points[0],points[-1])
        if trial and (isolated or sh.LineString(trial).length<=wire.length):
            after = forecast(trial)
            if not after.get("split_count") and not after.get("unavailable"):
                initial["return_web"] = dict(pins=sorted(isolated),prediction=after)
                return trial
    # A negative cut test is not connectivity proof. A positive split needs
    # another path or a revised placement, not a silent handoff.
    return None if old.get("split_count") else points


def plan(s, spec, *, checks, intent, variants=True):
    """A request authorizes the stated connection, never arbitrary repairs."""
    from .drawing import _permitted, _screen
    row = spec["connect"]
    if spec.keys()-{"connect","route_sensitive"} or not isinstance(row,list) or len(row)!=5:
        raise ValueError("connect needs [net, layer, width_mm, start_pin, end_pin]")
    net, layer, value, *pins = row
    b = s.board
    if not isinstance(net,str) or not net or net not in b.nets or not isinstance(layer,str) or layer not in s.z:
        raise ValueError("unknown connection net or layer")
    if not b.outline or any("haslam_pose_unknown" in f.attrs and f.pads for f in b.footprints):
        raise ValueError("resolve the outline and all part placements first")
    w = stage._mm(value)
    if value!=w or w<b.rules.track_min:
        raise ValueError("give an exact legal trace width on the editor grid")
    access_guard.require(s,intent)
    keep = set(protected(checks))
    invited = _permitted(spec.get("route_sensitive",[]),keep&{net},"route_sensitive")
    held = {r.net for r in b.tracks+b.vias+b.zones if r.locked}
    _scope(s,net,keep,invited,held)
    a,bp = _pair(s,net,layer,pins)
    space = _project(s, keep|held, intent)
    room, obstacle = space.room(Track("",net,layer,w,a,bp))
    conflicts = []
    if room is None or room<w:
        conflicts.append(dict(net=net,pins=pins,blocker=obstacle,
            straight_width_mm=math.floor(room*1e6)/1e6 if room is not None else None))
    inputs = dict(spec=spec,checks=checks,intent=intent)
    result = dict(schema="haslam.review.drawing/1",solver_version=__version__,inputs=inputs,
                  board_sha256=s.saved.board_sha256,fill_inputs_sha256=digest(s.saved.inputs),
                  request_sha256=digest(inputs), options=[],rejections=[],
                  initial=dict(conflicts=conflicts,conflict_count=len(conflicts),connect=row,
                               refill_planes=sorted({z.net for z in b.zones if z.net})),
                  scope="Add one path and invalidate saved fills. Preserve all existing solid routes and poses.",
                  pending=["Confirm the chosen pins, bend geometry, width, electrical role and coupling.",
                           "Refill and verify protected fills, native DRC, connectivity and physics on a copy."])
    points = _detour(space,net,layer,w,a,bp)
    if not points:
        result["rejections"].append(dict(id="connect",reason="No full-width path found at these terminals"))
        return result
    points = _clearance_retry(s,space,net,layer,w,points,keep|held,result["initial"])
    if points is None:
        result["rejections"].append(dict(id="connect",reason="Likely return-plane split. Try a different path."))
        return result
    geometry = _leg(net,layer,w,points)
    try:
        _screen(s,geometry,checks,intent)
    except ValueError as e:
        result["rejections"].append(dict(id="connect",reason=str(e)))
        return result
    def option(name, geo, pts):
        changes = [dict(net=net,pins=pins,layer=layer,width_mm=w,points=[list(p) for p in pts],
                        segments=len(pts)-1,added_mm=round(sum(map(math.dist,pts,pts[1:])),6))]
        result["options"].append(dict(id=name,geometry=geo,changes=changes))

    option("connect",geometry,points)
    simple = tidy(space,net,layer,w,points) if variants and len(points)>3 else None
    if simple:
        alt = _leg(net,layer,w,simple)
        try:
            _screen(s,alt,checks,intent)
            if any(layer in z.layers for z in b.zones):
                from .edit_screen import evaluate
                planes = {z.net for z in b.zones if z.net and layer in z.layers} - keep - held
                preview = evaluate(s,{"geometry":alt},editable=planes|{net},preview_fill=True)
                risk = preview.get("fill_preview",{})
                if risk.get("split_count") or risk.get("unavailable"):
                    raise ValueError("cannot rule out a displaced return")
        except ValueError as e:
            result["rejections"].append(dict(id="miter",reason=str(e)))
        else:
            option("miter",alt,simple)
            result["pending"].append("Miter uses fewer straight segments. Compare its length and return paths.")
    return result


def _poses(space, state, net, layer, width, a, b, pins):
    """Translate an intervening package perpendicular to the desired lane.

    A pad changes from one side of the lane to the other at a projection
    event. Try the nearest such events, including clearing the whole group,
    without rotating a part or moving either terminal's owner.
    """
    dx,dy = b[0]-a[0],b[1]-a[1]
    ux,uy = -dy/math.hypot(dx,dy),dx/math.hypot(dx,dy)
    owners = {p.rsplit(".",1)[0] for p in pins}
    blocked, candidates = set(), set()
    spans = defaultdict(list)
    line = sh.LineString([a,b])
    for gap,tree in space._groups(net,layer):
        radius = gap+width/2+5e-6
        for poly in tree.geometries:
            pin = space.obstacles[id(poly)].get("pin")
            if pin is None:
                continue
            ref = pin.rsplit(".",1)[0]
            # Allow a second trace between this package and a terminal
            # owner's adjacent pads. A one-axis sidestep alone can simply
            # exchange which pin is sealed off.
            reach = radius/math.cos(math.pi/32)
            distances = [float((x-a[0])*uy-(y-a[1])*ux) for x,y in sh.get_coordinates(poly)]
            if distances:
                spans[ref].extend([min(distances)-reach,max(distances)+reach])
            if ref in owners:
                continue
            if line.distance(poly)<=radius:
                blocked.add(ref)
            if ref in state:
                projection = [float((x-a[0])*ux+(y-a[1])*uy) for x,y in sh.get_coordinates(poly)]
                if projection:
                    for shift in (-min(projection)+radius,-max(projection)-radius):
                        x,y,angle = state[ref]
                        point = stage._point((x+ux*shift,y+uy*shift))
                        candidates.add((abs(shift),ref,(*point,angle)))
    for _,ref,pose in tuple(candidates):
        if ref not in blocked:
            continue
        for sign, pin in zip((1,-1),pins):
            group = spans[pin.rsplit(".",1)[0]]
            if not group:
                continue
            step = max(group)-min(spans[ref]) if sign==1 else min(group)-max(spans[ref])
            if step*sign>0:
                point = stage._point((pose[0]+uy*step,pose[1]-ux*step))
                candidates.add((math.dist(state[ref][:2],point),ref,(*point,pose[2])))
    return sorted(blocked),[(ref,{**state,ref:pose}) for _,ref,pose in sorted(candidates) if ref in blocked]


def placement(snapshot, held, seed, row, legal, *, checks, intent):
    """Re-read each proposed pose with its actual pad clearances and sidecars."""
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from .draft import _board_in
    from .sketch import _project as render
    if not isinstance(row,list) or len(row)!=5:
        raise ValueError("escape needs [net, layer, width_mm, start_pin, end_pin]")
    net,layer,value,*pins = row
    if (not isinstance(net,str) or not net or net not in snapshot.board.nets or
            not isinstance(layer,str) or layer not in snapshot.z):
        raise ValueError("unknown escape net or layer")
    width = stage._mm(value)
    if width!=value or width<snapshot.board.rules.track_min:
        raise ValueError("give an exact legal trace width on the editor grid")
    files = stage._files(Path(snapshot.board.path))
    text = files[".kicad_pcb"].decode("utf-8")
    info = dict(escape=row,checked=0,scope="Independent single-path test on a placed blank. No copper added.")
    keep = set(protected(checks)) | {z.net for z in snapshot.board.zones if z.locked}
    if any(z.net==net for z in snapshot.board.zones):
        raise ValueError("use escape on a non-plane net")
    choices = []
    with TemporaryDirectory(prefix="haslam-escape-") as folder:
        trials = [(None,seed)]
        for ref,state in trials:
            if ref and not legal(state):
                continue
            info["checked"] += 1
            content,_ = render(snapshot,dict(held=held),dict(place=state),text)
            fresh,_ = _board_in(Path(folder)/str(info["checked"]),files,content.encode("utf-8"))
            a,b = _pair(fresh,net,layer,pins)
            space = _project(fresh,keep,intent)
            points = _detour(space,net,layer,width,a,b)
            if points:
                tracks = [dict(net=net,layer=layer,width=width,start=list(x),end=list(y))
                          for x,y in zip(points,points[1:])]
                if not stage.protected_zone_conflicts(fresh,dict(geometry=dict(tracks=tracks)),keep):
                    if ref is None:
                        info.update(moved=None,points_mm=[list(p) for p in points])
                        return state,info
                    nearby = _neighbor_routes(space,ref,net,layer,width,points)
                    extra_length = sum(map(math.dist,points,points[1:]))-math.dist(a,b)
                    rank = (sum(row["detour_mm"] is None for row in nearby),
                            sum(row["detour_mm"] or 0. for row in nearby)+extra_length,
                            math.dist(state[ref][:2],seed[ref][:2]))
                    choices.append((rank,ref,state,points,nearby))
            if ref is None:
                info["blockers"], extra = _poses(space,state,net,layer,width,a,b,pins)
                trials.extend(extra)
    if choices:
        _,ref,state,points,nearby = min(choices,key=lambda c:c[0])
        info.update(moved=ref,points_mm=[list(p) for p in points],adjacent=nearby)
        return state,info
    return None,info
def _neighbor_routes(space, ref, net, layer, width, points):
    """Check whether securing this lane would seal off the package's other connections."""
    s = space.snapshot
    zones = {z.net for z in s.board.zones}
    space.added[layer].append((net,sh.LineString(points),width/2))
    rows = []
    for other,entries in sorted(s.pads.items()):
        if other==net or other in zones or len(entries)!=2 or other not in s.board.nets:
            continue
        pins = [p for p,g,ls in entries]
        if (sum(p.rsplit(".",1)[0]==ref for p in pins)!=1 or
                not all(layer in ls and not g.is_empty and g.contains(g.centroid) for p,g,ls in entries)):
            continue
        nc = s.board.rules.netclasses.get(s.board.nets[other].netclass)
        w = nc and nc.track_width
        if not w or w<s.board.rules.track_min:
            continue
        a,b = (_point(g) for _,g,_ in entries)
        if a==b:
            continue
        path = _detour(space,other,layer,w,a,b)
        rows.append(dict(net=other,pins=pins,width_mm=w,
                         detour_mm=round(sum(map(math.dist,path,path[1:]))-math.dist(a,b),6) if path else None))
    return rows


def _class_width(board, net):
    settings = board.rules.netclasses.get(board.nets[net].netclass)
    w = settings and settings.track_width
    if w and math.isfinite(w) and w>=board.rules.track_min and w==round(w,6):
        return w


def pin_exits(snapshot, sensitive):
    """Axis samples in the package frame. Never reveal actual movable poses."""
    from .settle import _shape
    from .probe import _clearance
    b = snapshot.board
    omit = {z.net for z in b.zones}
    eligible = {n for n,pads in snapshot.pads.items() if n in b.nets and n and n not in omit
                and len(pads)==2 and len({pin.rsplit(".",1)[0] for pin,_,_ in pads})==2}
    examples = []
    for f in b.footprints:
        if not any(p.net in eligible for p in f.pads):
            continue
        lands = defaultdict(list)
        for layer,net,pin,shape,clearance in _shape(f,0,b)[2]:
            if layer in snapshot.z and not shape.is_empty:
                lands[layer].append((net,pin,shape,clearance))
        for layer,entries in sorted(lands.items()):
            shapes = [g for _,_,g,_ in entries]
            l,t,r,d = sh.total_bounds(shapes)
            index = sh.STRtree(shapes)
            max_gap = max(gap for _,_,_,gap in entries)
            for net,pin,shape,_ in entries:
                if (net not in eligible or not pin or not shape.contains(shape.centroid)
                        or not all(layer in ls for _,_,ls in snapshot.pads[net])):
                    continue
                w = _class_width(b,net)
                if not w:
                    continue
                x,y = _point(shape)
                gap = _clearance(b,net)
                exits = []
                for label, end in (("-X",(l,y)),("+X",(r,y)),("-Y",(x,t)),("+Y",(x,d))):
                    ray = sh.LineString([(x,y),end])
                    near = index.query(ray,predicate="dwithin",distance=max(max_gap,gap)+w/2)
                    if all(entries[i][0]==net or shapes[i].distance(ray)>=max(gap,entries[i][3])+w/2
                           for i in near):
                        exits.append(label)
                if len(exits)<4:
                    other = next(p for p,_,_ in snapshot.pads[net] if p!=pin)
                    examples.append((len(exits),net not in sensitive,net,pin,layer,w,other,exits))
    if examples:
        _,_,net,pin,layer,w,other,exits = min(examples)
        return dict(constrained=len(examples),example=dict(escape=[net,layer,w,pin,other],clear=exits),
                    scope="Local axes at zero degrees, same-package pads only. Preserve exits when placing nearby parts. "
                          "Class width is provisional. Missing samples do not prove an open.")


def missing(s, net, checks, intent):
    """One explicit trace suggestion for the next drawing, never a repair authorization."""
    entries = s.pads.get(net,[])
    if net not in s.board.nets or len(entries)!=2:
        return
    pins = sorted(p for p,_,_ in entries)
    w = _class_width(s.board,net)
    if not w:
        return
    layers = set(entries[0][2])&set(entries[1][2])&s.z.keys()
    if not layers:
        return
    if net in protected(checks):
        return dict(protected=True,step="Obtain permission for the first sensitive route and verify its width and layer.")
    choices = []
    for layer in sorted(layers):
        row = [net,layer,w,*pins]
        spec = dict(connect=row)
        try:
            probe = plan(s,spec,checks=checks,intent=intent,variants=False)
        except ValueError:
            continue
        if probe["options"]:
            path = probe["options"][0]["changes"][0]
            choices.append((path["added_mm"],[net,layer,w,pins[0],*path["points"][1:-1],pins[1]]))
    if choices:
        _,trace = min(choices)
        return dict(trace=trace,protected=net in protected(checks),
                    step="If authorized, verify class width and add this to paths.traces. Recheck the whole drawing.")
