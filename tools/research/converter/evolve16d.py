# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Local edits to front and back copper, with fixed junctions and board-frame millimetres."""
from collections import defaultdict,Counter
from dataclasses import replace
from math import dist,log,sqrt,cos,sin,radians
from random import Random
from typing import NamedTuple
from functools import lru_cache
import re

import numpy as np
import shapely as sh
from shapely.affinity import rotate,translate

from board15 import load,Return,emit,nets_for,require,file_hash
from package15b import parts,BODIES
from place10 import BODY
from kit13 import read,save

ANGLES = tuple(i*22.5 for i in range(16))
CLEAR = .2
BOARD = sh.box(11,11,69,59)


@lru_cache(maxsize=8192)
def _stroke(a,b):
    # Shapely 2 geometries are immutable. Width edits keep the same centerline.
    return sh.LineString((a,b))


class Track(NamedTuple):
    a: tuple
    b: tuple
    layer: int
    net: str
    width: float

    def line(self):
        return _stroke(tuple(self.a),tuple(self.b))


def render_angles(text,angles):
    # circuit9 emits local pad offsets. KiCad stores pad angles in the board frame.
    blocks = text.split('  (footprint ')
    for i,block in enumerate(blocks[1:],1):
        key = re.search(r'\(property "Reference" "([^"]+)"',block)[1]
        angle = angles.get(key,0)
        require(angle in ANGLES,'unsupported angle')
        if angle:
            blocks[i] = re.sub(r'(^[^\n]*?\(at [^()]+|    \(pad "[^"]+" smd rect \(at [^()]+)\)',
                               lambda m:m[1]+f' {angle})',block)
    return '  (footprint '.join(blocks)


def check_angles(board,angles):
    require(set(angles)<={f.ref for f in board.footprints},'unknown rotation')
    for f in board.footprints:
        require(f.side=='F' and abs((f.rot-angles.get(f.ref,0)+180)%360-180)<1e-6
                and all(abs((p.lrot+180)%360-180)<1e-6 for p in f.pads),'changed orientation')


def extent(size,angle):
    c,s = abs(cos(radians(angle))),abs(sin(radians(angle)))
    w,h = size
    return c*w+s*h,s*w+c*h


def transform(point,center,angle):
    u,v = point
    c,s = cos(radians(angle)),sin(radians(angle))
    return (round(center[0]+c*u+s*v,6),round(center[1]-s*u+c*v,6))


def shapes(part,xy,angle):
    for i,x,y,w,h in part['lands']:
        a,b = transform((x,y),xy,angle)
        poly = rotate(sh.box(a-w/2,b-h/2,a+w/2,b+h/2),-angle)
        yield part['pins'][str(i)],poly,(a,b)


def body(part,xy,angle):
    w,h = (BODY|BODIES)[part['package']]
    return translate(rotate(sh.box(-w/2,-h/2,w/2,h/2),-angle),*xy)


def obstacles(p,pos,angles,vias,bus):
    obs = [(g,0,n,0.) for k,part in p.items() for n,g,_ in shapes(part,pos[k],angles.get(k,0))]
    obs += [(sh.Point(x,y),2,n,.30) for x,y,n in vias]
    if bus:
        obs.append((sh.Polygon(bus.outline),1,bus.net,0.))
    return obs


def tracks_of(board):
    return [Track(t.start,t.end,int(t.layer=='B.Cu'),t.net,t.width) for t in board.tracks]


def obstacle(t):
    return t.line(),t.layer,t.net,t.width/2


def guard(obs):
    geo,layer,net,radius = map(np.asarray,zip(*obs))
    def room(t):
        mask = ((layer==2)|(layer==t.layer)) & (net!=t.net)
        line = t.line()
        d = np.min(sh.distance(geo[mask],line)-radius[mask],initial=100.)
        return 2*(d-CLEAR)
    return room


