# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded local placement search. All dimensions in mm. No route is assumed."""
from .anchors import mounting
from collections import Counter, defaultdict
from functools import lru_cache
from math import dist, hypot, isfinite, sqrt
from statistics import mean

import shapely as sh
from shapely.affinity import translate

from haslam.board.geom import track_line
from haslam.board.transform import courtyard, place_geom, rotate
from haslam.place.legalize import hole_shape, pad_shape
from .pad_edges import annotate_fixed
from .summary import digest


def _with_corrections(report, board):
    """Explain the final edit relative to the request, after all ranking.

    Omission means retaining a requested change's original pose. A part
    already in its requested pose needs no edit. Unknown poses are reported
    separately and contribute neither a distance nor an angle.
    """
    requested = report["request"]["requested"]
    if not requested:
        return report
    counts = Counter(f.ref for f in board.footprints)
    def pose(x,y,a):
        return round(x,6),round(y,6),round(a%360,6)%360
    origin = {f.ref:pose(f.x,f.y,f.rot) for f in board.footprints
              if f.ref in requested and counts[f.ref]==1 and "haslam_pose_unknown" not in f.attrs}
    details = report["corrections"] = {}
    for option in report["alternatives"] or [None]:
        moves = option["place"] if option else {}
        changed = details[option["id"] if option else "retained"] = {}
        distances = {}
        omitted = angles = 0
        for n,target in sorted(requested.items()):
            if n not in origin:
                changed[n] = dict(unknown=True)
                continue
            want = pose(*target)
            actual = pose(*moves.get(n,origin[n]))
            distances[n] = dist(want[:2],actual[:2])
            if actual==want:
                continue
            kept = actual==origin[n]
            omitted += kept
            angles += actual[2]!=want[2]
            changed[n] = dict(dx_mm=round(actual[0]-want[0],6),dy_mm=round(actual[1]-want[1],6),
                              angle_deg=round((actual[2]-want[2]+180)%360-180,6),omitted=kept)
        size = len(distances)
        rms = hypot(*distances.values())/sqrt(size) if size else None
        peak = max(distances.values(),default=None)
        brief = dict(requested=len(requested),unknown=len(requested)-size,
                     rms_mm=round(rms,6) if size else None,max_mm=round(peak,6) if size else None,
                     max_ref=max(distances,key=distances.get) if peak else None,
                     angle_changes=angles,omitted=omitted)
        if option:
            option["correction"] = brief
        else:
            report["baseline"]["retained_correction"] = brief
    return report


def _front(rows):
    # Maintain every non-dominated placement. Equal scores can have different routing.
    front = []
    for point, values in sorted(rows.items(), key=lambda pair: pair[1]):
        if not any(other != values and all(x <= y for x,y in zip(other,values))
                   for _,other in front):
            front.append((point, values))
    return front


def _diverse(front, limit, axes):
    # Round-robin axis extremes with a different pose for each suggestion.
    if not front:
        return {}
    priorities = ["fan_mm2", "feed_mm", "return_mm", "sensitive_mm", "blocked_entries",
                  "congestion_mm", "drive_mm", "direct_mm", "longest_mm", "net_span_mm"]
    orders = [(axis, sorted(front, key=lambda p:p[1][axes.index(axis)]))
              for axis in priorities if axis in axes]
    picked = {}
    for group in zip(*(rows for _,rows in orders)):
        for (axis,_),(state,_) in zip(orders,group):
            picked.setdefault(state, axis)
            if len(picked) >= limit:
                return picked
    return picked


def _group_rotations(state, angles):
    """Rotate the whole group around each anchor, including its pad frames."""
    if len(state)<2:
        return
    for x,y,rot in state:
        for target in angles:
            turn = (target-rot)%360
            if not turn or any((a+turn)%360 not in angles for _,_,a in state):
                continue
            rotated = []
            for u,v,a in state:
                dx,dy = rotate(u-x,v-y,turn)
                rotated.append((round(x+dx,5),round(y+dy,5),(a+turn)%360))
            yield tuple(rotated)


