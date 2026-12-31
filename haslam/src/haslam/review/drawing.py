# SPDX-License-Identifier: GPL-3.0-or-later
"""Resolve a model's drawing against the actual saved pose of each pad.

The compact language is also the neutral editor in the direct drawing trials.
It deliberately does not guess which nets or terminals to connect.
"""
from collections import defaultdict
from copy import copy
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

import shapely as sh

from haslam.board.kicad_file import from_tree, parse_board
from haslam.route import critical_write as W
from . import __version__, access_guard, edit_screen, stage
from .checks import protected
from .summary import digest


def _rows(spec, name, length):
    rows = spec.get(name,[])
    if not isinstance(rows,list):
        raise ValueError(name+" requires a list")
    for i,r in enumerate(rows):
        if (not isinstance(r,list) or (len(r)<5 if length is None else len(r)!=length)
                or not isinstance(r[0],str) or not r[0]):
            raise ValueError(f"invalid {name} row {i+1}")
        yield r


def expand(board, spec):
    if not isinstance(spec,dict) or spec.keys()-{"traces","pours","vias","steer","route_sensitive","minimum_mm","reseat"}:
        raise ValueError("paths need traces, vias, pours and optional steer, minimum_mm, reseat or route_sensitive")
    pins = defaultdict(list)
    for n,entries in board.pads.items():
        for key,g,faces in entries:
            pins[key].append((n,g,faces))
    vias,tracks,pours = [],[],[]

    def at(p,net,layer=None):
        if isinstance(p,str):
            if p.startswith("#") and p[1:].isdigit():
                k=int(p[1:])-1
                if layer is None or not 0<=k<len(vias) or vias[k]["net"]!=net:
                    raise ValueError(f"unknown or inconsistent via {p} on {net}")
                return vias[k]["at"]
            if len(pins[p])!=1:
                raise ValueError(f"unknown or ambiguous pad {p}")
            n,g,faces = pins[p][0]
            if n!=net or layer and layer not in faces:
                raise ValueError(f"pad {p} not on this net and face")
            if g.is_empty or not g.contains(g.centroid):
                raise ValueError(f"supply an explicit connection point on {p}")
            return list(stage._point(g.centroid.coords[0]))
        if isinstance(p,list) and len(p)==3 and isinstance(p[0],str):
            x,y=at(p[0],net,layer)
            dx,dy=stage._point(p[1:])
            return list(stage._point((x+dx,y+dy)))
        return list(stage._point(p))

    for n,p,size,hole in _rows(spec,"vias",4):
        vias.append(dict(net=n,at=at(p,n),size=stage._mm(size),drill=stage._mm(hole),
                         layers=["F.Cu","B.Cu"]))
    for n,layer,w,*pts in _rows(spec,"traces",None):
        if layer not in board.z:
            raise ValueError("unknown trace face")
        points=[at(p,n,layer) for p in pts]
        for a,b in zip(points,points[1:]):
            if a==b:
                raise ValueError("coincident consecutive points on "+n)
            tracks.append(dict(net=n,layer=layer,width=stage._mm(w),start=a,end=b))
    for n,layer,ring in _rows(spec,"pours",3):
        poly=stage._polygon(ring)
        pours.append(dict(net=n,layer=layer,ring=[list(p) for p in poly],board_clearance=True))
    if not (tracks or vias or pours):
        raise ValueError("empty drawing")
    if any(x["net"] not in board.board.nets for x in tracks+vias+pours):
        raise ValueError("unknown drawing net")
    return dict(tracks=tracks,vias=vias,pours=pours)


def _signatures(tracks,vias):
    return (sorted((t.layer,t.net,t.width,tuple(t.start),tuple(t.end)) for t in tracks),
            sorted((v.net,v.x,v.y,v.size,v.drill) for v in vias))


def _make(snapshot,geometry,priority,seed):
    items, blocks=defaultdict(list),[]
    with W.seeded_uuids(W.uuid_seed(snapshot.saved.board_sha256,seed)):
        for kind,block,item in stage._geometry(geometry,snapshot,snapshot.board.nets,set(),priority):
            items[kind].append(item)
            blocks.append(block)
    return items,blocks


