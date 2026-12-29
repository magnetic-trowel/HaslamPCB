# SPDX-License-Identifier: GPL-3.0-or-later
"""Project-specific silkscreen preflight for optional unrouted placements.

A visible label is estimated by its existing library-frame text box. A
native glyph can be smaller. Keep the original candidate and never hide,
move or rewrite a reference independently of its footprint.
"""
from __future__ import annotations

import math

import shapely as sh
from shapely.affinity import translate

from haslam.board.transform import flip_layer, place_geom, side_sign
from haslam.place.legalize import pad_shape
from .settle import _bound, _pack


def required(board):
    return tuple(k for k in ("silk_overlap","silk_over_copper")
                 if board.rules.severity(k,"warning")=="error")


def clearance(board):
    """Keep the largest applicable project minimum, as in board.ref_labels."""
    limit = board.rules.silk_clearance
    for rule in board.rules.custom or ():
        if str(rule.get("severity","")).lower()=="ignore":
            continue
        for c in rule.get("constraints") or ():
            if c.get("type")=="silk_clearance" and isinstance(c.get("min"),(int,float)):
                limit = max(limit,c["min"])
    return limit


def _text(g):
    """Conservative envelope for imprecise text extents and upright baselines.

    Use the short edge, even for a rotated label. The 1/9 allowance mirrors
    the height term of the board loader's knockout text margin. It is only
    a search envelope, never a nominal design rule or measured glyph.
    """
    box = g.minimum_rotated_rectangle
    if box.geom_type!="Polygon":
        return g
    points = box.exterior.coords
    edge = min(math.dist(points[i],points[i+1]) for i in (0,1))
    return g.buffer(edge/9,join_style="mitre")


def _marks(board,state,mask,*,expand=True,openings=False):
    """Owner, board side, kind and geometry in the placement frame."""
    for f in board.footprints:
        x,y,a = state.get(f.ref,(f.x,f.y,f.rot))
        def place(g):
            return place_geom(g,x,y,a,f.side)
        for kind,graphics in (("text",f.silk_text),("stroke",f.silk)):
            for layer,polys in (graphics or {}).items():
                side = layer[0] if side_sign(f.side)>0 else ("F" if layer[0]=="B" else "B")
                for g in polys:
                    if not g.is_empty:
                        yield f.ref,side,kind,place(_text(g) if expand and kind=="text" else g)
        if not mask:
            continue
        if openings:
            for layer,polys in (f.graphics or {}).items():
                if layer.endswith(".Mask"):
                    side = layer[0] if f.side=="F" else flip_layer(layer)[0]
                    for g in polys:
                        if not g.is_empty:
                            yield f.ref,side,"mask",place(g)
        for pad in f.pads:
            layers = set(pad.layers or ())
            for side in ("F","B"):
                if not {side+".Mask","*.Mask","F&B.Mask"} & layers:
                    continue
                margin = board.rules.mask_margin if pad.mask_margin is None else pad.mask_margin
                g = place(pad_shape(pad,side+".Cu"))
                if margin:
                    g = g.buffer(margin)
                if not g.is_empty:
                    yield f.ref,side,"mask",g
    for layer,polys in (board.graphics or {}).items():
        kind = {"SilkS":"stroke","SilkS:text":"text","Mask":"mask"}.get(layer[2:])
        if kind and (mask or kind!="mask"):
            for g in polys:
                if not g.is_empty:
                    yield None,layer[0],kind,_text(g) if expand and kind=="text" else g


def fixed_silk(board,state):
    """A read-only warning before routing. A later reference pass cannot move a lock."""
    if (not state or board.rules.severity("silk_over_copper","warning")=="ignore"
            or not (board.graphics or any(f.ref not in state and (f.silk_text or f.silk)
                                          for f in board.footprints))):
        return
    ink,pads = [],[]
    for owner,side,kind,g in _marks(board,state,True,expand=False,openings=True):
        if kind=="mask" and owner in state:
            pads.append((owner,side,g))
        if kind in ("stroke","text") and owner not in state:
            ink.append((owner,side,kind,g))
    if not ink or not pads:
        return
    gap = clearance(board)
    tree = sh.STRtree([g for _,_,g in pads])
    pairs = set()
    first = None
    for owner,side,kind,g in ink:
        for i in sorted(tree.query(g,predicate="dwithin",distance=gap)):
            ref,other,opening = pads[i]
            if other!=side:
                continue
            pairs.add((owner,ref,side))
            if first is None:
                hit = g.intersection(opening)
                p = hit.representative_point() if not hit.is_empty else sh.shortest_line(g,opening).centroid
                first = dict(fixed=owner,movable=ref,side=side,ink=kind,xy_mm=[round(p.x,5),round(p.y,5)],
                             clearance_mm=gap,estimated_gap_mm=round(g.distance(opening),5))
    if pairs:
        return dict(estimated_pairs=len(pairs),example=first,step=(
            "Try shifting or rotating the movable part to clear the opening from fixed ink. "
            "Recheck power paths and actual glyphs."))


