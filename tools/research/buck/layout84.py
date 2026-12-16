# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Free placement and two-layer tree routing for the M7 control, in mm."""
from collections import defaultdict
from dataclasses import dataclass, replace
from hashlib import sha256
from heapq import heappop, heappush
from itertools import combinations
from random import Random
from layout83 import Board, WIDTHS
from geometry7 import PADS

DIR = ((1,0),(-1,0),(0,1),(0,-1))
GRID = [(x,y) for x in range(-2,15) for y in range(-3,12)]


@dataclass(frozen=True)
class Routed(Board):
    vias: tuple

    def render(self):
        prefix = Board(self.sites,(),()).render()[:-2]
        lines = []
        for (a,b,n,l),w in zip(self.traces,self.widths,strict=True):
            layer = ('F.Cu','B.Cu')[l]
            lines.append(f'  (segment (start {a[0]} {a[1]}) (end {b[0]} {b[1]}) (width {w}) (layer "{layer}") (net {n}))')
        for x,y,n in self.vias:
            lines.append(f'  (via (at {x} {y}) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net {n}))')
        return prefix+'\n'.join(lines+[')',''])

    def area(self):
        from shapely import union_all
        from shapely.geometry import Point,LineString
        # Sum projected metal separately per foil. Remove drilled holes.
        result = 0
        for layer in (0,1):
            shapes = [Point(x,y).buffer(.3) for x,y,_ in self.vias]
            if not layer:
                shapes.extend(Point(x,y).buffer(.4,cap_style='square')
                              for x,y,_,_ in pins(self.sites))
            shapes.extend(LineString([a,b]).buffer(w/2) for (a,b,_,l),w in
                          zip(self.traces,self.widths,strict=True) if layer==l)
            result += union_all(shapes).area-len(self.vias)*Point(0,0).buffer(.15).area
        return result


def pins(sites):
    for ref,(x,y,dx,dy) in sites.items():
        for i,n in enumerate(PADS[ref][2]):
            yield x+i*dx,y+i*dy,n,f'{ref}.{i+1}'


def place(rng):
    occupied = set()
    sites = {}
    for ref in ['U1','L1']+rng.sample([r for r in PADS if r not in ('U1','L1')],10):
        pitch = 1 if ref in ('J3','J4') else 2
        for _ in range(200):
            x,y = rng.choice(GRID)
            u,v = rng.choice(DIR)
            body = {(x+i*u,y+i*v) for i in range(pitch*(len(PADS[ref][2])-1)+1)}
            if body.isdisjoint(occupied) and body.issubset(GRID):
                occupied.update(body)
                step = 1.5 if ref=='L1' else pitch
                sites[ref] = x,y,u*step,v*step
                break
        else:
            raise ValueError('placement')
    return sites


def connect(tree,targets,blocked,no_drill,cost):
    """Multi-source shortest path with bend and layer-change penalties."""
    queue,prev = [],{}
    for p in sorted(tree):
        heappush(queue,(0,p,0,None))
    while queue:
        dist,p,d,parent = heappop(queue)
        if (p,d) in prev:
            continue
        prev[p,d] = parent
        if p in targets:
            path = []
            state = p,d
            while state:
                path.append(state[0])
                state = prev[state]
            return path
        x,y,l = p
        for u,v in DIR+((0,0),):
            k = 1 if u else 2 if v else 3
            q = x+u,y+v,l^(k==3)
            if (q in blocked or q in tree or (q,k) in prev or
                    not (-2<=q[0]<=14 and -3<=q[1]<=11)):
                continue
            if k==3 and (x,y) in no_drill:
                continue
            step = cost if k==3 else 10+(6 if d and d!=k else 0)
            heappush(queue,(dist+step,q,k,(p,d)))
    raise ValueError('unrouted')


def route(sites,rng):
    # L1.2 escapes outward by half a cell. Reserve the inside cell on F.Cu.
    pads = defaultdict(dict)
    blocked = set()
    for x,y,n,name in pins(sites):
        if name=='L1.2':
            _,_,dx,dy = sites['L1']
            u,v = int(dx),int(dy)
            blocked.add((int(x-u*.5),int(y-v*.5),0))
            stub = (x,y),(int(x+u*.5),int(y+v*.5)),n,0
            x,y = stub[1]
        pads[n][x,y,0] = name
        blocked.add((x,y,0))
    no_drill = {p[:2] for p in blocked}
    traces,vias,cuts = [stub],[],[]
    for n in rng.sample(sorted(pads),len(pads)):
        labels = pads[n]
        # The half-cell escape is an edge even when its grid endpoint
        # becomes a junction. Its physical pad is always a leaf.
        if n==stub[2]:
            cuts.append(min(('L1.2',),tuple(sorted(set(labels.values())-{'L1.2'}))))
        todo = set(labels)
        blocked.difference_update(todo)
        tree = {rng.choice(sorted(todo))}
        graph = defaultdict(set)
        penalty = rng.choice([55,95,170])
        while todo-tree:
            path = connect(tree,todo-tree,blocked,no_drill,penalty)
            for a,b in zip(path,path[1:]):
                graph[a].add(b)
                graph[b].add(a)
                if a[2]!=b[2]:
                    vias.append((*a[:2],n))
            tree.update(path)
        blocked.update(tree)
        # Bipartitions induced by cutting each edge identify a pin-labelled
        # tree after suppressing all unlabelled degree-two nodes (even vias).
        def walk(p,parent=None):
            below = {labels[p]} if p in labels else set()
            for q in sorted(graph[p]-{parent}):
                below.update(walk(q,p))
            if parent and n<6:
                other = set(labels.values())-below
                cuts.append(min(tuple(sorted(below)),tuple(sorted(other))))
            return below
        if walk(min(tree))!=set(labels.values()):
            raise ArithmeticError('disconnected tree')
        for a in sorted(tree):
            for b in sorted(graph[a]):
                if a>b or a[2]!=b[2]:
                    continue
                # Emit each straight run once, split at pads and branches.
                delta = tuple(y-x for x,y in zip(a,b))
                def interior(p):
                    return p not in labels and len(graph[p])==2
                if interior(a) and tuple(x-d for x,d in zip(a,delta)) in graph[a]:
                    continue
                while interior(b):
                    q = tuple(x+d for x,d in zip(b,delta))
                    if q not in graph[b]:
                        break
                    b = q
                traces.append((a[:2],b[:2],n,a[2]))
    widths = tuple(rng.choice(WIDTHS) for _ in traces)
    return Routed(sites,tuple(traces),widths,tuple(vias)),sorted(set(cuts))


def signature(obj):
    return sha256(repr(obj).encode()).hexdigest()


def placement(sites):
    # Ignore reference swaps, reflections, translations and rotations.
    centers = [(x+dx*(len(PADS[r][2])-1)/2,y+dy*(len(PADS[r][2])-1)/2)
               for r,(x,y,dx,dy) in sites.items() if r not in ('J3','J4')]
    return signature(sorted((x-u)**2+(y-v)**2 for (x,y),(u,v) in combinations(centers,2)))


def family(seed):
    rng = Random(840000+seed)
    board,cuts = route(place(rng),rng)
    i = rng.choice([j for j,(_,_,n,_) in enumerate(board.traces) if j and n<6])
    w = list(board.widths)
    w[i] = rng.choice([a for a in WIDTHS if abs(a-w[i])>=.2])
    return [board,replace(board,widths=tuple(w))],cuts,i