def _extent(f, angle, *, holes=False, pads_only=False):
    other = 'F' if f.side=='B' else 'B'
    faces = {f.side:[] if pads_only else courtyard(f,0,0,angle,which='extent'),
             other:[] if pads_only else courtyard(f,0,0,angle,which='opposite')}
    for p in f.pads:
        hole = hole_shape(p) if holes else None
        for side in faces:
            layer = side+'.Cu'
            if layer in p.layers:
                faces[side].append(place_geom(pad_shape(p,layer),0,0,angle,f.side))
            if hole is not None:
                faces[side].append(place_geom(hole,0,0,angle,f.side))
    return {side:sh.union_all(gs) for side,gs in faces.items() if gs}


def _edge_screen(board, outline, parts):
    """KiCad's board-wide copper setback applies to lands, not component bodies."""
    boundary = outline.boundary
    setback = getattr(board.rules,"edge_clearance",0.)

    @lru_cache(None)
    def lands(n, angle):
        f = parts[n]
        return sh.union_all([place_geom(pad_shape(p,layer),0,0,angle,f.side)
                             for p in f.pads if p.kind!="np_thru_hole"
                             for layer in p.layers if layer.endswith(".Cu")])

    @lru_cache(8192)
    def violates(n,pose):
        if setback<=0:
            return False
        copper = lands(n,pose[2])
        if copper.is_empty:
            return False
        g = translate(copper,*pose[:2])
        return not outline.covers(g) or boundary.distance(g)+1e-9<setback
    return violates