def bare(snapshot):
    b=snapshot.board
    if b.tracks or b.vias or b.copper or any(r.polygons for r in snapshot.saved.layers):
        raise ValueError("use a posed blank board with no tracks, vias or filled copper")
    # Only permit foreign solids that really participate in both track
    # and via clearance checks. A text bounding box is not a glyph.
    if any("copper text" in w for w in snapshot.warnings):
        raise ValueError("copper text requires a native glyph check before drawing")
    if snapshot.saved.artwork:
        from . import fixed_copper
        actual = {(layer,id(g)) for layer,rows in snapshot._shapes.items()
                  for net,g,_ in rows if net==""}
        for key,layer,g in fixed_copper.shapes(snapshot.saved.artwork):
            if (layer not in b.stackup.copper or g.is_empty or not g.is_valid
                    or (layer,id(g)) not in actual):
                raise ValueError(key+" unavailable to the clearance checker. "+fixed_copper.NEXT)
    if not b.outline:
        raise ValueError("need a board outline")
    if any("haslam_pose_unknown" in f.attrs and f.pads for f in b.footprints):
        raise ValueError("resolve all placements before routing")


def _compose(snapshot, geometry, files, seed):
    return _render(snapshot,geometry,files,seed)[0]


def _render(snapshot,geometry,files,seed,*,retain=False):
    """Pure CAD serialization. Screen separately before writing any deliverable."""
    if not retain:
        bare(snapshot)
    text=files[".kicad_pcb"].decode("utf-8")
    W.require_kicad10(text)
    edits,end,priority=stage._source_edits(text,{})
    if edits and not retain:
        raise ValueError("unexpected changes on a blank board")
    items,blocks=_make(snapshot,geometry,priority,seed)
    pieces=[]
    cursor=0
    # With empty width and removal maps the only edited spans are obsolete
    # filled_polygon and fill_segments caches. Keep all authored copper.
    for a,b,value in edits+[(end,end,"".join(blocks))]:
        pieces.extend([text[cursor:a],value])
        cursor=b
    output="".join(pieces)+text[cursor:]
    parsed=from_tree(parse_board(output),Path(snapshot.board.path),text_length=len(output),rules=False)
    if (_signatures(snapshot.board.tracks+items["tracks"],snapshot.board.vias+items["vias"])
            !=_signatures(parsed.tracks,parsed.vias)
            or len(parsed.zones)!=len(snapshot.board.zones)+len(geometry["pours"])
            or snapshot.board.netless!=parsed.netless):
        raise ValueError("saved object identity mismatch")
    return output.encode("utf-8"),parsed


def _permitted(values, valid, name):
    if not isinstance(values,list) or any(not isinstance(v,str) for v in values):
        raise ValueError(name+" must list net names")
    unknown = sorted(set(values)-valid)
    if unknown:
        why = {"route_sensitive":"only for initially drawing nets named in checks.preserve_nets",
               "steer":"only on non-preserved drawing nets",
               "reseat":"only on non-preserved nets with vias"}[name]
        raise ValueError("unknown or ineligible "+name+" nets "+repr(unknown)+". Use "+name+" "
                         +why+". Eligible in this drawing "+repr(sorted(valid)))
    return set(values)


def _screen(s,geometry,checks,intent):
    edit={"geometry":geometry}
    guarded=protected(checks)
    if stage.access_conflicts(s,edit,access_guard.regions(intent)):
        raise ValueError("overlaps declared access")
    if stage.protected_zone_conflicts(s,edit,guarded):
        raise ValueError("overlaps a retained zone")
    items,_=_make(s,geometry,0,digest(geometry))
    stage._screen(s,{},items,guarded)
    if geometry["pours"]:
        outline=sh.union_all(s.board.outline)
        for r in geometry["pours"]:
            if not outline.covers(sh.Polygon(r["ring"])):
                raise ValueError("pour extends outside the board or covers a slot")


