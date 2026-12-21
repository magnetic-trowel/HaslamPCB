# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Loaded, loss-directed changes to a routed power module. Units are mm and mW."""
from collections import Counter
from dataclasses import replace
from math import dist,cos,sin,radians,floor
from pathlib import Path
from subprocess import SubprocessError
import shapely as sh
import numpy as np
from joint16 import read,save,parts,require,file_hash,digest
from board15 import emit,Return,load,nets_for,saved_fills
from evolve16d import Track,guard,obstacle,obstacles,shapes,tracks_of,BOARD,body,ANGLES
from stage15 import WIDTHS


def affordable(t,room,limit):
    bounds = min(room(t),limit,2*t.line().distance(BOARD.boundary))
    return floor(100*bounds+1e-7)/100


def grow(ts,obs,loss,limit,protected,*,ties=None,fast=False):
    """Preserve the centerline. Offer free-side copper alongside a crowded run."""
    tracks = ts.copy()
    obstacles_by_track = list(map(obstacle,tracks))
    if fast:
        from material16z import indexed
        query = indexed(obs,obstacles_by_track,limit)
    for i in sorted(loss,key=loss.get,reverse=True):
        t = ts[i]
        if t.net in protected or not loss[i] or t.width>=limit:
            continue
        room = query if fast else guard(obs+obstacles_by_track)
        width = affordable(t,room,limit)
        if width>t.width:
            tracks[i] = t._replace(width=width)
            obstacles_by_track[i] = obstacle(tracks[i])
        if width>=limit or dist(t.a,t.b)<=t.width:
            continue
        d = np.subtract(t.b,t.a)
        normal = d[::-1]*[-1.,1.]/np.linalg.norm(d)
        best = max(width,t.width)
        side = None
        for scale in (.25,.5,.75,1.):
            for sign in (-1,1):
                shift = sign*scale*(limit-t.width)/2
                a,b = np.array([t.a,t.b])+shift*normal
                trial = Track(tuple(np.round(a,6)),tuple(np.round(b,6)),t.layer,t.net,t.width)
                w = affordable(trial,room,limit)
                # Require material overlap along the whole run. A displaced
                # lane never replaces the original pad, tee or via connection.
                if w>0 and abs(shift)<(t.width+w)/2-.05 and abs(shift)+(t.width+w)/2>best:
                    side = trial._replace(width=w)
                    best = abs(shift)+(t.width+w)/2
        if side:
            tracks.append(side)
            obstacles_by_track.append(obstacle(side))
            if ties is not None:
                ties.extend(Track(a,b,side.layer,side.net,min(t.width,side.width))
                            for a,b in zip(t[:2],side[:2]) if a!=b)
    return tracks


def shove(ts,vs,p,pos,angles,bus,loss,protected,limit):
    """Move blocking bends and drills together with all incident trace ends."""
    import shapely.ops as ops
    tracks,holes = ts.copy(),vs.copy()
    pads = obstacles(p,pos,angles,[],None)
    for i in sorted(loss,key=loss.get,reverse=True):
        hot = tracks[i]
        if not loss[i] or hot.net in protected or hot.width>=limit:
            continue
        line = hot.line()
        obs = obstacles(p,pos,angles,holes,bus)+list(map(obstacle,tracks))
        old = max(hot.width,affordable(hot,guard(obs),limit))
        if old>=limit:
            continue
        options = []
        for j,(x,y,n) in enumerate(holes):
            if n!=hot.net and n not in protected and line.distance(sh.Point(x,y))<limit/2+.55:
                options.append(((x,y),n,j))
        for t in tracks:
            if t.layer==hot.layer and t.net!=hot.net and t.net not in protected:
                for pt in (t.a,t.b):
                    if line.distance(sh.Point(pt))<(limit+t.width)/2+.24:
                        options.append((pt,t.net,None))
        best = 0
        for pt,n,j in dict.fromkeys(options):
            point = sh.Point(pt)
            if any(g.distance(point)<.4 for g,_,_,_ in pads):
                continue
            if j is None and any(dist(pt,v[:2])<.4 for v in holes):
                continue
            ids = [k for k,t in enumerate(tracks) if t.net==n and pt in t[:2] and (j is not None or t.layer==hot.layer)]
            if not ids or j is None and len(ids)!=2:
                continue
            delta = np.subtract(pt,ops.nearest_points(line,point)[0].coords[0])
            if not np.linalg.norm(delta):
                continue
            remaining = [v for k,v in enumerate(holes) if k!=j]
            fixed = obstacles(p,pos,angles,remaining,bus)+[obstacle(t) for k,t in enumerate(tracks) if k not in ids]
            room = guard(fixed)
            for step in (.25,.5,1.,2.):
                q = tuple(np.round(pt+step*delta/np.linalg.norm(delta),5))
                trial = tracks.copy()
                if j is not None:
                    if any(dist(q,v[:2])<.8 for v in remaining) or any(g.distance(sh.Point(q))<.5 for g,_,_,_ in pads):
                        continue
                    if min(affordable(Track(q,q,z,n,.6),room,limit) for z in (0,1))<.6:
                        continue
                penalty = 0.
                for k in ids:
                    t = tracks[k]
                    e = t._replace(a=q) if t.a==pt else t._replace(b=q)
                    if e.a==e.b or affordable(e,room,limit)<t.width:
                        break
                    trial[k] = e
                    penalty += loss.get(k,0)*max(0.,dist(e.a,e.b)/dist(t.a,t.b)-1)
                else:
                    moves = holes.copy()
                    if j is not None:
                        moves[j] = (*q,n)
                    width = affordable(hot,guard(obstacles(p,pos,angles,moves,bus)+list(map(obstacle,trial))),limit)
                    if width>old and (gain:=loss[i]*(1-old/width)-penalty)>best:
                        best,winner = gain,(trial,moves)
        if best:
            tracks,holes = winner
            # Rebuild loss attribution before spending another displacement.
            break
    return tracks,holes


