# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Authorized two-terminal path exchanges for a fresh editor copy only."""
from collections import Counter, defaultdict
from copy import copy
from dataclasses import replace
from math import isclose, isfinite
import re

import shapely as sh

from haslam.board.model import Track, Via
from . import access_guard, branch_geometry as geo
from .probe import _clearance
from .summary import digest


KIND = "branch-path"


def _taps(s,nets,rows,victims,pulsed):
    """Only the supply-side arm of an observed passive divider can be rerouted."""
    pins = set()
    for f in s.board.footprints:
        if (len(f.pads)!=2 or not re.fullmatch(r"R\d+[A-Za-z]?",f.ref)
                or not any(p.net in victims for p in f.pads)
                or not all(p.pintype=="passive" for p in f.pads)):
            continue
        for pad in f.pads:
            key = f.ref+"."+pad.number
            if pad.net in nets and key not in pulsed and key not in rows[pad.net]["injection_A"]:
                pins.add(key)
    for net in sorted(nets):
        if not any(k in pins for k,_,_ in s.pads.get(net,())):
            continue
        flow = rows[net]["injection_A"]
        for t in geo.chains(s,net):
            a,b = t.contacts
            if (a in pins and b in flow) or (b in pins and a in flow):
                yield t


def _geometry(ts,vs):
    return dict(tracks=[dict(net=t.net,layer=t.layer,start=list(t.start),end=list(t.end),width=t.width)
                        for t in ts],
                vias=[dict(net=v.net,layers=["F.Cu","B.Cu"],at=[v.x,v.y],size=v.size,drill=v.drill)
                      for v in vs])


def _annulus(v):
    p = sh.Point(v.x,v.y)
    drill = p.buffer(v.drill/2)
    return p.buffer(v.size/2).difference(drill),drill


def _without(live,removed):
    """Remove matched source objects from a temporary screening view, including both barrel faces."""
    b = live.board
    view = copy(live)
    view.board = replace(b,tracks=[t for t in b.tracks if t.uuid not in removed],
                         vias=[v for v in b.vias if v.uuid not in removed])
    strokes = {id(g) for pairs in live._strokes.values() for t,g in pairs if t.uuid in removed}
    remove_vias = [v for v in b.vias if v.uuid in removed]
    if len(strokes)+len(remove_vias)!=len(removed):
        raise ValueError("unknown, repeated or unsupported removal")
    holes = set()
    for v in remove_vias:
        annulus,drill = _annulus(v)
        for layer in v.layers:
            land, = [g for n,g,i in live._shapes[layer] if n==v.net
                     and live._electrodes.get(i,"").startswith("via(") and g.equals_exact(annulus,0)]
            hole, = [g for n,g in live._plated[layer] if n==v.net and g.equals_exact(drill,0)]
            strokes.add(id(land))
            holes.add(id(hole))
    view._shapes = defaultdict(list,{l:[r for r in rows if id(r[1]) not in strokes]
                                     for l,rows in live._shapes.items()})
    view._plated = defaultdict(list,{l:[r for r in rows if id(r[1]) not in holes]
                                     for l,rows in live._plated.items()})
    view._strokes = defaultdict(list,{k:[r for r in rows if r[0].uuid not in removed]
                                      for k,rows in live._strokes.items()})
    return view


def _connected(s,net,tracks=(),vias=()):
    """All edited copper must be connected without depending on any fill.

    A via is one graph vertex across layers. Check both annuli explicitly.
    """
    layers = defaultdict(list)
    nodes = set()
    barrels = set()
    for l in s.z:
        for n,g,i in s._shapes[l]:
            if n==net:
                layers[l].append((i,g))
                nodes.add(i)
                if s._electrodes.get(i,"").startswith("via("):
                    barrels.add(i)
    for t in tracks:
        if t.net==net:
            nodes.add(id(t))
            layers[t.layer].append((id(t),sh.LineString([t.start,t.end]).buffer(t.width/2)))
    for v in vias:
        if v.net==net:
            nodes.add(id(v))
            barrels.add(id(v))
            for l in v.layers:
                layers[l].append((id(v),_annulus(v)[0]))
    edges = defaultdict(set)
    for items in layers.values():
        tree = sh.STRtree([g for _,g in items])
        for i,g in items:
            hits = set()
            for j in tree.query(g,predicate="intersects"):
                k,h = items[j]
                if i!=k and g.intersection(h).area>0:
                    hits.add(k)
            if i in barrels and not hits:
                return False
            edges[i].update(hits)
    if not nodes:
        return False
    stack = [next(iter(nodes))]
    while stack:
        i = stack.pop()
        if i in nodes:
            nodes.remove(i)
            stack.extend(edges[i])
    return not nodes