def plan(s, spec, *, checks, intent):
    if isinstance(spec,dict) and "connect" in spec:
        from .escape_path import plan as connect
        return connect(s,spec,checks=checks,intent=intent)
    bare(s)
    access_guard.require(s,intent)
    g=expand(s,spec)
    nets={a["net"] for group in g.values() for a in group}
    locked={z.net for z in s.board.zones if z.locked}
    if nets&locked:
        raise ValueError("preserve locked zones")
    reserved=set(protected(checks))&nets
    permit=_permitted(spec.get("route_sensitive",[]),reserved,"route_sensitive")
    if reserved-permit:
        raise ValueError("initial routes require explicit route_sensitive permission on "
                         +", ".join(sorted(reserved-permit)))
    steer=_permitted(spec.get("steer",[]),nets-reserved,"steer")
    shift=_permitted(spec.get("reseat",[]),{v["net"] for v in g["vias"]}-reserved,"reseat")
    raw=spec.get("minimum_mm",{})
    if not isinstance(raw,dict) or raw.keys()-({t["net"] for t in g["tracks"]}-reserved):
        raise ValueError("minimum_mm must map adjustable, non-sensitive track nets to permitted widths")
    floors={n:stage._mm(w) for n,w in raw.items()}
    for t in g["tracks"]:
        if t["net"] in floors and not s.board.rules.track_min<=floors[t["net"]]<=t["width"]:
            raise ValueError("minimum_mm must fit between the board minimum and requested trace width")
    inputs=dict(spec=spec,checks=checks,intent=intent)
    # Treat requested board_clearance as an actual project rule in both screens.
    # As-yet unfilled planes are expected on a blank. Check solid
    # obstacles and list pending fills separately for native verification.
    solids=copy(s)
    solids.board=replace(s.board,zones=[])
    screen=edit_screen.evaluate(solids,{"geometry":g},editable=nets)
    screen["refill_planes"]=sorted({z.net for z in s.board.zones if z.net})
    out=dict(schema="haslam.review.drawing/1",solver_version=__version__,
             board_sha256=s.saved.board_sha256,fill_inputs_sha256=digest(s.saved.inputs),
             request_sha256=digest(inputs),inputs=inputs,initial=screen,options=[],rejections=[],
             scope="Geometry candidates only. No routing completion or manufacturing verdict.",
             pending=["Confirm each pin, width, layer, keepout and intentional sensitive route.",
                      "Refill the staged copy and verify native rules and connectivity before comparing physics."])

    def trial(name,geo,changes):
        try:
            _screen(s,geo,checks,intent)
        except ValueError as exc:
            out["rejections"].append(dict(id=name,reason=str(exc)))
            return
        out["options"].append(dict(id=name,geometry=geo,changes=changes))

    trial("exact",g,[])
    if not out["options"]:
        from .path_search import alternatives, balanced, reseat
        changed=reseat(s,g,shift) if shift else None
        if changed:
            g,events=changed
            trial("reseat",g,events)
            out["pending"].append("Via centers shifted within the original lands. Inspect pad, mask and hole gaps.")
        else:
            events=[]
        if floors and not out["options"]:
            candidate=balanced(s,g,floors,intent)
            if candidate:
                repaired,changes=candidate
                trial("width",repaired,events+changes)
                out["pending"].append("Widths changed within minimum_mm. Verify drop, peak currents and heating.")
        if steer and not any(t["id"]=="reseat" for t in out["options"]):
            for name,geo,changes in alternatives(s,g,steer,intent,out["rejections"]):
                trial(name,geo,events+changes)
    return out


def compact(report, key=None):
    options=report["options"]
    selected=options[:1] if key is None else [x for x in options if key in (x["id"],"all")]
    if key and key!="all" and not selected:
        raise ValueError("unknown drawing option")
    if key is None and "connect" in report["initial"]:
        selected = [dict(id=r["id"],changes=[{k:v for k,v in row.items() if k!="points"}
                    for row in r["changes"]]) for r in options]
    return dict(board_sha256=report["board_sha256"],scope=report["scope"],pending=report["pending"],
                count=len(options),options=[{k:v for k,v in x.items() if k!="geometry"} for x in selected],
                initial=report["initial"],rejections=report["rejections"])


def write(snapshot, report, key, destination):
    from .dc import Snapshot
    source=Path(snapshot.board.path)
    if source.suffix!=".kicad_pcb":
        raise ValueError("offline staging requires a KiCad 10 board")
    files=stage._files(source)
    live=Snapshot(source)
    fresh=plan(live,**report["inputs"])
    if fresh!=report or snapshot.saved.board_sha256!=fresh["board_sha256"]:
        raise ValueError("changed drawing, pose, rules or request")
    row,=(x for x in fresh["options"] if x["id"]==key)
    geometry=row["geometry"]
    from . import realization
    content,parsed=_render(live,geometry,files,digest([fresh["request_sha256"],key]),
                           retain="connect" in fresh["inputs"]["spec"])
    routes=realization.receipt(realization.inventory(parsed))
    if stage._files(source)!=files or sha256(files[".kicad_pcb"]).hexdigest()!=fresh["board_sha256"]:
        raise ValueError("source changed while drawing")
    files.pop(".kicad_pcb")
    files[".kicad_pcb"]=content
    hashes=stage._write(destination,files)
    return dict(schema="haslam.review.drawn/1",variant=key,board="board.kicad_pcb",
        board_sha256=hashes["board.kicad_pcb"],parent_sha256=fresh["board_sha256"],files=hashes,
        request_sha256=fresh["request_sha256"],routes=routes,refilled=False,pending=fresh["pending"],
        context=realization.context(live.board,fresh["inputs"]),
        objects={k:len(v) for k,v in geometry.items()},changes=row["changes"])
