# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Complementary host searches and compact libraries of physical implementations."""
from collections import Counter,defaultdict
from math import dist
import numpy as np
from scipy.stats import qmc
from fusion16u import Fusion,physical
from pareto10 import prune
from joint16 import read,vector


def spread(records,layouts,axes):
    banks = defaultdict(set)
    for h,pool in projections(records,layouts,axes).items():
        for k in prune(pool):
            banks[h].add(layouts[records[k]['layout']]['copper'])
    return banks


class Portfolio(Fusion):
    def select(self,records,layouts,bank,completed,active,attempted,warm,full,reserve):
        cross,d = super().select(records,layouts,bank,completed,active,attempted,warm,full,reserve)
        if full or reserve or not records or d['action']!='start':
            return cross,d
        # Independent regeneration at interfaces with few distinct physical options.
        groups = spread(records,layouts,self.axes)
        trials = Counter((x['decision']['site'],x['decision'].get('target')) for x in completed+active)
        pending = {(x['decision']['site'],x['decision'].get('target')) for x in active}
        hosts = [(i,h) for i,s in enumerate(self.sites) for h in range(len(s['cases'])) if (i,h) not in pending]
        if not hosts:
            return cross,d
        weak = min(hosts,key=lambda h:(len(groups[h])+trials[h],trials[h],h))
        # Allocate independent starts to poorly served interfaces. Preserve
        # occasional loss-driven part alternatives even under persistent gaps.
        if (not groups[weak] or self.starts%2) and self.starts%3!=0:
            self.anchor = None
            return None,dict(action='start',reason='complement',plain=True,site=weak[0],
                             target=weak[1],cell=self.next_cell)
        return cross,d

    def edit(self,job,decision,protected):
        base,r,donor,n,value,records,layouts = self.context
        field = physical(r)['electric']
        def score(op):
            return value(op)+(field if op in ('tighten','joint','paths') else 0.)
        self.context = base,r,donor,n,score,records,layouts
        task,op,method,guard = super().edit(job,decision,protected)
        task[4]['corridor'] = True
        task[4]['pickup'] = r['metrics']['noise_V']
        task[4]['induction'] = r['metrics']['magnetic_V']
        return task,op,method,guard


def projections(records,layouts,axes):
    pools = defaultdict(dict)
    for k,r in sorted(records.items()):
        if r['status']!='verified':
            continue
        b = layouts[r['layout']]
        for h,(loss,pickup) in zip(b['fits'],r['loading'],strict=True):
            m = dict(r['metrics'],loss_W=r['metrics']['loss_W']+loss)
            pools[tuple(h)][k] = [*vector(m,axes),pickup]
    return pools


def library(records,layouts,axes,limit):
    """Greedy marginal coverage across hosts and normalized objective targets."""
    pools = projections(records,layouts,axes)
    points = qmc.Sobol(len(axes)+1,scramble=True,seed=9049).random_base2(8)
    masks = defaultdict(dict)
    for h,pool in pools.items():
        v = np.asarray(list(pool.values()))
        targets = v.min(0)+1.1*np.ptp(v,axis=0)*points
        for k,row in pool.items():
            masks[k][h] = int.from_bytes(np.packbits((targets>=row).all(axis=1)).tobytes(),'little')
    extremes = defaultdict(set)
    for axis in axes:
        if masks:
            k = min(masks,key=lambda k:vector(records[k]['metrics'],[axis]))
            extremes[k].add(axis)
    covered = {}
    used = Counter()
    keys = []
    auto = limit=='auto'
    curve = []
    total_hosts = len(pools)
    while masks and (auto or len(keys)<limit):
        def score(k):
            gain = sum((bits & ~covered.get(h,0)).bit_count() for h,bits in masks[k].items())
            return len(masks[k].keys()-covered.keys()),len(extremes[k]),gain,-used[records[k]['layout']],len(masks[k])
        k = max(masks,key=score)
        if auto and not any(score(k)[:3]):
            break
        keys.append(k)
        used[records[k]['layout']] += 1
        for h,bits in masks.pop(k).items():
            covered[h] = covered.get(h,0)|bits
        if auto:
            curve.append((len(covered),sum(b.bit_count() for b in covered.values()),len(used)+len(keys)))
    if auto and keys:
        # Preserve projected fit coverage and each axis champion. Then choose
        # the largest excess of fractional joint coverage over fractional work.
        eligible = [i for i,(n,_,_) in enumerate(curve) if n==total_hosts and
                    all(k in keys[:i+1] for k in extremes if extremes[k])]
        def knee(i):
            _,benefit,cost = curve[i]
            return benefit/max(1,curve[-1][1])-cost/curve[-1][2]
        return keys[:max(eligible,key=knee)+1]
    return keys