def flux(field,tracks):
    """Attribute solved element Joule heat to nearby same-net copper for proposal ordering."""
    mesh = field['domain'].mesh
    tri = mesh.xyz*1000
    centers = tri.mean(axis=1)
    nets = np.asarray(mesh.nets)
    power = np.zeros(len(tracks))
    for n in set(nets):
        for layer in (0,1):
            ids = [i for i,t in enumerate(tracks) if t.net==n and t.layer==layer]
            if not ids:
                continue
            mask = (nets==n)&((centers[:,2]<field['domain'].top/2)==bool(layer))
            tree = sh.STRtree([tracks[i].line() for i in ids])
            pick = tree.nearest(sh.points(centers[mask,:2]))
            power[ids] = np.bincount(pick,weights=field['element_peak'][mask],minlength=len(ids))
    return [[t.net,*t.line().centroid.coords[0],float(w)] for t,w in zip(tracks,power) if w>0]


def runs(tracks,blocked):
    nodes = defaultdict(list)
    for i,t in enumerate(tracks):
        for xy in (t.a,t.b):
            nodes[t.layer,t.net,xy].append(i)
    seen = set()
    for i,t in enumerate(tracks):
        if i in seen:
            continue
        seen.add(i)
        run = [i]
        for xy in (t.a,t.b):
            while xy not in blocked:
                edges = nodes[t.layer,t.net,xy]
                if len(edges)!=2 or all(k in seen for k in edges):
                    break
                j = next(k for k in edges if k not in seen)
                seen.add(j)
                run.append(j)
                xy = tracks[j].a if tracks[j].b==xy else tracks[j].b
            run.reverse()
        yield run


def profile(length,low,high,penalty):
    """Minimize sheet squares plus an optional step cost. A sharp step is always legal."""
    states = sorted(set(low+high))
    costs = {None:(0.,())}
    for size,lo,hi in zip(length,low,high,strict=True):
        costs = {w:min((old+size/w+penalty*int(prev is not None and prev!=w),path+(w,))
                       for prev,(old,path) in costs.items()) for w in states if lo<=w<=hi}
    return min(costs.values())[1]


def allocate(tracks,obs,vias,loads,heat,limit,penalty,protected,ctx=None):
    # Allocate against the exact swept centerlines.
    candidates = [i for i,t in enumerate(tracks) if t.net in loads and t.net not in protected]
    bounds = [t.width for t in tracks]
    original = list(bounds)
    where = defaultdict(list)
    for n,x,y,w in heat:
        where[n].append((x,y,w))
    def priority(i):
        t = tracks[i]
        x,y = t.line().centroid.coords[0]
        near = sum(w/(1+(x-a)**2+(y-b)**2) for a,b,w in where[t.net])
        if ctx:
            amps = ctx['amps'].get(t)
            if amps is not None:
                return (amps**2*dist(t.a,t.b)/t.width,near)
            return (0.,near)
        return (near,loads[t.net]*dist(t.a,t.b)/t.width)
    all_obs = obs+[obstacle(t) for t in tracks]
    geo,layer,net,radius = map(np.asarray,zip(*all_obs))
    for i in sorted(candidates,key=priority,reverse=True):
        t = tracks[i]
        mask = (net!=t.net)&((layer==2)|(layer==t.layer))
        gap = np.min(sh.distance(geo[mask],geo[len(obs)+i])-radius[mask],initial=100.)
        ceiling = min(limit,np.floor((gap-CLEAR)*200+1e-7)/100)
        bounds[i] = max(original[i],float(ceiling))
        radius[len(obs)+i] = bounds[i]/2
    # One option can trade short wide plateaus for more consistent copper
    # provided the run's total sheet squares do not increase.
    result = tracks.copy()
    for group in runs(tracks,{(x,y) for x,y,_ in vias}):
        if tracks[group[0]].net not in loads or tracks[group[0]].net in protected:
            continue
        lengths = [dist(tracks[i].a,tracks[i].b) for i in group]
        old = [original[i] for i in group]
        ceilings = [bounds[i] for i in group]
        widths = profile(lengths,old,ceilings,penalty)
        if penalty and len(group)>1:
            smooth = profile(lengths,[min(old)]*len(old),ceilings,penalty)
            squares = lambda ws:sum(x/w for x,w in zip(lengths,ws,strict=True))
            if squares(smooth)<=squares(old):
                widths = smooth
        for i,w in zip(group,widths,strict=True):
            result[i] = tracks[i]._replace(width=w)
    return result


