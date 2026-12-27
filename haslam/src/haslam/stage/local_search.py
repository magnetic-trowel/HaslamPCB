# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Continuous descent for power vias or rigid groups and their host trace endpoints.

Search on the routed board. Sheet resistance and parent field samples guide
the proposal only. The ordinary member evaluator measures the refilled result.
"""
from collections import defaultdict
import json
import math
from pathlib import Path
import shutil

import shapely as sh
from haslam.route.critical_recheck import pad_poly
from . import dispatch, shared, shortcuts, spread
from .integrate import board_inside
from .resources import clearance


class Obstacles:
    """Broad-phase index across all copper layers with net-specific clearance."""
    def __init__(self, board):
        self.inside = board_inside(board)
        self.gaps = {}
        self.items = []
        shapes = []

        def add(obj, layers, geom, drilled=False):
            if obj.net not in self.gaps:
                self.gaps[obj.net] = clearance(board,obj.net)
            self.items.append((obj,layers,drilled))
            shapes.append(geom)

        layers = board.stackup.copper
        for f in board.footprints:
            for pad in f.pads:
                for layer in layers:
                    if layer in pad.layers or "*.Cu" in pad.layers:
                        add(pad,(layer,),pad_poly(f,pad,layer),True)
        for v in board.vias:
            add(v,layers,sh.Point(v.x,v.y).buffer(v.size/2),True)
        for t in board.tracks:
            add(t,(t.layer,),spread.centerline(t).buffer(t.width/2))
        self.tree = sh.STRtree(shapes)
        self.margin = max(self.gaps.values(),default=0.)

    def clear(self, net, geom, moved, layer=None):
        if self.inside is None or not self.inside.covers(geom):
            return False
        for i in self.tree.query(geom,predicate="dwithin",distance=self.margin):
            obj,layers,drilled = self.items[i]
            if id(obj) in moved or (layer is not None and layer not in layers):
                continue
            other = self.tree.geometries[i]
            if obj.net==net:
                # Never introduce a via in pad or collide with another hole.
                if layer is None and drilled and geom.intersects(other):
                    return False
            elif geom.intersects(other) or geom.distance(other)<max(self.gaps[net],self.gaps[obj.net]):
                return False
        return True

    def contacts(self, net, geom, moved, layer=None):
        """Preserve same-net branches and Kelvin taps that a DRC may allow changing."""
        hits = set()
        for i in self.tree.query(geom,predicate="intersects"):
            obj,layers,_ = self.items[i]
            if id(obj) in moved or obj.net!=net or (layer is not None and layer not in layers):
                continue
            endpoints = (obj.start,obj.end) if hasattr(obj,"start") else ()
            hits.add((i,tuple(geom.covers(sh.Point(pt)) for pt in endpoints)))
        return hits


def _descent(xy, legs):
    """One weighted geometric-median step, with a first derivative at the via."""
    factors = [w/math.dist(xy,end) for _,end,w in legs]
    return tuple(sum(q*(end[i]-xy[i]) for q,(_,end,_) in zip(factors,legs))/sum(factors)
                 for i in (0,1))


def _candidates(via,legs,scene):
    """Backtrack on the continuous gradient and rotate around obstacles."""
    xy = via.x,via.y
    delta = _descent(xy,legs)
    moved = {id(via),*(id(t) for t,_,_ in legs)}
    cost = lambda p: sum(w*math.dist(p,end) for _,end,w in legs)
    initial = cost(xy)
    seen = {xy}
    best = None
    def contacts(p):
        return [scene.contacts(via.net,sh.Point(p).buffer(via.size/2),moved)] + [
            scene.contacts(via.net,sh.LineString([p,end]).buffer(t.width/2),moved,t.layer)
            for t,end,_ in legs]
    prior = contacts(xy)
    # A positive directional derivative cannot lower this convex estimate.
    for angle in (0,22.5,-22.5,45,-45,67.5,-67.5):
        c,s = math.cos(math.radians(angle)),math.sin(math.radians(angle))
        dx,dy = delta[0]*c-delta[1]*s,delta[0]*s+delta[1]*c
        for level in range(8):
            p = round(xy[0]+dx/(2**level),6),round(xy[1]+dy/(2**level),6)
            if p in seen or any(p==end for _,end,_ in legs):
                continue
            seen.add(p)
            gain = initial-cost(p)
            if gain<=0 or (best and gain<=best[0]):
                continue
            if not scene.clear(via.net,sh.Point(p).buffer(via.size/2),moved):
                continue
            if any(not scene.clear(via.net,sh.LineString([p,end]).buffer(t.width/2),moved,t.layer)
                   for t,end,_ in legs):
                continue
            if contacts(p)!=prior:
                continue
            best = (gain,p)
            break
    if best:
        gain,p = best
        edits = {via.uuid:p}
        for t,end,_ in legs:
            edits[t.uuid] = tuple((t.layer,*pt) for pt in ((p,end) if t.start==xy else (end,p)))
        return edits,dict(net=via.net,via=via.uuid,before=xy,after=p,legs=len(legs),
                          score_before=initial,score_gain=gain)


def proposals(board,cells,*,fixed=(),field=None):
    """Exclude sensitive rails, locked copper and original module transitions."""
    from .field_search import widths
    current = defaultdict(float)
    protected = set()
    for cell in cells:
        protected.update(cell.get("sensitive",()))
        from .commutation import switch_nodes
        protected.update(switch_nodes(cell))
        for key in ("vin","vout","gnd"):
            n = cell["nets"][key]
            current[n] = max(current[n],cell.get("current_A") or 1.)
    scene = Obstacles(board)
    layers = dict(zip(board.stackup.copper,board.stackup.cu_thickness))
    weights = widths(board,field) if field else [1.]*len(board.tracks)
    edges = defaultdict(list)
    for t,factor in zip(board.tracks,weights):
        if t.net in current and t.net not in protected:
            for start,end in ((t.start,t.end),(t.end,t.start)):
                edges[t.net,*start].append((t,end,factor))
    result = []
    for v in board.vias:
        legs = edges.get((v.net,v.x,v.y))
        if not legs or v.locked or v.type!="through" or not v.uuid:
            continue
        if any(v.net==net and math.dist((v.x,v.y),pt)<=1e-5 for net,pt in fixed):
            continue
        if any(t.locked or t.mid or not t.uuid or t.width<=0 or layers.get(t.layer,0)<=0
               or t.start==t.end for t,_,_ in legs):
            continue
        # Joule loss is proportional to I² L/(width * foil thickness).
        # Field multipliers estimate branch demand, never absolute watts.
        weighted = [(t,end,(current[v.net]*f)**2/(t.width*layers[t.layer])) for t,end,f in legs]
        choice = _candidates(v,weighted,scene)
        if choice:
            result.append(choice)
    return sorted(result,key=lambda pair:(-pair[1]["score_gain"],pair[1]["via"]))


def _contacts(via,fills):
    ring = sh.Point(via.x,via.y).buffer(via.size/2).difference(sh.Point(via.x,via.y).buffer(via.drill/2))
    return {layer for layer,shapes in fills.get(via.net,{}).items()
            if any(g.intersection(ring).area>0 for g in shapes)}


def local(root,tag,parent,seed,seconds,*,field=None,exclude=(),translate_group=False):
    """Submit a single verified move. Failed trials leave the parent untouched."""
    from haslam.module import plan
    from haslam.route import drc
    from haslam.route.critical_recheck import fills_of
    from . import mechanics, population
    if not shared.clean(parent) or not parent.get("selected"):
        return None
    root = Path(root)
    base = root/parent["tag"]
    src = base/"out.kicad_pcb"
    if dispatch.digest(src)!=parent["output"]:
        raise ValueError("stale local parent")
    board = dispatch.load(src)
    cells = [c for c in dispatch.recognize(board) if c["cell"] in parent["selected"]]
    if len(cells)!=len(parent["selected"]):
        return None
    modules = [json.loads((base/"offers"/f).read_text()) for f in parent["selected"].values()]
    inp = root/("plane.kicad_pcb" if parent["plane"] else "in.kicad_pcb")
    if translate_group:
        from . import rigid_step
        proposals_by_cell=dict(zip(parent["selected"],modules,strict=True))
        moves=rigid_step.proposals(board,dispatch.load(inp),proposals_by_cell,cells,field)
        candidates=[(None,m) for m in moves]
        focus,mode="placement","rigid_translation"
    else:
        fixed = []
        for module in modules:
            layout = plan(board,module,module["anchor"]["ref"],inside=board_inside(board))
            fixed.extend((v["net"],(v["x"],v["y"])) for v in layout["vias"])
        candidates = proposals(board,cells,fixed=fixed,field=field)
        focus,mode="vias","via_descent"
    if not candidates:
        return None
    target = root/tag
    target.mkdir(exist_ok=True)
    out = target/src.name
    if out.exists() or (target/"member.json").exists():
        raise ValueError("existing local member")
    for suffix in (".kicad_pro",".kicad_dru",".haslam_intent.json"):
        if src.with_suffix(suffix).exists():
            shutil.copyfile(src.with_suffix(suffix),out.with_suffix(suffix))
    anchors = mechanics.anchor_parts(dispatch.load(inp))
    vias = {v.uuid:v for v in board.vias}
    prior = fills_of(src)
    attempts = []
    raw = src.read_text()
    for edits,move in candidates:
        attempts.append(move)
        if translate_group:
            rigid_step.write(src,out,move)
        else:
            try:
                out.write_text(shortcuts.rewrite(raw,edits))
            except ValueError as exc:
                # Old KiCad tstamp records are outside the UUID writer's coverage.
                move["rejected"] = str(exc)
                continue
        if exclude and dispatch.digest(out) in exclude:
            move["rejected"] = "already evaluated"
            continue
        updated = dispatch.load(out)
        if not all(dispatch.measure(updated,m)["retained"] for m in modules):
            move["rejected"] = "specialist"
            continue
        mechanical = mechanics.inspect(updated,anchors)
        if not mechanical["clear"]:
            move["rejected"] = "mechanics"
            continue
        check = target/("placement-drc.json" if translate_group else "via-drc.json")
        dr = drc.run(str(out),str(check),cache=False)
        if exclude and dispatch.digest(out) in exclude:
            move["rejected"] = "duplicate after normalization"
            continue
        move.update(errors=sum(v["severity"]=="error" for v in dr["violations"]),
                    opens=len(dr["unconnected_items"]))
        if move["errors"] or move["opens"]:
            move["rejected"] = "drc"
            continue
        checked=set(vias) if translate_group else {move["via"]}
        after={v.uuid:v for v in updated.vias}
        if not translate_group and (after[move["via"]].x,after[move["via"]].y)!=move["after"]:
            raise ValueError("via motion failed to round trip")
        refill=fills_of(out)
        if any(vid not in after or not _contacts(vias[vid],prior)<=_contacts(after[vid],refill)
               for vid in checked):
            move["rejected"] = "lost plane contact"
            continue
        shutil.copytree(base/"offers",target/"offers",dirs_exist_ok=True)
        shutil.copyfile(check,target/"local.json")
        child = dict(tag=tag,parent=parent["tag"],parent_sha=parent["output"],seed=seed,seconds=seconds,
                     preflight=dict(files=shared.signature(out),report=dispatch.digest(check)),
                     selected=parent["selected"],focus=focus,plane=parent["plane"],input=dispatch.digest(inp),
                     output=dispatch.digest(out),retained=True,mechanical=mechanical,
                     local=dict(attempts=attempts,proposal=dict(mode=mode,field=bool(field),move=move)))
        population.save(target/"member.json",child)
        return child
    out.unlink(missing_ok=True)
    population.save(target/("placement-rejections.json" if translate_group else "via-rejections.json"),attempts)
    return None
