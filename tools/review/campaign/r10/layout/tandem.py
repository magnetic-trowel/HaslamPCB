# SPDX-License-Identifier: GPL-3.0-or-later
"""Ablate trace-only ordering, paired returns and legal one-axis translation.

This developer experiment consumes an existing unreserved pilot placement.
It reads no post-route outcomes. Always reroute the result on a copy and
retain the original. Pre-route non-regression says nothing about actual
copper, loop area, pickup, stability or temperature.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from functools import lru_cache
import itertools
import json
import math
from pathlib import Path
import random
from time import perf_counter

from haslam.review.dc import Snapshot
from haslam.review.layout_cost import Geometry
from haslam.review.layout_roles import Roles
from haslam.review.layout_search import Search
from haslam.review.settle import _Scene, _Score, _paths
from lane import leq, refine
from pilot import read, verify
from sheet import transfer


def tree(coords):
    """Independent, small-net Kruskal control. Keep unexcited taps as vertices."""
    names = sorted(coords)
    groups = {a:a for a in names}
    edges = defaultdict(dict)
    def length(a,b):
        x,y = coords[a]
        u,v = coords[b]
        lo,hi = sorted((abs(x-u),abs(y-v)))
        return hi+(math.sqrt(2.)-1.)*lo
    for distance,a,b in sorted((length(a,b),a,b) for a,b in itertools.combinations(names,2)):
        if groups[a]==groups[b]:
            continue
        old,new = groups[b],groups[a]
        for k in names:
            if groups[k]==old:
                groups[k] = new
        edges[a][b] = edges[b][a] = distance
    return edges


def path(edges,a,b):
    queue = [a]
    parent = {a:None}
    for n in queue:
        if n==b:
            points = [b]
            while points[-1]!=a:
                points.append(parent[points[-1]])
            return points[::-1]
        for neighbor in edges[n]:
            if neighbor not in parent:
                parent[neighbor] = n
                queue.append(neighbor)
    raise ValueError("missing terminal on the hypothetical tree")


def trace_cost(edges,loads,width):
    """Compute the squared current crossing each tree cut exactly once."""
    if not edges or width<=0:
        raise ValueError("a trace tree needs at least two terminals and a width")
    queue = [min(edges)]
    parent = {}
    current = {n:loads.get(n,0.) for n in edges}
    for n in queue:
        for p in edges[n]:
            if p!=parent.get(n):
                queue.append(p)
                parent[p] = n
    loss = 0.
    for n in reversed(queue[1:]):
        p = parent[n]
        current[p] += current[n]
        loss += current[n]**2*edges[n][p]/width
    return loss


def fan(points):
    x = sum(p[0] for p in points)/len(points)
    y = sum(p[1] for p in points)/len(points)
    return sum(abs((a-x)*(v-y)-(u-x)*(b-y)) for (a,b),(u,v) in
               zip(points,points[1:]+points[:1]))/2


class Experiment:
    def __init__(self, placed, prompt, checks, intent=None):
        self.s = placed
        board = placed.board
        if board.tracks or board.vias or board.copper or placed.saved.artwork:
            raise ValueError("expected an unrouted placement")
        held = prompt["held"]
        names = sorted({f.ref for f in board.footprints}-set(held))
        roles = Roles(placed,intent,names) if intent else None
        if roles and roles.blocked:
            raise ValueError("held geometry conflicts with the interface")
        self.roles = roles if roles and roles.check else None
        self.scene = _Scene(board,names,set(held),set(),specified_plugs=roles.plugs if roles else ())
        self.seed = prompt["request"]["seed"]
        self.loads = prompt["request"]["loads"]
        self.loops = list(checks.get("loops",{}).values())
        self.legs = [loop.get(k,[]) for loop in self.loops for k in ("drive","receiver")]
        pairs,owners = _paths(board,self.loads,[leg for group in self.legs for leg in group])
        score = _Score(self.scene,pairs,owners)
        self.m = model = Geometry(score,set(prompt["compact_nets"]),set(prompt["sensitive_nets"]),[])
        self.active = sorted(set(self.loads) | {n for group in self.legs for n,_,_ in group})
        self.idx = {n:{model.pin[i]:i for i in model.nets[n]} for n in self.active}
        if any(len(model.nets[n])!=len(self.idx[n]) for n in self.active):
            raise ValueError("ambiguous terminal geometry")
        self.probe = defaultdict(list)
        for i,group in enumerate(self.legs):
            for net,a,b in group:
                self.probe[net].append((i,a,b))
        self.area = {net:{n:g.area for n,g,_ in entries} for net,entries in placed.pads.items()}
        self.search = Search(model,self.seed,self.roles)
        self.cached = lru_cache(4096)(self._net)

    def legal(self,state):
        return not (self.scene.check(self.s,state) or self.roles and self.roles.issues(state))

    def _net(self,net,points):
        # A cached entry includes all terminal positions on one net. Other
        # nets can move without invalidating it. Access is rechecked later.
        coords = dict(zip(self.idx[net],points))
        probed = self.probe[net]
        lengths = [0. for _ in self.legs]
        mutual = [0. for _ in self.loops]
        if net in self.m.planes:
            for i,a,b in probed:
                lengths[i] += math.dist(coords[a],coords[b])
                if i%2:
                    continue
                for j,c,d in probed:
                    if j==i+1:
                        pts = [(*coords[q],self.area[net][q]) for q in (a,b,c,d)]
                        mutual[i//2] += transfer(*pts,self.scene.bounds)
            return 0.,lengths,mutual
        edges = tree(coords)
        width = self.m.score.rules[net][1]
        loss = trace_cost(edges,self.loads.get(net,{}),width)
        flow = [defaultdict(float) for _ in self.legs]
        for i,a,b in probed:
            pins = path(edges,a,b)
            for p,q in zip(pins,pins[1:]):
                lengths[i] += math.dist(coords[p],coords[q])
                flow[i][tuple(sorted((p,q)))] += 1 if p<q else -1
        for k in range(len(self.loops)):
            drive,receive = flow[2*k:2*k+2]
            mutual[k] = sum(edges[p][q]*drive[p,q]*receive[p,q]/width
                            for p,q in drive.keys()&receive.keys())
        return loss,lengths,mutual

    def measures(self,state):
        boxes = self.m.boxes(state)
        pos = [tuple(map(float,p)) for p in (boxes[:,:2]+boxes[:,2:])/2]
        costs = [self.cached(net,tuple(pos[i] for i in self.idx[net].values())) for net in self.active]
        rows = dict(feed=math.fsum(c[0] for c in costs))
        for i,group in enumerate(self.legs):
            if group:
                points = [pos[self.idx[net][n]] for net,a,b in group for n in (a,b)]
                rows[("drive" if i%2==0 else "receive")+str(i//2)] = math.fsum(c[1][i] for c in costs)
                rows["area"+str(i)] = fan(points)
        for i in range(len(self.loops)):
            rows["shared"+str(i)] = abs(math.fsum(c[2][i] for c in costs))
        return rows

    def safeguards(self,state):
        r = self.m.measures(state)
        row = {k:r[k] for k in ("direct_obstruction_mm","sensitive_exposure_mm","compact_span_mm")
               if r.get(k) is not None}
        row["blocked"] = sum(int((~free).sum()) for _,_,_,free in
                             self.m._access(self.m.boxes(state)[None,:,:]))
        return row

    def challenge(self,policy):
        state = dict(self.scene.origin)
        if not self.legal(state):
            raise ValueError("the seed must pass the same geometry checks")
        initial = best = self.measures(state)
        original = guard = self.safeguards(state)
        axes = ["feed"] if policy=="feed" else [
            k for k in initial if not k.startswith("area") or policy=="protected"]
        order = list(self.scene.names)
        random.Random(self.seed).shuffle(order)
        count = accepted = 0
        for sequence in (order,order[::-1]):
            for n in sequence:
                options = []
                for pose in self.search._poses(n,state,set(state)-{n}):
                    if pose==state[n]:
                        continue
                    proposed = {**state,n:pose}
                    count += 1
                    row = self.measures(proposed)
                    if not all(leq(row[k],best[k]) for k in axes):
                        continue
                    if not any(not leq(best[k],row[k]) for k in axes):
                        continue
                    ratios = [row[k]/best[k] for k in axes if best[k]]
                    options.append(((math.prod(ratios),max(ratios,default=0.)),proposed,row))
                for _,test,row in sorted(options,key=lambda o:o[0]):
                    revised = self.safeguards(test)
                    if policy=="protected" and not all(leq(revised[k],v) for k,v in original.items()):
                        continue
                    if self.legal(test):
                        accepted += 1
                        state,best,guard = test,row,revised
                        break
        if policy=="lane":
            state,attempts,moves = refine(self,state,initial)
            count += attempts
            accepted += moves
            best,guard = self.measures(state),self.safeguards(state)
        return dict(policy=policy,requested=state,before=initial,after=best,
                    initial=original,final=guard,attempted=count,steps=accepted,
                    scope="Pre-route trial. Feed in A² squares, ideal rectangular plane transfer in squares, "
                          "leg spans in mm, unsigned pad fans in mm². Keep the original and verify both.")


def generate(folder,policy):
    start = Snapshot(folder/"start.kicad_pcb")
    placed = Snapshot(folder/"placed.kicad_pcb")
    plan = read(folder/"plan.json")
    decision = read(folder/"decision.json")
    if plan["board_sha256"]!=start.saved.board_sha256 or decision not in plan["alternatives"]:
        raise ValueError("changed inputs or proposal")
    verify(start,placed,decision["place"])
    intent = read(folder/"intent.json") if (folder/"intent.json").exists() else None
    return Experiment(placed,plan,read(folder/"checks.json"),intent).challenge(policy)


if __name__=="__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input",type=Path)
    ap.add_argument("policy",choices=("feed","joint","protected","lane"))
    ap.add_argument("output",type=Path)
    args = ap.parse_args()
    start = perf_counter()
    result = generate(args.input,args.policy)
    result["seconds"] = perf_counter()-start
    with args.output.open("x",encoding="utf-8") as f:
        json.dump(result,f,sort_keys=True,allow_nan=False,indent=2)
