# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Host-aware search on fixed connector origins in the staging coordinate system."""
from collections import defaultdict,Counter
from math import sqrt
import shapely as sh
import numpy as np
from hybrid16p import Hybrid,prune,vector
from joint16 import require


def region(site):
    free = sh.Polygon(site['free_mm'])
    require(free.is_valid and not free.is_empty,'invalid host region')
    for obstacle in site.get('keepouts_mm',[]):
        free = free.difference(sh.Polygon(obstacle))
    return free.buffer(-site.get('clearance_mm',0.))


def validate(sites):
    require(isinstance(sites,list) and sites,'expected host site list')
    for site in sites:
        require(set(site)<={'anchors','free_mm','keepouts_mm','clearance_mm','cases','revision'} and
                site.get('clearance_mm',0.)>=0,'invalid site')
        free = region(site)
        xy = np.asarray(list(site['anchors'].values()),float)
        require(set(site['anchors'])=={'J1','J2'} and xy.shape==(2,2) and np.isfinite(xy).all()
                and sh.contains_xy(free,*xy.T).all(),'invalid connector origins')


def fits(path,r,m,site):
    from host16p import envelope
    if any(not np.allclose(r['pos'][k],xy,rtol=0,atol=1e-7)
           or r.get('angles',{}).get(k,0)%360 for k,xy in site['anchors'].items()):
        return False
    env = envelope(path,r,m)
    return region(site).covers(env['occupied'])


def banks(records,layouts,axes):
    groups = defaultdict(dict)
    for key,r in records.items():
        if r['status']=='verified':
            groups[layouts[r['layout']]['site_id']][key] = vector(r['metrics'],axes)
    return {i:sorted(prune(group)) for i,group in groups.items()}


def promotion(records,name,axes):
    # Refine when the two uncertainty intervals cannot order a pair.
    for a,x in records.items():
        if x['layout']!=name or x.get('pitch_mm')!=.48 or x['status']!='verified':
            continue
        for b,y in records.items():
            if b==a or y['status']!='verified':
                continue
            for k in ('noise_V','phase_deg'):
                if k in axes and abs(x['metrics'][k]-y['metrics'][k])<=(
                        x['radius'].get(k,0)+y['radius'].get(k,0)):
                    return .24
    return .30


class Modules(Hybrid):
    def __init__(self,sites,*args):
        super().__init__(*args)
        self.sites = sites

    def select(self,records,layouts,bank,completed,active,attempted,warm,full,reserve):
        by_site = banks(records,layouts,self.axes)
        hits = set().union(*by_site.values())
        trials = Counter(x['decision']['site'] for x in completed+active)
        costs = Counter()
        for x in completed:
            costs[x['decision']['site']] += x['duration']
        # Balance unserved interfaces before exploiting demonstrated yield.
        site = min(range(len(self.sites)),key=lambda i:(
            trials[i]>0, bool(by_site.get(i)) or trials[i]>=2,
            (costs[i]+sum(costs.values())/max(1,len(completed))*
             sum(x['decision']['site']==i for x in active))/sqrt(1+len(by_site.get(i,[]))),
            i))
        local = set(by_site.get(site,[]))
        # Score each action against surviving designs across all interfaces.
        # A local vector cannot be discarded by a design that does not fit.
        from scheduler16o import action_rates
        rates = action_rates(completed,active,hits)
        busy = {x['name'] for x in active}
        cross = self.assignment(records,layouts,local,busy,attempted,warm)
        parent = self.parent(records,layouts,local,completed,active)
        if (full or reserve) and not cross:
            cross = self.assignment(records,layouts,hits,busy,attempted,warm)
        choices = ['start']+(['edit'] if parent else [])+(['assign'] if cross else [])
        step = len(active)+len(completed)
        missing = self.coverage(records,layouts,active)
        if cross and (full or reserve):
            action,reason = 'assign','completion'
        elif not local or missing or step-self.last_start>int(sqrt(step)):
            action,reason = 'start','explore'
        else:
            action,reason = max(choices,key=rates.get),'rate'
        info = dict(action=action,reason=reason,rates=rates,site=site)
        if action=='start':
            self.last_start = step
            info['cell'] = self.next_cell
        if action=='edit':
            info['parent_key'] = parent
        if action=='assign':
            info['site'] = cross[0]['site_id']
            info['pitch'] = promotion(records,cross[0]['name'],self.axes)
        return (cross if action=='assign' else None),info