def twin(ts,vs,p,pos,angles,bus,barrels,protected):
    """Bridge both sides of a loaded drill with a parallel plated path."""
    tracks,holes = ts.copy(),vs.copy()
    for i in sorted(barrels,key=barrels.get,reverse=True):
        x,y,n = vs[i]
        if n in protected or barrels[i]<=0:
            continue
        obs = obstacles(p,pos,angles,holes,bus)
        all_items = obs+list(map(obstacle,tracks))
        room = guard(all_items)
        lands = [g for g,z,_,_ in obs if z==0]
        pad = sh.STRtree(lands)
        choices = []
        for radius in (.9,1.3):
            for a in ANGLES:
                pt = round(x+radius*cos(radians(a)),5),round(y+radius*sin(radians(a)),5)
                q = sh.Point(pt)
                if not BOARD.covers(q.buffer(.5)) or len(pad.query(q,predicate='dwithin',distance=.5)):
                    continue
                if any(dist(pt,(u,v))<.8 for u,v,_ in holes):
                    continue
                pair = [Track((x,y),pt,l,n,.6) for l in (0,1)]
                widths = [affordable(t,room,1.) for t in pair]
                if min(widths)<.6:
                    continue
                choices.append((sum(radius/w for w in widths),pt,
                                [t._replace(width=w) for t,w in zip(pair,widths)]))
        if choices:
            _,pt,pair = min(choices)
            holes.append((*pt,n))
            tracks.extend(pair)
    return tracks,holes


def zones(ts,loss,bus,protected,limit,quiet):
    """Allocate nonoverlapping local pours in descending order of path loss."""
    rank = Counter()
    for i,value in loss.items():
        t = ts[i]
        if t.layer or t.net in protected or quiet and t.net in ('SW','LX'):
            continue
        rank[t.net] += value
    taken = sh.GeometryCollection()
    result = []
    for n,w in rank.most_common():
        if not w:
            continue
        lines = [ts[i].line() for i in loss if ts[i].net==n and not ts[i].layer and loss[i]>0]
        skin = sh.union_all(lines).buffer(limit*.75,quad_segs=2)
        fill = skin.difference(taken).intersection(BOARD.buffer(-.25))
        for part in sh.get_parts(fill):
            if part.geom_type!='Polygon' or not part.area:
                continue
            # KiCad clips competing nets and drills. Never fill through
            # a previously claimed outline when simplifying the corridor.
            g = sh.Polygon(part.exterior).simplify(.12)
            if g.is_empty or not g.is_valid or g.buffer(-.2).is_empty or g.intersects(taken):
                continue
            if not any(g.intersection(edge).length>0 for edge in lines):
                continue
            result.append(Return(n,'F.Cu',tuple(g.exterior.coords[:-1]),{'seed':g.representative_point().coords[0]},'seed'))
            taken = taken.union(g.buffer(.27))
    return result


