# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Add closely paired, fed barrels at the actual switch-current crossings.

The same branch is rebuilt from the original board when staged. No
arbitrary track, via or replacement can use this authorization.
"""
from collections import defaultdict
from copy import deepcopy
from dataclasses import replace

import shapely as sh

from haslam.board.model import Track, Via
from . import access_guard, branch_width
from .edits import resolved_weight
from .probe import _clearance
from .reinforce import _access, _reserve, _view
from .summary import digest


KIND = "branch-vias"


def place(view, via, arms, solid):
    """Reserve contacts and both ends of any new connection together."""
    for t in arms:
        g = _reserve(t)
        view.board.tracks.append(t)
        view._shapes[t.layer].append((t.net,g,None))
        solid[t.layer].append(g)
    view.board.vias.append(via)
    center = sh.Point(via.x,via.y)
    drill = center.buffer(via.drill/2)
    land = center.buffer(via.size/2)
    for layer in via.layers:
        view._plated[layer].append((via.net,drill))
        view._shapes[layer].append((via.net,land.difference(drill),None))
        solid[layer].append(land)


def reserve(view, geometry, solid):
    for t in geometry["tracks"]:
        arm = Track("",t["net"],t["layer"],t["width"],tuple(t["start"]),tuple(t["end"]))
        g = _reserve(arm)
        view.board.tracks.append(arm)
        view._shapes[arm.layer].append((arm.net,g,None))
        solid[arm.layer].append(g)
    for data in geometry["vias"]:
        via = Via("",data["net"],*data["at"],data["size"],data["drill"],list(view.z))
        place(view,via,[],solid)


def sites(snapshot,report,net):
    """Reproduce the crossing currents with live pads even for serialized reports."""
    nominal = report["results"][net]
    cases = [nominal["injection_A"]]
    node = report["checks"]["switching"][net]
    from .bank import pricing
    current = pricing(node)
    for leg in current["legs"]:
        if leg["net"]==net:
            rms = current["rms_ac_A"]
            cases.extend(leg.get("drive_patterns_A") or [{leg["source"]:rms,leg["sink"]:-rms}])
    rows = defaultdict(list)
    for amps in cases:
        result = snapshot.solve(net,amps,pitch=nominal["pitch_mm"])
        if "error" in result:
            raise ValueError("unresolved transition current on "+net)
        for x,y,l,a,w in result["vias"]:
            if resolved_weight(w,result["loss_W"]):
                rows[x,y].append((x,y,l,a,w))
    return sorted(rows.values(),key=lambda values:-sum(v[4] for v in values))


def proposed(snapshot,report,policy):
    switched = report.get("checks",{}).get("switching",{})
    enabled = {n:r["request"] for n,r in switched.items()
               if r.get("request",{}).get("explore_vias") is True}
    b = snapshot.board
    if (not enabled or not policy.get("compact_declared") or policy.get("branch_vias_sha256")!=digest(enabled)
            or not b.outline or not b.rules.track_min or b.rules.dru_rejected or snapshot.saved.teardrops):
        return
    compact = set(policy["compact_nets"])
    locked = {x.net for group in (b.tracks,b.vias,b.zones) for x in group if x.locked}
    editable = set(policy["editable_nets"])-locked-set(policy["preserve_nets"])
    for net in sorted(editable.intersection(enabled,compact)):
        controls = enabled[net].get("observations")
        if not controls or not _clearance(b,net)>0 or not any(v.net==net for v in b.vias):
            continue
        targets = sites(snapshot,report,net)
        if not targets:
            continue
        sensitive = set(controls["followers"]+controls["victims"])
        planes = editable - compact - sensitive
        # Keep the original bare or terminal-width array. Also try the
        # loss-priced stroke widths on tapped nodes before allocating
        # vias. Their conductors and apertures compete for the same room.
        widths = [r for r in branch_width.propose(snapshot,report,policy)
                 if r["branch"]["net"]==net and set(r["exposed_planes"])<=planes]
        seeds = [r for r in widths if "basis" not in r["branch"]]
        if not seeds:
            seeds = [dict(branch=dict(net=net,pins=sorted(report["results"][net]["injection_A"])),
                          request=dict(tracks={}),exposed_planes=[],pending=[])]
        for base in [*seeds, *(r for r in widths if "basis" in r["branch"])]:
            yield from _arrays(snapshot,base,targets,planes)


def _arrays(snapshot,base,targets,planes):
    net = base["branch"]["net"]
    view = _view(snapshot)
    widths = base["request"]["tracks"]
    release = {id(g) for r in snapshot.saved.layers if r.net in planes and
               r.status=="saved_unverified" for g in r.polygons}
    for layer,rows in view._shapes.items():
        view._shapes[layer] = [r for r in rows if id(r[1]) not in release]
    for i,t in enumerate(view.board.tracks):
        if t.uuid in widths:
            wider = replace(t,width=widths[t.uuid])
            view.board.tracks[i] = wider
            view._shapes[t.layer].append((net,_reserve(wider),None))
    def blocked(name,layer,shape):
        for zone in view.board.zones:
            if zone.net==name or layer not in zone.layers or zone.net in planes:
                continue
            gap = max(_clearance(view.board,name),_clearance(view.board,zone.net),zone.clearance)
            if shape.distance(zone.outline)<=gap:
                return True
        return False
    changes = dict(tracks=[],vias=[])
    solid = defaultdict(list)
    # Try a pair, then a trio, at each current-bearing crossing. Avoid
    # multiplying vias at a numerically idle tap. Existing holes stay put.
    for _ in range(2):
        prior = len(changes["vias"])
        for crossing in targets:
            peak = max(abs(v[3]) for v in crossing)
            found = _access(view,net,dict(injection_A={"port":peak},vias=crossing),blocked)
            if not found:
                continue
            via,arms = found
            place(view,via,arms,solid)
            changes["vias"].append(dict(net=net,at=[via.x,via.y],size=via.size,
                                         drill=via.drill,layers=[via.layers[0],via.layers[-1]]))
            changes["tracks"].extend(dict(net=net,layer=t.layer,width=t.width,
                                          start=list(t.start),end=list(t.end)) for t in arms)
        if len(changes["vias"])==prior:
            break
        affected = set(base["exposed_planes"])
        for z in view.board.zones:
            if z.net in planes:
                gap = max(_clearance(view.board,net),_clearance(view.board,z.net),z.clearance)
                if any(g.distance(z.outline)<=gap for l in z.layers for g in solid.get(l,())):
                    affected.add(z.net)
        yield dict(kind=KIND,branch=base["branch"],exposed_planes=sorted(affected),
                   request=dict(tracks=widths,geometry=deepcopy(changes)),
                   pending=[*base["pending"],"Verify barrel currents, drill, return, added charge and coupling."])


def replay(live,report,handoff):
    """Validate the entire compact subset including additions and width changes."""
    item,policy = handoff["trial"],handoff["policy"]
    request = item["edit"]
    compact = set(policy["compact_nets"])
    full = {t.uuid for t in live.board.tracks if t.net in compact and t.uuid}
    tracks = request.get("tracks",{})
    geometry = request.get("geometry",{})
    if (not isinstance(geometry,dict) or not isinstance(tracks,dict) or request.get("width")
            or set(tracks).intersection(k[:8] for k in full)):
        raise ValueError("only generated exact switch IDs are permitted")
    selected = {k:v for k,v in tracks.items() if k in full}
    groups = {}
    for kind in ("tracks","vias","pours"):
        rows = geometry.get(kind,[])
        if not isinstance(rows,list) or any(not isinstance(t,dict) for t in rows):
            raise ValueError("invalid geometry")
        groups[kind] = [r for r in rows if r.get("net") in compact]
    if groups.pop("pours") or not groups["vias"]:
        raise ValueError("unexpected switch geometry")
    intent = access_guard.bound_intent(report)
    view = access_guard.constrained(live,access_guard.regions(intent))
    for entry in proposed(view,report,policy):
        if (entry["branch"]==item.get("branch")
                and digest(entry["request"])==digest(dict(tracks=selected,geometry=groups))
                and set(entry["exposed_planes"])<=set(item.get("exposed_planes",()))):
            return entry["branch"]["net"]
    raise ValueError("unverified switch transition array")
