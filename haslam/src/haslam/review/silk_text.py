# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline reference-label inspection and opt-in translations on a copy.

Retain lock, pose, layer, justification, orientation, font and visibility.
Only the two numeric tokens of an authorized Reference property can change.
The footprint loader estimates stroke-font boxes. This cannot certify glyphs
or replace a native check of the final board.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from hashlib import sha256
import math
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import numpy as np
import shapely as sh
from shapely.affinity import translate

from haslam.board import drawings, kicad_file as cad, sexpr as sx
from haslam.board.transform import courtyard, rotate
from haslam.route import critical_write as writer
from . import __version__, realization, stage
from .dc import Snapshot
from .layout_silk import _marks, _text, clearance
from .summary import digest


def _coordinates(text):
    """Token offsets by footprint and property ordinal. Ignore quoted lookalikes."""
    stack = []
    i = j = -1
    result = defaultdict(list)
    for token in sx._TOK.finditer(text):
        atom = token.group()
        if atom=="(":
            if not stack and token.start() and text[:token.start()].strip():
                raise ValueError("unexpected content outside the board")
            stack.append([None,[]])
        elif atom==")":
            if not stack:
                raise ValueError("unexpected closing parenthesis")
            head,coords = stack.pop()
            if head=="at" and [k for k,_ in stack]==["kicad_pcb","footprint","property"]:
                result[i,j].append(coords)
        elif not stack:
            raise ValueError("expected a single board")
        elif stack[-1][0] is None:
            stack[-1][0] = atom
            if len(stack)==2 and atom=="footprint":
                i += 1
                j = -1
            if len(stack)==3 and atom=="property" and stack[1][0]=="footprint":
                j += 1
        elif len(stack)==4 and stack[-1][0]=="at":
            stack[-1][1].append(token.span())
    if stack:
        raise ValueError("unbalanced board")
    return result


def _locked(tree):
    """Propagate an enclosing group lock through nested groups."""
    groups = sx.kids(tree,"group")
    def identity(g):
        return sx.value(g,"uuid") or sx.value(g,"id")
    locked = {identity(g) for g in groups if sx.flag(g,"locked") and identity(g)}
    while True:
        prior = len(locked)
        for g in groups:
            if sx.flag(g,"locked") or identity(g) in locked:
                locked.update((sx.first(g,"members") or [])[1:])
        if len(locked)==prior:
            return locked


def _approval(spec,board):
    if not isinstance(spec,dict) or spec.keys()-{"move"}:
        raise ValueError('legend expects {} or {"move":["R1",...]} or {"move":"all"}')
    refs = {f.ref for f in board.footprints}
    names = spec.get("move",[])
    if names=="all":
        return refs
    if (not isinstance(names,list) or any(not isinstance(n,str) or not n for n in names)
            or len(set(names))!=len(names) or set(names)-refs):
        raise ValueError("move needs unique existing references")
    return set(names)