def _guard(s,net,v,editable,protected,regions):
    from .stage import _screen,access_conflicts,protected_zone_conflicts
    b = s.board
    old = set(v["remove"])
    prev = [t for t in b.tracks if t.uuid in old]
    holes = [x for x in b.vias if x.uuid in old]
    if (not prev or len(prev)+len(holes)!=len(old) or any(t.locked for t in prev+holes)
            or any(t.mid for t in prev)):
        raise ValueError("missing, shared or locked source item")
    ts = [Track("",n,l,w,a,bp) for n,l,w,a,bp in v["tracks"]]
    vs = [Via("",n,x,y,d,r,["F.Cu","B.Cu"]) for n,x,y,d,r in v.get("vias",[])]
    changed = {x.net for x in prev+holes}
    if (net not in changed or changed != {x.net for x in ts+vs}
            or not changed <= editable-protected or len(vs)>len(holes)):
        raise ValueError("invalid branch membership")
    geometry = _geometry(ts,vs)
    source = _geometry(prev,holes)
    for data in (source,geometry):
        if (access_conflicts(s,dict(geometry=data),regions)
                or protected_zone_conflicts(s,dict(geometry=data),protected)):
            raise ValueError("access or protected zone intersection")
    view = _without(s,old)
    for n in changed:
        if not _connected(s,n) or not _connected(view,n,ts,vs):
            raise ValueError("branch coverage or via continuity changed")
    _screen(view,{},dict(tracks=ts,vias=vs),protected)
    remove = {t.uuid:"segment" for t in prev}
    remove.update({x.uuid:"via" for x in holes})
    item = dict(kind=KIND,request=dict(remove=remove,geometry=geometry),
                branch=dict(net=net,pins=list(v["through"]),tap=list(v.get("donor",())),
                            original_sha256=digest(source)),
                exposed_planes=sorted({z.net for z in b.zones if z.net in editable-protected}),
                pending=["Refill in the native editor. Recheck connectivity, masks, drill, access, "
                         "feedback coupling, land balance and return current. Keep the original."])
    return item,view


def _candidates(snapshot,report,policy):
    b = snapshot.board
    checks = report.get("checks",{})
    rows = report["results"]
    switch = checks.get("switching",{})
    allowed = {n:r["request"] for n,r in switch.items()
               if r.get("request",{}).get("explore_path") is True and not r.get("error")}
    if not allowed:
        return
    if policy.get("branch_paths_sha256")!=digest(allowed) or not policy.get("compact_declared"):
        raise ValueError("branch path authorization changed or missing")
    if (not b.outline or set(snapshot.z)!={"F.Cu","B.Cu"} or not b.rules.track_min
            or b.rules.custom or b.rules.dru_rejected or snapshot.saved.teardrops
            or any(row.status!="saved_unverified" for row in snapshot.saved.layers)):
        return
    controls = {k:row.get("request",{}).get("observations") for k,row in switch.items()}
    if any(not data or not {"victims","followers"}<=data.keys() for data in controls.values()):
        return
    victims = {n for obs in controls.values() for n in obs["victims"]}
    followers = {n for obs in controls.values() for n in obs["followers"]}
    locked = {t.net for items in (b.tracks,b.vias,b.zones) for t in items if t.locked}
    protected = set(policy["preserve_nets"]) | locked | victims | followers
    editable = set(policy["editable_nets"])-protected
    if any(not _clearance(b,n)>0 or "error" in rows[n] for n in editable):
        return
    protected.update({z.net for z in b.zones if z.net not in editable and z.net})
    compact = set(policy["compact_nets"])
    if not set(allowed)<=compact or not set(switch)<=compact:
        return
    if any(c!=1 or not uid for uid,c in Counter(t.uuid for t in [*b.tracks,*b.vias]).items()):
        return
    legs = []
    for name,node in switch.items():
        loop = checks.get("loops",{}).get(node.get("request",{}).get("drive"))
        if not loop or "error" in loop or loop.get("unverified_links"):
            return
        legs.extend(loop["drive"]["legs"])
    pulsed = {leg[term] for leg in legs for term in ("source","sink")}
    intent = access_guard.bound_intent(report)
    regions = access_guard.regions(intent)
    s = access_guard.constrained(snapshot,regions)
    taps = list(_taps(s,editable-compact,rows,victims,pulsed))
    for net in sorted(editable.intersection(allowed)):
        load = rows[net]["injection_A"]
        if (len(load)!=2 or not all(isfinite(i) for i in load.values())
                or not isclose(min(load.values()),-max(load.values())) or max(load.values())<=0):
            continue
        for v in geo.choices(s,net,load,taps,protected):
            try:
                item,view = _guard(s,net,v,editable,protected,regions)
            except ValueError:
                continue
            yield item,view,protected


def propose(snapshot,report,policy):
    """Pass each result directly to assist.build.add."""
    for item,_,_ in _candidates(snapshot,report,policy):
        yield item


def replay(live,report,handoff):
    """Validate exact regenerated branch and return a screening-only view.

    Never apply a subset of a failed route. The caller must use the standard
    serializer, board/rule/intent verification, and fresh-copy protections.
    """
    trial = handoff["trial"]
    for item,view,protected in _candidates(live,report,handoff["policy"]):
        item["edit"] = item.pop("request")
        if digest(item)==digest({k:v for k,v in trial.items() if k!="id"}):
            return view,item["edit"]["remove"],item["branch"]["net"],protected
    raise ValueError("unauthorized or stale branch replacement")
