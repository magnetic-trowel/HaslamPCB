# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional through-stack contact search on declared, loaded multilayer rails.

A sheet-pair voltage difference is a search direction. A manufactured through
barrel can connect additional layers and displace copper on every single one.
The final solve uses those simultaneous changes. Native refill is still required.
"""
from collections import Counter, defaultdict
from copy import deepcopy
from itertools import combinations
import math

import numpy as np
import shapely as sh

from . import access_guard, commutate, copper_channels, copper_hybrid, copper_overlay
from . import copper_reflow, copper_transfer as T, distribute as D, reinforce
from .branch_vias import place
from .probe import _clearance
from .summary import digest

_SOURCE = "contact-layers"
_FACES = ("F.Cu","B.Cu")
_RISK = ("Through barrels cross every copper layer. Verify plane cuts, return paths, "
         "pickup, drill rules, thermal contacts and mask after native refill.")


def _names(value,valid,label):
    if (not isinstance(value,list) or not value or
            any(not isinstance(n,str) or n not in valid for n in value) or len(set(value))!=len(value)):
        raise ValueError("Expected explicit, distinct and usable "+label+".")
    return set(value)


def _authority(s,report,policy):
    evidence = report.get("checks",{}).get("layer_trials",{})
    permissions = evidence.get("permissions") if isinstance(evidence,dict) else None
    row = permissions.get("request") if isinstance(permissions,dict) else None
    if (not isinstance(row,dict) or digest(row)!=policy.get("layer_trials_sha256")
            or row.keys()-{"through_stack","allow_through","yield_planes","mirror_to","local_rails","inner_rails","replace_inner"}):
        raise ValueError("Missing, altered or unsupported layer trial permission.")
    if (len(s.z)<3 or row.get("through_stack")!=list(s.z) or (list(s.z)[0],list(s.z)[-1])!=_FACES
            or any(z is None or not math.isfinite(z) for z in s.z.values())
            or len(set(s.z.values()))!=len(s.z)):
        raise ValueError("Require exact ordered through_stack and a resolved multilayer copper stack.")
    if not s.board.outline or s.saved.teardrops or s.board.rules.dru_rejected:
        raise ValueError("Unsupported board outline, teardrops or custom rules.")
    editable = set(policy["editable_nets"])-set(policy["preserve_nets"])-set(policy["compact_nets"])
    rails = _names(row.get("allow_through"),editable,"loaded, unlocked, non-compact through nets")
    for n in rails:
        if not T._style(s,n) or not _clearance(s.board,n)>0:
            raise ValueError("Unresolved via style or clearance for "+n)
    planes = row.get("yield_planes",{})
    mirror = row.get("mirror_to",{})
    if not isinstance(planes,dict) or not planes.keys()<=rails or not isinstance(mirror,dict) or not mirror.keys()<=rails:
        raise ValueError("Declare yield_planes and mirror_to only for the listed through nets.")
    saved = {(r.net,r.layer) for r in s.saved.layers if r.status=="saved_unverified" and r.polygons}
    yieldable = {(n,l) for n,ll in planes.items() for l in _names(ll,s.z,"saved plane layers")}
    if not yieldable<=saved:
        raise ValueError("A declared plane has no saved copper on that net and layer.")
    for n,target in mirror.items():
        if (target not in _FACES or (n,target) in saved or
                (n,_FACES[1-_FACES.index(target)]) not in saved):
            raise ValueError("Require an unused outer face opposite a saved pour on "+n)
    return rails,yieldable,mirror


def _links(view,net,drives,pitch,solid):
    mesh,matrix,keep,active,voltage = T._states(view,net,drives,pitch)
    layers = [block[5] for block in mesh[2] if active[block[0][:,0]].any()]
    candidates = []
    pool = T.PairAccess(view,solid,net,mesh,active)
    for pair in combinations(layers,2):
        for link in T._collect(view,net,mesh,active,voltage,drives,solid,layers=pair,pool=pool):
            idx,coeff = link.ends
            delta = coeff @ voltage[idx]
            candidates.append((np.dot(delta,delta)/link.resistance,pair,link))
    # Keep one insertion per drill site, then price contact interactions.
    rules = view.board.rules
    chosen = []
    for _,pair,link in sorted(candidates,key=lambda q:-q[0]):
        v = link.via
        gap = max(v.size,v.drill+rules.hole_to_hole)+2*max(rules.max_error,2.e-6)
        if any(math.hypot(v.x-q.via.x,v.y-q.via.y)<gap for _,q in chosen):
            continue
        chosen.append((pair,link))
        if len(chosen)>=T._PORTS:
            break
    order = T._knee(matrix,keep,voltage,[link for _,link in chosen])
    return [chosen[i] for i,_ in order]


def _access(view,planes):
    solid = reinforce._view(view)
    removable = {id(g) for n,l in planes for g in view.fills.get(n,{}).get(l,())}
    removable.update(view._proposed)
    for layer,rows in solid._shapes.items():
        solid._shapes[layer] = [r for r in rows if id(r[1]) not in removable]
    return solid


def _mirror(s,g,planes,mirror):
    if not mirror:
        return
    gaps = {n:_clearance(s.board,n) for n in set(s.board.nets)|{""}}
    margin = max(D._ZONE_WEB/32,s.board.rules.max_error)
    masks = commutate._relief_regions(s)
    zones = {z.uuid:z for z in s.board.zones}
    # A face can yield to a broad copied region only if the original net
    # has a retained internal sheet. A final connectivity check follows.
    movable = {id(p):zones[r.zone] for r in s.saved.layers if (r.net,r.layer) in planes
               and r.status=="saved_unverified" and r.zone in zones
               and any(s.fills.get(r.net,{}).get(l) for l in s.z if l not in _FACES)
               for p in r.polygons}
    claims = defaultdict(dict)
    for n,target in sorted(mirror.items()):
        source = _FACES[1-_FACES.index(target)]
        desired = sh.union_all([z.outline for z in s.board.zones if z.net==n and source in z.layers])
        blocked = [p for _,p in masks.get(target,())]
        free,_ = copper_channels._aperture(s,n,target,desired,blocked,movable,claims[target],gaps,margin)
        pieces,_ = D._zone_parts(free)
        if not pieces:
            raise ValueError("No reserved aperture on "+target+" for "+n)
        claims[target][n] = free
        for p in pieces:
            g.setdefault("pours",[]).append(dict(net=n,layer=target,board_clearance=True,
                                                 ring=[list(x) for x in p.exterior.coords[:-1]]))


def _cuts(s,view,planes):
    """Retain each saved plane component and every conducting pad/track landing."""
    lost = {}
    for n,faces in s.fills.items():
        for layer,parts in faces.items():
            after = view.fills.get(n,{}).get(layer,())
            intact = {id(p) for p in after}
            old = {id(p) for p in parts}
            if old<=intact:
                continue
            metal = sh.union_all(after)
            if (n,layer) not in planes:
                raise ValueError(f"No permission to cut {n} on {layer}.")
            original = sh.union_all(parts)
            delta = original.difference(metal).area
            if delta:
                lost.setdefault(n,{})[layer] = delta
            for p in parts:
                if id(p) in intact:
                    continue
                retained = sh.set_precision(p.intersection(metal),D._GRID)
                if len(list(D._areas(retained)))!=1:
                    raise ValueError(f"Predicted cut removes or splits {n} on {layer}.")
                for net,g,_ in s._shapes[layer]:
                    if net==n and id(g) not in old and g.intersects(p):
                        if g.intersection(p).area>0 and g.intersection(retained).area==0:
                            raise ValueError(f"Predicted cut orphans a landing on {n} {layer}.")
    return lost


def _support(view,rails,drills,*,require_inner=True):
    """Rebuild finite-area joins instead of trusting the original connectivity."""
    from copy import copy
    graph = copy(view)
    graph._parent = list(range(len(view._parent)))
    graph._shapes = defaultdict(list)
    graph.issues = defaultdict(set)
    plated = {}
    for via in drills:
        p = sh.Point(via.x,via.y)
        pad = p.buffer(via.size/2).difference(p.buffer(via.drill/2))
        plated[via.net,pad.wkb] = graph._node()
    required = defaultdict(set)
    fills = {id(p) for faces in view.fills.values() for pieces in faces.values() for p in pieces}
    for layer,rows in view._shapes.items():
        for n,g,node in rows:
            if n not in rails:
                continue
            if node is None:
                node = plated.get((n,g.wkb))
                if node is None:
                    node = graph._node()
                if id(g) in view._proposed or id(g) not in fills:
                    required[n].add(node)
            graph._add(layer,n,g,node)
    if graph._connect()["possible_shorts"]:
        raise ValueError("Predicted copper contact between different loaded rails.")
    # An annulus must reach actual copper on at least two distinct layers.
    attached = defaultdict(set)
    for layer,rows in graph._shapes.items():
        for n,p,i in rows:
            if i in plated.values() and any(net==n and j!=i and p.intersects(g) and
                                            p.intersection(g).area>0 for net,g,j in rows):
                attached[i].add(layer)
    witnesses = defaultdict(Counter)
    for (n,_),i in plated.items():
        if len(attached[i])<2:
            raise ValueError("Insufficient conducting layers for a through contact on "+n)
        required[n].add(i)
        witnesses[n]["/".join(l for l in view.z if l in attached[i])] += 1
    for n in rails:
        terminals = [j for _,j in graph._terminals[n]]
        if not terminals or len({graph._root(j) for j in required[n].union(terminals)})!=1:
            raise ValueError("Detached copper, barrel or terminal on "+n)
    if require_inner and not any(layers.difference(_FACES) for layers in attached.values()):
        raise ValueError("No conductive inner-layer landing. Keep the ordinary through options.")
    return {n:dict(row) for n,row in witnesses.items()}


def _preview(s,report,policy,request):
    from . import stage
    rails,planes,mirror = _authority(s,report,policy)
    fixed = set(policy["preserve_nets"])|set(policy["compact_nets"])
    if request.keys()-{"geometry","tracks","width"}:
        raise ValueError("Layer trials support additive edits and widening only.")
    widths = stage._widths(s.board,request,rails)
    g = request.get("geometry",{})
    items = defaultdict(list)
    for key,_,piece in stage._geometry(g,s,rails,set(),0):
        if piece is not None:
            items[key].append(piece)
    if not items["vias"]:
        raise ValueError("No active contact pair for the declared through nets.")
    for p in g.get("pours",()):
        n,l = p["net"],p["layer"]
        if mirror.get(n)!=l and not s.fills.get(n,{}).get(l):
            raise ValueError("No permission for a new pour face on "+n+" "+l)
    if stage.protected_zone_conflicts(s,request,fixed):
        raise ValueError("Trial may touch a protected, locked or compact plane.")
    if stage.access_conflicts(s,request,access_guard.regions(access_guard.bound_intent(report))):
        raise ValueError("Trial overlaps declared access.")
    if s.saved.layers and stage.access_conflicts(s,request,commutate._relief_regions(s)):
        raise ValueError("Trial overlaps a reserved thermal connection.")
    stage._screen(s,widths,items,fixed)
    after,exposed = copper_overlay.build(s,request,rails)
    loss = _cuts(s,after,planes)
    witnesses = _support(after,rails,items["vias"])
    return after,sorted(exposed),loss,witnesses


def _insert(g,solid,links):
    for _,link in links:
        v = link.via
        place(solid,v,link.arms,defaultdict(list))
        g.setdefault("vias",[]).append(dict(net=v.net,at=[v.x,v.y],size=v.size,drill=v.drill,
                                             layers=[v.layers[0],v.layers[-1]]))
        g.setdefault("tracks",[]).extend(dict(net=t.net,layer=t.layer,width=t.width,
                                               start=list(t.start),end=list(t.end)) for t in link.arms)


def propose(s,report,loads,policy,pitch,*,variants,drive_rows=None):
    rails,planes,mirror = _authority(s,report,policy)
    parent = next((v for v in variants if v["kind"]!="projected" and
                   not any(v.get(k) for k in ("branch","designer_edit","corridors_from_edit","source"))
                   and set(v.get("nets",()))<=rails
                   and all(s.fills.get(p["net"],{}).get(p["layer"]) for p in
                           v["edit"].get("geometry",{}).get("pours",()))),None)
    request = deepcopy(parent["edit"]) if parent else {}
    g = request.setdefault("geometry",{})
    _mirror(s,g,planes,mirror)
    view,_ = copper_overlay.build(s,request,rails)
    solid = _access(view,planes)
    cases,switch = copper_hybrid._drives(s,report,loads,sorted(rails),pitch,drive_rows)
    mean = {n:view.solve(n,loads[n],pitch=pitch) for n in rails}
    if any("error" in r for r in mean.values()):
        raise ValueError("Resolve the parent sheet connectivity before drilling.")
    sites = {}
    for n in sorted(rails,key=lambda n:(-mean[n]["loss_W"],n)):
        links = _links(view,n,cases[n],pitch,solid)
        _insert(g,solid,links)
        if links:
            sites[n] = dict(Counter("/".join(pair) for pair,_ in links))
    if not sites:
        raise ValueError("No active contact pair for the declared through nets.")
    after,exposed,lost,witnesses = _preview(s,report,policy,request)
    forecast = dict(experimental=True,through_stack=list(s.z),pair_sites=sites,landing_layers=witnesses,
                    plane_displacement_mm2=lost,mirror_to=mirror,risk=_RISK)
    trial = dict(kind=_SOURCE,source=_SOURCE,request=request,nets=sorted(rails),
                 exposed_planes=exposed,layer_forecast=forecast,
                 transition_array={n:sum(values.values()) for n,values in sites.items()},
                 model="Experimental through-stack contacts and simultaneous clipped sheet solves. "
                       "Pulse modes use the original spectrum. No field or native refill forecast.")
    if parent:
        trial["parent_edit_sha256"] = digest(parent["edit"])
    copper_hybrid._price(s,after,trial,report,cases,switch,pitch)
    trial["estimated_reflow"],_ = copper_reflow.predict(after,report)
    return trial


def _landings(s,report,n,protected):
    """Pick two stack contacts near opposite injections, retaining existing vias."""
    from .stage import _screen
    from haslam.board.model import Via
    from haslam.route.arcs import track_coords
    b=s.board
    size,drill=T._style(s,n)
    existing={(v.x,v.y) for v in b.vias if v.net==n and list(v.layers)==list(s.z)}
    pins={name:g for name,g,_ in s.pads[n]}
    existing.update((g.centroid.x,g.centroid.y) for _,g,ll in s.pads[n]
                    if len(ll)==len(s.z) and any(g.intersects(h) for h in s._holes))
    candidates=set(existing)
    for t in b.tracks:
        if t.net!=n or t.layer not in _FACES:
            continue
        curve=sh.LineString(track_coords(t))
        count=max(1,math.ceil(curve.length/(size/2)))
        for i in range(count+1):
            pt=curve.interpolate(i/count,normalized=True)
            candidates.add((round(pt.x,6),round(pt.y,6)))
    accepted=[]
    used=[]
    amps=report["results"][n]["injection_A"]
    for sign in (1,-1):
        ends=[k for k,i in amps.items() if sign*i>0]
        if not ends:
            break
        def distance(xy):
            return (sum(abs(amps[k])*pins[k].distance(sh.Point(xy)) for k in ends),xy)
        for xy in sorted(candidates,key=distance):
            if any(math.dist(xy,prior)<size for prior in used):
                continue
            if xy not in existing:
                via=Via("",n,*xy,size,drill,list(s.z))
                try:
                    _screen(s,{},dict(vias=accepted+[via],tracks=[]),protected)
                except ValueError:
                    continue
                accepted.append(via)
            used.append(xy)
            break
    vias=[dict(net=n,at=[v.x,v.y],size=size,drill=drill,layers=list(_FACES)) for v in accepted]
    return used,vias


def inner(s,report,policy):
    """Offer a new supply sheet only on permitted empty internal layers.

    Pick access points on existing tracks, near loaded pins of opposite
    polarity. Keep all outer routing. Never assume the refill succeeded.
    """
    rails,_,_=_authority(s,report,policy)
    row=report["checks"]["layer_trials"]["permissions"]["request"]
    allowed=_names(row["inner_rails"],rails,"inner supply rails")
    b=s.board
    replace=row.get("replace_inner",{})
    if not isinstance(replace,dict) or not set(replace)<=set(list(s.z)[1:-1]):
        raise ValueError("Name the internal layer and existing net to replace.")
    layers={}
    for l in list(s.z)[1:-1]:
        if any(t.layer==l for t in b.tracks):
            continue
        zones=[z for z in b.zones if l in z.layers]
        if not zones and l not in replace:
            layers[l]=None
        elif l in replace and len(zones)==1:
            z=zones[0]
            # Only a declared, editable duplicate. Require an actual saved
            # alternate sheet. Keepouts are re-applied by native refill.
            if (z.net!=replace[l] or z.net not in policy["editable_nets"] or
                    z.net in policy["compact_nets"] or z.net in policy["preserve_nets"]
                    or z.locked or z.footprint or z.teardrop or z.layers!=[l] or not z.uuid
                    or not s.fills.get(z.net,{}).get(l)):
                continue
            if any(q.net==z.net and not q.footprint and not q.teardrop and
                   any(m!=l and s.fills.get(q.net,{}).get(m) for m in q.layers) and
                   # Compare usable extents at the board's arc tessellation error.
                   # Never buffer the generated metal or loosen a DRC rule.
                   q.outline.buffer(b.rules.max_error).covers(
                       z.outline.intersection(sh.union_all(b.outline).buffer(-b.rules.edge_clearance)))
                   for q in b.zones):
                layers[l]=z
    if not layers:
        raise ValueError("No available internal layer. Verify plane permissions and duplicate coverage.")
    outline=sh.union_all(b.outline)
    if outline.geom_type!="Polygon" or outline.interiors:
        raise ValueError("Check separated outlines or board cutouts before assigning a sheet.")
    # Zone boundaries are clipped to the board below.
    protected=set(policy["preserve_nets"])|{m.net for items in (b.tracks,b.vias,b.zones)
                                         for m in items if m.locked}
    for n in sorted(allowed,key=lambda x:(-report["results"][x]["loss_W"],x)):
        used,vias=_landings(s,report,n,protected)
        if len(used)!=2:
            continue
        for layer,old in layers.items():
            if old and old.net==n:
                continue
            boundary=old.outline if old else outline
            if boundary.geom_type!="Polygon" or boundary.is_empty:
                continue
            shape=dict(net=n,layer=layer,ring=[list(p) for p in list(boundary.simplify(0).exterior.coords)[:-1]],
                       board_clearance=True)
            yield dict(kind="inner-supply",nets=[n],layer=layer,replace_zone=old.uuid if old else None,landings=[list(p) for p in used],
                       request=dict(geometry=dict(pours=[shape],vias=vias,pending=[
                           "Verify both landings on the refilled sheet and review every displaced return.",
                           _RISK])))


def replay(live,report,handoff):
    """Repeat geometric preflight on current, access-constrained metal."""
    trial = handoff["trial"]
    if trial.get("kind")!=_SOURCE or trial.get("source")!=_SOURCE:
        raise ValueError("Layer trial has incomplete provenance.")
    s = access_guard.constrained(live,access_guard.regions(access_guard.bound_intent(report)))
    _,exposed,lost,witnesses = _preview(s,report,handoff["policy"],trial["edit"])
    proof = trial.get("layer_forecast")
    if (not isinstance(proof,dict) or trial.get("exposed_planes")!=exposed or
            proof.get("plane_displacement_mm2")!=lost or proof.get("landing_layers")!=witnesses):
        raise ValueError("Layer trial plane exposure differs from the reviewed geometry.")