def bridge(ts,p,pos,angles,obs,loss,limit,protected):
    """Compare direct parallel pad paths with winding routes on dissipative nets."""
    lands = [(n,pt,k) for k,v in p.items() for n,_,pt in shapes(v,pos[k],angles.get(k,0))]
    rank = Counter()
    for i,v in loss.items():
        rank[ts[i].net] += v
    result = ts.copy()
    for net,w in rank.most_common():
        if net in protected or not w:
            continue
        room = guard(obs+list(map(obstacle,result)))
        graph = [(pt,k) for n,pt,k in lands if n==net]
        for i,(a,k) in enumerate(graph):
            for b,j in graph[:i]:
                if j==k or a==b:
                    continue
                t = Track(a,b,0,net,limit)
                width = affordable(t,room,limit)
                if width>=.2:
                    result.append(t._replace(width=width))
    return result


def predictor(receiver):
    """Reciprocity estimate at fs with frozen return current and terminal phasors."""
    from scipy.spatial.distance import cdist
    probes = np.array(receiver['probes'])
    lengths = np.array(receiver['lengths'])
    initial = complex(*receiver['initial'])
    def estimate(paths):
        change = 0j
        for key,old,new in paths:
            # A positive injection now flows from the new land to the old one.
            a,b = np.array([(*new,0.),(*old,0.)])*1e-3
            N = max(1,int(np.ceil(np.linalg.norm(b-a)/.00045)))
            q = a+((np.arange(N)+.5)/N)[:,None]*(b-a)
            q[:,2] = receiver['top']*.001  # domain height in mm, probe coordinates in metres
            d2 = cdist(q,probes,'sqeuclidean')
            A = (1e-7/np.sqrt(d2+receiver['radius']+(.0001)**2)) @ lengths
            change += complex(*receiver['currents'][key])*(A.mean(axis=0) @ (b-a))
        return abs(initial+2j*np.pi*receiver['fs']*change)
    return estimate