def move(p,pos,angles,tracks,vias,bus,loads,rng,swap,protected,turn=False):
    # Keep all unrelated copper immutable. Reconnect the exits of the moved
    # parts to their first fixed vertices, with DRC on the whole result.
    bodies = {k:body(v,pos[k],angles.get(k,0)) for k,v in p.items()}
    pins = {k:list(shapes(v,pos[k],angles.get(k,0))) for k,v in p.items()}
    movable = [k for k,v in p.items() if len(v['lands'])==2 and v['package']!='wire'
               and not any(n in protected for n,_,_ in pins[k])]
    rng.shuffle(movable)
    moves = []
    for k in movable:
        if swap:
            moves.extend({k:(pos[j],angles.get(k,0)),j:(pos[k],angles.get(j,0))}
                         for j in movable if j<k and p[k]['package']==p[j]['package'])
        else:
            x,y = pos[k]
            for a in ANGLES:
                if a!=angles.get(k,0):
                    moves.append({k:((x,y),a)})
            if turn:
                continue
            for dx,dy in ((.5,0),(-.5,0),(0,.5),(0,-.5)):
                moves.append({k:((x+dx,y+dy),angles.get(k,0))})
    # Identify all endpoint contacts, including fan-in at a pin.
    exits = {}
    for k in movable:
        exits[k] = []
        for net,g,_ in pins[k]:
            exits[k].append([(i,j) for i,t in enumerate(tracks) if t.layer==0 and t.net==net
                              for j,xy in enumerate((t.a,t.b)) if g.covers(sh.Point(xy))])
    best = None
    tested = set()
    for action in moves:
        if any(not all(exits[k]) for k in action):
            continue
        changed = {}
        valid = True
        for k,(xy,a) in action.items():
            tested.add(a)
            b = body(p[k],xy,a)
            if not BOARD.covers(b) or any(b.distance(g)<.25 for j,g in bodies.items() if j not in action):
                valid = False
                break
            for (_,_,pt),ends in zip(shapes(p[k],xy,a),exits[k],strict=True):
                for i,j in ends:
                    changed[i] = changed.get(i,tracks[i])._replace(**{'ab'[j]:pt})
        if not valid or any(t.a==t.b for t in changed.values()):
            continue
        gain = sum((dist(*tracks[i][:2])-dist(*t[:2]))*(1+loads.get(t.net,0))/t.width
                   for i,t in changed.items())
        if best and gain<=best[0]:
            continue
        newpos = dict(pos,**{k:v[0] for k,v in action.items()})
        newangles = dict(angles,**{k:v[1] for k,v in action.items()})
        new = [changed.get(i,t) for i,t in enumerate(tracks)]
        obs = obstacles(p,newpos,newangles,vias,bus)
        check = guard(obs+list(map(obstacle,new)))
        if any(check(t)<t.width-1e-6 for t in changed.values()):
            continue
        if any(g.distance(sh.Point(x,y))<.5 for k in action
               for _,g,_ in shapes(p[k],newpos[k],newangles[k]) for x,y,_ in vias):
            continue
        best = gain,newpos,newangles,new,sorted(action)
    if best:
        return (*best[1:],sorted(tested))
    return pos,angles,tracks,[],sorted(tested)


