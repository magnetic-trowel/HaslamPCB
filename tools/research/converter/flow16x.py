# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Continuous material allocation and reciprocal current-loop proposals."""
from math import dist
import numpy as np
import shapely as sh
from scipy.spatial.distance import cdist
from copper16w import (Track,guard,obstacle,obstacles,affordable,relocate,require,
                        load,read,BOARD)
from board15 import shape_board,Process,PLATING_M


def harmonics(receiver):
    """Signed mutual voltage from the displaced leads for nine switch harmonics."""
    probes = np.array(receiver['probes'])
    lengths = np.array(receiver['lengths'])
    decode = lambda pairs:np.array([complex(*p) for p in pairs])
    base = decode(receiver['background'])
    currents = {k:decode(v) for k,v in receiver['tones'].items()}
    omega = 2j*np.pi*receiver['fs']*np.arange(1,10)
    def estimate(paths):
        change = np.zeros_like(base)
        for key,old,new in paths:
            a,b = np.array([(*new,0.),(*old,0.)])*.001
            n = max(1,int(np.ceil(np.linalg.norm(b-a)/.00045)))
            q = a+((np.arange(n)+.5)/n)[:,None]*(b-a)
            q[:,2] = receiver['top']*.001
            d2 = cdist(q,probes,'sqeuclidean')
            A = (1e-7/np.sqrt(d2+receiver['radius']+1e-8)) @ lengths
            change += currents[key]*(A.mean(axis=0) @ (b-a))
        return float(np.linalg.norm(base+omega*change))
    return estimate


def cluster(m,p,pos,angles,ts,vs,bus,loss,protected,limit,receiver):
    """Block-coordinate move with joint acceptance and attached via translation."""
    from evolve16d import shapes
    start = pos
    moved = set()
    for _ in range(2):
        pos,angles,ts = relocate(m,p,pos,angles,ts,vs,bus,loss,protected,limit,False,
                                 dict(receiver,broadband=True),moved)
        moved = {k for k in pos if tuple(pos[k])!=tuple(start[k])}
    require(len(moved)>=2,'no joint move')
    holes = vs.copy()
    fixed = set(map(tuple,bus.sites.values())) if bus else set()
    pads = obstacles(p,pos,angles,[],None)
    for j,(x,y,n) in enumerate(vs):
        if (x,y) in fixed or n in protected:
            continue
        candidates = [k for k in sorted(moved) if any(net==n for net,_,_ in shapes(p[k],pos[k],angles.get(k,0)))]
        if not candidates:
            continue
        k = min(candidates,key=lambda k:dist(start[k],(x,y)))
        ids = [i for i,t in enumerate(ts) if t.net==n and (x,y) in t[:2]]
        if not ids or min(dist(start[k],q) for i in ids for q in ts[i][:2])>limit:
            continue
        q = tuple(np.round(np.array([x,y])+np.subtract(pos[k],start[k]),5))
        other = holes[:j]+holes[j+1:]
        if any(dist(q,v[:2])<.8 for v in other) or any(g.distance(sh.Point(q))<.5 for g,_,_,_ in pads):
            continue
        room = guard(obstacles(p,pos,angles,other,bus)+list(map(obstacle,ts)))
        if any(affordable(Track(q,q,z,n,.6),room,limit)<.6 for z in (0,1)):
            continue
        trial = ts.copy()
        for i in ids:
            t = ts[i]
            e = t._replace(a=q) if t.a==(x,y) else t._replace(b=q)
            if e.a==e.b or affordable(e,room,limit)<t.width:
                break
            trial[i] = e
        else:
            ts = trial
            holes[j] = (*q,n)
    return pos,angles,ts,holes


def redistribute(ts,obs,loss,limit,protected,actions,*,fast=False):
    """Minimize sum(P_i*w_i/u_i + lambda*length_i*u_i) with local clearance bounds."""
    result = ts.copy()
    obstacles_by_track = list(map(obstacle,result))
    if fast:
        from material16z import indexed
        query = indexed(obs,obstacles_by_track,limit)
    positive = [w/(dist(*ts[i][:2])*ts[i].width) for i,w in loss.items() if w>0 and dist(*ts[i][:2])]
    if not positive:
        return result
    price = np.median(positive) if 'lean' in actions else np.mean(positive)/8
    sense = sh.union_all([t.line() for t in ts if t.net=='FB'])
    for i in sorted(loss,key=loss.get,reverse=True):
        t = ts[i]
        length = dist(t.a,t.b)
        if not length or t.net in protected or loss[i]<=0:
            continue
        penalty = price
        if 'shield' in actions and t.net in ('LX','SW','SW1','SW2') and not sense.is_empty:
            penalty *= 1+limit/(.2+sense.distance(t.line()))
        goal = np.sqrt(loss[i]*t.width/(length*penalty))
        floor = min(.2,t.width) if 'lean' in actions else t.width
        goal = min(limit,max(floor,goal))
        if abs(goal-t.width)<.01:
            continue
        room = query if fast else guard(obs+obstacles_by_track)
        # Keep land and via launches intact when taking material out.
        if goal<t.width and length<2*t.width:
            continue
        cuts = max(3 if goal<t.width else 1,min(5,int(length/max(t.width,.8))))
        pts = [tuple(q) for q in np.round(np.linspace(t.a,t.b,cuts+1),6)]
        strokes = []
        for a,b in zip(pts,pts[1:]):
            e = t._replace(a=a,b=b)
            width = round(max(floor,min(goal,affordable(e,room,limit))),2)
            if goal<t.width and (a==pts[0] or b==pts[-1]):
                width = t.width
            if strokes and strokes[-1].width==width:
                strokes[-1] = strokes[-1]._replace(b=b)
            else:
                strokes.append(e._replace(width=width))
        result[i] = strokes[0]
        result.extend(strokes[1:])
        obstacles_by_track[i] = obstacle(strokes[0])
        obstacles_by_track.extend(map(obstacle,strokes[1:]))
    return result