def relocate(m,p,pos,angles,ts,vs,bus,loss,protected,limit,turn,receiver=None,exclude=(),*,launch=False):
    """Move a two-terminal power part and reconnect both of its exits as a unit."""
    from package15b import drives
    from compact16f import pins
    pads = pins(p,pos,angles)
    locations = {k+'.'+str(a[0]):pt for k,v in p.items()
                 for a,(_,g,pt) in zip(v['lands'],pads[k],strict=True)}
    pairs = [pair for drive in drives(m['kind']) for pair in drive]
    weights = Counter()
    for i,w in loss.items():
        weights[ts[i].net] += w
    bodies = {k:body(v,pos[k],angles.get(k,0)) for k,v in p.items()}
    items = []
    for k,v in p.items():
        if k in exclude or len(pads[k])!=2 or v['package']=='wire' or any(n in protected for n,_,_ in pads[k]):
            continue
        goals = []
        for land,(n,g,pt) in zip(v['lands'],pads[k]):
            key = k+'.'+str(land[0])
            targets = [locations[q] for a in pairs if key in a for q in a if q!=key]
            if not targets:
                break
            goals.append(targets)
        if launch:
            # Shorten high-resistance launches and retain targets for parts
            # outside the power-drive list (feedback and compensation).
            goals = []
            penalties = []
            for n,g,pt in pads[k]:
                exits = [(loss.get(i,0),dist(*t[:2])/t.width,q)
                         for i,t in enumerate(ts) if not t.layer and t.net==n
                         for u,q in (t[:2],t[:2][::-1]) if g.covers(sh.Point(u)) and not g.covers(sh.Point(q))]
                if exits:
                    w,s,q = max(exits)
                    goals.append([q])
                    penalties.append((w+1)*s)
                else:
                    goals.append([pt])
                    penalties.append(1.)
        if len(goals)!=2:
            continue
        def cost(lands):
            if launch:
                return sum(w*dist(p[2],q[0]) for p,q,w in zip(lands,goals,penalties))
            return sum(weights[n]*min(dist(pt,q) for q in targets) for (n,g,pt),targets in zip(lands,goals))
        prior = cost(pads[k])
        for deg in ANGLES:
            if turn and deg==angles.get(k,0):
                continue
            origin = np.asarray(pos[k])
            target = np.mean([np.mean(points,axis=0) for points in goals],axis=0)
            sites = [origin+f*(target-origin) for f in (.25,.5,.75,1.)]
            sites.extend(origin+radius*np.array([cos(radians(a)),sin(radians(a))])
                         for a in ANGLES for radius in (1.,2.5,5.))
            for xy in sites:
                xy = tuple(np.round(xy,4))
                if launch:
                    from evolve16d import transform
                    lands = None
                    delta = prior-sum(w*dist(transform(land[1:3],xy,deg),goal[0])
                                      for land,goal,w in zip(v['lands'],goals,penalties))
                else:
                    lands = list(shapes(v,xy,deg))
                    delta = prior-cost(lands)
                if delta>0:
                    items.append((delta,k,xy,deg,lands))
    estimate = predictor(receiver) if receiver else None
    if receiver and receiver.get('broadband'):
        from flow16x import harmonics
        estimate = harmonics(receiver)
    best = None
    for gain,k,xy,a,lands in sorted(items,key=lambda x:-x[0]):
        if best and gain<=best[0]:
            break
        b = body(p[k],xy,a)
        if not BOARD.covers(b) or any(b.distance(g)<.25 for j,g in bodies.items() if j!=k):
            continue
        if lands is None:
            lands = list(shapes(p[k],xy,a))
        if any(g.distance(sh.Point(x,y))<.5 for _,g,_ in lands for x,y,_ in vs):
            continue
        newpos = dict(pos,**{k:xy})
        newangles = dict(angles,**{k:a})
        obs = obstacles(p,newpos,newangles,vs,bus)+list(map(obstacle,ts))
        if any(g.distance(h)<r+.200001 for n,g,_ in lands for h,z,o,r in obs if z!=1 and o!=n):
            continue
        # Reterminate leaf strokes. Leave junctions and via centers fixed.
        changed = ts.copy()
        valid = True
        for (n,g,pt),(_,old,_) in zip(lands,pads[k],strict=True):
            for i,t in enumerate(ts):
                if t.net!=n or t.layer:
                    continue
                for j,q in enumerate((t.a,t.b)):
                    if not old.covers(sh.Point(q)) or g.covers(sh.Point(q)):
                        continue
                    if sum(q in e[:2] for e in ts if e.net==n and not e.layer)>1 or (*q,n) in vs:
                        continue
                    e = t._replace(**{'ab'[j]:pt})
                    if e.a==e.b:
                        valid = False
                        break
                    width = affordable(e,guard(obs),t.width)
                    if width<.2:
                        valid = False
                        break
                    changed[i] = e._replace(width=width)
        if not valid:
            continue
        obs = obstacles(p,newpos,newangles,vs,bus)+list(map(obstacle,changed))
        leads = []
        for n,g,pt in lands:
            choices = []
            room = guard(obs+list(map(obstacle,leads)))
            for edge in changed:
                if edge.net!=n or edge.layer:
                    continue
                line = edge.line()
                if g.distance(line)<edge.width/2-.02:
                    choices.append((0.,None))
                    break
                q = line.interpolate(line.project(sh.Point(pt))).coords[0]
                t = Track(pt,q,0,n,.2)
                width = affordable(t,room,limit)
                if width>=.2:
                    choices.append((dist(pt,q)/width,t._replace(width=width)))
            if not choices:
                break
            _,lead = min(choices,key=lambda x:x[0])
            if lead:
                leads.append(lead)
        else:
            value = gain/(1+sum(dist(t.a,t.b)/t.width for t in leads))
            if estimate:
                v = estimate([(k+'.'+str(land[0]),old[2],new[2])
                              for land,old,new in zip(p[k]['lands'],pads[k],lands,strict=True)])
                base = abs(complex(*receiver['initial']))
                if receiver.get('broadband'):
                    base = estimate([])
                if base+v:
                    value *= base/(base+v)
            if not best or value>best[0]:
                best = value,newpos,newangles,changed+leads
    require(best,'no productive joint placement')
    return best[1:]