def shortcut(tracks,obs,vias,protected):
    # No edits through a branch point, terminal, via or intentional loop.
    locked = {(x,y) for x,y,_ in vias}
    pads = [g for g,l,_,_ in obs if l==0]
    index = sh.STRtree(pads)
    for t in tracks:
        for pt in (t.a,t.b):
            if len(index.query(sh.Point(pt),predicate='intersects')):
                locked.add(pt)
    # A maze branch often lands halfway along an unsplit segment.
    # Keep both endpoints of a through segment at those T junctions.
    wires = [t.line() for t in tracks]
    tree = sh.STRtree(wires)
    for t in tracks:
        for pt in (t.a,t.b):
            for i in tree.query(sh.Point(pt),predicate='intersects'):
                v = tracks[i]
                if v[2:4]==t[2:4] and pt not in v[:2]:
                    locked.update((pt,v.a,v.b))
    # Only test against the original wiring plus accepted shortcuts.
    extra = []
    check = guard(obs+list(map(obstacle,tracks)))
    output = []
    for group in runs(tracks,locked):
        edges = [tracks[i] for i in group]
        t = edges[0]
        if len(edges)<2 or t.net in protected:
            output.extend(edges)
            continue
        start = t.a if t.b in edges[1][:2] else t.b
        pts = [start]
        for e in edges:
            pts.append(e.b if e.a==pts[-1] else e.a)
        i = 0
        while i<len(edges):
            for j in range(len(edges),i+1,-1):
                if pts[j]==pts[i]:
                    continue
                w = min(e.width for e in edges[i:j])
                candidate = Track(pts[i],pts[j],t.layer,t.net,w)
                if dist(pts[i],pts[j])/w>sum(dist(e.a,e.b)/e.width for e in edges[i:j])+1e-6:
                    continue
                if check(candidate)+1e-7<w or (extra and guard(extra)(candidate)+1e-7<w):
                    continue
                output.append(candidate)
                extra.append(obstacle(candidate))
                i = j
                break
            else:
                output.append(edges[i])
                i += 1
    return output


def stitch(tracks,vias,bus,obs,heat,rng,slide=False):
    # Parallel launch at the highest dissipation accessible ground connection.
    if not bus:
        return tracks,vias
    core = sh.Polygon(bus.outline).buffer(-.42)
    by_site = {(x,y) for x,y,n in vias if n==bus.net}
    copper = obs+list(map(obstacle,tracks))
    room = guard(copper)
    options = []
    for t in tracks:
        if t.net!=bus.net or t.layer or t.b not in by_site:
            continue
        score = sum(w/(1+dist((x,y),t.a)**2) for n,x,y,w in heat if n==bus.net)
        for dx,dy in ((1,0),(-1,0),(0,-1),(0,1)):
            xy = (round(t.b[0]+dx,6),round(t.b[1]+dy,6))
            q = sh.Point(xy)
            if not core.covers(q) or any(dist(xy,(x,y))<.81 for x,y,_ in vias):
                continue
            if any(q.distance(g)<.501+r for g,l,n,r in copper if n!=t.net or (l==0 and r==0)):
                continue
            branch = t._replace(b=xy,width=.3)
            if room(branch)>=.3:
                if slide and (dist(t.a,xy)>=dist(t.a,t.b) or
                              sum(t.b in q[:2] for q in tracks)!=1):
                    continue
                options.append((score+dist(t.a,t.b)/t.width*1e-6,rng.random(),branch,t))
    if options:
        _,_,t,old = max(options)
        if slide:
            # The caller rebinds and checks any mandatory site after moving it.
            tracks = [q for q in tracks if q!=old]
            vias = [v for v in vias if v[:2]!=old.b]
        return tracks+[t],vias+[(*t.b,t.net)]
    return tracks,vias