def fabrication(values,tariff):
    """Optional marginal fabrication quote, in the supplier's common currency."""
    units = dict(base=1,**values)
    require(isinstance(tariff,dict) and tariff and tariff.keys()<=units.keys() and
            all(type(x) in (int,float) and np.isfinite(x) and x>=0 for x in tariff.values()),
            'invalid fabrication quote')
    return sum(units[k]*rate for k,rate in tariff.items())


def resources(d,key,tariffs=None,ledger=None):
    r = read(d/(read(d/(key+'.json'))['layout']+'.route'))
    path = d/(r['name']+'.kicad_pcb')
    b = load(path)
    _,cu,_,holes,foil,gap = shape_board(path,Process(),board=b)
    if ledger is not None:
        from shared16aa import raw_copper
        if ledger.match(r,read(d/(key+'.json'))['model'],holes,cu,lambda:raw_copper(path,r['sha'])):
            return None
    drilled = sh.union_all([sh.Point(x,y).buffer(radius) for n,x,y,radius in holes])
    area = [sh.union_all([g for (_,l),g in cu.items() if l==layer]).difference(drilled).area
            for layer in ('F.Cu','B.Cu')]
    result = dict(copper_mm2=sum(area),drills=len(b.vias),drill_tools=len({v.drill for v in b.vias}),
                copper_mm3=float(np.dot(area,foil)+sum(np.pi*v.drill*gap*PLATING_M*1000 for v in b.vias)))
    if tariffs is not None:
        require(isinstance(tariffs,dict) and r['stack'] in tariffs,'missing stack fabrication quote')
        result['fabrication_cost'] = fabrication(result,tariffs[r['stack']])
    return result


EXTRA = ('harmonics_V','magnetic_V','electric_V','copper_mm2','drills')


def objectives(result,cost,axes=EXTRA):
    return list(result['v'])+[cost[k] if k in cost else result['metrics'][k] for k in axes]


def contour(zones,ts,loss,limit):
    """Grow connected copper around high loss density and trim lightly loaded shoulders."""
    from dataclasses import replace
    import shapely as sh
    price = np.median([w/(dist(*ts[i][:2])*ts[i].width) for i,w in loss.items() if w>0])
    result = []
    for zone in zones:
        if zone.net in ('LX','SW','SW1','SW2'):
            continue
        if zone.net=='GND':
            result.append(zone)
            continue
        source = sh.Polygon(zone.outline)
        corridors = []
        for i,w in loss.items():
            t = ts[i]
            if t.layer or t.net!=zone.net or not w:
                continue
            radius = min(limit,max(t.width/2,np.sqrt(w*t.width/(price*dist(*t[:2])))/2))
            corridors.append(t.line().buffer(radius,quad_segs=2))
        if not corridors:
            continue
        cut = source.intersection(sh.union_all(corridors).buffer(.18,quad_segs=2))
        for part in sh.get_parts(cut):
            if part.geom_type!='Polygon' or part.buffer(-.2).is_empty:
                continue
            g = sh.Polygon(part.exterior).simplify(.14)
            if not g.is_valid or not source.buffer(.15).covers(g):
                continue
            result.append(replace(zone,outline=tuple(g.exterior.coords[:-1]),
                                  sites={'seed':g.representative_point().coords[0]}))
    return result


class Population:
    def __init__(self,key,evidence,zones,axes):
        self.root = key
        self.axes = axes
        self.traces = {key:evidence}
        self.scores = {}
        self.attempts = set()
        self.zones = zones
        self.first = 'flow+shield+quiet+compact' if zones else 'flow+shield'
        self.plan = [(None,self.first),(7,'bridge+knee+wide+shield'),
                     (None,'cluster+flow+shield'+('+quiet+compact' if zones else '')),
                     (None,'wide+bridge+knee'+('+pour+compact' if zones else '')),
                     (0,'lean+shield'),(None,'cluster+lean+shield'+('+quiet+compact' if zones else ''))]

    def propose(self):
        from pareto10 import prune
        front = sorted(prune(self.scores))
        def best(axis):
            if axis is None or not front:
                return self.root
            return min(front,key=lambda k:self.scores[k][axis%len(self.scores[k])])
        while self.plan:
            axis,mode = self.plan.pop(0)
            k = best(axis)
            if (k,mode) not in self.attempts:
                self.attempts.add((k,mode))
                return k,mode
        modes = ['flow+shove','lean+shield','flow+cluster','wide+bridge+shield','flow+knee','flow+field+turn']
        if self.zones:
            modes.extend(['quiet+shield+lean','pour+wide+bridge'])
        for i in range(len(self.axes)+7):
            k = best(i+len(self.attempts))
            for mode in modes:
                if (k,mode) not in self.attempts:
                    self.attempts.add((k,mode))
                    return k,mode
        return None
