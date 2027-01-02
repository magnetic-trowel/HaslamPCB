# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded internal supply bridges on explicitly editable multilayer boards.

Choose two contacts near opposite injections on the highest-loss supported
rail. Compare two corridor widths on the available inner layers. Preserve
every modeled plane component and its landings. No plane is replaced.
"""
from collections import defaultdict

import shapely as sh

from . import access_guard, commutate, copper_layers as layers, copper_overlay

_KIND = "local-copper"
_RISK = ("Refill and check both contacts, return continuity and coupling. "
         "The clipping preview cannot certify a return path or a loss benefit.")


def _annulus(s,n,xy,drills):
    p = sh.Point(xy)
    for v in [*drills,*s.board.vias]:
        if v.net==n and list(v.layers)==list(s.z) and p.distance(sh.Point(v.x,v.y))<1.e-6:
            return p.buffer(v.size/2).difference(p.buffer(v.drill/2))
    for _,g,ll in s.pads[n]:
        if len(ll)==len(s.z) and g.centroid.distance(p)<1.e-6:
            return g.difference(sh.union_all([h for h in s._holes if h.intersects(g)]))
    raise ValueError("Missing through contact on "+n)


def _preview(s,report,rails,planes,fixed,request,used):
    from . import stage
    g = request["geometry"]
    pour, = g["pours"]
    n,layer = pour["net"],pour["layer"]
    items = defaultdict(list)
    for key,_,piece in stage._geometry(g,s,rails,set(),0):
        if piece is not None:
            items[key].append(piece)
    if stage.protected_zone_conflicts(s,request,fixed):
        raise ValueError("Local pour may touch a protected plane.")
    if stage.access_conflicts(s,request,access_guard.regions(access_guard.bound_intent(report))):
        raise ValueError("Local pour touches declared access.")
    if s.saved.layers and stage.access_conflicts(s,request,commutate._relief_regions(s)):
        raise ValueError("Local pour touches a reserved thermal connection.")
    stage._screen(s,{},items,fixed)
    view,exposed = copper_overlay.build(s,request,rails)
    loss = layers._cuts(s,view,planes)
    fractions = {}
    for net,changes in loss.items():
        for face,area in changes.items():
            fraction = area/sh.union_all(s.fills[net][face]).area
            if fraction>.25:
                raise ValueError(f"Would displace over a quarter of {net} on {face}.")
            fractions.setdefault(net,{})[face] = fraction
    drills = items["vias"]
    contacts = [_annulus(s,n,p,drills) for p in used]
    added = [p for p in view.fills.get(n,{}).get(layer,()) if id(p) in view._proposed]
    if len(added)!=1 or any(added[0].intersection(p).area<=0 for p in contacts):
        raise ValueError("No single local pour reaches both conducting lands.")
    before = sh.union_all([g for net,g,_ in s._shapes[layer] if net==n])
    gain = added[0].difference(before).area
    if gain<=0:
        raise ValueError("The rail already covers this corridor.")
    links = layers._support(view,exposed|{n},drills,require_inner=False)
    displaced = sum(sum(row.values()) for row in loss.values())
    proof = dict(net=n,layer=layer,landings=[list(p) for p in used],landing_layers=links,
                 added_mm2=gain,plane_displacement_mm2=loss,displaced_fraction=fractions,
                 risk=_RISK,scope="predicted clipping only")
    # Prefer less return displacement per unit of new copper. With no
    # displacement prefer the wider usable bridge and retain stack order.
    return (displaced/gain,-gain),dict(kind=_KIND,source=_KIND,nets=[n],request=request,
                                      exposed_planes=sorted(exposed),local_forecast=proof)


def propose(s,report,policy):
    rails,planes,_ = layers._authority(s,report,policy)
    row = report["checks"]["layer_trials"]["permissions"]["request"]
    allowed = layers._names(row.get("local_rails"),rails,"local supply rails")
    if any(r.status!="saved_unverified" for r in s.saved.layers):
        raise ValueError("Resolve missing or stale fills before local plane work.")
    b = s.board
    fixed = set(policy["preserve_nets"])|set(policy["compact_nets"])
    fixed.update(m.net for items in (b.tracks,b.vias,b.zones) for m in items if m.locked)
    core = sh.union_all(b.outline).buffer(-b.rules.edge_clearance)
    results = report["results"]
    if any("loss_W" not in results.get(n,{}) or not results[n].get("injection_A") for n in rails):
        raise ValueError("Resolve all declared through loads before local plane work.")
    failure = "No two eligible, separated supply landings."
    for n in sorted(allowed,key=lambda net:(-results[net]["loss_W"],net)):
        used,vias = layers._landings(s,report,n,fixed)
        if len(used)!=2:
            continue
        path = sh.LineString(used)
        size,_ = layers.T._style(s,n)
        best = None
        for scale in (2.5,1.25):
            ring = sh.set_precision(path.buffer(scale*size,quad_segs=6).intersection(core),1.e-6)
            if (ring.is_empty or ring.geom_type!="Polygon" or ring.interiors or
                    ring.area>.25*core.area):
                failure = "No continuous corridor within one quarter of usable board area."
                continue
            for face in list(s.z)[1:-1]:
                pour = dict(net=n,layer=face,ring=[list(p) for p in ring.exterior.coords[:-1]],
                            board_clearance=True)
                req = dict(geometry=dict(pours=[pour],vias=vias,pending=[_RISK,layers._RISK]))
                try:
                    trial = _preview(s,report,rails,planes,fixed,req,used)
                except ValueError as exc:
                    failure = str(exc)
                    continue
                if best is None or trial[0]<best[0]:
                    best = trial
        if best:
            return best[1]
    raise ValueError(failure)


def replay(live,report,handoff):
    """Reconstruct the authorized geometry and the displacement disclosure."""
    s = access_guard.constrained(live,access_guard.regions(access_guard.bound_intent(report)))
    trial = handoff["trial"]
    proof = propose(s,report,handoff["policy"])
    if any(trial.get("edit" if k=="request" else k)!=v for k,v in proof.items()):
        raise ValueError("Local supply trial does not match the reviewed bridge.")