def redundant_tracks(tracks,protected):
    # Remove only full containment. A parallel path or an intentional stub
    # with any additional copper is left intact even on a power net.
    trees = defaultdict(list)
    for t in sorted(tracks,key=lambda q:-q.width):
        group = trees[t.layer,t.net]
        if t.net not in protected and any(q.width>=t.width and
                max(q.line().distance(sh.Point(pt)) for pt in t[:2])<=(q.width-t.width)/2
                for q in group if q.width>t.width or q[:2]==t[:2]):
            continue
        group.append(t)
    return [t for group in trees.values() for t in group]


def remove_redundant(tracks,vias,bus,protected):
    # A return launch may end only on a zone. Never remove it. A non-stitch
    # drill with copper on one face only is a candidate for removal.
    if bus:
        return vias
    keep = []
    lines = [t.line() for t in tracks]
    for x,y,n in vias:
        point = sh.Point(x,y)
        layers = {t.layer for t,g in zip(tracks,lines) if t.net==n and g.distance(point)<=.30+t.width/2}
        if len(layers)==2 or n in protected:
            keep.append((x,y,n))
    return keep


def refine(path,source,r,m,method,seed,heat,protected,limit):
    require(file_hash(source)==r['sha'],'changed parent')
    rng = Random(seed)
    board = load(source)
    angles = r.get('angles',{})
    check_angles(board,angles)
    p = parts(m)
    pos = r['pos']
    tracks = tracks_of(board)
    vias = [(v.x,v.y,v.net) for v in board.vias]
    bus = Return(**r['distribution_bus']) if r['pour'] else None
    spread = replace(bus,outline=r['thermal_outline']) if r.get('thermal_outline') else None
    loads = r['intent']['loads']
    moved,attempted = [],[]
    settling = method in ('settle','relieve','bypass')
    ctx = None
    if r.get('relax') and (settling or method in ('flow','reinforce','shove','cluster','branch','shoulder','paths','tighten','joint','descent')):
        from relax16f2 import plan,relax
        original = list(tracks)
        ctx = plan(r,tracks,obstacles(p,pos,angles,vias,bus),method)
    predict = None
    if ctx and ctx['level']>=8:
        from guide16l import predictor,tighten
        predict = predictor(p,pos,angles,tracks,r['intent'])
        if ctx['level']>=9 and source.with_suffix('.local.npz').exists():
            from local16m import screen
            predict = screen(source,p,pos,angles,tracks,r['intent'],predict,ctx)
        if r.get('corridor'):
            from portfolio16v import loop_area
            reference = loop_area(p,pos,angles,tracks)
            ctx['corridor'] = r['intent'].get('sensitivity',{})
            # Combine the signed local Maxwell change with a conservative
            # exposure estimate when a move disrupts the old cancellation.
            def predict(ts,xy,rot,base=predict):
                hint = base(ts,xy,rot)
                local = hint['noise_V']
                geometry = hint.get('geometry_V',local)
                hint['noise_V'] = max(abs(r['pickup']+x) for x in (local,geometry))-r['pickup']
                if reference:
                    ratio = loop_area(p,xy,rot,ts)/reference
                    hint['sense_area_ratio'] = ratio
                    hint['noise_V'] += r['induction']*max(0.,ratio-1)
                return hint
        if method=='descent':
            from descent16m import optimize
            if ctx['level']==10:
                from network16n import network
                ctx['network'] = network(tracks,vias,bus,r['intent'],ctx['calls'],
                                         obstacles(p,pos,angles,vias,bus))
            pos,tracks,vias,bus,moved = optimize(p,pos,angles,tracks,vias,bus,ctx,limit,protected,
                                                  predict,seed,**r['descent'])
            if spread:
                spread = replace(spread,sites=bus.sites)
        if method=='joint':
            from local16m import joint
            pos,angles,tracks,vias,bus,moved = joint(p,pos,angles,tracks,vias,bus,r,protected,ctx,predict,limit)
            if spread:
                spread = replace(spread,sites=bus.sites)
        if method=='tighten':
            pos,angles,tracks,vias,moved = tighten(p,pos,angles,tracks,vias,bus,r['intent'],protected,
                                                    ctx,predict,r.get('target',0))
            require(moved or ctx['calls']['kept_pose'],'no movable support group')
    if ctx and method in ('shove','cluster'):
        if method=='cluster':
            ctx['coupled_clearance'] = r.get('coupled_clearance',False)
            from cluster16h import coordinated as shove
        else:
            from corridor16g import shove
        pos,tracks,vias,bus,moved = shove(p,pos,angles,tracks,vias,bus,ctx,limit,protected)
        if spread:
            spread = replace(spread,sites=bus.sites)
    if ctx and method=='flow':
        from relax16f2 import drift
        pos,tracks,moved = drift(p,pos,angles,tracks,vias,bus,ctx,protected)
    if settling:
        from compact16f import compact,bypass
        if method=='bypass':
            original_vias = set(vias)
            pos,angles,tracks,vias,moved = bypass(p,pos,angles,tracks,vias,bus,loads,protected,
                                                   r['intent']['links'],seed%3,ctx)
            if bus:
                removed = [v[:2] for v in original_vias-set(vias) if v[2]==bus.net]
                added = [v[:2] for v in set(vias)-original_vias if v[2]==bus.net]
                if removed:
                    require(len(removed)==len(added)==1,'ambiguous stitch relocation')
                    bus = replace(bus,sites={k:added[0] if tuple(v)==removed[0] else v for k,v in bus.sites.items()})
                    if spread:
                        spread = replace(spread,sites=bus.sites)
        else:
            pos,angles,tracks,vias,moved = compact(p,pos,angles,tracks,vias,bus,loads,protected,
                                                    2*(seed%3)+int(method=='relieve'),ctx=ctx)
        attempted = list(ANGLES)
    if method in ('pose','rotate','swap','all'):
        pos,angles,tracks,moved,attempted = move(p,pos,angles,tracks,vias,bus,loads,rng,method=='swap',protected,method=='rotate')
    obs = obstacles(p,pos,angles,vias,bus)
    # Alternate continuous and graph-changing steps. Re-extract the emitted
    # graph before using its currents for another gradient iteration.
    multi = method=='descent' and ctx and ctx['level']==10
    if multi:
        graph = r['graph_step']
        ctx['calls']['graph_'+str(graph)] += 1
        if graph==1:
            from shift16j import detour
            tracks,holes = detour(tracks,obs,loads,protected,ctx['calls'])
            vias.extend(holes)
            obs = obstacles(p,pos,angles,vias,bus)
    if method in ('shortcut','all','pose','swap') or multi and graph==0:
        tracks = shortcut(tracks,obs,vias,protected)
        tracks = redundant_tracks(tracks,protected)
        vias = remove_redundant(tracks,vias,bus,protected)
    if (method in ('stitch','slide','all') or multi and graph==2) and bus and bus.net not in protected:
        old = set(vias)
        tracks,vias = stitch(tracks,vias,bus,obs,heat,rng,method=='slide')
        if method=='slide' and old!=set(vias):
            removed = next(iter(old-set(vias)))[:2]
            added = next(iter(set(vias)-old))[:2]
            bus = replace(bus,sites={k:added if tuple(xy)==removed else xy for k,xy in bus.sites.items()})
            if spread:
                spread = replace(spread,sites=bus.sites)
    if bus and (method in ('all','stitch') or multi and graph==2) and bus.net not in protected:
        from board15 import thermal_zone
        hub = next(k for k,v in p.items() if 'exits' in v)
        wing = thermal_zone(bus,pos[hub],rng.choice([5,7,9]))
        if wing and (not spread or sh.Polygon(wing.outline).covers(sh.Polygon(spread.outline))):
            spread = wing
    obs = obstacles(p,pos,angles,vias,bus)
    if method=='branch' and ctx:
        from shift16j import detour
        tracks,holes = detour(tracks,obs,loads,protected,ctx['calls'])
        vias.extend(holes)
        obs = obstacles(p,pos,angles,vias,bus)
    if ctx and method not in ('branch','shoulder','paths','tighten','joint','descent'):
        if ctx['level']>=2:
            from relax16f2 import reinforce
            tracks = reinforce(tracks,obs,ctx,limit,protected)
        tracks = relax(tracks,obs,vias,ctx,protected)
    penalty = 0 if method=='sharp' else rng.choice([.05,.25,1.])
    if settling:
        penalty = 1.
    def grow(ts):
        grown = allocate(ts,obs,vias,loads,heat,limit,penalty,protected,ctx)
        if 'field_trade' in r and r['intent'].get('sensitivity'):
            from fusion16u import temper
            from guide16l import predictor
            score = predictor(p,pos,angles,tracks_of(board),r['intent'])
            trial = temper(ts,grown,lambda trial:score(trial,pos,angles),r['field_trade'])
            if ctx:
                ctx['calls']['tempered'] += sum(a!=b for a,b in zip(trial,grown))
            return trial
        return grown
    before = tracks
    if multi or method not in ('tighten','joint','descent'):
        tracks = grow(tracks)
    if ctx and method=='paths':
        from paths16k import paths
        grade = r.get('path_grade',bool(seed%2))
        if predict:
            options = []
            for style in (grade,not grade):
                calls = Counter()
                trial = paths(tracks,obs,vias,limit,loads,protected,calls,style)
                estimate = predict(trial,pos,angles)
                axis = 'noise_V' if r.get('target',0)==0 else 'weighted_squares'
                options.append((estimate[axis],trial,calls))
            _,tracks,calls = min(options,key=lambda row:row[0])
            ctx['calls'].update(calls)
        else:
            tracks = paths(tracks,obs,vias,limit,loads,protected,ctx['calls'],grade)
    extra = Counter()
    if r.get('continuous'):
        if method in ('tighten','joint','descent'):
            tracks = grow(tracks)
        from shift16j import open_side
        current = ctx['amps'] if ctx else dict(zip(tracks_of(board),r['intent']['section_A'],strict=True))
        rank = None
        if r.get('corridor'):
            from portfolio16v import shoulder_score
            rank = shoulder_score(p,pos,angles,tracks_of(board),r['intent'],r['field_trade'])
        tracks = open_side(tracks,obs,limit,loads,protected,extra,current,continuous=True,rank=rank)
        if ctx:
            ctx['calls'].update(extra)
    elif ctx and ctx['level']>=6 and method in ('shoulder','branch','flow','cluster','relieve'):
        from shift16j import open_side
        tracks = open_side(tracks,obs,limit,loads,protected,ctx['calls'],ctx['amps'])
    codes = {net:i for i,net in enumerate(sorted(nets_for(p)),1)}
    grid = lambda x:round((x-11)*10,5)
    lines = [(*map(grid,(*t.a,*t.b)),t.layer,codes[t.net],t.width) for t in tracks]
    drills = [(grid(x),grid(y),codes[n]) for x,y,n in vias]
    result = emit(path,p,pos,r['stack'],(lines,drills),None,bus=bus,spread=spread,angles=angles)
    if protected:
        from mount5 import saved_fills
        def signature(board,path):
            return (sorted((t.net,t.layer,t.start,t.end,t.width) for t in board.tracks if t.net in protected),
                    sorted((v.net,v.x,v.y) for v in board.vias if v.net in protected),
                    sorted((n,l,g.normalize().wkb_hex) for n,l,g in saved_fills(path) if n in protected))
        require(signature(board,source)==signature(load(path),path),'protected geometry changed')
    require(result['copper']!=r['copper'],'no physical edit')
    if bus:
        from dataclasses import asdict
        result['distribution_bus'] = asdict(bus)
    if ctx:
        calls = ctx['calls']
        calls.update(retained=sum((Counter(original)&Counter(tracks)).values()),original=len(original),
                     radius_mm=ctx['radius'],groups=ctx['groups'])
        result.update(pressure=ctx['pressure'],stalls=0 if moved or calls['bends'] else ctx['stalls']+1)
    if predict:
        result['prediction'] = predict(tracks,pos,angles)
    return dict(result,angles=angles,mutation=dict(method=method,work=dict(ctx['calls']) if ctx else dict(extra),moved=moved,angles_tested=attempted,
           transition_cost=penalty,heat_cells=len(heat),segments_removed=len(board.tracks)-len(tracks),
           via_change=len(vias)-len(board.vias),grown=int(sum(t.width>v.width for v,t in zip(before,tracks)))))