def choose(d,archive,limit):
    layouts = {name:read(d/(name+'.route')) for name in
               {archive['records'][k]['layout'] for k in archive['ranked']}}
    return library(archive['records'],layouts,archive['axes'],limit)


def loop_area(p,pos,angles,tracks):
    """Unsigned projected triangles around the package return centroid, in mm².
    A ranking proxy for partial layouts, not the reciprocal field integral.
    """
    from compact16f import pins
    hub = next((k for k in p if 'exits' in p[k] and k in pos),None)
    if hub is None:
        return 0.
    parts = {k:v for k,v in p.items() if k in pos and (k==hub or 'FB' in v['pins'].values())}
    pads = pins(parts,pos,angles)
    ground = [pt for n,_,pt in pads[hub] if n=='GND']
    if not ground:
        return 0.
    x,y = np.mean(ground,axis=0)
    def triangle(a,b):
        return abs((a[0]-x)*(b[1]-y)-(a[1]-y)*(b[0]-x))*.5
    area = sum(triangle(t.a,t.b) for t in tracks if t.net=='FB')
    for k,lands in pads.items():
        if k!=hub:
            area += sum(triangle(a,b) for n,_,a in lands if n=='FB' for m,_,b in lands if m=='GND')
    return float(area)


def corridor(net,start,goals,obs,width,ctx):
    """Offer a larger soft keepout on the most influential switch nodes.
    Respect real clearance at both terminals. Retain ordinary escapes on failure.
    """
    import shapely as sh
    from guide16l import straight
    from relax16f2 import visible
    weights = {k.split('/')[1]:abs(w) for k,w in ctx['corridor'].items() if k.split('/')[0]==net}
    if not any(weights.values()) or not goals or start in goals:
        return
    scale = sum(map(abs,ctx['corridor'].values()))
    inflated = []
    for g,z,n,r in obs:
        gap = weights.get(n,0.)/scale
        room = gap*max(width,2*r)
        if room:
            free = g.distance(sh.Point(start))-r-.2-width/2
            room = min(room,max(0.,free*.5))
        inflated.append((g,z,n,r+room))
    trial = straight(net,start,goals,inflated,width)
    if trial is None:
        trial = visible(net,start,goals,inflated,width,ctx['calls'])
    if trial is None:
        return
    direct = straight(net,start,goals,obs,width)
    if direct is None:
        direct = visible(net,start,goals,obs,width,ctx['calls'])
    if not direct or trial==direct:
        return trial
    ctx['calls']['corridors'] += 1
    # Penalize parallel exposure over the length of the route. Opposite
    # copper remains relevant, with extra separation for the other foil.
    sources = [(g,z,weights[n]/scale,r) for g,z,n,r in obs if n in weights]
    def cost(option):
        score = 0.
        for t in option[0]:
            length = dist(t.a,t.b)
            pts = sh.line_interpolate_point(t.line(),[.1127,.5,.8873],normalized=True)
            burden = sum(w*np.mean(1/(.25+(z==1)+np.maximum(0,sh.distance(pts,g)-r)**2))
                         for g,z,w,r in sources)
            score += length*(1+burden)
        return score
    if cost(trial)<cost(direct):
        ctx['calls']['diverted'] += 1
        return trial
    return direct


def shoulder_score(p,pos,angles,ts,intent,share):
    from guide16l import predictor
    from noise16i import VICTIMS
    estimate = predictor(p,pos,angles,ts,intent)
    # Preserve the other side of each mutual term, including its routed copper.
    env = {}
    def rank(t,options,widths,costs,feasible,work):
        if t.net not in ('SW','LX',*VICTIMS):
            return costs
        if t.net not in env:
            env[t.net] = [e for e in ts if (e.net in VICTIMS if t.net in ('SW','LX') else e.net in ('SW','LX'))]
        old = estimate(env[t.net]+[t],pos,angles)['noise_V']
        physical = np.full(len(costs),np.inf)
        for i in np.flatnonzero(feasible):
            trial = [x._replace(width=float(w)) for x,w in zip(options[i],widths[i])]
            physical[i] = estimate(env[t.net]+trial,pos,angles)['noise_V']-old
        work['coupling_trials'] += int(feasible.sum())
        def relative(v):
            return (v-np.min(v[feasible]))/max(1e-18,np.ptp(v[feasible]))
        score = relative(costs)
        score[feasible] = (1-share)*score[feasible]+share*relative(physical)[feasible]
        return score
    return rank
