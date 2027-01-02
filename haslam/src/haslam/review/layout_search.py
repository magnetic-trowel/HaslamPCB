# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate, legalize and compare floorplans before the first track exists.

Independent construction and a model's arrangement are alternative seeds.
Keep the unmodified legal seed available while exploring pad-aligned moves.
Only the native host can route, refill, verify and measure any alternative.
"""
from __future__ import annotations

from .anchors import mounting
from collections import Counter
import math
import random

import numpy as np
import shapely as sh

from haslam.board.transform import rotate
from . import checks as contracts
from .layout_cost import Geometry
from .layout_tree import forecast
from .pad_edges import annotate_fixed
from .placement import _front, _with_corrections
from .settle import _Scene, _Score, _SNAP, _bounds, _center, _number, _paths
from .summary import digest


def _validate(board, request, checks):
    if not isinstance(checks,dict):
        raise ValueError("expected checks object")
    if not isinstance(request,dict) or request.keys()-{"fixed","requested","drive","seed","limit","escape","fixed_overlaps","exit_capacity","route_trials","author_first","evolve"}:
        raise ValueError("layout accepts fixed, fixed_overlaps, requested, drive, seed, limit, exit_capacity, route_trials, author_first, evolve and escape")
    if type(request.get("route_trials",False)) is not bool:
        raise ValueError("route_trials must be boolean")
    if type(request.get("exit_capacity",False)) is not bool:
        raise ValueError("exit_capacity must be boolean")
    fixed = request.get("fixed",[])
    refs = Counter(f.ref for f in board.footprints)
    if not isinstance(fixed,list) or not all(isinstance(n,str) and n in refs for n in fixed):
        raise ValueError("fixed must list known references")
    poses = request.get("requested",{})
    if not isinstance(poses,dict) or any(not isinstance(n,str) or not n or
            not isinstance(p,(list,tuple)) or len(p)!=3 or not all(map(_number,p)) for n,p in poses.items()):
        raise ValueError("requested must map references to finite [x_mm,y_mm,degrees] poses")
    if type(request.get("seed",0))!=int:
        raise ValueError("seed must be an integer")
    if type(request.get("limit",3))!=int or not 1<=request.get("limit",3)<=100:
        raise ValueError("limit must be an integer in 1..100")
    sensitive,compact,_ = contracts.roles(checks) if checks else (set(),set(),set())
    for obs in checks.get("switching",{}).get("nodes",{}).values():
        sensitive.update(obs.get("observations",{}).get("victims",[]))
    if (sensitive|compact)-board.nets.keys():
        raise ValueError("unknown sensitive or compact net")
    requested = {n:(x,y,a%360) for n,(x,y,a) in sorted(poses.items())}
    return sorted(set(fixed)),requested,sensitive,compact


def _directions(board, loads, spec, checks):
    """Retain each ordered contour separately. No invented inter-loop links."""
    loops = checks.get("loops",{})
    if not isinstance(loops,dict) or any(not isinstance(k,str) or not k for k in loops):
        raise ValueError("loops must be an object")
    explicit = spec.get("drive",[])
    groups = []
    _paths(board,{},explicit)
    if explicit:
        groups.append([list(x) for x in explicit])
    for key in sorted(loops):
        if not isinstance(loops[key],dict) or not loops[key].get("drive"):
            raise ValueError("each placement loop needs ordered drive legs")
        path = loops[key]["drive"]
        _paths(board,{},path)
        legs = [list(x) for x in path]
        if legs not in groups:
            groups.append(legs)
    drive = [leg for group in groups for leg in group]
    pairs,owners = _paths(board,loads,drive)
    closed = [group for group in groups if len(group)>=2 and all(
              owners[n,a]==owners[m,b] for (n,_,a),(m,b,_) in zip(group,group[1:]+group[:1]))]
    return pairs,owners,drive,closed


def _free_bands(cuts, y, bounds, forbidden):
    """Nearest vertical gaps per x event, without building the full x-y grid."""
    left,top,right,bottom = bounds
    xs = tuple(dict.fromkeys(min(right,max(left,u)) for u in [*cuts,left,right]))
    # Sweep the same intervals in the scalar sort order for every column.
    # Stable ordering matters when several boxes share a boundary.
    ab = sorted(forbidden, key=lambda p:(p[1],p[3]))
    x = np.array(xs, float)
    lo = np.full(len(x), min(bottom,max(top,y)), dtype=float)
    hi = lo.copy()
    for l,a,r,b in ab:
        hi[(l<x)&(x<r)&(a<hi)&(hi<b)] = b+_SNAP
    for l,a,r,b in sorted(ab, key=lambda p:-p[3]):
        lo[(l<x)&(x<r)&(a<lo)&(lo<b)] = a-_SNAP
    for i, value in enumerate(xs):
        for v in (lo[i],hi[i],top,bottom):
            if top<=v<=bottom:
                yield value,v


def _clear_positions(points, obstacles, outline, limit):
    """Filter candidate translations without changing event order or contact rules.

    The open rectangles are Minkowski differences. At exact tangency both
    faces are legal under this broad-phase test. The polygon check and the
    final pad/clearance checks remain separate. Bound the temporary arrays
    independently of the number of poses and blocked windows.
    """
    if not points:
        return
    points = list(points)
    if obstacles:
        left, top, right, bottom = np.asarray(obstacles, float).T
    chunk = max(1, 262144 // max(len(obstacles), 1))
    for start in range(0, len(points), chunk):
        group = points[start:start+chunk]
        x, y = np.asarray(group, float).T
        if obstacles:
            blocked = ((left < x[:, None]) & (x[:, None] < right) &
                       (top < y[:, None]) & (y[:, None] < bottom))
            idx = np.flatnonzero(~blocked.any(axis=1))
        else:
            idx = np.arange(len(group))
        if outline is not None and len(idx):
            a,b,c,d = limit
            footprint = sh.box(x[idx]+a, y[idx]+b, x[idx]+c, y[idx]+d)
            idx = idx[sh.covers(outline,footprint)]
        for i in idx:
            yield group[i]


class Search:
    """Construct around free/blocked rectangle events, then sweep every part."""

    def __init__(self, model, seed, roles=None):
        self.roles = roles
        self.m = model
        self.scene = model.scene
        self.outline = None
        if not self.scene.rectangular:
            self.outline = sh.union_all(self.scene.board.outline)
            sh.prepare(self.outline)
        self.rng = random.Random(seed)

    def _poses(self, n, state, fixed):
        m,scene = self.m,self.scene
        x,y,a = state[n]
        blocks = list(scene.blocks)
        for name in sorted(fixed):
            blocks.extend(scene.blocks_of(name,state[name]))
        partners = list(m.anchors(n,state,fixed))
        gap = max(scene.width,scene.board.rules.clearance,2*_SNAP)
        angles = dict.fromkeys((*((a+r)%360 for r in (0,90,180,270)),0,90,180,270))
        if self.roles and n in self.roles.angles:
            angles = (self.roles.angles[n],)
        for angle in angles:
            walls,limit,_ = scene.shape(n,angle)
            if limit is None:
                continue
            l,t,r,b = scene.interval(n,angle)
            if l>r or t>b:
                continue
            body = _bounds([g for _,k,g in walls if not k] or [limit])
            # Minkowski obstacles for this translation and board side.
            forbidden = [(h[0]-g[2],h[1]-g[3],h[2]-g[0],h[3]-g[1])
                         for s,k,g in walls for u,v,h in blocks if s==u and not (k and v)]
            points = [(x,y)]
            if a==angle:
                points.extend(m.sidestep(n,state))
            for pin,(tx,ty),other in partners:
                px,py = _center(m.local(n,angle)[pin])
                left,top,right,bottom = other
                points.extend(((left-body[2]-gap,ty-py),(right-body[0]+gap,ty-py),
                               (tx-px,top-body[3]-gap),(tx-px,bottom-body[1]+gap),
                               (x,ty-py),(tx-px,y)))
            # Use the access boxes to find escape points, leaving concave
            # regions and owner exemptions to the exact polygon check.
            extra = []
            if self.roles:
                extra = [(h[0]-g[2],h[1]-g[3],h[2]-g[0],h[3]-g[1])
                         for s,k,g in walls for u,_,h in self.roles.obstacles(n) if not k and s==u]
            cuts_forbidden = forbidden+extra if extra else forbidden
            # Cross cuts find free corners when the target is in a cluster.
            cuts = []
            for i,p in enumerate((x,y)):
                events = {p}
                for g in cuts_forbidden:
                    events.update((g[i]-_SNAP,g[i+2]+_SNAP))
                cuts.append(sorted(events,key=lambda e:(abs(e-p),e)))
            crowded = any(g[0]<x<g[2] and g[1]<y<g[3] for g in cuts_forbidden)
            if crowded:
                points.extend((u,v) for u in cuts[0][:6] for v in cuts[1][:6])
            for attempt in range(2):
                if attempt:
                    points = _free_bands(cuts[0],y,(l,t,r,b),cuts_forbidden)
                seen = dict.fromkeys((round(float(min(r,max(l,u))),6),
                                      round(float(min(b,max(t,v))),6)) for u,v in points)
                any_free = False
                for u,v in _clear_positions(seen, forbidden, self.outline, limit):
                    if extra and any(a0<u<a1 and b0<v<b1 for a0,b0,a1,b1 in extra) and (
                            self.roles.check(n,(u,v,angle))):
                        continue
                    yield u,v,angle
                    any_free = True
                if any_free:
                    break

    def construct(self):
        m = self.m
        angles = {n:self.rng.choice((0,90,180,270)) for n in m.names}
        if self.roles:
            angles.update(self.roles.angles)
        state = m.harmonic(angles)
        fixed = set()
        # Pin-rich, highly constrained partners precede small satellites.
        def priority(n):
            s = m.parts[n]
            linked = [m.owner[j] for i in range(s.start,s.stop) for j in m.partner[i]]
            return (sum(not p or p in fixed for p in linked),len(linked),s.stop-s.start)
        while len(fixed)<len(m.names):
            n = max((n for n in m.names if n not in fixed),key=priority)
            options = list(self._poses(n,state,fixed))
            if not options:
                return None
            cost = m.rank(n,state,options)
            state[n] = options[np.argmin(cost)]
            fixed.add(n)
        return state

    def align(self,state):
        """Translate/turn a whole island. Single moves can trap a tight loop.

        The shifts minimizing squared external pin length are weighted means
        of the fixed-minus-moving vectors. Test those and axis alignments,
        against the same pad-and-shadow score used by the local search.
        """
        scene,m = self.scene,self.m
        external = [(i,j,m.spring_weight(i,j,w)) for i,j,w in m.legs
                    if (m.owner[i] is None)!=(m.owner[j] is None)]
        if not external or len(state)<2:
            return state
        options = [state]
        x,y = map(float,np.mean([p[:2] for p in state.values()],axis=0))
        for turn in ((0,) if self.roles and self.roles.angles else (0,90,180,270)):
            group = {}
            limits = []
            blocks = []
            for n,(u,v,a) in state.items():
                dx,dy = rotate(u-x,v-y,turn)
                p,q,a = x+dx,y+dy,(a+turn)%360
                group[n] = (p,q,a)
                h,j,k,l = scene.interval(n,a)
                limits.append((h-p,j-q,k-p,l-q))
                blocks.extend(scene.blocks_of(n,group[n]))
            h,j = np.max(limits,axis=0)[:2]
            k,l = np.min(limits,axis=0)[2:]
            if h>k or j>l:
                continue
            b = m.boxes(group)
            pos = (b[:,:2]+b[:,2:])/2
            delta = [pos[i]-pos[j] if m.owner[i] is None else pos[j]-pos[i] for i,j,w in external]
            weights = [w for i,j,w in external]
            if sum(weights)<=0:
                continue
            shift = np.average(delta,weights=weights,axis=0)
            # A few Weiszfeld steps also find a robust length-based target.
            med = shift
            for _ in range(5):
                lengths = np.linalg.norm(np.array(delta)-med,axis=1)
                med = np.average(delta,weights=weights/np.maximum(lengths,_SNAP),axis=0)
            forbidden = [(z[0]-g[2],z[1]-g[3],z[2]-g[0],z[3]-g[1])
                         for s,t,g in blocks for u,v,z in scene.blocks if s==u and not (t and v)]
            restrictions = []
            if self.roles and self.roles.access:
                restrictions = [(n,z[0]-g[2],z[1]-g[3],z[2]-g[0],z[3]-g[1])
                                for n,p in group.items() for s,t,g in scene.blocks_of(n,p)
                                for u,_,z in self.roles.obstacles(n) if not t and s==u]
            proposals = [(0.,0.),shift,med,(shift[0],0.),(0.,shift[1])]
            for dx,dy in delta:
                proposals.extend(((dx,shift[1]),(shift[0],dy)))
            for dx,dy in list(proposals):
                for a,c,d,e in forbidden:
                    if a<dx<d and c<dy<e:
                        proposals.extend(((a-_SNAP,dy),(d+_SNAP,dy),(dx,c-_SNAP),(dx,e+_SNAP)))
            clipped = dict.fromkeys((float(min(k,max(h,dx))),float(min(l,max(j,dy)))) for dx,dy in proposals)
            for dx,dy in clipped:
                if any(a<dx<d and c<dy<e for a,c,d,e in forbidden):
                    continue
                trial = {n:(round(u+dx,6),round(v+dy,6),a) for n,(u,v,a) in group.items()}
                if self.outline is not None:
                    if any(not self.outline.covers(sh.box(u+g[0],v+g[1],u+g[2],v+g[3]))
                           for n,(u,v,a) in trial.items() for g in [scene.shape(n,a)[1]]):
                        continue
                if restrictions and any(a<dx<d and c<dy<e and self.roles.check(n,trial[n])
                                        for n,a,c,d,e in restrictions):
                    continue
                options.append(trial)
        return m.best(options)

    def refine(self, initial, *, aligned=False):
        state = dict(initial)
        order = list(self.m.names)
        self.rng.shuffle(order)
        for step,sequence in enumerate((order,order[::-1])):
            if step or not aligned:
                state = self.align(state)
            for n in sequence:
                poses = [state[n],*self._poses(n,state,set(state)-{n})]
                cost = self.m.rank(n,state,poses)
                state[n] = poses[np.argmin(cost)]
        return self.align(state)


def propose(snapshot, request, *, loads=None, checks=None, intent=None, competition=False, service=None, tried=(), _islands=False):
    """All free footprints may move. Never alter the saved board or change side."""
    loads = {} if loads is None else loads
    checks = {} if checks is None else checks
    board = snapshot.board
    fixed,requested,sensitive,compact = _validate(board,request,checks)
    pairs,owners,drive,closed = _directions(board,loads,request,checks)
    seed,limit = request.get("seed",0),request.get("limit",3)
    trials = request.get("route_trials",False)
    capacity = request.get("exit_capacity",False) or trials
    local = "evolve" in request
    author = request.get("author_first",False)
    if type(author) is not bool:
        raise ValueError("author_first must be boolean")
    if author or local:
        if not trials or competition or service is not None or "escape" in request:
            raise ValueError("author_first and evolve require single-sketch route_trials")
        if local:
            from .evolution import validate
            validate(request["evolve"],loads,limit)
    counts = Counter(f.ref for f in board.footprints)
    held = {f.ref for f in board.footprints if counts[f.ref]!=1 or mounting(f) or f.locked or not f.pads
            or f.edge_cuts or "haslam_pose_unknown" in f.attrs} | set(fixed)
    names = sorted(counts.keys()-held)
    duties = None
    if service is not None:
        from .layout_service import Service
        duties = Service(board, service, held, drive, checks)
    conflicts = [dict(ref=n,reason="fixed or ineligible reference" if n in counts else "unknown reference")
                 for n in requested if n not in names]
    result = dict(schema="haslam.review.layout/1",board_sha256=snapshot.saved.board_sha256,
                  scope="Blank board only. All eligible parts may move, including those on preserve_nets. "
                        "Those nets are sensitive routing goals here. Lock packages with fixed. "
                        "Keep the legal model sketch and test other options on copies. "
                        "Route and refill before comparing physics and verify assembly and DRC.",
                  request=dict(requested=request.get("requested",{}),fixed=fixed,drive=drive,seed=seed,
                               limit=limit,loads=loads,preserve_nets=sorted(contracts.protected(checks))),
                  sensitive_nets=sorted(sensitive),compact_nets=sorted(compact),held=sorted(held),
                  estimates_only="Length and clearance proxies. Obstructions can overlap. "
                                 "Exposure weights the direct length by relative pad size and distance. "
                                 "Via directions are individual samples. A trace tree scores current squared "
                                 "times length over width, excluding plane nets. Recheck after routing and refill.",
                  fallback_extents=sorted(f.ref for f in board.footprints if not f.courtyard),
                  alternatives=[],frontier=[],baseline={},conflicts=conflicts,
                  coverage=dict(checked=["moving poses","side extents","pad and drill spacing",
                                         "outline","keepouts","fixed connector access estimates"],
                                pending=["fixed pads and 3-D assembly","custom rules","height and mating","native DRC",
                                         "actual traces, mask and through-via checks","plane fill and spaced exits",
                                         "routed connectivity, returns, shielding, loss and thermals"]))
    annotate_fixed(board,result,fixed)
    from .intent import fixed_geometry, obstacle_inventory, with_fixed_objects
    anchors = {f.ref:f for f in board.footprints if f.ref in held and f.pads}
    assembly = fixed_geometry(with_fixed_objects(board, anchors), request.get("fixed_overlaps", ()))
    if objects:=obstacle_inventory(board):
        result["padless"] = objects
        if any(not faces or "estimated_body" in faces.values() for faces in objects.values()):
            result["coverage"]["pending"].append(
                "Check padless objects. Empty faces have no known envelope. Body estimates may be artwork.")
    result["coverage"]["checked"].append("fixed courtyard pairs")
    if assembly:
        result["fixed_geometry"] = assembly
        result["request"]["fixed_overlaps"] = request.get("fixed_overlaps", [])
        conflicts.extend(r for r in assembly if r["status"] == "approval_required")
    if snapshot.saved.artwork:
        from . import fixed_copper
        result["fixed_copper"] = fixed_copper.inventory(snapshot.saved.artwork)
    if board.tracks or board.vias or board.copper:
        result["reason"] = "layout requires an unrouted board without tracks, vias or fixed copper artwork"
    elif snapshot.saved.artwork and not capacity:
        result["reason"] = fixed_copper.NEXT
    elif not board.outline or not sh.union_all(board.outline).area:
        result["reason"] = "placement needs a closed board outline"
    elif any(r["status"] == "approval_required" for r in assembly):
        result["reason"] = "unresolved fixed courtyard overlap; review fixed_geometry before approving fixed_overlaps"
    elif conflicts:
        result["reason"] = "requested movement unavailable"
    elif not names:
        result["reason"] = "no eligible movable components"
    if "reason" in result:
        return _with_corrections(result,board)
    roles = None
    if intent is not None:
        from .layout_roles import Roles
        # sketch.planning has already validated this board intent.
        controls = Roles(snapshot,intent,names)
        if controls.blocked:
            result.update(intent_blocked=True,conflicts=controls.blocked,
                          reason="held pose or component side conflicts with declared intent")
            return _with_corrections(result,board)
        if controls.check:
            roles = controls
            result["coverage"]["checked"].append("declared orientation and planar access")
    scene = _Scene(board,names,set(fixed),set(),specified_plugs=roles.plugs if roles else (),islands=_islands)
    if snapshot.saved.artwork:
        from .exit_capacity import reserve_artwork
        if not reserve_artwork(scene,snapshot.saved.artwork):
            result["reason"] = "fixed artwork conflicts with a fixed contact or cannot be resolved"
            if hasattr(scene,"art_conflict"):
                result["conflicts"].append(scene.art_conflict)
            return _with_corrections(result,board)
        result["coverage"]["checked"].append("fixed netless drawing clearance to pads and drills")
    target = {**scene.origin,**requested}
    if any(scene.shape(n,p[2])[1] is None for n,p in target.items()):
        result["reason"] = "missing component extent and land geometry"
        return _with_corrections(result,board)
    score = _Score(scene,pairs,owners)
    score.closed = len(closed)==1 and len(drive)==len(closed[0])
    model = Geometry(score,compact,sensitive,closed)
    if trials:
        from . import trial_place
        from .plane_paths import attach
        attach(model)
        objectives = trial_place.Objectives(model,checks)
        result["request"]["route_trials"] = True
        result["estimates_only"] += (
            " Temporary paths sample outer-face access. Drive fan uses unsigned triangles, "
            "feed moment uses relative squared currents and victim exposure uses projected "
            "distance to declared pads. Provisional sheets and heat are placement screens only.")
    result["drive_closed"] = score.closed
    result["baseline"].update(score.score(target,True),**model.measures(target))
    if loads:
        feed = forecast(model,target,loads)
        result["baseline"]["trace_tree_A2_squares"] = feed and feed["weighted_squares_A2"]
    result["conflicts"] = scene.check(snapshot,target)
    if roles:
        result["conflicts"].extend(roles.issues(target))

    def legal(state):
        return state is not None and not scene.check(snapshot,state) and not (roles and roles.issues(state))

    if author:
        result["request"]["author_first"] = True
    if local:
        result["request"]["evolve"] = request["evolve"]
        if result["conflicts"]:
            result["reason"] = "Cannot evolve an illegal parent. Supply the exact routed poses on the blank."
            return _with_corrections(result,board)
    prior = target
    if result["conflicts"]:
        prior = None
        if requested:
            prior = roles.repair(scene,target) if roles else scene.pack(target,names)
        if not legal(prior):
            prior = None
    candidates = []
    seen = {}

    def add(kind,state):
        if state is None:
            return
        key = tuple(state[n] for n in names)
        # The exact seed, or its corrected replacement, was already checked
        # on these same polygons. No route exists between checks.
        if key in seen:
            seen[key].setdefault("also",[]).append(kind)
            return
        if state is not prior and not legal(state):
            return
        moves = {n:list(state[n]) for n in names if state[n]!=scene.origin[n]}
        metrics = score.score(state,True)
        metrics.update(model.measures(state))
        metrics.update(max_displacement_mm=max(math.dist(target[n][:2],state[n][:2]) for n in names),
                       rotations=sum(target[n][2]!=state[n][2] for n in names))
        hints = model.routing(state)
        if capacity:
            from .exit_capacity import inspect
            pressure,hints["exit_capacity"] = inspect(model,state,loads)
            metrics.update(pressure)
        if loads:
            tree = forecast(model,state,loads)
            metrics["trace_tree_A2_squares"] = tree and tree["weighted_squares_A2"]
            if tree:
                hints["trace_tree"] = tree
        if duties is not None and duties.named:
            links = duties.spans(state)
            metrics.update(service_worst_mm=max(links.values()),service_total_mm=math.fsum(links.values()))
            hints["declared_spans_mm"] = links
        if competition:
            from .layout_evidence import screen
            screen(model,state,loads,checks,metrics,hints)
        row = dict(id=digest([snapshot.saved.board_sha256,moves])[:16],kind=kind,
                   place=moves,estimates=metrics,routing=hints)
        if trials:
            metrics.update({k:float(v[0]) for k,v in objectives.values(model.boxes(state)[None]).items()})
            field, ports = objectives.fields.evaluate(model.boxes(state)[None],explain=True)
            metrics.update({k:float(v[0]) for k,v in field.items()})
            if ports:
                hints["receiver_paths"] = ports
            if objectives.fields.held:
                hints["receiver_holds"] = objectives.fields.held
            trial_place.inspect(model,state,loads,intent,row)
            if hasattr(model,"inner"):
                model.inner.explain(model,state,row)
            objectives.preview.evaluate(state,row,objectives.fields)
        candidates.append(row)
        seen[key] = candidates[-1]

    if author and prior and prior!=target:
        # Undo incidental packer moves while retaining exact legality.
        for n in sorted(names,key=lambda k:-math.dist(prior[k][:2],target[k][:2])):
            if prior[n]!=target[n] and legal(restored:={**prior,n:target[n]}):
                prior = restored
    search = Search(model,seed,roles)
    if local:
        from .evolution import explore
        add("exact",target)
        result["evolution"] = explore(search,target,request["evolve"],candidates,add,limit,objectives,intent)
        return _finish(result,candidates,capacity,board)
    if author and prior:
        add("exact" if prior==target else "joint",prior)
        return _finish(result,candidates,capacity,board)
    # Projection is the defensible default for an existing design. A shorter
    # straight-line path can route around a pad or pour and lose on copper.
    if requested and prior:
        add("exact" if prior==target else "joint",prior)
        if limit>1:
            # Give the host both the local sweep and its rigid intermediate.
            # The latter preserves each relative angle, spacing and pin vector.
            guide = Search(model,seed,roles)
            aligned = guide.align(prior)
            add("guided",guide.refine(aligned,aligned=True))
            add("aligned",aligned)
    independent = search.construct() if len(candidates)<limit or (capacity and limit>1) else None
    if independent:
        add("automatic",search.refine(independent))
        if capacity and limit>1 and candidates and candidates[-1]["kind"]=="automatic":
            candidates.insert(1 if len(candidates)>1 else 0,candidates.pop())
    if not requested and prior:
        add("unchanged",prior)
        if len(candidates)<limit:
            add("refined",search.refine(prior))
    if independent:
        add("constructed",independent)
    if requested and not prior:
        result["seed_issue"] = "requested poses could not be jointly legalized"
    if duties is not None:
        from .layout_seat import seat
        # Keep every earlier eligible proposal. Try a single additional
        # family member on the closest legal parent, or diagnose a blocked
        # sketch when construction itself failed.
        candidates[:] = candidates[:limit]
        seen = {k:r for k,r in seen.items() if any(r is item for item in candidates)}
        parent = candidates[0] if candidates else None
        poses = {**scene.origin, **parent["place"]} if parent else target
        groups,audit = duties.resolve(poses)
        # Native opens only describe one particular attempted pose. No
        # transfer to the automatic family or a second designer's revision.
        use_opens = bool(duties.opens and parent and isinstance(tried,(list,tuple))
                          and len(tried)==1 and parent["id"]==tried[0])
        trial = seat(snapshot,poses,fixed,groups,loads=loads,checks=checks,seed=seed,
                     failed_nets=sorted(duties.opens) if use_opens else (),
                     intent=intent,fixed_overlaps=request.get("fixed_overlaps",()))
        if use_opens and trial.get("ready") and "open_evidence" in trial:
            duties.exits(trial)
        elif duties.opens:
            trial["opens_held"] = "need a single matching tried placement ID and its unaltered legal parent"
        next_pose = trial.pop("requested")
        result["service"] = dict(matched=audit,skipped=duties.skipped,rejected=duties.invalid,
                                 parent=parent and parent["id"],**trial)
        if trial["ready"]:
            state = {n:tuple(next_pose[n]) for n in names}
            add("seated",state)
            staged = seen.get(tuple(state[n] for n in names))
            if staged is None:
                result["service"].update(ready=False,reason="rejected in placement recheck")
            else:
                result["service"]["id"] = staged["id"]
        limit = len(candidates)
    if not candidates and not _islands and any(len(f.pads)>1 for f in board.footprints):
        recovered=propose(snapshot,request,loads=loads,checks=checks,intent=intent,
                          competition=competition,service=service,tried=tried,_islands=True)
        if recovered.get("alternatives"):
            recovered["coverage"]["checked"].append("disjoint face envelopes after rectangular search exhausted")
            return recovered
    if not candidates:
        result["reason"] = "no checked placement found. Keep the original and inspect conflicts."
        return _with_corrections(result,board)
    from .layout_silk import offer
    if trials and limit>1 and "escape" not in request:
        parent = {**scene.origin, **{k:tuple(v) for k,v in candidates[0]["place"].items()}}
        for kind,trial_state in trial_place.proposals(search,parent,candidates[0],objectives):
            add(kind,trial_state)
        candidates = trial_place.select(candidates,limit)
    offer(scene,candidates,limit,add)
    if "escape" in request:
        from .escape_path import placement
        current = {**scene.origin, **{k:tuple(v) for k,v in candidates[0]["place"].items()}}
        solved, info = placement(snapshot,result["held"],current,request["escape"],legal,
                                 checks=checks,intent=intent)
        result["escape"] = info
        if solved is None:
            result["reason"] = "No checked single-face escape found. Reconsider the blockers, layer or placement."
            return _with_corrections(result,board)
        if solved!=current:
            add("joint",solved)
        candidates = [seen[tuple(solved[n] for n in names)]]
        candidates[0]["routing"]["escape"] = info
    return _finish(result,candidates[:limit],capacity,board)


def _finish(result,rows,capacity,board):
    result["alternatives"] = rows
    if capacity:
        from .exit_capacity import plan
        result["exit_plan"] = plan(rows)
        if "evolution" in result and len(rows)>1:
            result["exit_plan"]["evolved"] = rows[1]["id"]
    axes = [k for k in rows[0]["estimates"] if k!="corridors" and
            all(r["estimates"].get(k) is not None for r in rows)]
    result["frontier_axes"] = axes
    vectors = {i:tuple(r["estimates"][k] for k in axes) for i,r in enumerate(rows)}
    result["frontier"] = [rows[i] for i,_ in _front(vectors)]
    return _with_corrections(result,board)