METHODS = ('all','rotate','stitch','shortcut','sharp','swap','pose','slide')


def select(jobs,records,axes,layouts,protected):
    """Explore each family first. Learn from frontier survivors per worker second."""
    from joint16 import vector,prune
    valid = {k:vector(r['metrics'],axes) for k,r in records.items() if r['status']=='verified'}
    winners = {records[k]['layout'] for k in prune(valid)} if valid else set()
    counts,cost,success = Counter(),Counter(),Counter()
    for name,r in layouts.items():
        method = r.get('requested')
        if method:
            counts[method] += 1
            cost[method] += r['route_s']+r.get('solve_s',0)
            success[method] += int(name in winners and method==r.get('mutation',{}).get('method'))
    tasks = []
    for job in jobs:
        name,m,demand,seed,parent,stack,width,pour = job
        methods = [a for a in METHODS if a not in ('stitch','slide') or (parent or {}).get('pour',pour)]
        def utility(a):
            if not counts[a]:
                return float('inf')
            # Dimensionless exploration bonus plus relative rate of front entries.
            average = sum(cost.values())/max(1,sum(counts.values()))
            return success[a]*average/max(1.,cost[a])+sqrt(2*log(1+sum(counts.values()))/counts[a])
        method = max(methods,key=utility)
        counts[method] += 1
        if parent:
            stack,pour = parent['stack'],parent['pour']
            width = max(width,parent['width'])
        tasks.append(((name,m,demand,seed,parent,stack,width,pour),method,protected))
    return tasks