def _fields(board,text,marks):
    """Resolve centered, visible KiCad Reference properties to loader text boxes."""
    tree = cad.parse_board(text)
    nodes = sx.kids(tree,"footprint")
    if len(nodes)!=len(board.footprints):
        raise ValueError("ambiguous footprint identity")
    locked = _locked(tree)
    spans = _coordinates(text)
    owners = defaultdict(list)
    for i,(owner,side,kind,g) in enumerate(marks):
        if kind=="text":
            owners[owner,side].append(i)
    refs = Counter(p[2] for n in nodes for p in sx.kids(n,"property")
                   if len(p)>2 and p[1]=="Reference" and isinstance(p[2],str))
    result,skip = {},{}
    for number,(f,node) in enumerate(zip(board.footprints,nodes)):
        fields = [(j,p) for j,p in enumerate(sx.kids(node,"property")) if len(p)>2 and p[1]=="Reference"]
        if len(fields)!=1 or fields[0][1][2]!=f.ref or refs[f.ref]!=1:
            skip[f.ref] = "unresolved reference"
            continue
        j,p = fields[0]
        layer = sx.value(p,"layer")
        effects = sx.first(p,"effects") or []
        font = sx.first(effects,"font") or []
        at = sx.first(p,"at") or []
        if layer not in ("F.SilkS","B.SilkS") or sx.flag(p,"hide") or sx.flag(effects,"hide"):
            skip[f.ref] = "not a visible silk reference"
            continue
        if len(at)<3:
            skip[f.ref] = "missing label position"
            continue
        xy = tuple(map(float,at[1:3]))
        dx,dy = rotate(*xy,f.rot)
        pos = f.x+dx,f.y+dy
        side = layer[0]
        hits = [k for k in owners[f.ref,side]
                if marks[k][3].centroid.distance(sh.Point(pos))<1e-6]
        if len(hits)!=1:
            skip[f.ref] = "unsupported or ambiguous text anchor"
            continue
        ranges = spans[number,j]
        if (f.locked or sx.flag(node,"locked") or sx.flag(p,"locked") or sx.flag(at,"locked")
                or sx.flag(effects,"locked") or sx.value(p,"unlocked") in ("no","false")
                or sx.value(node,"uuid") in locked
                or sx.value(p,"uuid") in locked):
            skip[f.ref] = "locked"
        elif (not f.pads or "haslam_pose_unknown" in f.attrs or f.side!=side
              or not re.fullmatch(r"[A-Za-z0-9_.+-]+",f.ref)
              or sx.first(font,"face") or sx.flag(font,"italic")
              or set((sx.first(effects,"justify") or [])[1:])-{"mirror"}
              or len(sx.kids(p,"layer"))!=1 or len(sx.first(p,"layer"))!=2):
            skip[f.ref] = "unsupported label or owner"
        elif (len(ranges)!=1 or len(at) not in (3,4) or len(ranges[0])!=len(at)-1
              or any(text[a:b]!=v for (a,b),v in zip(ranges[0],at[1:]))):
            skip[f.ref] = "ambiguous coordinates"
        result[f.ref] = (hits[0],f,pos,xy,ranges[0][:2] if len(ranges)==1 else ())
    return result,skip


def _walls(board):
    """Mask openings, existing ink, edges and assembly envelopes in board space."""
    # Estimate existing positions with the loader's usual stroke-font box.
    # Add the larger search margin only when placing a new label.
    marks = list(_marks(board,{},True,expand=False,openings=True))
    for f in board.footprints:
        for which,side in (("extent",f.side),("opposite","B" if f.side=="F" else "F")):
            body = sh.union_all(courtyard(f,which=which))
            if not body.is_empty and f.pads:
                marks.append((f.ref,side,"body",body))
    for z in board.zones:
        for side in "FB":
            if side+".Mask" in z.layers:
                marks.append((None,side,"mask",z.outline))
    for face,g in drawings._open_vias(board):
        marks.append((None,"FB"[face],"mask",g))
    margin = cad.margin_shapes(board)
    if margin is not None:
        for side in "FB":
            marks.append((None,side,"margin",margin))
    return marks


def _issues(labels,marks,edge,gap):
    """Coalesce strokes into one warning per reference/obstacle/rule."""
    tree = sh.STRtree([g for _,_,_,g in marks])
    keys = {row[0]:ref for ref,row in labels.items()}
    rows = {}
    for ref,(k,*_) in sorted(labels.items()):
        _,side,_,g = marks[k]
        def warn(rule,obstacle,kind,other=None):
            refs = sorted({ref,keys.get(other,ref)})
            key = rule,side,tuple(refs),obstacle if len(refs)==1 else "",kind
            rows[key] = dict(rule=rule,side=side,refs=refs,
                             obstacle=obstacle if len(refs)==1 else None,kind=kind)
        if not edge.covers(g):
            warn("silk_edge_clearance",None,"edge")
        for other in sorted(tree.query(g,predicate="dwithin",distance=gap)):
            owner,face,kind,o = marks[other]
            if k==other or side!=face:
                continue
            if kind=="body":
                if (owner!=ref and g.relate_pattern(o,"T********")) or o.contains(g.centroid):
                    warn("assembly",owner,kind)
                continue
            rule = {"mask":"silk_over_copper","margin":"silk_edge_clearance"}.get(kind,"silk_overlap")
            warn(rule,owner,kind,other)
    return list(rows.values())