def project(snapshot, requested, *, fixed=(), protected=(), radius_mm=3., step_mm=.25, clearance_mm=0.):
    """Project a batch onto a bounded translation grid or return no edits.

    Keep the requested orientations and sides. Try multiple insertion orders
    and then move each part back toward its target with the others held fixed.
    This is a local search, with no claim of global minimum displacement.
    """
    def numeric(v):
        return type(v) in (int,float) and isfinite(v)

    if (not isinstance(requested,dict) or not isinstance(fixed,(list,tuple,set,dict))
            or not all(isinstance(k,str) and k for k in [*requested,*fixed])
            or any(not isinstance(p,(list,tuple)) or len(p)!=3 or not all(map(numeric,p))
                   for p in requested.values())):
        raise ValueError("expected requested poses {ref:[x,y,angle]} and optional fixed references")
    if (not all(map(numeric,(radius_mm,step_mm,clearance_mm))) or step_mm<=0
            or min(radius_mm,clearance_mm)<0 or radius_mm/step_mm>32):
        raise ValueError("expected positive step, nonnegative clearance and radius up to 32 steps")
    board = snapshot.board
    outline = sh.union_all(board.outline)
    if outline.is_empty:
        raise ValueError("placement needs a closed board outline")
    counts = Counter(f.ref for f in board.footprints)
    parts = {f.ref:f for f in board.footprints if counts[f.ref]==1}
    target = {n:(x,y,a%360) for n,(x,y,a) in sorted(requested.items())}
    blocked = []
    for n in target:
        f = parts.get(n)
        if not f or not f.pads:
            reason = "unknown, ambiguous or padless reference"
        elif n in fixed or mounting(f) or f.locked or f.edge_cuts:
            reason = "fixed component"
        elif any(p.net in protected for p in f.pads):
            reason = "protected net"
        elif "haslam_pose_unknown" in f.attrs:
            reason = "unknown component pose"
        else:
            continue
        blocked.append(dict(ref=n,reason=reason))
    fallback = sorted(f.ref for f in board.footprints if not f.courtyard)
    coverage = dict(checked=["outline","same-side extents","pad and drill envelopes",
                             "footprint and pad keepouts","locks and protected nets"],
                    pad_edge_clearance_mm=getattr(board.rules,"edge_clearance",0.),
                    missing_extents=sorted(f.ref for f in board.footprints if not f.courtyard and not f.body),
                    unchecked=["fixed-only pairs","routing and connectivity","native DRC",
                               "connector access and height","custom rules"])
    scope = ("Local geometry screen on requested poses only. Rollback leaves the input unchanged. "
             "Reroute, refill and verify assembly and DRC before accepting.")
    report = dict(schema="haslam.review.placement/1",board_sha256=snapshot.saved.board_sha256,
                  scope=scope,request=dict(requested=requested,fixed=sorted(fixed),radius_mm=radius_mm,
                                           step_mm=step_mm,clearance_mm=clearance_mm),
                  fallback_extents=fallback,tried=0,legal=0,alternatives=[],frontier=[],
                  baseline=dict(requested_count=len(target)))
    result = report["projection"] = dict(status="rollback",place={},coverage=coverage,conflicts=blocked)
    if blocked:
        return _with_corrections(report,board)
    if not target:
        result["status"]="unchanged"
        return report

    # Rows are (side, keepout, reference, geometry). Keepouts follow the
    # owning part's pose and are never tested against their own envelope.
    fixed_rows,local = [],{}
    origin = {}
    owners = {}
    for f in board.footprints:
        moving = f.ref in target
        angle = target[f.ref][2] if moving else f.rot
        shapes = _extent(f,angle,holes=True)
        if moving:
            origin[f.ref] = (f.x,f.y,f.rot%360)
            if f.uuid:
                owners[f.uuid]=f.ref
            local[f.ref] = [(s,False,f.ref,g) for s,g in shapes.items()]
            if not shapes:
                blocked.append(dict(ref=f.ref,reason="missing extent and pad geometry"))
        else:
            fixed_rows.extend((s,False,f.ref,translate(g,f.x,f.y)) for s,g in shapes.items())
    if blocked:
        return _with_corrections(report,board)
    for k in board.keepouts:
        if not (k.footprints or k.pads):
            continue
        owner = owners.get(k.footprint)
        g = k.outline
        if owner:
            x,y,a = origin[owner]
            g = place_geom(translate(g,-x,-y),0,0,target[owner][2]-a,"F")
        for side in ("F","B"):
            if side+".Cu" in k.layers:
                (local[owner] if owner else fixed_rows).append((side,True,owner or k.uuid,g))

    def rows(n,p):
        return [(s,k,n,translate(g,*p[:2])) for s,k,_,g in local[n]]

    boundary = outline.boundary
    sh.prepare(outline)
    edge_violation = _edge_screen(board,outline,parts)

    @lru_cache(None)
    def pad_envelopes(n):
        f = parts[n]
        angle = target[n][2] if n in target else f.rot
        return _extent(f,angle,holes=True,pads_only=True)

    def contact(n,p,m,q,side):
        a,b = pad_envelopes(n).get(side),pad_envelopes(m).get(side)
        return a is not None and b is not None and translate(a,*p[:2]).intersects(translate(b,*q[:2]))

    def index(placed):
        others = fixed_rows+[r for n,p in placed.items() for r in rows(n,p)]
        tree = sh.STRtree([g for *_,g in others])

        def conflicts(n,p):
            if edge_violation(n,p):
                yield dict(ref=n,reason="pad copper edge clearance",required_mm=board.rules.edge_clearance)
            for side,area,_,g in rows(n,p):
                if not area and (not outline.covers(g) or boundary.distance(g)<clearance_mm):
                    yield dict(ref=n,reason="board edge",side=side)
                for i in sorted(tree.query(g,predicate="dwithin",distance=clearance_mm)):
                    s,k,m,h = others[i]
                    if s!=side or (area and k):
                        continue
                    # Same-side bodies may share a boundary. Retain a strict
                    # test for pads, drills, keepouts and requested spacing.
                    if (not area and not k and not clearance_mm and m in parts
                            and g.touches(h) and not contact(n,p,m,placed.get(m,(parts[m].x,parts[m].y)),side)):
                        continue
                    if g.intersects(h) or g.distance(h)<clearance_mm:
                        yield dict(ref=n,blocker=m,side=side,
                                   reason="keepout" if area or k else "extent or clearance",
                                   obstacle_bounds_mm=[round(v,6) for v in h.bounds])
        return conflicts

    placed = {}
    for n,p in target.items():
        blocked.extend(index(placed)(n,p))
        placed[n]=p
    report["baseline"]["requested_conflicts"]=len(blocked)
    result["search_rejections"] = Counter()
    size = int(radius_mm/step_mm+1e-12)
    offsets = sorted((i*i+j*j,i,j) for i in range(-size,size+1) for j in range(-size,size+1)
                     if i*i+j*j<=(radius_mm/step_mm)**2+1e-12)

    def nearest(n,others):
        x,y,a = target[n]
        check = index(others)
        for _,i,j in offsets:
            p = (x+i*step_mm,y+j*step_mm,a)
            report["tried"]+=1
            rejection = next(check(n,p),None)
            if not rejection:
                return p
            result["search_rejections"][rejection["reason"]]+=1

    def displacement(state):
        return {n:dist(target[n][:2],p[:2]) for n,p in state.items()}

    def cost(state):
        ds = displacement(state)
        return sum(v*v for v in ds.values()),max(ds.values())

    if blocked:
        large = sorted(target,key=lambda n:-sum(g.area for _,k,_,g in local[n] if not k))
        best = None
        failed = set()
        orders = list(dict.fromkeys((tuple(large),tuple(reversed(large)),tuple(target),tuple(reversed(target)))))
        for order in orders:
            placed = {}
            for n in order:
                p = nearest(n,placed)
                if p is None:
                    failed.add(n)
                    # Retry with constrained parts first. A larger radius cannot
                    # fix a narrow slot already occupied by an easier part.
                    priority = tuple(sorted(large,key=lambda m:m not in failed))
                    if len(orders)<10 and priority not in orders:
                        orders.append(priority)
                    break
                placed[n]=p
            else:
                for n in reversed(order):
                    if placed[n]!=target[n]:
                        old = placed.pop(n)
                        placed[n]=nearest(n,placed) or old
                if best is None or cost(placed)<cost(best):
                    best=placed
        if best is None:
            result.update(reason="no complete placement found within search budget",
                          exhausted_refs=sorted(failed))
            return _with_corrections(report,board)
        placed=best
    move = {n:placed[n] for n in target if placed[n]!=origin[n]}
    result.update(place=move,status=("projected" if blocked else "exact") if move else "unchanged",
                  deviation_mm=displacement(placed))
    if move:
        estimates = dict(max_deviation_mm=cost(placed)[1],sum_squared_deviation_mm2=cost(placed)[0])
        entry = dict(id=digest([snapshot.saved.board_sha256,move])[:16],place=move,estimates=estimates)
        report.update(legal=1,alternatives=[entry],frontier=[entry])
    return _with_corrections(report,board)


