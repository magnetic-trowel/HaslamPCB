# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Distribute paid-for drill sites over the actual feed and return currents.

A crossing is a physical barrel, including all its layer intervals. The
continuous weights are mean and independent RMS loss after a proposed edit,
never a sum of signed currents. The allocation orders experiments. Their
ranking uses the new sheet solution, including entry and exit arms.
"""
from collections import defaultdict
from copy import deepcopy
import heapq
import math

import shapely as sh

from . import reinforce as R
from .branch_vias import place
from .edits import resolved_weight
from .probe import _clearance


def _schedule(net, states):
    """Allocate by diminishing ideal I²R saved per additional drill.

    The equivalent count (participation ratio) is one for one concentrated
    crossing and N for N equal loaded barrels. Use it to sample both a
    light and a more heavily drilled option, without current thresholds.
    """
    weights = defaultdict(float)
    positions = defaultdict(list)
    for row,scale in states:
        for x,y,l,a,w in row["vias"]:
            if resolved_weight(w,row["loss_W"]):
                weights[x,y] += scale*w
                positions[x,y].append((x,y,l,a,w))
    if not weights:
        return [],0
    total = math.fsum(weights.values())
    if total<=0:
        return [],0
    shares = {k:w/total for k,w in weights.items() if w>0}
    count = math.ceil(1/math.fsum(v*v for v in shares.values()))
    sites = [(-w/2,net,k,1,w,positions[k]) for k,w in weights.items() if w>0]
    return sites,min(count,len(sites))


def _remaining(view,trial):
    """Check the predicted new fills as well as existing fixed copper.

    Do not use provisional pours as access arms. Only a solid contact on
    each face or an explicit connecting track can feed a new barrel.
    """
    reservations = defaultdict(list)
    for item in trial["edit"].get("geometry",{}).get("pours",()):
        reservations[item["layer"]].append((item["net"],sh.Polygon(item["ring"])))
    def blocked(net,layer,shape):
        for n,g in reservations.get(layer,()):
            if n!=net and g.distance(shape)<=max(_clearance(view.board,net),_clearance(view.board,n)):
                return True
        return False
    return blocked


def extend(view,trial,rails,states):
    """Keep every candidate independent and leave the source view untouched."""
    if not view.board.outline or view.board.rules.dru_rejected or view.saved.teardrops:
        return
    sites = []
    budget = 0
    for n in rails:
        rows,size = _schedule(n,states.get(n,()))
        sites.extend(rows)
        budget += size
    if not budget:
        return
    heapq.heapify(sites)
    blocked = _remaining(view,trial)
    dest = R._view(view)
    item = deepcopy(trial)
    g = item["edit"].setdefault("geometry",{})
    vias = g.setdefault("vias",[])
    tracks = g.setdefault("tracks",[])
    counts = defaultdict(int)
    solid = defaultdict(list)
    for requested in (budget,2*budget):
        before = len(vias)
        for _ in range(requested):
            while sites:
                _,net,key,k,w,rows = heapq.heappop(sites)
                peak = max(abs(v[3]) for v in rows)
                if not peak:
                    continue
                found = R._access(dest,net,dict(injection_A={"port":peak},vias=rows),blocked)
                if found:
                    break
            else:
                break
            via,arms = found
            place(dest,via,arms,solid)
            vias.append(dict(net=net,at=[via.x,via.y],size=via.size,drill=via.drill,
                             layers=[via.layers[0],via.layers[-1]]))
            tracks.extend(dict(net=net,layer=t.layer,width=t.width,
                               start=list(t.start),end=list(t.end)) for t in arms)
            counts[net]+=1
            k+=1
            heapq.heappush(sites,(-w/(k*(k+1)),net,key,k,w,rows))
        if len(vias)==before:
            return
        item.update(transition_array=dict(sorted(counts.items())),
                    nets=sorted(set(item["nets"])|set(counts)))
        yield R._view(dest),deepcopy(item)


def reserve_first(snapshot,report,rails,powers,pulses):
    """Reserve loaded feed/return barrel groups before the first pour.

    Include the existing planes as obstacles. Later widening, new pours
    and shortcut tracks negotiate around the whole group instead of
    hiding legitimate sites against the original terminal lands.
    """
    states = {n:[(report["results"][n],1.)] for n in rails}
    for leg in powers["legs"]:
        name = leg["net"]
        if name in states and name in pulses:
            from .bank import states as pulse_states
            rows = pulse_states(pulses[name])
            scale = leg["ac_W"]/math.fsum(row["loss_W"] for row in rows)
            states[name].extend((row,scale) for row in rows)
    empty = dict(kind="pulse-first",nets=[],edit={})
    allocation = None
    for view,trial in extend(snapshot,empty,rails,states):
        allocation = view,trial
    return allocation


def merge(item,reservation):
    """Include the actual drill sites and feeds, even for a via-only net."""
    geo = item["edit"].setdefault("geometry",{})
    for k,items in reservation["edit"]["geometry"].items():
        geo.setdefault(k,[]).extend(items)
    item["transition_array"] = reservation["transition_array"]
    item["array_order"] = "before pours"
    item["nets"] = sorted(set(reservation["nets"])|set(item["nets"]))