def _other_ink(labels,marks,edge,gap):
    """Summarize graphics and other text separately from reference conflicts."""
    handled = {r[0] for r in labels.values()}
    tree = sh.STRtree([g for _,_,_,g in marks])
    items = {}
    for i,(owner,side,kind,g) in enumerate(marks):
        if i in handled or kind not in ("text","stroke"):
            continue
        def record(rule,other,material,hit):
            key = rule,side,owner,other,kind,material
            if key not in items:
                p = hit.representative_point() if not hit.is_empty else g.centroid
                items[key] = dict(rule=rule,side=side,owner=owner,kind=kind,
                                  obstacle=other,material=material,xy_mm=[round(p.x,5),round(p.y,5)])
        if not edge.covers(g):
            record("silk_edge_clearance",None,"edge",g.difference(edge))
        for j in sorted(tree.query(g,predicate="dwithin",distance=gap)):
            other,face,material,o = marks[j]
            if j in handled or side!=face or material=="body":
                continue
            if material in ("text","stroke"):
                # Artwork within one footprint commonly joins at corners.
                if j<=i or (owner==other and kind==material=="stroke"):
                    continue
            rule = {"mask":"silk_over_copper","margin":"silk_edge_clearance"}.get(material,"silk_overlap")
            record(rule,other,material,g.intersection(o))
    return dict(grouped=dict(Counter(row["rule"] for row in items.values())),
                examples=list(items.values())[:3],
                scope="Estimated non-reference ink conflicts by owner. Check the artwork separately.")


def _spots(row,marks,edge,gap,omitted):
    """Perimeter searches retain the original text angle and nearest owner.

    Use the adjacent band and quarter-height steps from board.ref_labels.
    Test the candidate's whole box. Never pick a spot under a component,
    even its owner. An overlapping pair is handled again after each move.
    """
    index,f,(x,y),_,_ = row
    _,side,_,label = marks[index]
    walls = [_text(g) if kind=="text" else g for i,(_,face,kind,g) in enumerate(marks)
             if i not in omitted and face==side and kind!="body"]
    bodies = {n:g for n,face,kind,g in marks if kind=="body" and face==side}
    own = bodies.pop(f.ref,None)
    if own is None:
        return []
    x0,y0,x1,y1 = own.bounds
    u,v,t,w = _text(label).bounds
    a,b = (t-u)/2,(w-v)/2
    short = 2*min(a,b)
    pitch = max(short/4,.05)
    mx,my = (x0+x1)/2,(y0+y1)/2
    # Round the written anchors to nanometres only after finding the nearest
    # legal slot. Leave room for rounding at the owner and other boundaries.
    eps = .000002
    def centres(start,end,anchor):
        mid = (start+end)/2
        return np.unique(np.r_[start,mid,end,np.clip(anchor,start,end),
                               np.arange(start,end,pitch)])
    horizontal,vertical = centres(x0-a,x1+a,x),centres(y0-b,y1+b,y)
    pairs = []
    for d in np.unique(np.r_[eps,gap+eps,np.arange(pitch,short+pitch/2,pitch)]):
        pairs.extend((u,r) for u in horizontal for r in (y0-b-d,y1+b+d))
        pairs.extend((r,v) for v in vertical for r in (x0-a-d,x1+a+d))
    xs,ys = np.asarray(pairs).T
    boxes = sh.box(xs-a,ys-b,xs+a,ys+b)
    legal = sh.covers(edge,boxes)
    if walls:
        legal[sh.STRtree(walls).query(boxes,predicate="dwithin",distance=gap+eps/2)[0]] = False
    dist = sh.distance(own,boxes)
    legal &= (dist>eps/2) & (dist<=short+eps)
    if bodies and legal.any():
        keep = np.flatnonzero(legal)
        (src,_),other = sh.STRtree(list(bodies.values())).query_nearest(
            boxes[keep],return_distance=True,all_matches=False)
        legal[keep[src[other<=dist[keep][src]+eps]]] = False
    def key(i):
        return (round(dist[i],4),math.hypot(xs[i]-mx,ys[i]-my),
                math.hypot(xs[i]-x,ys[i]-y),ys[i],xs[i])
    return [(float(xs[i]),float(ys[i])) for i in sorted(np.flatnonzero(legal),key=key)]


