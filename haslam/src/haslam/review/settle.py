# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Propose a realizable floorplan and electrically distinct alternatives.

Resolve simultaneous requests by projecting onto sets of relative position
constraints. Rectangles generate candidates. Polygon tests veto candidates.
Only the host's routed, refilled measurements can establish improvement.
"""
from .anchors import mounting
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import count
import math

import shapely as sh
from shapely.affinity import translate

from haslam.board.geom import track_line
from haslam.board.transform import place_geom
from haslam.place.legalize import hole_shape, pad_shape
from .intent import approach
from .pad_edges import annotate_fixed
from .placement import _extent, _front, _with_corrections, project
from .probe import _clearance
from .summary import digest

# Account for final snapping to KiCad's integer nanometres.
_SNAP = 2e-6


def _number(x):
    return type(x) in (int, float) and math.isfinite(x)


def _bound(g, halo=0.):
    a, b, c, d = g.bounds
    return a-halo, b-halo, c+halo, d+halo


def _box(x, y, bounds):
    a, b, c, d = bounds
    return x+a, y+b, x+c, y+d


def _meet(a, b):
    return a[2] > b[0] and b[2] > a[0] and a[3] > b[1] and b[3] > a[1]


def _bounds(boxes):
    x, y, xx, yy = zip(*boxes)
    return min(x), min(y), max(xx), max(yy)


def _axes(target, bounds, cuts):
    """Nearest translation under gap inequalities q[i] + d <= q[j].

    The fixed origin is vertex n. Propagate lower bounds to reject positive
    cycles and impossible edges. Then solve the Euclidean projection with an
    active forest. A tight tree translates as one piece. Its optimal step is
    the mean correction, zero when attached to the origin. An edge carries
    the summed gradient of its subtree, with sign determined by orientation.
    """
    n = len(target)
    eps = 1e-10
    if any(lo>hi for lo,hi in bounds):
        return None
    rows = list(cuts)
    x = [min(hi,max(lo,t)) for t,(lo,hi) in zip(target,bounds)]+[0.]
    if all(x[i]+d<=x[j]+eps for i,j,d in rows):
        return x[:-1]
    x = [lo for lo,_ in bounds]+[0.]
    high = [hi for _,hi in bounds]+[0.]
    for _ in range(n+1):
        changed = False
        for i,j,d in rows:
            lower = x[i]+d
            if lower > x[j]+eps:
                if lower>high[j]+eps:
                    return None
                x[j] = lower
                changed = True
        if not changed:
            break
    else:
        return None
    for i,(lo,hi) in enumerate(bounds):
        rows.extend(((n,i,lo),(i,n,-hi)))

    active = set()
    visited = set()
    while True:
        adj = [[] for _ in x]
        for k in sorted(active):
            i,j,_ = rows[k]
            adj[i].append((j,k))
            adj[j].append((i,k))
        direction = [0.]*len(x)
        parent = [None]*len(x)
        order = []
        for root in (n,*range(n)):
            if parent[root] is not None:
                continue
            parent[root] = (root,None)
            tree = [root]
            for i in tree:
                for j,k in adj[i]:
                    if parent[j] is None:
                        parent[j] = (i,k)
                        tree.append(j)
            if root!=n:
                step = math.fsum(target[i]-x[i] for i in tree)/len(tree)
                for i in tree:
                    direction[i] = step
            order.extend(tree[1:])

        # Move to the first blocking constraint. Only different trees
        # have relative velocity, so a new tight edge cannot form a cycle.
        fraction,blocker = 1.,None
        for k,(i,j,d) in enumerate(rows):
            speed = direction[i]-direction[j]
            if speed>eps:
                stop = (x[j]-x[i]-d)/speed
                if stop<fraction:
                    fraction,blocker = max(0.,stop),k
        x = [u+fraction*v for u,v in zip(x,direction)]
        if blocker is not None:
            active.add(blocker)
            continue

        # At the constrained optimum, release any edge that would require
        # negative contact force. Stable row order breaks degeneracies.
        gradient = [u-t for u,t in zip(x,target)]+[0.]
        release = []
        for i in reversed(order):
            j,k = parent[i]
            force = gradient[i] if rows[k][1]==i else -gradient[i]
            if force < -eps:
                release.append(k)
            gradient[j] += gradient[i]
        if not release:
            return x[:-1] if all(x[i]+d<=x[j]+1e-7 for i,j,d in rows) else None
        key = frozenset(active)
        if key in visited:
            return None
        visited.add(key)
        active.remove(min(release))


def _pack(poses, bounds, blocks, budget=96, active=None):
    """Explore four separation directions per clash. Locked items share one index."""
    n = len(poses)
    queue = []
    seen = set()
    serial = count()
    target = [[p[k] for p in poses] for k in (0, 1)]
    intervals = [[(b[k], b[k+2]) for b in bounds] for k in (0, 1)]

    def try_cuts(cuts):
        if cuts in seen:
            return
        seen.add(cuts)
        xy = [_axes(target[k], intervals[k], [c[1:] for c in sorted(cuts) if c[0]==k])
              for k in (0, 1)]
        if any(a is None for a in xy):
            return
        cost = sum((a-b)**2 for u, v in zip(target, xy) for a, b in zip(u, v))
        x, y = [a+[0.] for a in xy]
        # A requested neighbor may yield to an approaching conflict.
        # Leave unrelated neighbors in place when their true polygons pass
        # even if conservative rectangles happen to overlap.
        stationary = {n}
        if active is not None:
            stationary.update(i for i,pose in enumerate(poses) if i not in active and
                              x[i]==pose[0] and y[i]==pose[1])
        obstacles = defaultdict(list)
        collisions = 0
        worst = (0., ())
        lower = []
        for i, s, ko, g in blocks:
            a = _box(x[i], y[i], g)
            for j, lock, b, h in obstacles[s] if i!=n else ():
                if i == j or (ko and lock) or (i in stationary and j in stationary) or not _meet(a,b):
                    continue
                # Four half-spaces tangent to the configuration-space obstacle.
                choices = []
                gap = math.inf
                for k in (0,1):
                    choices.extend(((k,i,j,g[k+2]-h[k]+_SNAP),(k,j,i,h[k+2]-g[k]+_SNAP)))
                    gap = min(gap, a[k+2]-b[k], b[k+2]-a[k])
                collisions += 1
                need = gap*gap/(1 if j==n else 2)
                worst = max(worst, (need, tuple(choices)))
                lower.append((need, i, j))
            obstacles[s].append((i, ko, a, g))
        # Projecting onto any descendant adds at least the squared distance
        # from this projection to it. Sum disjoint pair bounds only, or a
        # single shift resolving two overlaps would be counted twice.
        remaining = 0.
        used = set()
        for need, i, j in sorted(lower,reverse=True):
            if i not in used and j not in used:
                used.add(i)
                if j!=n:
                    used.add(j)
                remaining += need
        queue.append((cost+remaining, collisions, next(serial), x, y, cuts, worst[1]))

    try_cuts(frozenset())
    best = None
    for _ in range(budget):
        if not queue:
            break
        if best is None:
            # Get a complete incumbent first. Then spend the rest on the
            # most promising lower bounds instead of abandoning all edits.
            top = min(queue,key=lambda r:(r[1],r[0],r[2]))
            queue.remove(top)
        else:
            # Bound pruning is independent of visit order. A bound shared
            # by many unresolved collisions is generally optimistic.
            queue = [r for r in queue if r[0]<best[0]]
            if not queue:
                break
            top = min(queue,key=lambda r:(r[0]*(1+r[1]),r[1],r[2]))
            queue.remove(top)
        value, collisions, _, x, y, cuts, options = top
        if not collisions:
            best = (value,[(round(x[i],6), round(y[i],6), p[2]) for i,p in enumerate(poses)])
            continue
        for option in options:
            try_cuts(cuts | {option})
    return None if best is None else best[1]


def _shape(f, angle, board, *, islands=False):
    """Local side envelopes, pad/hole shapes and keepouts at a given orientation."""
    faces = _extent(f,angle,holes=True)
    envelopes = [(s, False, _bound(g)) for s,g in faces.items()]
    limits = [g.bounds for g in faces.values()]
    lands = []
    for pad in f.pads:
        pin = f"{f.ref}.{pad.number}"
        clearance = max(_clearance(board,pad.net),pad.clearance)
        if pad.kind != "np_thru_hole":
            for layer in pad.layers:
                if not layer.endswith(".Cu"):
                    continue
                g = place_geom(pad_shape(pad,layer),0,0,angle,f.side)
                lands.append((layer, pad.net, pin, g, clearance))
                limits.append(_bound(g,board.rules.edge_clearance))
        h = hole_shape(pad)
        if h is not None:
            h = place_geom(h,0,0,angle,f.side)
            lands.append(("*", pad.net, pin, h, board.rules.hole_clearance))
    # Enlarge the rectangle only where a pad lacks a clearance allowance.
    for i, (s, _, box) in enumerate(envelopes):
        extra = [_bound(g,max(c,board.rules.clearance)/2+_SNAP)
                 for layer,_,_,g,c in lands if layer in ("*",s+".Cu")]
        envelopes[i] = (s,False,_bounds([box,*extra]))
    # During recovery keep disjoint land rows separate. Their enclosing
    # box would reserve empty space on the opposite face. Do not apply
    # a copper spacing margin to inert artwork. Actual land clearances
    # still go through the exact pair checks in _Scene.check.
    if islands:
        for side,geom in faces.items():
            pieces=sh.get_parts(geom)
            if len(pieces)>1:
                envelopes=[wall for wall in envelopes if wall[0]!=side]
                envelopes.extend((side,False,_bound(g,_SNAP)) for g in pieces)
    for k in board.keepouts:
        if not f.uuid or k.footprint != f.uuid:
            continue
        g = place_geom(translate(k.outline,-f.x,-f.y),0,0,angle-f.rot,"F")
        for layer in k.layers:
            if (k.pads or k.footprints) and layer in ("F.Cu","B.Cu"):
                envelopes.append((layer[0],True,_bound(g,_SNAP)))
            if k.tracks:
                lands.append((layer,None,None,g,0.))
    return envelopes, _bounds(limits) if limits else None, lands


class _Scene:
    def __init__(self, board, names, fixed, preserve, *, specified_plugs=(), islands=False):
        self.board = board
        self.names = names
        self.parts = {f.ref:f for f in board.footprints if f.ref in names}
        self.origin = {n:(f.x,f.y,f.rot%360) for n,f in self.parts.items()}
        self.shape = lru_cache(None)(lambda n,a:_shape(self.parts[n],a,board,islands=islands))
        outline = sh.union_all(board.outline)
        self.bounds = outline.bounds
        self.rectangular = outline.equals(sh.box(*self.bounds))
        self.blocks = []
        self.static = []
        self.reach = []
        self.preserve = preserve
        self.width = board.rules.track_min
        self.edge = board.rules.edge_clearance
        owners = {f.uuid for f in board.footprints if f.uuid}
        for f in board.footprints:
            if f.ref in names:
                continue
            boxes,_,lands = _shape(f,f.rot,board,islands=islands)
            self.blocks.extend((s,k,_box(f.x,f.y,g)) for s,k,g in boxes)
            self.static.extend((layer,net,pin,translate(g,f.x,f.y),c)
                               for layer,net,pin,g,c in lands)
            # Explicit insertion geometry supersedes a guessed nearest edge.
            if (mounting(f) or f.locked or f.ref in fixed) and f.ref not in specified_plugs:
                body = _extent(f,f.rot).get(f.side)
                area = approach(f,translate(body,f.x,f.y) if body is not None else None,self.bounds)
                if area is not None:
                    self.blocks.append((f.side,True,area.bounds))
                    self.reach.append((f.side,area))
        for k in board.keepouts:
            if k.footprint in owners:
                continue
            for layer in k.layers:
                if (k.pads or k.footprints) and layer in ("F.Cu","B.Cu"):
                    self.blocks.append((layer[0], True, _bound(k.outline,_SNAP)))
                if k.tracks:
                    self.static.append((layer,None,None,k.outline,0.))
        for t in board.tracks:
            if t.locked or t.net in preserve:
                self.static.append((t.layer,t.net,None,track_line(t).buffer(t.width/2),_clearance(board,t.net)))
        for v in board.vias:
            if v.locked or v.net in preserve:
                for layer in v.layers:
                    self.static.append((layer,v.net,None,sh.Point(v.x,v.y).buffer(v.size/2),_clearance(board,v.net)))
                self.static.append(("*",v.net,None,sh.Point(v.x,v.y).buffer(v.drill/2),board.rules.hole_clearance))

    def interval(self, n, angle):
        u,v,w,z = self.bounds
        a,b,c,d = self.shape(n,angle)[1]
        return u-a+_SNAP, v-b+_SNAP, w-c-_SNAP, z-d-_SNAP

    def blocks_of(self, n, pose):
        x,y,a = pose
        return [(s,k,_box(x,y,g)) for s,k,g in self.shape(n,a)[0]]

    def pack(self, target, moving):
        active = {i for i,n in enumerate(self.names) if n in moving}
        blocks = [(len(self.names),*r) for r in self.blocks]
        poses = [target[n] for n in self.names]
        bounds = []
        for i,n in enumerate(self.names):
            angle = target[n][2]
            blocks.extend((i,*r) for r in self.shape(n,angle)[0])
            bounds.append(self.interval(n,angle))
        joint = _pack(poses,bounds,blocks,active=active)
        if joint is not None:
            return {**target,**dict(zip(self.names,joint))}

    def contacts(self, state):
        for row in self.static:
            yield None,*row
        for n,(x,y,a) in state.items():
            for layer,net,pin,g,c in self.shape(n,a)[2]:
                yield n,layer,net,pin,translate(g,x,y),c

    def enclosed(self,state):
        """Sufficient, cheap certificate. Fall back to polygons on any doubt."""
        if not self.rectangular:
            return False
        blocks = list(self.blocks)
        for n,p in state.items():
            a,b,c,d = self.interval(n,p[2])
            if not (a<=p[0]<=c and b<=p[1]<=d):
                return False
            local = self.blocks_of(n,p)
            if any(s==z and not (k and v) and _meet(g,h)
                   for s,k,g in local for z,v,h in blocks):
                return False
            blocks.extend(local)
        return True

    def check(self, snapshot, state):
        # Reuse the single exact projection checker at zero radius. It tests
        # the real outline, holes and attached keepouts after every rotation.
        if not self.enclosed(state):
            result = project(snapshot,state,protected=self.preserve,radius_mm=0.)["projection"]
            if result["status"]=="rollback":
                return result["conflicts"]
        for n,(x,y,a) in state.items():
            if self.reach:
                bodies = _extent(self.parts[n],a,holes=True)
                if any(s in bodies and translate(bodies[s],x,y).intersection(g).area>1e-5
                       for s,g in self.reach):
                    return [dict(ref=n, reason="possible connector access conflict")]
        contacts = [r for r in self.contacts(state) if r[2] is not None]
        tree = sh.STRtree([r[4] for r in contacts])
        rules = self.board.rules
        radius = max([rules.hole_to_hole,*(r[5] for r in contacts)])
        for i,(n,layer,net,pin,g,c) in enumerate(contacts):
            if n is None:
                continue
            for j in sorted(tree.query(g,predicate="dwithin",distance=radius)):
                m,l,key,other,h,d = contacts[j]
                if m==n or (layer!=l and "*" not in (layer,l)):
                    continue
                if layer==l=="*":
                    gap=rules.hole_to_hole
                elif net and net==key:
                    continue
                elif "*" in (layer,l):
                    gap=rules.hole_clearance
                else:
                    gap=max(c,d)
                if g.intersects(h) or g.distance(h)+1e-9<gap:
                    from .fixed_copper import contact
                    return [dict(ref=n,**contact(pin,layer,g,other,l,h,gap))]
        return []

def _paths(board, loads, drive):
    """Pair sources and sinks proportionally for the ordering heuristic only."""
    owners = defaultdict(list)
    for f in board.footprints:
        for p in f.pads:
            if p.net:
                owners[p.net,f"{f.ref}.{p.number}"].append(f.ref)
    pairs = []
    if not isinstance(loads,dict) or not isinstance(drive,(list,tuple)):
        raise ValueError("supply loads by net and ordered drive legs")
    for net,inj in sorted(loads.items()):
        if (not net or not isinstance(net,str) or not isinstance(inj,dict)
                or not all(isinstance(k,str) and _number(v) for k,v in inj.items())):
            raise ValueError("expected terminal currents by net")
        total = sum(v for v in inj.values() if v>0)
        if not total or not math.isfinite(total) or not math.isclose(
                total,-sum(v for v in inj.values() if v<0),rel_tol=1e-10):
            raise ValueError("terminal currents must balance")
        pairs.extend((net,a,b,i*(-j/total)) for a,i in sorted(inj.items()) if i>0
                     for b,j in sorted(inj.items()) if j<0)
    for leg in drive:
        if (not isinstance(leg,(tuple,list)) or len(leg)!=3 or leg[1]==leg[2]
                or any(not isinstance(k,str) or not k for k in leg)):
            raise ValueError("expected drive legs [net,source,sink]")
        pairs.append((*leg,None))
    for net,a,b,_ in pairs:
        for pin in (a,b):
            if len(owners[net,pin])!=1:
                raise ValueError(f"unknown or ambiguous terminal {pin} on {net}")
    return pairs,{k:v[0] for k,v in owners.items() if len(v)==1}


def _center(box):
    a,b,c,d=box
    return ((a+c)/2,(b+d)/2)


def _channel(source, sink, obstacles, clearance, pitch, bounds=None):
    """Slice a direct tapered corridor at obstacle events in projected coordinates.

    Integrate sheet squares on the two independent sides. An obstruction can
    leave space on just one side. Mark any blocked distance separately.
    """
    x,y = _center(source)
    u,v = _center(sink)
    length = math.hypot(u-x,v-y)
    if length<1e-10:
        return 0.,0.,0.
    dx,dy = (u-x)/length,(v-y)/length
    def local(r):
        a,b,c,d = r
        w,h = (c-a)/2,(d-b)/2
        px,py = a+w-x,b+h-y
        z,t = dx*px+dy*py,dx*py-dy*px
        return z,t,abs(dx)*w+abs(dy)*h,abs(dx)*h+abs(dy)*w
    def radius(box,x,y):
        a,b,c,d = box
        return min((c-a)/abs(x) if x else math.inf,
                   (d-b)/abs(y) if y else math.inf)/2
    lo = radius(source,dx,dy)
    exit_length = radius(sink,dx,dy)
    w0,w1 = [radius(r,dy,dx) for r in (source,sink)]
    hi = length-exit_length
    if lo>=hi:
        return 0.,0.,length
    narrow = pitch or min(w0,w1)*2
    # Linear half widths are clipped independently. Rectangular board edges
    # have exact linear bounds along a diagonal too. Using obstacle boxes
    # for edges would incorrectly mark many diagonal routes as blocked.
    breaks = {lo,hi}
    limits = []
    for side in (-1,1):
        caps = [(w0-lo,1.),(w1+hi,-1.)]
        if bounds:
            a,b,c,d = bounds
            for normal,slope,pos,low,high in ((-dy*side,dx,x,a,c),(dx*side,dy,y,b,d)):
                if abs(normal)>1e-12:
                    caps.append((((high if normal>0 else low)-pos)/normal,-slope/normal))
        for k,(a,b) in enumerate(caps):
            for c,d in caps[:k]:
                if b!=d:
                    cross = (c-a)/(b-d)
                    if lo<cross<hi:
                        breaks.add(cross)
        limits.append(caps)
    events = []
    for box,gap in obstacles:
        z,t,l,w = local(box)
        extra = max(gap,clearance)
        a,b = max(lo,z-l-extra),min(hi,z+l+extra)
        if b<=a or abs(t)-w-extra>max(w0,w1)+(hi-lo)/2:
            continue
        breaks.update((a,b))
        events.append((a,b,t-w-extra,t+w+extra))
    blocked = squares = 0.
    previous = lo
    for z in sorted(breaks):
        if z<=previous:
            continue
        center = (z+previous)/2
        left = right = math.inf
        obstruction = False
        for a,b,c,d in events:
            if not a<center<b:
                continue
            if c>=0:
                right = min(right,c)
            elif d<=0:
                left = min(left,-d)
            else:
                obstruction = True
        if obstruction:
            blocked += z-previous
            squares += (z-previous)/max(narrow,1e-10)
            previous = z
            continue
        # On each piece the true D / W integral is logarithmic. A midpoint
        # estimate makes long, unobstructed corridors look almost free.
        spans = []
        cuts = {previous,z}
        for cap,lines in zip((left,right),limits):
            a,b = min(lines,key=lambda line:line[0]+line[1]*center)
            spans.append((a,b,cap))
            if b:
                for h in (cap,0.):
                    cross = (h-a)/b
                    if previous<cross<z:
                        cuts.add(cross)
        def width(x):
            return sum(max(0.,min(cap,a+b*x)) for a,b,cap in spans)
        p = previous
        base = max(1e-10,narrow)
        for q in sorted(cuts)[1:]:
            small,large = sorted((width(p),width(q)))
            distance = q-p
            if small<base:
                gap = distance if large<=base else distance*(base-small)/(large-small)
                blocked += gap
                squares += gap/base
                distance -= gap
                small = base
            if distance:
                squares += (distance/small if large==small else
                            distance*math.log1p((large-small)/small)/(large-small))
            p = q
        previous = z
    return squares,blocked,length


def _fan(points):
    x = sum(p[0] for p in points)/len(points)
    y = sum(p[1] for p in points)/len(points)
    return sum(abs((a-x)*(d-y)-(b-y)*(c-x)) for (a,b),(c,d) in zip(points,points[1:]+points[:1]))/2


class _Score:
    def __init__(self, scene, pairs, owners):
        self.scene = scene
        self.pairs = pairs
        self.nearby = defaultdict(list)
        if not pairs:
            # Use the closest pad on each incident net to propose movement
            # when the designer has supplied no load or switching intent.
            pins = defaultdict(list)
            for f in scene.board.footprints:
                for p in f.pads:
                    pin = f"{f.ref}.{p.number}"
                    if (p.net,pin) in owners:
                        pins[p.net].append((pin,f.ref,(p.x,p.y)))
            for net, members in pins.items():
                for pin,n,xy in members:
                    others = [(math.dist(xy,pos),b) for b,m,pos in members if n!=m]
                    if others:
                        self.nearby[n].append((net,pin,min(others)[1],None))
        self.peak = max((i for *_,i in pairs if i is not None),default=0.)
        self.owners = owners
        self.at = lru_cache(2048)(self._placed)
        self.static = [(l,key,p,g.bounds,c) for l,key,p,g,c in scene.static]
        self.static_pos = defaultdict(list)
        for layer,net,pin,box,_ in self.static:
            if pin and layer in ("F.Cu","B.Cu"):
                self.static_pos[net,pin].append((layer,box))
        x,y,u,v = scene.bounds
        self.frame = (x+scene.edge,y+scene.edge,u-scene.edge,v-scene.edge)
        self.rules = {}
        for net,_,_,_ in pairs:
            nc = scene.board.rules.netclasses.get(scene.board.nets[net].netclass) if net in scene.board.nets else None
            self.rules[net] = (_clearance(scene.board,net), max(scene.width,(nc.track_width if nc else None) or 0.))
        loop = [(owners[n,a],owners[n,b]) for n,a,b,i in pairs if i is None]
        self.closed = len(loop)>=2 and all(a==b for (_,a),(b,_) in zip(loop,loop[1:]+loop[:1]))
        self.group = sorted({n for leg in loop for n in leg})

    def _placed(self,n,pose):
        x,y,a = pose
        return [(l,key,p,_box(x,y,g.bounds),c) for l,key,p,g,c in self.scene.shape(n,a)[2]]

    def score(self,state,details=False):
        layers = defaultdict(list)
        pads = defaultdict(dict)
        spans = defaultdict(list)
        for l,key,p,box,c in self.static+[r for n,pose in state.items() for r in self.at(n,pose)]:
            layers[l].append((key,box,c))
            if p and l!="*" and key:
                pads[key,p][l] = box
                spans[key].append(_center(box))
        hpwl = sum(max(a)-min(a) for pts in spans.values() for a in zip(*pts))
        rows,pts = [],[]
        losses = blocked = loop = direct = amp2 = 0.
        missing = 0
        for net,a,b,current in self.pairs:
            left,right = pads[net,a],pads[net,b]
            l = sorted(left.keys() & right.keys() & {"F.Cu","B.Cu"})
            if not left or not right:
                raise ValueError("terminal lacks a modeled land")
            mid = [_center(next(iter(g.values()))) for g in (left,right)]
            length = math.dist(*mid)
            direct += length
            if current is None:
                pts.extend(mid)
            if l:
                def channel(layer):
                    obstacles = [(box,c) for key,box,c in layers[layer]+layers["*"] if key!=net]
                    return (*_channel(left[layer],right[layer],obstacles,*self.rules[net],self.frame),layer)
                squares,occupied,_,layer = min(map(channel,l))
                blocked += occupied
            else:
                missing += 1
                squares = occupied = layer = None
            if details:
                rows.append(dict(leg=[net,a,b],role="drive" if current is None else "distribution",
                                 layer=layer,direct_mm=length,blocked_mm=occupied,squares=squares))
            if current is None:
                loop += length
            elif squares is not None and self.peak:
                weight = (current/self.peak)**2
                losses += weight*squares
                amp2 += weight
        score = dict(direct_mm=direct,net_span_mm=hpwl,unresolved_legs=missing,blocked_mm=blocked,
                     drive_mm=loop if pts else None,fan_mm2=_fan(pts) if self.closed else None,
                     distribution_squares=losses/amp2 if amp2 else None)
        return dict(score,corridors=rows) if details else score

    def neighbors(self,n,state):
        """Try rotations about the anchor, plus pad-aligned edge tangencies."""
        scene = self.scene
        x,y,rotation = state[n]
        static = list(scene.blocks)
        for m,pose in state.items():
            if m!=n:
                static.extend(scene.blocks_of(m,pose))

        def legal(p):
            x,y,a = p
            l,t,r,b = scene.interval(n,a)
            if not (l<=x<=r and t<=y<=b):
                return False
            return not any(s==z and not (k and v) and _meet(g,b)
                           for s,k,g in scene.blocks_of(n,p) for z,v,b in static)
        # Partner pad positions at the current state.
        partners = []
        for net,a,b,_ in (self.pairs or self.nearby.get(n,())):
            for u,v in ((a,b),(b,a)):
                if self.owners[net,u]!=n or self.owners[net,v]==n:
                    continue
                m = self.owners[net,v]
                # A through-hole partner exposes both faces. Preserve all of
                # them until the moving pad's own layers are known.
                lands = ([(l,g) for l,key,pin,g,_ in self.at(m,state[m])
                          if key==net and pin==v and l in ("F.Cu","B.Cu")]
                         if m in state else self.static_pos.get((net,v),()))
                partners.extend((u,*land) for land in lands)
        seen = {state[n]}
        for turn in (0,90,180,270):
            angle = (rotation+turn)%360
            poses = [(x,y)]
            box = self.scene.shape(n,angle)[1]
            for pin,layer,target in partners:
                own = next((g for l,_,p,g,c in self.at(n,(0,0,angle)) if p==pin and l==layer),None)
                if own is None:
                    continue
                tx,ty = _center(target)
                px,py = _center(own)
                poses.extend(((tx-px,y),(x,ty-py)))
                # Snap to the actual partner envelope rather than the board grid.
                blockers = [g for s,k,g in static if s==layer[0] and not k and
                            g[0]<=tx<=g[2] and g[1]<=ty<=g[3]]
                if blockers:
                    a,b,c,d = _bounds(blockers)
                    gap = max(scene.width,scene.board.rules.clearance,_SNAP)
                    poses.extend(((a-box[2]-gap,ty-py),(c-box[0]+gap,ty-py),
                                  (tx-px,b-box[3]-gap),(tx-px,d-box[1]+gap)))
            for u,v in poses:
                pose = (round(u,6),round(v,6),angle)
                if pose not in seen and legal(pose):
                    yield pose
                seen.add(pose)

    def refine(self, start, focus):
        order = []
        for net,a,b,i in self.pairs:
            if (focus=="loop") == (i is None):
                order.extend([self.owners[net,a],self.owners[net,b]])
        if not order:
            order = list(start)
        state = dict(start)
        initial = self.score(state)
        primary = dict(corridor="distribution_squares",loop="drive_mm",wire="net_span_mm")[focus]
        if initial[primary] is None:
            primary = "direct_mm"

        def rank(cost):
            # A very short feed can be a bad trade if it pulls a member of a
            # switching group far away. Price the largest relative setback
            # beside the primary relative gain for this search direction.
            def change(k):
                return cost[k]/initial[k]-1 if initial[k] else 0.
            regret = max(0.,*(change(k) for k in ("distribution_squares","drive_mm","net_span_mm")
                              if k!=primary))
            return (cost["unresolved_legs"],change(primary)+regret,
                    cost["blocked_mm"],cost["fan_mm2"] or 0.,cost["net_span_mm"])
        best = rank(initial)
        if focus=="corridor" and self.closed and set(self.group)<=start.keys():
            # Whole-loop quarter turns preserve pair geometry. They can
            # expose a different approach to the input and output partners.
            from .placement import _group_rotations
            loop = tuple(state[n] for n in self.group)
            angles = sorted({(p[2]+turn)%360 for p in loop for turn in (0,90,180,270)})
            for group in _group_rotations(loop,angles):
                trial = {**start,**dict(zip(self.group,group))}
                if self.scene.enclosed(trial):
                    metrics = rank(self.score(trial))
                    if metrics<best:
                        best,state = metrics,trial
        for n in dict.fromkeys(order):
            if n not in start:
                continue
            # Equal physical costs favor the smaller movement.
            for p in sorted(self.neighbors(n,state),key=lambda q:math.dist(start[n][:2],q[:2])):
                trial = {**state,n:p}
                metrics = rank(self.score(trial))
                if metrics < best:
                    best = metrics
                    state = trial
        return state

def propose(snapshot, requested, *, fixed=(), loads=None, drive=(), preserve_nets=(), limit=3):
    """Plan moves without changing the board. All poses are absolute mm, mm, degrees.

    Explicit requests limit changes to their referenced components. Without
    them, propose movements of eligible current partners, or net-span
    alternatives when no electrical intent is known. Keep the board side.
    """
    loads = {} if loads is None else loads
    if (not isinstance(requested,dict) or any(not isinstance(k,str) or not k
            or not isinstance(p,(tuple,list)) or len(p)!=3 or not all(map(_number,p)) for k,p in requested.items())
            or type(limit)!=int or not 1<=limit<=100
            or any(not isinstance(items,(tuple,list,set,dict)) or not all(isinstance(x,str) and x for x in items)
                   for items in (fixed,preserve_nets))):
        raise ValueError("supply requested poses, fixed references, preserve_nets and a positive integer limit")
    b = snapshot.board
    pairs,owners = _paths(b,loads,drive)
    counts = Counter(f.ref for f in b.footprints)
    protected = set(preserve_nets)
    excluded = {}
    for f in b.footprints:
        if counts[f.ref]!=1 or not f.pads:
            excluded[f.ref] = "ambiguous or padless reference"
        elif mounting(f) or f.locked or f.ref in fixed or f.edge_cuts:
            excluded[f.ref] = "fixed component"
        elif "haslam_pose_unknown" in f.attrs:
            excluded[f.ref] = "unknown component pose"
        elif any(p.net in protected for p in f.pads):
            excluded[f.ref] = "protected net"
    partners = {owners[n,p] for n,a,z,_ in pairs for p in (a,z)}
    names = sorted(requested or ((partners or counts.keys())-excluded.keys()))
    conflicts = [dict(ref=n,reason=excluded.get(n,"unknown reference"))
                 for n in names if n not in counts or n in excluded]
    result = dict(schema="haslam.review.settle/1",board_sha256=snapshot.saved.board_sha256,
                  scope="Pre-route geometry and corridor estimates. Reroute, refill, verify assembly, DRC and physics.",
                  request=dict(requested=requested,fixed=sorted(fixed),preserve_nets=sorted(protected),
                               loads=loads,drive=drive,limit=limit),
                  fallback_extents=sorted(f.ref for f in b.footprints if not f.courtyard),
                  baseline={},alternatives=[],frontier=[],conflicts=conflicts,
                  coverage=dict(checked=["requested poses","outline and copper setback","side extents",
                                         "pad and drill spacing","keepouts","fixed connector access estimates"],
                                pending=["native checks","unmoved pairs","nonrectangular route obstacles",
                                         "custom rules","layer changes","mating and height","routed measurements"]))
    annotate_fixed(b,result,fixed,protected)
    if not b.outline or sh.union_all(b.outline).is_empty:
        result["reason"]="placement needs a closed board outline"
    elif conflicts:
        result["reason"]="requested movement unavailable"
    elif not names:
        result["reason"]="no eligible movable components"
    if "reason" in result:
        return _with_corrections(result,b)
    scene = _Scene(b,names,set(fixed),protected)
    target = ({n:(x,y,a%360) for n,(x,y,a) in sorted(requested.items())}
              if requested else dict(scene.origin))
    if any(scene.shape(n,p[2])[1] is None for n,p in target.items()):
        result["reason"]="missing component extent and land geometry"
        return _with_corrections(result,b)
    score = _Score(scene,pairs,owners)
    result["baseline"].update(score.score(target,True))
    result["drive_closed"]=score.closed
    result["conflicts"]=scene.check(snapshot,target)
    seed = target
    if result["conflicts"]:
        # Separate true conflicts first, admitting additional requested
        # parts into the moving set as the correction propagates.
        conflicts = {c.get(k) for c in result["conflicts"] for k in ("ref","blocker")}
        moving = [n for n in names if n in conflicts]
        seed = scene.pack(target,moving)
        if moving!=names and (seed is None or scene.check(snapshot,seed)):
            seed = scene.pack(target,names)
        if seed is None or scene.check(snapshot,seed):
            prior = project(snapshot,target,protected=protected)["projection"]
            repaired = {**scene.origin,**prior["place"]}
            if prior["status"]=="rollback" or scene.check(snapshot,repaired):
                result["reason"]="no joint placement found, retain the unmodified parent"
                return _with_corrections(result,b)
            seed = repaired
    seen = set()
    proposals = []
    def add(kind,state):
        key = tuple(state[n] for n in names)
        if key in seen:
            return
        seen.add(key)
        if state!=seed:
            conflicts = scene.check(snapshot,state)
            if conflicts:
                result.setdefault("rejected",[]).append(dict(kind=kind,conflicts=conflicts))
                return
        moves = {n:list(p) for n,p in state.items() if p!=scene.origin[n]}
        estimates = score.score(state,True)
        estimates["max_displacement_mm"]=max(math.dist(target[n][:2],p[:2]) for n,p in state.items())
        estimates["rotations"]=sum(target[n][2]!=p[2] for n,p in state.items())
        proposals.append(dict(id=digest([snapshot.saved.board_sha256,moves])[:16],
                              kind=kind,place=moves,estimates=estimates))
    if requested:
        add("exact" if seed==target else "joint",seed)
    for focus,on in (("corridor",loads),("loop",drive),("wire",not loads and not drive)):
        if on and len(proposals)<limit:
            candidate=score.refine(seed,focus)
            if candidate!=seed:
                add(focus,candidate)
    if not requested and len(proposals)<limit:
        add("unchanged" if seed==target else "joint",seed)
    result["alternatives"]=proposals
    axes = [k for k in proposals[0]["estimates"] if k!="corridors" and
            all(a["estimates"][k] is not None for a in proposals)]
    result["frontier_axes"]=axes
    vectors = {i:tuple(a["estimates"][k] for k in axes) for i,a in enumerate(proposals)}
    result["frontier"]=[proposals[i] for i,_ in _front(vectors)]
    return _with_corrections(result,b)