def improve_route(task):
    from geometry16 import route,GEOSException,SubprocessError
    from time import perf_counter
    out,job,method,protected = task
    name,m,demand,seed,parent,stack,width,pour = job
    target = out/(name+'.kicad_pcb')
    start = perf_counter()
    errors = []
    # Use a separate candidate file so failure never damages a verified parent.
    base = parent or route((out,*job))
    if not base:
        return None
    source = out/(base['name']+'.kicad_pcb')
    trial = out/(name+'.trial.kicad_pcb')
    for op in dict.fromkeys((method,'sharp')):
        try:
            g = refine(trial,source,base,m,op,seed,demand.get('heat',[]),protected,width)
            trial.replace(target)
            from package15b import network
            r = dict(base,**g)
            r.update(name=name,model=m,seed=seed,parent=parent and parent['name'],width=width,
                     compensation=network(m),intent=demand,failures=errors,requested=method)
            # Earlier route caches refer to the unedited board.
            r.pop('skeleton',None)
            break
        except (ArithmeticError,ValueError,GEOSException,SubprocessError) as e:
            errors.append(str(e)[:100] if not isinstance(e,SubprocessError) else 'DRC execution')
    else:
        # Retry with an independent topology and an unrotated placement.
        if parent and protected:
            save(out/(name+'.failed'),dict(errors=errors,route_s=perf_counter()-start))
            return None
        r = route((out,name,m,demand,seed,None,stack,width,pour)) if parent else base
        if not r:
            return None
        r.update(requested=method,edit_failures=errors)
    r['route_s'] = perf_counter()-start
    save(out/(name+'.route'),r)
    return r
