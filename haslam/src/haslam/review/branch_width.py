# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Widen loaded branches of declared switch nets. No rip-up, pad or via changes."""
from collections import Counter, defaultdict
from copy import copy
from math import floor

import shapely as sh

from . import access_guard
from .guide import Space
from .probe import _clearance
from .summary import digest


KIND = "branch-width"


def _arms(s,net):
    """Cut the copper graph at pad interiors, preserving unloaded stubs."""
    pads = s.pads[net]
    if s.fills.get(net) or len({p for p,_,_ in pads}) != len(pads):
        return
    ts = [t for t in s.board.tracks if t.net==net]
    vs = [v for v in s.board.vias if v.net==net]
    ids = {t.uuid:i for i,t in enumerate(ts+vs)}
    if len(ids)!=len(ts)+len(vs) or not all(ids) or not ts:
        return
    edges,hits = defaultdict(set),defaultdict(set)
    for layer in s.z:
        rows = [(ids[t.uuid],g) for t,g in s._strokes.get((net,layer),())]
        rows.extend((ids[v.uuid],sh.Point(v.x,v.y).buffer(v.size/2)) for v in vs if layer in v.layers)
        lands = {p:g for p,g,layers in pads if layer in layers}
        cover = sh.union_all(list(lands.values()))
        tree = sh.STRtree([g for _,g in rows])
        for i,g in rows:
            hits[i].update(p for p,x in lands.items() if g.intersects(x))
            for j in tree.query(g,predicate="intersects"):
                k,h = rows[j]
                if i!=k and not cover.covers(g.intersection(h)):
                    edges[i].add(k)
    todo = set(ids.values())
    while todo:
        stack,seen,pins = [min(todo)],set(),set()
        while stack:
            i = stack.pop()
            if i not in seen:
                seen.add(i)
                pins.update(hits[i])
                stack.extend(edges[i])
        todo.difference_update(seen)
        tracks = [ts[i] for i in sorted(seen) if i<len(ts)]
        if len(pins)==2 and tracks and not any(t.mid for t in tracks):
            yield sorted(pins),tracks


def _movable(snapshot,editable):
    """Leave all fixed and unpriced fills in the clearance tree."""
    release = {id(g) for r in snapshot.saved.layers
               if r.net in editable and r.status=="saved_unverified" for g in r.polygons}
    view = copy(snapshot)
    view._shapes = defaultdict(list,{l:[r for r in rows if id(r[1]) not in release]
                                     for l,rows in snapshot._shapes.items()})
    return Space(view)


def _exposed(s,tracks,widths):
    exposed = set()
    for t in tracks:
        if t.uuid not in widths:
            continue
        geom = sh.LineString([t.start,t.end])
        for z in s.board.zones:
            if not z.net or z.net==t.net or t.layer not in z.layers:
                continue
            gap = max(_clearance(s.board,z.net),_clearance(s.board,t.net),z.clearance)
            if geom.distance(z.outline)<=gap+widths[t.uuid]/2:
                exposed.add(z.net)
    return sorted(exposed)


def propose(snapshot,report,policy):
    """Yield keyword arguments for assist.build.add. Regenerable on a fresh snapshot."""
    b = snapshot.board
    switch = report.get("checks",{}).get("switching",{})
    if (not switch or not policy.get("compact_declared") or not b.outline
            or not b.rules.track_min or b.rules.dru_rejected or snapshot.saved.teardrops):
        return
    enabled = {k:v["request"] for k,v in switch.items()
               if v.get("request",{}).get("explore_width") is True}
    if not enabled or policy.get("branch_widths_sha256")!=digest(enabled):
        return
    locked = {item.net for group in (b.tracks,b.vias,b.zones) for item in group if item.locked}
    editable = set(policy["editable_nets"])-locked-set(policy["preserve_nets"])
    duplicate = Counter(t.uuid for t in [*b.tracks,*b.vias])
    candidates = editable.intersection(switch,policy["compact_nets"])
    space = _movable(snapshot,editable)
    for net in sorted(candidates,key=lambda n:(-report["results"][n]["loss_W"],n)):
        sample = switch[net]
        if ("error" in sample or not sample.get("request",{}).get("drive")
                or sample["request"].get("explore_width") is not True
                or not _clearance(b,net)>0):
            continue
        load = report["results"][net]["injection_A"]
        for pins,tracks in _arms(snapshot,net):
            if load.get(pins[0],0)*load.get(pins[1],0)>=0:
                continue
            # Bound the widening by the broader terminal mouth, then apply
            # centered local headroom independently to each existing stroke.
            def mouth(g):
                edges = list(g.minimum_rotated_rectangle.exterior.coords)
                return min(sh.LineString([a,b]).length for a,b in zip(edges,edges[1:]))
            cap = max(mouth(g) for p,g,_ in snapshot.pads[net] if p in pins)
            widths = {}
            for t in tracks:
                if duplicate[t.uuid]!=1:
                    continue
                room,_ = space.room(t)
                if room is None:
                    continue
                width = floor(min(cap,room)*1e6)/1e6
                if width>t.width and width>=b.rules.track_min:
                    widths[t.uuid] = width
            if not widths:
                continue
            exposed = _exposed(snapshot,tracks,widths)
            if set(exposed)-editable:
                continue
            yield dict(kind=KIND,request=dict(tracks=widths),branch=dict(net=net,pins=pins),
                       exposed_planes=exposed,
                       pending=["Recheck switch capacitance, pulse loss, feedback coupling, "
                                "return continuity and land balance after refill."])


def available(live,report,handoff):
    """Validate only the compact part. Stage must still check the complete request."""
    item,policy = handoff["trial"],handoff["policy"]
    if item.get("kind") not in (KIND,"branch-paired"):
        raise ValueError("expected a branch width proposal")
    edit = item["edit"]
    compact = set(policy["compact_nets"])
    full = {t.uuid for t in live.board.tracks if t.net in compact and t.uuid}
    short = {u[:8] for u in full}
    tracks = edit.get("tracks",{})
    groups = edit.get("width",{})
    geometry = edit.get("geometry",{})
    if (not isinstance(tracks,dict) or not isinstance(groups,dict) or not isinstance(geometry,dict)
            or set(tracks) & short or set(groups) & compact):
        raise ValueError("use exact track IDs for generated branch widths")
    for kind in ("tracks","vias","pours"):
        rows = geometry.get(kind,[])
        if not isinstance(rows,list) or any(not isinstance(r,dict) or r.get("net") in compact for r in rows):
            raise ValueError("branch widths cannot add compact copper geometry")
    selected = {k:v for k,v in tracks.items() if k in full}
    intent = access_guard.bound_intent(report)
    view = access_guard.constrained(live,access_guard.regions(intent))
    for replay in propose(view,report,policy):
        if (replay["branch"] == item.get("branch")
                and digest(replay["request"]["tracks"]) == digest(selected)
                and set(replay["exposed_planes"]) <= set(item.get("exposed_planes",()))):
            return (set(policy["editable_nets"])-compact) | {replay["branch"]["net"]}
    raise ValueError("width map does not match a verified switch branch")