def _allocate(candidates,labels,marks,edge,gap):
    """Park the least flexible labels first, then try paired displacements.

    A slot must be independently legal relative to all immutable geometry.
    During a displacement every other authorized reference remains reserved
    at its original or provisional location. A move is accepted only when
    every displaced label can also be placed without introducing a conflict.
    """
    names = sorted(candidates)
    omitted = {labels[n][0] for n in names}
    slots = {}
    for ref in names:
        choices = _spots(labels[ref],marks,edge,gap,omitted)
        slots[ref] = np.asarray(choices,dtype=float).reshape((-1,2))
    half,side = {},{}
    for ref in names:
        k,f,*_ = labels[ref]
        a,b,c,d = _text(marks[k][3]).bounds
        half[ref] = np.array([(c-a)/2,(d-b)/2])
        side[ref] = f.side

    def blockers(ref,positions):
        # A candidate's centre is always the centre of a symmetrically
        # justified field. Conservative bounding boxes include rounding.
        xy = slots[ref]
        out = {}
        for n,p in positions.items():
            if n==ref or side[n]!=side[ref]:
                continue
            dist = np.maximum(np.abs(xy-p)-half[ref]-half[n],0.)
            d = np.hypot(dist[:,0],dist[:,1])<=gap+1e-6
            if d.any():
                out[n] = d
        return out

    def first(ref,positions):
        valid = np.ones(len(slots[ref]),dtype=bool)
        for hits in blockers(ref,positions).values():
            valid &= ~hits
        if valid.any():
            return slots[ref][valid.argmax()]

    def assign(ref,positions,allow_shift):
        if not len(slots[ref]):
            return None
        free = first(ref,positions)
        if free is not None:
            return {ref:free}
        if not allow_shift:
            return None
        mask = blockers(ref,positions)
        for i,choice in enumerate(slots[ref]):
            trial = {ref:choice}
            for other,hits in mask.items():
                if not hits[i]:
                    continue
                replacement = first(other,{**positions,**trial})
                if replacement is None:
                    break
                trial[other] = replacement
            else:
                return trial

    initial = {n:labels[n][2] for n in names}
    def freedom(ref):
        free = np.ones(len(slots[ref]),dtype=bool)
        for hits in blockers(ref,initial).values():
            free &= ~hits
        return free.sum()

    return sorted(names,key=lambda n:(freedom(n),n)),assign


def _edit(board,text,spec,expected=()):
    allowed = _approval(spec,board)
    if not board.outline:
        raise ValueError("legend needs a closed board outline")
    gap = clearance(board)
    outline = sh.union_all(board.outline)
    edge = outline.buffer(-gap) if gap else outline
    if not outline.is_valid or edge.is_empty:
        raise ValueError("unresolved board edges")
    marks = _walls(board)
    labels,skipped = _fields(board,text,marks)
    for move in expected:
        ref = move["ref"]
        if ref not in labels or ref in skipped or labels[ref][3]!=tuple(move["to_local_mm"]):
            raise ValueError("reference readback differs from requested translation")
    before = _issues(labels,marks,edge,gap)
    candidates = {n for issue in before for n in issue["refs"] if n in allowed and n not in skipped}
    order,assign = _allocate(candidates,labels,marks,edge,gap)
    positions = {n:labels[n][2] for n in order}
    selected = {}
    allow_shift = False
    while True:
        start_count = len(selected)
        for ref in order:
            if not any(ref in issue["refs"] and selected.keys().isdisjoint(issue["refs"])
                       for issue in before):
                continue
            moveset = assign(ref,positions,allow_shift)
            if moveset:
                positions.update(moveset)
                selected.update(moveset)
        if allow_shift and len(selected)==start_count:
            break
        allow_shift = True
    edits,moves = [],[]
    for ref,(u,v) in selected.items():
        k,f,(x,y),xy,spans = labels[ref]
        pos = tuple(round(float(z),6) for z in rotate(u-f.x,v-f.y,-f.rot))
        a,b = rotate(*pos,f.rot)
        u,v = f.x+a,f.y+b
        old = marks[k]
        marks[k] = (*old[:3],translate(old[-1],u-x,v-y))
        moves.append(dict(ref=ref,from_local_mm=list(xy),to_local_mm=list(pos),
                          from_board_mm=[x,y],to_board_mm=[u,v]))
        edits.extend((a,b,writer.fmt(z)) for (a,b),z in zip(spans,pos))
    after = _issues(labels,marks,edge,gap)
    for issue in after:
        if not selected.keys().isdisjoint(issue["refs"]):
            raise ValueError("rounded label did not land in free space")
        for n in issue["refs"]:
            if n in candidates:
                skipped[n] = "no unambiguous local space found"
    chunks,start = [],0
    for a,b,atom in sorted(edits):
        if a<start or not math.isfinite(float(atom)):
            raise ValueError("invalid reference edit")
        chunks.extend((text[start:a],atom))
        start = b
    chunks.append(text[start:])
    report = dict(before=before,after=after,clearance_mm=gap,moves=moves,
                  other_ink=_other_ink(labels,marks,edge,gap),
                  authorized=sorted(allowed),skipped=skipped,visible=len(labels))
    return report,"".join(chunks)