def plane(bus,spread,host,pose,limit):
    from shapely.affinity import rotate,translate
    require(bus and host,'no return reference')
    free = sh.Polygon(host['free_mm'])
    if host.get('sensitive_mm'):
        free = free.difference(sh.LineString(host['sensitive_mm']).buffer(host['clearance_mm']+.02))
    dx,dy = pose['offset_mm']
    free = rotate(translate(free.buffer(-host['clearance_mm']-.02),-dx,-dy),-pose['angle_deg'],origin=(0,0))
    old = sh.Polygon((spread or bus).outline)
    proposed = old.convex_hull.buffer(2*limit,quad_segs=2).intersection(free).intersection(BOARD.buffer(-.25))
    candidates = [g for g in sh.get_parts(proposed) if g.geom_type=='Polygon' and g.covers(old) and not g.interiors]
    require(candidates,'no space for larger return')
    return replace(bus,outline=tuple(candidates[0].exterior.coords[:-1]))


def build(d,key,evidence,mode,host=None,*,reduce=False):
    record = read(d/(key+'.json'))
    r = read(d/(record['layout']+'.route'))
    m = record['model']
    path = d/(r['name']+'.kicad_pcb')
    require(file_hash(path)==r['sha']==evidence['sha'] and evidence['key']==key,'stale parent')
    board = load(path)
    p,pos,angles = parts(m),r['pos'],r.get('angles',{})
    vs = [(v.x,v.y,v.net) for v in board.vias]
    ts = tracks_of(board)
    bus = Return(**r['distribution_bus']) if r.get('distribution_bus') else None
    spread = replace(bus,outline=r['thermal_outline']) if bus and r.get('thermal_outline') else None
    require((not r.get('added_zones') or r.get('zone_records')) and (bus or r.get('zone_records') or not r.get('fills_mm2')),'unsupported parent zone')
    protected = set(read(d/'policy.json').get('protected',[]))
    routing = read(d/'input.json')['routing']
    limit = max(routing['widths'] or WIDTHS)
    powers = lambda kind:{x['index']:x['mW'] for x in evidence['rows'] if x['kind']==kind and x['mW'] is not None}
    loss,barrels = powers('track'),powers('via')
    actions = mode.split('+')
    material = actions[0] in ('unpair','prune')
    require(set(actions)<=set('plane compact pour quiet select knee pair hottest shove wide bridge launch move turn field flow lean cluster shield unpair prune'.split()),'unknown operator')
    require(routing['pours']!='off' or not {'plane','pour','quiet'}.intersection(actions),'pours disabled')
    if bus is None and ('plane' in actions or 'compact' in actions):
        require(not r.get('fills_mm2'),'unrecorded parent zones')
        # Trace-only returns have no verified back-plane stitching. Spread the
        # existing launches with front pours instead of inventing a floating plane.
        actions = [a for a in actions if a not in ('plane','compact')]+['pour']
    if 'compact' in actions:
        require(routing['pours']!='off' and bus and bus.net not in protected,'fixed return')
        spread = replace(bus,outline=tuple(sh.Polygon((spread or bus).outline).buffer(limit/2,quad_segs=2).intersection(BOARD.buffer(-.25)).exterior.coords[:-1]))
    if 'plane' in actions:
        require(bus and bus.net not in protected,'fixed return')
        spread = plane(bus,spread,host,evidence['pose'],limit)
    if 'launch' in actions or 'move' in actions or 'turn' in actions or 'field' in actions:
        pos,angles,ts = relocate(m,p,pos,angles,ts,vs,spread or bus,loss,protected,limit,'turn' in actions,
                                 evidence['receiver'] if 'field' in actions else None,launch='launch' in actions)
    if 'cluster' in actions:
        from flow16x import cluster
        pos,angles,ts,vs = cluster(m,p,pos,angles,ts,vs,spread or bus,loss,protected,limit,evidence['receiver'])
    if 'shove' in actions:
        ts,vs = shove(ts,vs,p,pos,angles,bus,loss,protected,limit)
    if 'hottest' in actions or 'knee' in actions:
        # Natural break at the largest drop between consecutive barrel losses
        # on a log scale can be dominated by nearly idle vias. Instead maximize
        # cumulative recovered share minus the fraction of drilled holes.
        ranked = Counter(barrels).most_common()
        if ranked:
            curve = np.cumsum([w for _,w in ranked])
            cost = np.arange(1,len(curve)+1)/len(curve)
            count = 1 if 'hottest' in actions else 1+int(np.argmax(curve-cost*curve[-1]))
            barrels = dict(ranked[:count])
        actions.append('pair')
    if 'select' in actions:
        # Effective number of contributors, based on inverse concentration.
        sq = sum(w*w for w in barrels.values())
        count = int(np.ceil(sum(barrels.values())**2/sq)) if sq else 0
        barrels = dict(Counter(barrels).most_common(count))
        actions.append('pair')
    obs = obstacles(p,pos,angles,vs,bus if 'plane' in actions else spread or bus)
    extra = [Return(**z) for z in r.get('zone_records',[])]
    if 'pair' in actions:
        ts,vs = twin(ts,vs,p,pos,angles,bus if 'plane' in actions else spread or bus,barrels,protected)
        obs = obstacles(p,pos,angles,vs,bus if 'plane' in actions else spread or bus)
    ties = []
    if 'wide' in actions:
        fixed = protected|{'LX','SW','SW1','SW2'} if 'shield' in actions else protected
        ts = grow(ts,obs,loss,limit,fixed,ties=ties,fast=reduce)
    if 'bridge' in actions:
        excluded = protected|{'SW','LX','SW1','SW2'} if 'shield' in actions else protected
        ts = bridge(ts,p,pos,angles,obs,loss,limit,excluded)
    if 'pour' in actions or 'quiet' in actions:
        extra = zones(ts,loss,bus,protected,limit,'quiet' in actions)
    if 'shield' in actions and extra:
        from flow16x import contour
        if 'lean' in actions:
            extra = contour(extra,ts,loss,limit)
    if set(actions)&{'lean','flow','shield'}:
        from flow16x import redistribute
        ts = redistribute(ts,obs,loss,limit,protected,actions,fast=reduce)
    change = {}
    if material:
        from board15 import shape_board,Process
        from material16z import candidates,remove
        _,_,_,_,foil,gap = shape_board(path,Process(),board=board)
        options = candidates(ts,vs,loss,barrels,protected,bus,foil,gap,evidence['receiver'])
        ts,vs,selected = remove(ts,vs,options,actions[0])
        change = dict(eligible=len(options),removed=selected)
    original = ts
    if reduce:
        from material16z import canonical,outlines
        before = len(ts)
        ts = canonical(ts,protected)
        extra = outlines(extra)
        change.update(strokes_before=before,strokes_after=len(ts))
    codes = {net:i for i,net in enumerate(sorted(nets_for(p)),1)}
    grid = lambda x:round((x-11)*10,5)
    lines = [(*map(grid,(*t.a,*t.b)),t.layer,codes[t.net],t.width) for t in ts]
    vias = [(grid(x),grid(y),codes[n]) for x,y,n in vs]
    name = ('trim-' if reduce else 'power-')+digest([key,evidence['sha'],mode,evidence['split'],host,evidence['pose']])[:16]
    target = d/(name+'.kicad_pcb')
    # KiCad uses explicit endpoints for dangling-track checks. Preserve
    # the unreduced edit as a fallback, including the original lane ties.
    variants = [lines]
    if ties:
        variants.append(lines+[(*map(grid,(*t.a,*t.b)),t.layer,codes[t.net],t.width) for t in ties])
    fallback = reduce and len(original)>len(ts)
    if fallback:
        variants.append([(*map(grid,(*t.a,*t.b)),t.layer,codes[t.net],t.width) for t in original+ties])
    for i,variant in enumerate(variants):
        try:
            geometry = emit(target,p,pos,r['stack'],(variant,vias),None,bus=bus,spread=spread,angles=angles,zones=extra,stable=True)
            if fallback and i==len(variants)-1:
                change.update(strokes_after=len(original),restored=True)
            break
        except ValueError as exc:
            if i==len(variants)-1 or str(exc)!='connectivity or DRC failure':
                raise
    require(geometry['copper']!=r['copper'],'unchanged')
    child = name+'-attached'
    save(d/(name+'.route'),dict(r,**geometry,angles=angles,name=name,model=m,parent=r['name'],strategy=mode,added_zones=len(extra),zone_records=[vars(z) for z in extra]))
    save(d/(child+'.json'),dict(layout=name,model=m,attachment_only=True,parent=key))
    return dict(key=child,mode=mode,**change,moved={k:(v,angles.get(k,0)) for k,v in pos.items() if tuple(v)!=tuple(r['pos'][k]) or angles.get(k,0)!=r.get('angles',{}).get(k,0)},vias=len(vs),fills=len(extra),area=geometry['fills_mm2'])
