# SPDX-License-Identifier: GPL-3.0-or-later
"""Temporary, mutually spaced centerlines for comparing *placements*.

Route a small family of full-width paths through the transformed copper
polygons. Try a local escape on terminals with no accepted incident wire.
All geometry is disposable. An omitted path has no bearing on DRC.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass
from math import dist, fsum, hypot

import numpy as np
import shapely as sh

from .access_guard import regions
from .exit_capacity import tree
from .layout_links import _paths
from .probe import _clearance

_FACES = ("F.Cu", "B.Cu")
_RAYS = ((1,0), (0,1), (-1,0), (0,-1), (1,1), (-1,1), (-1,-1), (1,-1))


@dataclass(frozen=True)
class Stroke:
    request: tuple
    net: str
    face: str
    width: float
    gap: float
    points: tuple


def _collisions(paths, shapes, nets, sides, radii, gaps):
    """Round swept traces versus pads, cuts, drills, or each other.

    Same-net overlaps are permitted. A track keepout forbids intersecting
    copper. A hole always uses the board hole-to-copper distance.
    """
    if not len(paths) or not len(shapes):
        return
    tree = sh.STRtree(shapes)
    radii, gaps = np.asarray(radii), np.asarray(gaps)
    layers, nets = np.asarray(sides), np.asarray(nets, object)
    fixed_gap = (layers=="*") | np.array([n is None for n in nets])
    # Bound the number of queries in each vectorized predicate batch.
    for start in range(0, len(paths), 256):
        batch = paths[start:start+256]
        layer = np.array([p.face for p in batch])
        net = np.array([p.net for p in batch], object)
        gap = np.array([p.gap for p in batch])
        radius = np.array([p.width/2 for p in batch])
        lines = np.array([sh.LineString(p.points) for p in batch], object)
        a,b = tree.query(lines, predicate="dwithin",
                         distance=radius+radii.max()+np.maximum(gaps.max(),gap))
        use = (nets[b]!=net[a]) & ((layers[b]==layer[a]) | (layers[b]=="*"))
        a,b = a[use],b[use]
        clearance = np.where(fixed_gap[b],
                             gaps[b], np.maximum(gap[a],gaps[b]))
        distances = sh.distance(lines[a], tree.geometries[b])
        hit = distances < radius[a]+radii[b]+clearance
        for i,j in zip(a[hit],b[hit]):
            yield start+int(i),int(j)


def _eligible(paths, objects, outline, edge, blockers):
    """Keep stroke centers and their full round caps inside the outline."""
    if not paths:
        return []
    lines = np.array([sh.LineString(p.points) for p in paths], object)
    margin = np.array([p.width/2+edge for p in paths])
    ok = sh.covers(outline, lines) & (sh.distance(outline.boundary, lines)>=margin)
    for i in np.flatnonzero(~ok):
        blockers[paths[i].request]["board edge"] += 1
    if objects:
        layers,nets,pins,geoms,gaps = zip(*objects)
        for i,j in _collisions(paths,geoms,nets,layers,np.zeros(len(geoms)),gaps):
            ok[i] = False
            blockers[paths[i].request][pins[j] or "keepout or fixed copper"] += 1
    return [p for p,clear in zip(paths,ok) if clear]


def _assign(paths, important, blockers, uncovered=None):
    """Find a feasible independent set by scarce choices then local exchanges."""
    if not paths:
        return []
    choices = defaultdict(list)
    conflicts = [set() for p in paths]
    lines = [sh.LineString(p.points) for p in paths]
    for i,p in enumerate(paths):
        choices[p.request].append(i)
    for i,j in _collisions(paths,lines,[p.net for p in paths],[p.face for p in paths],
                           [p.width/2 for p in paths],[p.gap for p in paths]):
        if i<j:
            conflicts[i].add(j)
            conflicts[j].add(i)
    lengths = sh.length(lines)
    def rank(i):
        return len(conflicts[i]),uncovered(paths[i]) if uncovered else 0.,lengths[i],len(paths[i].points),i
    for group in choices.values():
        group.sort(key=rank)
    ordered = sorted(choices, key=lambda k:(len(choices[k]),paths[choices[k][0]].net not in important,
                                             min(lengths[i] for i in choices[k]),k))
    chosen = set()
    missing = []
    for k in ordered:
        q = next((i for i in choices[k] if chosen.isdisjoint(conflicts[i])), None)
        if q is None:
            missing.append(k)
        else:
            chosen.add(q)
    for k in missing:
        for i in choices[k]:
            taken = chosen & conflicts[i]
            trial = (chosen - taken) | {i}
            for j in sorted(taken):
                alt = next((v for v in choices[paths[j].request] if trial.isdisjoint(conflicts[v])), None)
                if alt is None:
                    break
                trial.add(alt)
            else:
                chosen = trial
                break
        else:
            for i in choices[k]:
                for j in sorted(chosen & conflicts[i]):
                    blockers[k]["trial track on "+paths[j].net] += 1
    return [paths[i] for i in sorted(chosen)]


def _spokes(g, origin, pitch):
    """Go beyond the land by one trace pitch, sampling eight local exits."""
    l,t,r,b = g.bounds
    x,y = origin
    for dx,dy in _RAYS:
        distances = []
        if dx:
            distances.append(r-x if dx>0 else x-l)
        if dy:
            distances.append(b-y if dy>0 else y-t)
        reach = min(distances)+pitch/hypot(dx,dy)
        yield origin,(x+reach*dx,y+reach*dy)


def _point(g):
    p = g.centroid
    if not g.covers(p):
        p = g.representative_point()
    return p.x,p.y


def _inventory(scene, state, intent):
    objects, lands = [], defaultdict(dict)
    for _,face,net,pin,g,clearance in scene.contacts(state):
        if face not in (*_FACES,"*") or g.is_empty:
            continue
        objects.append((face,net,pin,g,clearance))
        if face in _FACES and net and pin:
            pt = _point(g)
            # Merge opposite lands only for co-located contacts. Repeated
            # pad numbers at different locations remain separate demands.
            key = net,pin,pt
            lands[key][face] = g
    for face, exclusions in regions(intent).items():
        objects.extend((face,None,name,g,0.) for name,g in exclusions)
    return objects, lands


def route(scene, state, loads, sensitive, planes, intent=None, inner=None):
    """Try actual centerlines on the exposed faces. Return the evidence separately."""
    board = scene.board
    objects, lands = _inventory(scene,state,intent)
    from .plane_paths import gap as plane_gap,detours
    domains={}
    def exposed(path):
        if path.net not in inner.reference or len(path.request)<2:
            return 0.
        key=path.face,path.net
        if key not in domains:
            domains[key]=inner.projected(*key,objects)
        return plane_gap(sh.LineString(path.points),domains[key])
    pins = sorted(lands)
    xy = np.asarray([p[2] for p in pins])
    outline = sh.union_all(board.outline)
    sh.prepare(outline)
    by_net = defaultdict(list)
    for i,(net,_,_) in enumerate(pins):
        by_net[net].append(i)
    required, paths, rules, active, missing = {}, [], {}, set(), set()
    important = set(loads)|set(sensitive)
    for net, ids in by_net.items():
        if len(ids)<2:
            continue
        nc = board.rules.netclasses.get(board.nets[net].netclass) if net in board.nets else None
        width = max(scene.width,(nc.track_width if nc else None) or 0.)
        if width<=0:
            missing.add(net)
            continue
        gap = _clearance(board,net)
        rules[net] = width,gap
        active.update(ids)
        if net in planes:
            # Do not force a one-dimensional tree through a potential pour.
            # Still need room for an escape on a pad with no filled access.
            continue
        for i,j in tree(ids,xy):
            a,b = pins[i],pins[j]
            required[i,j] = dist(a[2],b[2])
            for face in _FACES:
                if face in lands[a] and face in lands[b]:
                    options=dict.fromkeys(_paths(a[2],b[2]))
                    if inner and net in inner.reference:
                        if (face,net) not in domains:
                            domains[face,net]=inner.projected(face,net,objects)
                        options.update(dict.fromkeys(detours(a[2],b[2],width,domains[face,net])))
                    for points in options:
                        paths.append(Stroke((i,j),net,face,width,gap,points))
    blockers = defaultdict(Counter)
    def trial(paths):
        viable = _eligible(paths,objects,outline,scene.edge,blockers)
        return _assign(viable,important,blockers,exposed if inner else None)
    wires = trial(paths)
    done = {p.request for p in wires}
    unresolved = required.keys()-done
    paths = []
    # Wire obstacles carry their own radii. Test separately to avoid
    # polygonizing a round swept outline or losing class-specific gaps.
    need = active-{i for w in wires for i in w.request}
    for i in sorted(need):
        net,pin,pt = a = pins[i]
        width,gap = rules[net]
        for face,g in sorted(lands[a].items()):
            for points in _spokes(g,pt,width+gap):
                paths.append(Stroke((i,),net,face,width,gap,points))
    clashes = set()
    if wires:
        for i,j in _collisions(paths,[sh.LineString(w.points) for w in wires],
                                [w.net for w in wires],[w.face for w in wires],
                                [w.width/2 for w in wires],[w.gap for w in wires]):
            clashes.add(i)
            blockers[paths[i].request]["trial track on "+wires[j].net] += 1
    spokes = trial([p for i,p in enumerate(paths) if i not in clashes])
    trapped = need-{p.request[0] for p in spokes}
    def blocked(k):
        net = pins[k[0]][0]
        count = blockers[k]
        return dict(net=net,pins=[pins[i][1] for i in k],
                    obstacle=min(count,key=lambda n:(-count[n],n)) if count else "no common face")
    order = sorted([(i,) for i in trapped]+list(unresolved),
                   key=lambda k:(len(k),pins[k[0]][0] not in important,-required.get(k,0),k))
    uncovered = fsum(required[k] for k in sorted(unresolved))
    relevant = [k for k in unresolved if pins[k[0]][0] in important]
    metrics = dict(unescaped_pads=len(trapped),unrouted_branches=len(unresolved),
                   unrouted_span_mm=uncovered,unrouted_priority=len(relevant))
    summary = dict(pads=len(active),escape_only=len(spokes),unescaped=len(trapped),
                   branches=len(required),joined=len(wires),missing_width=sorted(missing),
                   plane_nets=sorted(set(rules)&set(planes)),blockers=[blocked(k) for k in order[:3]])
    if inner and inner.reference:
        paired=[p for p in wires if p.net in inner.reference]
        summary["reference_trials"]=len(paired)
        if paired:
            metrics["trial_return_gap_mm"]=fsum(exposed(p) for p in paired)
    return metrics,summary,wires+spokes,pins