class Legend:
    def __init__(self,scene,angles):
        self.rules = required(scene.board)
        self.clearance = scene.board.rules.silk_clearance
        self.scene = scene
        self.local = list(_marks(scene.board,{k:(0.,0.,a) for k,a in angles.items()},
                                  "silk_over_copper" in self.rules))

    def clashes(self,state):
        posed = [translate(g,*state[n][:2]) if n in state else g for n,_,_,g in self.local]
        tree = sh.STRtree(posed)
        for i,(n,side,kind,g) in enumerate(self.local):
            for index in sorted(tree.query(posed[i],predicate="dwithin",distance=self.clearance)):
                if index<=i:
                    continue
                m,other,h,_ = self.local[index]
                if side!=other or n==m or kind==h=="mask":
                    continue
                rule = "silk_over_copper" if "mask" in (kind,h) else "silk_overlap"
                if rule not in self.rules:
                    continue
                if (posed[i].distance(posed[index])<self.clearance or
                        posed[i].relate_pattern(posed[index],"T********")):
                    yield i,int(index),rule

    def report(self,conflicts):
        rows = {}
        for i,j,rule in conflicts:
            n,side,k,_ = self.local[i]
            m,_,t,_ = self.local[j]
            refs = sorted({r for r in (n,m) if r is not None})
            row = rows.setdefault((rule,side,tuple(refs)),dict(rule=rule,side=side,refs=refs))
            row["estimated_text"] = row.get("estimated_text",False) or "text" in (k,t)
        return list(rows.values())

    def propose(self,state,conflicts):
        """Add pair cuts lazily. Do not treat a box around a logo as a keepout."""
        scene = self.scene
        names = scene.names
        fixed = len(names)
        index = {n:i for i,n in enumerate(names)}
        blocks = [(fixed,*r) for r in scene.blocks]
        poses = [state[n] for n in names]
        bounds = [scene.interval(n,p[2]) for n,p in zip(names,poses)]
        for n,p in zip(names,poses):
            blocks.extend((index[n],*r) for r in scene.shape(n,p[2])[0])
        known,active = set(),set()
        while conflicts:
            count = len(known)
            for i,j,_ in conflicts:
                if (i,j) in known:
                    continue
                a,b = sorted((index.get(self.local[k][0],fixed),k) for k in (i,j))
                if a[0]==fixed:
                    return
                known.add((i,j))
                for owner,k in (b,a):
                    g = self.local[k][3]
                    if owner!=fixed:
                        active.add(owner)
                    blocks.append((owner,("legend",i,j),False,_bound(g,self.clearance/2)))
            if len(known)==count:
                return
            moved = _pack(poses,bounds,blocks,active=active)
            if moved is None:
                return
            trial = dict(zip(names,moved))
            conflicts = list(self.clashes(trial))
            if not conflicts:
                return trial


def offer(scene,candidates,limit,add):
    """Describe ink risks and retain the first pose beside its legal alternate."""
    if candidates:
        row = candidates[0]
        poses = {**scene.origin,**{n:tuple(v) for n,v in row["place"].items()}}
        warning = fixed_silk(scene.board,poses)
        if warning:
            row["routing"]["fixed_silk"] = warning
    if not required(scene.board):
        return
    index = 0
    while index<min(limit,len(candidates)):
        row = candidates[index]
        index += 1
        state = {**scene.origin,**{n:tuple(v) for n,v in row["place"].items()}}
        legend = Legend(scene,{n:p[2] for n,p in state.items()})
        conflicts = list(legend.clashes(state))
        if not conflicts:
            continue
        risks = legend.report(conflicts)
        note = row["routing"]["silkscreen"] = dict(
            pairs=len(risks),example=risks[0],
            reason="Project treats this rule as an error. Estimated text boxes may differ from glyphs. "
                   "Check labels and exposed pads with native DRC before routing.")
        if index!=1:
            continue
        if limit==1:
            note["step"] = "Increase the placement limit to try a separate translation."
            continue
        proposed = legend.propose(state,conflicts)
        if proposed is None:
            continue
        # The usual scene and declared-role checks still govern this candidate.
        add("legend",proposed)
        for i,other in enumerate(candidates):
            if other["kind"]=="legend" or "legend" in other.get("also",()):
                note["alternative"] = other["id"]
                if len(candidates)>limit:
                    note["available_at_limit"] = len(candidates)
                candidates.insert(1,candidates.pop(i))
                break