def plan(snapshot, spec, protected=()):
    if isinstance(spec,dict) and "requested" in spec:
        if spec.keys()-{"requested","fixed","radius_mm","step_mm","clearance_mm"}:
            raise ValueError("projection accepts requested, fixed, radius_mm, step_mm and clearance_mm")
        report = project(snapshot,protected=protected,**spec)
        return annotate_fixed(snapshot.board,report,spec.get("fixed",()),protected)
    roles = ("drive", "feed", "return", "sensitive")
    if not isinstance(spec,dict) or spec.keys()-{"move","angles",*roles,"step_mm","rounds","limit","clearance_mm","corridor_mm"}:
        raise ValueError("expected move, paths and optional angles, step_mm, clearance_mm, corridor_mm, rounds, limit")
    names = spec.get("move")
    width = spec.get("corridor_mm", max(.25, getattr(snapshot.board.rules, "track_min", 0.)))
    angles = spec.get("angles",[0,90,180,270])
    step, clearance = spec.get("step_mm",.5), spec.get("clearance_mm",0.)
    rounds, limit = spec.get("rounds",2), spec.get("limit",4)
    numeric = lambda x: type(x) in (int,float) and isfinite(x)
    if (not isinstance(names,list) or not names or not all(isinstance(n,str) and n for n in names)
            or len(names)!=len(set(names)) or not isinstance(angles,list) or not angles
            or not all(numeric(a) for a in angles) or not numeric(step) or step<=0
            or not numeric(clearance) or clearance<0 or not numeric(width) or width<=0
            or type(rounds)!=int or not 1<=rounds<=12
            or type(limit)!=int or not 1<=limit<=100):
        raise ValueError("invalid group, orientations or search budget")
    if any(not isinstance(spec.get(r,[]),list) for r in roles) or not any(spec.get(r) for r in roles):
        raise ValueError("provide ordered [net, source, sink] legs")
    b = snapshot.board
    outline = sh.union_all(b.outline)
    if outline.is_empty:
        raise ValueError("placement needs a closed board outline")
    sh.prepare(outline)
    counts = Counter(f.ref for f in b.footprints)
    # Fixed mounting holes often share a placeholder reference. Retain every
    # obstacle but never offer ambiguous terminals or a move on such a group.
    parts = {(f.ref if counts[f.ref] == 1 else (f.ref, i)): f
             for i, f in enumerate(b.footprints) if f.pads}
    for n in names:
        if counts[n]!=1 or n not in parts:
            raise ValueError(f"unknown or ambiguous part {n}")
        if mounting(parts[n]) or parts[n].locked or parts[n].edge_cuts or any(p.net in protected for p in parts[n].pads):
            raise ValueError(f"fixed or protected part {n}")
    origin = {n:(f.x,f.y,f.rot%360) for n,f in parts.items()}
    initial = tuple(origin[n] for n in names)
    terminals = defaultdict(list)
    layers = {}
    nets = defaultdict(list)
    fallback = []
    for n,f in parts.items():
        if not f.courtyard:
            fallback.append(f.ref)
        for p in f.pads:
            if p.net:
                a = place_geom(pad_shape(p),0,0,0,f.side).centroid
                pin = (n,a.x,a.y)
                if isinstance(n, str):
                    terminals[p.net,f"{n}.{p.number}"].append(pin)
                layers[p.net,f"{n}.{p.number}"] = set(p.layers)
                nets[p.net].append(pin)
    paths = []
    partners = defaultdict(list)
    for role,leg in ((r,l) for r in roles for l in spec.get(r,[])):
        if not isinstance(leg,list) or len(leg)!=3 or not all(isinstance(a,str) for a in leg) or leg[1]==leg[2]:
            raise ValueError("invalid current path")
        pair = []
        for key in leg[1:]:
            options = terminals[leg[0],key]
            if len(options)!=1:
                raise ValueError(f"unknown or ambiguous terminal {key}")
            pair.append(options[0])
        paths.append((role,leg,*pair))
        for a,bpin in (pair,pair[::-1]):
            if a[0]!=bpin[0]:
                partners[a[0]].append((a,bpin))
    drive = [(a,bpin) for role,_,a,bpin in paths if role=="drive"]
    closed = len(drive)>=2 and all(a[0]==bpin[0] for (_,a),(bpin,_) in zip(drive,drive[1:]+drive[:1]))
    if not any(p[0] in names for _,_,a,bpin in paths for p in (a,bpin)):
        raise ValueError("group must include a path terminal")
    touched = [v for v in nets.values() if any(p[0] in names for p in v)]

    @lru_cache(None)
    def shape(n, angle):
        return _extent(parts[n],angle)

    @lru_cache(8192)
    def located(n,pose):
        x,y,angle=pose
        return {s:translate(g,x,y) for s,g in shape(n,angle).items()}

    fixed = defaultdict(list)
    for n in sorted(parts.keys()-set(names), key=str):
        for side,g in located(n,origin[n]).items():
            fixed[side].append(g)
    for f in b.footprints:
        if not f.pads:
            if not f.courtyard:
                fallback.append(f.ref)
            for side,g in _extent(f,f.rot).items():
                fixed[side].append(translate(g,f.x,f.y))
    fixed_parts = {s:sh.union_all(gs) for s,gs in fixed.items()}
    owners = {parts[n].uuid:n for n in names if parts[n].uuid}
    attached = defaultdict(list)
    for k in b.keepouts:
        if k.footprint in owners:
            attached[owners[k.footprint]].append(k)
            continue
        if k.footprints or k.pads:
            for s in ('F','B'):
                if s+'.Cu' in k.layers:
                    fixed[s].append(k.outline)
    obstacles = {s:sh.union_all(gs) for s,gs in fixed.items()}
    for g in obstacles.values():
        sh.prepare(g)

    @lru_cache(8192)
    def areas(n,pose):
        # Rule polygons already include the original side flip.
        x,y,a = origin[n]
        return [(k, place_geom(translate(k.outline,-x,-y),*pose[:2],pose[2]-a,'F'))
                for k in attached[n]]

    edge_violation = _edge_screen(b,outline,parts)

    @lru_cache(8192)
    def legal_pose(n,pose):
        if edge_violation(n,pose):
            return False
        for s,g in located(n,pose).items():
            if not outline.covers(g) or (s in obstacles and obstacles[s].intersects(g)):
                return False
            if clearance and (outline.boundary.distance(g)<clearance or
                              (s in obstacles and obstacles[s].distance(g)<clearance)):
                return False
        for k,g in areas(n,pose):
            if (k.pads or k.footprints) and any(
                    s+'.Cu' in k.layers and g.intersects(h) for s,h in fixed_parts.items()):
                return False
        return True

    def legal(state):
        prior = defaultdict(list)
        for n,pose in zip(names,state):
            if pose!=origin[n] and not legal_pose(n,pose):
                return False
            for k,g in areas(n,pose):
                if k.pads or k.footprints:
                    for m,q in zip(names,state):
                        if m!=n and (pose!=origin[n] or q!=origin[m]) and any(
                                s+'.Cu' in k.layers and g.intersects(h) for s,h in located(m,q).items()):
                            return False
            for side,g in located(n,pose).items():
                for h,moved in prior[side]:
                    if not moved and pose==origin[n]:
                        continue
                    if g.intersects(h) or (clearance and g.distance(h)<clearance):
                        return False
                prior[side].append((g,pose!=origin[n]))
        return True

    def points(state):
        poses = dict(origin, **dict(zip(names,state)))
        def point(pin):
            n,u,v=pin
            x,y,a=poses[n]
            dx,dy=rotate(u,v,a)
            return (x+dx,y+dy)
        return point

    # Dilate foreign copper by half the requested width plus spacing. Measure
    # clipped centerline length, analogous to stage.pathways.blocked_length.
    radius = width/2 + max(clearance, getattr(b.rules,"clearance",0.))
    channels = []
    unresolved = []
    for role,leg,_,_ in paths:
        net,a,z = leg
        common = sorted(layers[net,a] & layers[net,z] & {'F.Cu','B.Cu'})
        channels.append(common)
        if not common:
            unresolved.append(leg)

    def pad_blocks(f,pose):
        for p in f.pads:
            for layer in p.layers:
                if layer in ('F.Cu','B.Cu'):
                    yield layer,p.net,place_geom(pad_shape(p,layer),*pose,f.side).buffer(radius)

    static = []
    for f in b.footprints:
        if f.ref not in names:
            static.extend(pad_blocks(f,(f.x,f.y,f.rot)))
    for k in b.keepouts:
        if k.tracks and k.footprint not in owners:
            static.extend((layer,None,k.outline.buffer(radius)) for layer in k.layers)
    for t in b.tracks:
        static.append((t.layer,t.net,track_line(t).buffer(t.width/2+radius)))
    for v in b.vias:
        static.extend((layer,v.net,sh.Point(v.x,v.y).buffer(v.size/2+radius)) for layer in v.layers)
    tree = sh.STRtree([g for _,_,g in static])
    interior = outline.buffer(-radius)

    @lru_cache(4096)
    def dynamic(n,pose):
        blocks = list(pad_blocks(parts[n],pose))
        for k,g in areas(n,pose):
            if k.tracks:
                blocks.extend((layer,None,g.buffer(radius)) for layer in k.layers)
        return blocks

    def corridors(state,point):
        blocks = [row for n,p in zip(names,state) for row in dynamic(n,p)]
        for (role,leg,a,z),common in zip(paths,channels):
            if not common:
                continue
            u,v = point(a),point(z)
            line = sh.LineString((u,v))
            near = [static[i] for i in tree.query(line)] + blocks
            options = []
            outside = line.difference(interior)
            for layer in common:
                # Count occupied length once even where several foreign pads overlap.
                hits = [g for ly,net,g in near if ly==layer and net!=leg[0] and g.intersects(line)]
                clipped = outside.union(line.intersection(sh.union_all(hits))) if hits else outside
                entries = 0 if clipped.is_empty else sum(clipped.distance(sh.Point(p))<=width for p in (u,v))
                options.append((entries,round(clipped.length,6),layer))
            entries,length,layer = min(options)
            yield dict(role=role,leg=leg,layer=layer,blocked_entries=entries,congestion_mm=length)

    axes = ["direct_mm","net_span_mm","longest_mm"]
    axes.extend(r+"_mm" for r in roles if spec.get(r))
    if closed:
        axes.append("fan_mm2")
    if any(channels):
        axes.extend(["blocked_entries","congestion_mm"])

    def score(state):
        point=points(state)
        lengths=[dist(point(a),point(z)) for _,_,a,z in paths]
        span=sum(max(axis)-min(axis) for net in touched for axis in zip(*map(point,net)))
        metrics = Counter(direct_mm=sum(lengths),net_span_mm=span,longest_mm=max(lengths))
        for (role,*_),length in zip(paths,lengths):
            metrics[role+"_mm"]+=length
        if closed:
            # Absolute triangle fan prevents cancellation across crossed ideal links.
            q=[point(pin) for pair in drive for pin in pair]
            cx,cy=map(mean,zip(*q))
            metrics["fan_mm2"]=sum(abs((x-cx)*(v-cy)-(y-cy)*(u-cx))
                                    for (x,y),(u,v) in zip(q,q[1:]+q[:1]))/2
        for row in corridors(state,point):
            metrics["blocked_entries"]+=row["blocked_entries"]
            metrics["congestion_mm"]+=row["congestion_mm"]
        return tuple(round(metrics[k],6) for k in axes)

    scores = {}
    seen = {initial}
    def consider(state):
        if state not in seen:
            seen.add(state)
            if legal(state):
                scores[state]=score(state)

    orientations=sorted(set(a%360 for a in angles))
    beam=[initial]
    for level in range(rounds):
        delta=step/(2**level)
        for state in beam:
            for rotated in _group_rotations(state,orientations):
                consider(rotated)
            point=points(state)
            for i,n in enumerate(names):
                x,y,rot=state[i]
                # Rotated pad alignment plus tangencies at the other loop parts.
                targets=[(point(pin),pin[0],local) for local,pin in partners[n]]
                for angle in orientations:
                    g=shape(n,angle)[parts[n].side]
                    x0,y0,x1,y1=g.bounds
                    locations={(x,y)}
                    for dx in (-delta,0,delta):
                        for dy in (-delta,0,delta):
                            locations.add((x+dx,y+dy))
                    if not level:
                        for (tx,ty),ref,local in targets:
                            px,py=rotate(*local[1:],angle)
                            tx,ty=tx-px,ty-py
                            pose=state[names.index(ref)] if ref in names else origin[ref]
                            bounds=located(ref,pose).get(parts[n].side)
                            if bounds is None:
                                locations.add((tx,ty))
                                continue
                            a,b0,c,d=bounds.bounds
                            gap=clearance+max(delta/2,width)
                            for shift in (-delta,0,delta):
                                locations.update([(a-x1-gap,ty+shift),(c-x0+gap,ty+shift),
                                                  (tx+shift,b0-y1-gap),(tx+shift,d-y0+gap)])
                    for u,v in sorted(locations):
                        consider(state[:i]+((round(u,5),round(v,5),angle),)+state[i+1:])
            for dx,dy in ((delta,0),(-delta,0),(0,delta),(0,-delta)):
                consider(tuple((x+dx,y+dy,a) for x,y,a in state))
        beam=_diverse(_front(scores),max(4,limit),axes) or [initial]
    front=_front(scores)
    chosen=_diverse(front,limit,axes)
    def entry(state):
        move={n:p for n,p in zip(names,state) if p!=origin[n]}
        return dict(id=digest([snapshot.saved.board_sha256,move])[:16],place=move,
                    estimates=dict(zip(axes,scores[state])))
    report = dict(schema="haslam.review.placement/1",board_sha256=snapshot.saved.board_sha256,
                scope="Planar placement proxies only. Corridors screen straight same-face links against current "
                      "foreign copper and track keepouts. Rip up affected routes, reroute, refill, DRC and remeasure."
                      + (f" {len(unresolved)} legs omitted from corridors for lack of a shared outer layer."
                         if unresolved else ""),
                corridor_mm=width, drive_closed=closed, unresolved_corridors=unresolved,
                pad_edge_clearance_mm=getattr(b.rules,"edge_clearance",0.),
                baseline_corridors=list(corridors(initial,points(initial))),
                request=spec, fallback_extents=sorted(fallback), tried=len(seen)-1, legal=len(scores),
                baseline=dict(zip(axes,score(initial))),
                alternatives=[dict(entry(s),focus=axis,corridors=list(corridors(s,points(s))))
                              for s,axis in chosen.items()],
                frontier=[entry(s) for s,_ in front])
    return annotate_fixed(b,report,(),protected)