# Specialization of frozen M12e pour10.terminal_layout with constrained sites.
def terminal_layout(parts,seed,links,groups,hub,connectors,*,parent=None,site=None):
    """Place from weighted terminal pairs on the staging outline, in mm.

    links contains (from, to, nonnegative weight). Multiple pads on the
    same package node share a single attraction to the nearest usable exit.
    """
    from random import Random
    from place10 import BODY,legal_sites
    from escape10 import fanout
    rng = Random(seed)
    phase,paths = fanout(parts[hub])
    sizes = {k:np.array(BODY[p['package']])/2 for k,p in parts.items()}
    pins = {}
    for k,p in parts.items():
        for i,x,y,w,h in p['lands']:
            if k==hub and i in paths:
                x,y = np.asarray(paths[i][-1][1])/10-[0,phase/10]
                sizes[k] = np.maximum(sizes[k],np.abs([x,y])+.5)
            pins.setdefault(f'{k}.{i}',[]).append((x,y))
    for group in groups:
        ends = [xy for pin in group for xy in pins[pin]]
        for pin in group:
            pins[pin] = ends
    xy = {hub:np.array([rng.randint(32,48),rng.randint(26,44)+phase/10])}
    for side,k in zip((-1,1),connectors,strict=True):
        xy[k] = np.array([40+25*side,rng.randint(21,49)])
    if parent:
        for k in xy:
            xy[k] = np.array(parent[k])
    if site:
        free_area = region(site)
        for k in connectors:
            xy[k] = np.array(site['anchors'][k],float)
        # Bias the hub toward the terminal midpoint while preserving escape phase.
        mid = np.mean([xy[k] for k in connectors],axis=0)
        xy[hub] += np.rint((mid-xy[hub])*.65)
        if site.get('compact'):
            grid = xy[hub]+np.array([(x,y) for x in range(-6,7,2) for y in range(-6,7,2)])
            valid = grid[sh.contains_xy(free_area.buffer(-np.linalg.norm(sizes[hub])),*grid.T)]
            if len(valid):
                xy[hub] = min(valid,key=lambda q:np.linalg.norm(q-mid)+.35*np.linalg.norm(q-xy[hub]))
        if not free_area.covers(sh.box(*(xy[hub]-sizes[hub]),*(xy[hub]+sizes[hub]))):
            raise ValueError('hub outside host region')
    edges = {k:[] for k in parts}
    peak = max(w for _,_,w in links)
    if not np.isfinite(peak) or peak<=0:
        raise ValueError('missing terminal drive')
    for a,b,w in links:
        ka,kb = a.split('.')[0],b.split('.')[0]
        if not np.isfinite(w) or w<0:
            raise ValueError('invalid terminal weight')
        if ka!=kb:
            edges[ka].append((kb,a,b,w/peak))
            edges[kb].append((ka,b,a,w/peak))
    # Keep passive support nets close to their pins without letting the
    # number of ground pins overwhelm the power path weights.
    nets = {}
    for k,p in parts.items():
        for i,net in p['pins'].items():
            if net:
                nets.setdefault(net,[]).append((k,f'{k}.{i}'))
    for nodes in nets.values():
        for k,a in nodes:
            edges[k].extend((j,a,b,1/len(nodes)**2) for j,b in nodes if k!=j)
    gap = rng.choice([1.3,1.6,2.])
    while len(xy)<len(parts):
        rest = sorted(set(parts)-xy.keys())
        k = max(rest,key=lambda r:sum(w for j,_,_,w in edges[r] if j in xy)*rng.uniform(.8,1.2))
        boxes = np.array([(*pos,*(sizes[j]+sizes[k]+gap)) for j,pos in xy.items()])
        free = legal_sites(*sizes[k],11.+sizes[k][1],boxes)
        if site:
            free = free[sh.contains_xy(free_area.buffer(-np.linalg.norm(sizes[k])),*free.T)]
        if not len(free):
            raise ValueError('no legal terminal placement')
        cost = np.abs(free-xy[hub]).sum(axis=1)*.05
        for j,a,b,w in edges[k]:
            if j in xy:
                offsets = np.array([xy[j]+v-np.asarray(u) for u in pins[a] for v in pins[b]])
                cost += w*np.abs(free[:,None]-offsets).sum(axis=2).min(axis=1)
        if parent:
            cost += rng.random()*np.abs(free-parent[k]).sum(axis=1)
        if site and site.get('avoid'):
            gap_to_line = sh.distance(sh.points(free),sh.LineString(site['avoid']))
            cost += 1./np.maximum(.1,gap_to_line-sizes[k][1])
        count = min(len(free),rng.randint(4,16 if site and site.get('compact') else 48))
        xy[k] = free[rng.choice(np.argpartition(cost,count-1)[:count])]
    return {k:tuple(map(float,xy[k])) for k in parts}
