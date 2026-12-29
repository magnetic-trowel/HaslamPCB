# SPDX-License-Identifier: GPL-3.0-or-later
"""Pose-dependent planning evidence. No copper, temperatures or returns are assumed solved."""
from collections import defaultdict
import math

import numpy as np
import shapely as sh

from .layout_tree import feeder_tree


def sheet(points, loads, positive, negative):
    """Transfer on an unbounded unit sheet with finite contact radii, in A per square-law factor.

    Dividing the differential voltage by sheet resistance leaves amperes.
    Keep the sign until all injections on this net have been superposed.
    """
    def potential(q, k):
        x, y, r = points[q]
        a, b, s = points[k]
        return math.log(max(r, s, math.hypot(x-a, y-b)))
    return math.fsum(i * (potential(negative, k) - potential(positive, k))
                     for k, i in loads.items()) / math.tau


def _forest(model, xy):
    """Octilinear spanning trees for projected crossing demand. Plane access is separate."""
    owners, segments = [], []
    for net in sorted(model.nets.keys()-model.planes.keys()):
        ids = model.nets[net]
        pts = xy[ids]
        seen = np.zeros(len(pts), dtype=bool)
        near = np.full(len(pts), np.inf)
        previous = np.zeros(len(pts), dtype=int)
        i = 0
        for _ in range(len(pts)-1):
            seen[i] = True
            delta = np.abs(pts-pts[i])
            cost = delta.max(axis=1) + (math.sqrt(2)-1)*delta.min(axis=1)
            replace = cost < near
            previous[replace] = i
            near[replace] = cost[replace]
            near[seen] = np.inf
            i = int(near.argmin())
            a = previous[i]
            if near[i] > 0:
                segments.append([pts[a], pts[i]])
                owners.append(net)
    if not segments:
        return 0, {}
    lines = sh.linestrings(segments)
    first, second = sh.STRtree(lines).query(lines, predicate="crosses")
    by_net = defaultdict(int)
    for u,v in zip(first, second):
        if u < v and owners[u] != owners[v]:
            by_net[owners[u]] += 1
            by_net[owners[v]] += 1
    return sum(by_net.values())//2, dict(by_net)


def screen(model, state, loads, checks, metrics, routing):
    boxes = model.boxes(state)
    xy = (boxes[:,:2]+boxes[:,2:])/2
    width = (boxes[:,2:]-boxes[:,:2]).min(axis=1)
    pins = {}
    for net, ids in model.nets.items():
        d = pins[net] = {}
        for i in ids:
            name = model.pin[i]
            d[name] = None if name in d or width[i] <= 0 else (*map(float,xy[i]),float(width[i])/2)
    crossings, by_net = _forest(model, xy)
    metrics["projected_crossings"] = crossings
    if by_net:
        routing["crossing_demand"] = sorted(by_net.items(),key=lambda x:(-x[1],x[0]))[:3]
    escapes = routing.get("test_via_escapes",[])
    if escapes:
        metrics["trapped_plane_pins"] = sum(not r["clear_directions"] for r in escapes)
    branches = []
    missing = []
    for net in sorted(loads.keys()-model.planes.keys()):
        contacts = pins.get(net, {})
        if (not contacts or not all(contacts.values()) or loads[net].keys()-contacts.keys()
                or net not in model.score.rules):
            missing.append(net)
            continue
        w = model.score.rules[net][1]
        tree = feeder_tree([(p,x,y,loads[net].get(p,0)) for p,(x,y,_) in contacts.items()], w)
        if tree is None:
            missing.append(net)
            continue
        for row in tree["branches"]:
            a, b = row["source"], row["sink"]
            aperture = min(w, 2*contacts[a][2], 2*contacts[b][2])
            branches.append(dict(net=net, **row, aperture_mm=aperture,
                                 sheet_A_per_mm=row["current_A"]/aperture))
    if branches:
        peak = max(branches, key=lambda v:v["sheet_A_per_mm"])
        routing["stress_branch"] = peak
        if not missing:
            metrics["tree_peak_A_per_mm"] = peak["sheet_A_per_mm"]
    if missing:
        routing["unresolved_trees"] = missing
    for name, spec in sorted(checks.get("sense",{}).items()):
        net, a, b = (spec.get(k) for k in ("net","positive","negative"))
        pts = pins.get(net,{})
        currents = loads.get(net,{})
        if currents and all(pts.get(p) for p in [a,b,*currents]):
            value = sheet(pts, currents, a, b)
            metrics["reference_A/"+name] = abs(value)
            routing.setdefault("transfer_A",{})[name] = value
        else:
            routing.setdefault("unresolved_reference",[]).append(name)
    watts = checks.get("heat",{}).get("part_W",{})
    if len(watts)>1:
        centers = {f.ref:state.get(f.ref, (f.x,f.y))[:2] for f in model.scene.board.footprints}
        if set(watts) <= centers.keys():
            # Proximity of imposed sources. Do not infer a spreading area or temperature.
            pairs = [(math.dist(centers[a],centers[b]),w) for a in watts for b,w in watts.items() if a!=b]
            if all(d > 0 for d,_ in pairs):
                metrics["neighbour_W_per_mm"] = max(math.fsum(w/math.dist(centers[a],centers[b])
                    for b,w in watts.items() if a!=b) for a in watts)