def compose(source,spec,destination=None):
    """Live inspection or one copy. Never use coordinates from a saved report."""
    source = Path(source)
    if source.suffix!=".kicad_pcb":
        raise ValueError("legend needs a KiCad 10 board")
    files = stage._files(source)
    raw = files[".kicad_pcb"]
    text = raw.decode("utf-8")
    writer.require_kicad10(text)
    live = Snapshot(source)
    if live.saved.board_sha256!=sha256(raw).hexdigest() or files!=stage._files(source):
        raise ValueError("board changed during import")
    report,updated = _edit(live.board,text,spec)
    payload = dict(files)
    payload[".kicad_pcb"] = updated.encode("utf-8")
    context = realization.context(live.board,{})
    routes = realization.receipt(realization.inventory(live.board))
    if report["moves"]:
        with TemporaryDirectory(prefix="haslam-legend-") as folder:
            stage._write(folder,payload)
            new = Snapshot(Path(folder)/"board.kicad_pcb")
            if (context!=realization.context(new.board,{}) or
                    routes!=realization.receipt(realization.inventory(new.board))):
                raise ValueError("reference projection changed assembly or routing")
            check,_ = _edit(new.board,updated,{},report["moves"])
            if check["before"]!=report["after"] or check["visible"]!=report["visible"]:
                raise ValueError("label readback conflicts with projection")
    if stage._files(source)!=files:
        raise ValueError("source changed during reference projection")
    ready = bool(report["moves"])
    step = ("Check every translated reference, real glyphs, assembly, mask and native DRC."
            if ready else "No changes. Inspect the estimated conflicts and text permissions.")
    report.update(schema="haslam.review.legend/1",solver_version=__version__,
                  parent_sha256=live.saved.board_sha256,board_sha256=sha256(payload[".kicad_pcb"]).hexdigest(),
                  request_sha256=digest(spec),ready=ready,staged=False,refilled=False,
                  context=context,routes=routes,step=step,
                  warnings=["Estimated text bounds only. Retained fill polygons are unverified.",
                            "Use the original copper receipt and inputs to verify the electrical study."])
    if destination is not None and ready:
        report.update(staged=True,files=stage._write(destination,payload),board="board.kicad_pcb")
    return report


def compact(report):
    out = {k:report[k] for k in ("ready","staged","step","board_sha256","parent_sha256","warnings")}
    if report["staged"]:
        out.update({k:report[k] for k in ("routes","context","files","board","refilled")})
    out["moved"] = [m["ref"] for m in report["moves"]]
    out["remaining"] = dict(Counter(v["rule"] for v in report["after"]))
    out["examples"] = report["after"][:3]
    if report["other_ink"]["grouped"]:
        out["other_ink"] = report["other_ink"]
    out["blocked"] = {n:report["skipped"][n] for r in report["after"] for n in r["refs"]
                      if n in report["skipped"]}
    if out["blocked"]:
        out["review"] = ("Keep locked references fixed. Inspect neighboring mask openings and "
                         "available space at placement before changing any component.")
    elif out["remaining"] and not report["authorized"]:
        out["review"] = "If repositioning is authorized, list the permitted references in move."
    return out
