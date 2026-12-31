# SPDX-License-Identifier: GPL-3.0-or-later
"""Simultaneous escape demand on a provisional routing tree, in mm."""
from collections import Counter
from math import fsum

import numpy as np
import shapely as sh

from .probe import _clearance


def reserve_artwork(scene, artwork):
    """Preserve board-level copper graphics as foreign copper on the exact layer."""
    rules = scene.board.rules
    fixed = []
    for layer,polygons in artwork.items():
        if layer not in scene.board.stackup.copper:
            return False
        for polygon in polygons:
            if polygon.is_empty or not polygon.is_valid:
                return False
            for side,net,_,g,gap in scene.static:
                if side not in (layer,"*") or net is None:
                    continue
                clearance = rules.hole_clearance if side=="*" else max(gap,rules.clearance)
                if polygon.intersects(g) or polygon.distance(g)+1e-9<clearance:
                    return False
            # Empty net is checked as foreign copper by _Scene.check.
            # None would indicate a keepout and skip the contact test.
            fixed.append((layer,"",None,polygon,rules.clearance))
    scene.static.extend(fixed)
    return True


def tree(ids, xy):
    """Prim on pin centres. No dependence on a routed example or its fill."""
    ids = np.asarray(ids)
    pts = xy[ids]
    used = np.zeros(len(ids), bool)
    costs = np.full(len(ids), np.inf)
    parent = np.zeros(len(ids), int)
    i = 0
    for _ in range(len(ids)-1):
        used[i] = True
        d = np.abs(pts-pts[i])
        trial = d.max(axis=1) + (2**.5-1)*d.min(axis=1)
        parent[trial < costs] = i
        costs = np.minimum(costs, trial)
        costs[used] = np.inf
        i = int(costs.argmin())
        if costs[i]:
            yield int(ids[parent[i]]), int(ids[i])


def conflicts(geometry, nets, masks, radii, gaps, paths):
    """Pairwise deficit for paths versus paths and paths versus other pads.

    Resolve flexible sides separately after collecting possible conflicts.
    """
    if not paths:
        return []
    objects = np.asarray(geometry, object)
    radii, gaps = np.asarray(radii), np.asarray(gaps)
    a,b = sh.STRtree(objects).query(objects[:paths], predicate="dwithin",
                                   distance=radii[:paths]+max(radii)+max(gaps))
    hits = []
    for i,j,d in zip(a,b,sh.distance(objects[a],objects[b])):
        if i>=j or nets[i]==nets[j] or not masks[i]&masks[j]:
            continue
        debt = float(radii[i]+radii[j]+max(gaps[i],gaps[j])-d)
        if debt>0:
            hits.append((int(i),int(j),debt))
    return hits


def inspect(model, state, loads):
    boxes = model.boxes(state)
    xy = (boxes[:,:2]+boxes[:,2:])/2
    board = model.scene.board
    paths, nets, masks, radii, gaps, ends = [], [], [], [], [], []
    transitions = Counter()
    for net in sorted(model.nets):
        nc = board.rules.netclasses.get(board.nets[net].netclass) if net in board.nets else None
        width = max(model.scene.width, (nc.track_width if nc else None) or 0.)
        for i,j in tree(model.nets[net],xy):
            mask = model.faces[i]&model.faces[j]
            if not mask:
                transitions[net] += 1
                continue
            paths.append(sh.LineString([xy[i],xy[j]]))
            nets.append(net)
            masks.append(mask)
            radii.append(width/2)
            gaps.append(_clearance(board,net))
            ends.append((i,j))
    count = len(paths)
    paths.extend(sh.box(*boxes.T))
    nets.extend(model.net)
    masks.extend(model.faces)
    radii.extend([0.]*len(boxes))
    gaps.extend(model.pad_gaps)
    hits = conflicts(paths,nets,masks,radii,gaps,count)
    # Choose the less constrained face for a plated pair. A same-face
    # conflict is counted once. Do not infer another layer is usable.
    costs = Counter()
    for i,j,d in hits:
        for side in (1,2):
            if masks[i]&masks[j]&side:
                costs[i,side] += d
                if j<count:
                    costs[j,side] += d
    for i in range(count):
        if masks[i]==3:
            masks[i] = 1 if costs[i,1]<=costs[i,2] else 2
    hits = [(i,j,d) for i,j,d in hits if masks[i]&masks[j]]
    def paths_in(i,j):
        return {nets[i],nets[j]} if j<count else {nets[i]}
    def detail(hit):
        i,j,d = hit
        a,b = ends[i]
        return dict(net=nets[i],pins=[model.pin[a],model.pin[b]],
                    face="F.Cu" if masks[i]==1 else "B.Cu",
                    competing_net=nets[j],obstacle="trace" if j<count else "pad/drill",
                    blocker=None if j<count else model.pin[j-count],shortfall_mm=d)
    return dict(exit_conflict_mm=fsum(d for i,j,d in hits),
                loaded_exit_mm=fsum(d for i,j,d in hits if paths_in(i,j)&loads.keys()),
                sensitive_exit_mm=fsum(d for i,j,d in hits if paths_in(i,j)&model.sensitive),
                transitions=sum(transitions.values())), dict(
                    projected_edges=count,unassigned_transitions=dict(transitions),
                    conflicts=len(hits),examples=[detail(h) for h in sorted(hits,key=lambda h:-h[2])[:5]])


def plan(rows, tried=()):
    """Choose a routing experiment. A lower shortfall never authorizes an edit."""
    control = rows[0]
    independent = next((r for r in rows if r["kind"]=="automatic" or "automatic" in r.get("also",[])
                        or "automatic" in r.get("concepts",[])),None)
    names = ("loaded_exit_mm","sensitive_exit_mm","exit_conflict_mm","transitions")
    def vector(r):
        return tuple(r["estimates"][k] for k in names)
    def better(a,b):
        return all(x<=y for x,y in zip(vector(a),vector(b))) and vector(a)!=vector(b)
    fresh = [a for a in rows if a["id"] not in tried]
    front = [a for a in fresh if not any(better(b,a) for b in fresh)]
    suggested = min(front,key=lambda r:(vector(r)[2],vector(r),r is not control),default=None)
    # Retain a feasible sketch even if a projection prefers a congested alternative.
    reserve = [control,suggested,independent,*front,*fresh]
    route_order = list(dict.fromkeys(r["id"] for r in reserve if r and r["id"] not in tried))
    result = dict(control=control["id"],independent=independent and independent["id"],
                route_order=route_order,
                suggested=suggested and suggested["id"],alternatives=[r["id"] for r in front],
                scope="Straight tree and pad-box conflicts on outer layers at class widths. "
                      "Planes also count as tree demand. Detours, refill, internal layers, vias and "
                      "simultaneous face choices need actual routing. Keep the original.")
    if all("route_trials" in r.get("routing",{}) for r in rows):
        from .trial_place import order
        return order(result,rows,tried)
    return result
