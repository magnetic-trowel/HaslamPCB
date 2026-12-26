# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""One scheduling policy for geometry, component assignments and physical refinement."""
from collections import Counter,defaultdict
from math import sqrt
import numpy as np
from adaptive16t import Adaptive,gaps
from unified16s import evidence,served,key_of
from joint16 import digest,signature,vector
from module16q import promotion


def verification_order(records,groups,axes):
    """Complete whole layouts. Use native estimates only, with no access to loaded results."""
    from pareto10 import prune
    pools = defaultdict(dict)
    hosts = defaultdict(set)
    for layout,keys in groups.items():
        for k in keys:
            r = records[k]
            for host,(delta,victim) in zip(r['coverage'],r['loading'],strict=True):
                h = tuple(host)
                hosts[layout].add(h)
                m = dict(r['metrics'],loss_W=r['metrics']['loss_W']+delta)
                pools[h][k] = [*vector(m,axes),victim]
    credit = Counter()
    for pool in pools.values():
        keys = sorted(prune(pool))
        for k,gain in zip(keys,credit_share([pool[k] for k in keys])):
            credit[records[k]['layout']] += 1/len(keys)+float(gain)
    seen = set()
    visits = Counter()
    remaining = set(groups)
    while remaining:
        def merit(layout):
            cost = 1+len(groups[layout])*len(hosts[layout])
            new = len(hosts[layout]-seen)
            novelty = sum(1/(1+visits[h]) for h in hosts[layout])
            return bool(new),new/cost,(credit[layout]+novelty)/cost,layout
        layout = max(remaining,key=merit)
        remaining.remove(layout)
        seen.update(hosts[layout])
        visits.update(hosts[layout])
        yield layout


def queue(d,archive,groups):
    records = {}
    from joint16 import read
    for name,keys in groups.items():
        fit = read(d/(name+'.route'))['fits']
        for k in keys:
            records[k] = dict(archive['records'][k],coverage=fit)
    return verification_order(records,groups,archive['axes'])


def ports(interfaces,fitter):
    from boundary16q import sheet
    hosts,models = [],[]
    for i,site in enumerate(interfaces):
        for h,case in enumerate(site['cases']):
            fit = fitter.fit(site,case)
            if fit:
                *_,R,transfer = sheet(case,fit[1],np.eye(2)[None])
                hosts.append([i,h])
                models.append([R.tolist(),transfer.tolist()])
    return hosts,models


def loading(m,rows,f,models):
    """First host correction with unchanged native currents. Never accepted as a solve."""
    from interference16j import currents
    moment = np.asarray([row['port_moment'] for row in rows])[:,:2,:2]
    harmonic = np.asarray([currents(m,row,f['R'],f['L'])[0,:2] for row in rows])
    loss = np.asarray([x['loss_W'] for x in rows])
    return [[float((loss+(moment*R).sum(axis=(1,2))).max()-loss.max()),
             float(abs(harmonic @ transfer).max())] for R,transfer in models]


def credit_share(values):
    """Approximate exclusive dominated volume using common deterministic targets."""
    from scipy.stats import qmc
    v = np.asarray(values)
    dim = v.shape[1]
    if dim not in TARGETS:
        TARGETS[dim] = qmc.Sobol(dim,seed=49043).random_base2(7)
    targets = v.min(axis=0)+1.1*np.ptp(v,axis=0)*TARGETS[dim]
    mask = (v[:,None,:]<=targets).all(axis=2)
    covered = mask.sum(axis=0)
    return (mask & (covered==1)).sum(axis=1)/max(1,np.count_nonzero(covered))


TARGETS = {}


def priorities(records,layouts,axes,elite,turn):
    """Equal voice per served host. Select a different extreme on each visit."""
    pools = defaultdict(list)
    for k in sorted(elite):
        base = layouts[records[k]['layout']]
        r = records[k]
        local = dict(zip(map(tuple,base.get('fits',[])),r.get('loading',[])))
        for host in served(base):
            penalty,pickup = local.get(host,(0.,0.))
            m = dict(r['metrics'],loss_W=r['metrics']['loss_W']+penalty)
            pools[host].append((k,[*vector(m,axes),pickup]))
    credit = Counter()
    for host,pool in sorted(pools.items()):
        axis = (turn+sum(host))%(len(axes)+1)
        winner = min(pool,key=lambda row:row[1][axis])[0]
        credit[winner] += 1/sqrt(len(pool))
        for (k,_),gain in zip(pool,credit_share([v for _,v in pool])):
            credit[k] += float(gain)
    return credit


def pitch_for(records,name,axes):
    return min([promotion(records,name,axes)]+[r['pitch_mm'] for r in records.values()
               if r['layout']==name and 'pitch_mm' in r])


def physical(rec):
    m = rec['metrics']
    losses = rec.get('split',{})
    total = max(m['loss_W'],1e-15)
    c = m['copper_W']/total
    field = [m[k] for k in ('electric_V','magnetic_V','ground_V')]
    return dict(copper=c,electric=field[0]/max(sum(field),1e-15),
                coil=losses.get('L1',0.)/total,switch=losses.get('U1',0.)/total)


def temper(before,after,estimate,share):
    """Trade signed pickup against Joule savings, only inside newly available copper."""
    profiles = []
    for fraction in (1.,.5,0.):
        tracks = [b._replace(width=round(a.width+fraction*(b.width-a.width),3))
                  if a.net in ('SW','LX') and a.width<b.width else b
                  for a,b in zip(before,after,strict=True)]
        if profiles and tracks==profiles[0][0]:
            continue
        profiles.append((tracks,estimate(tracks)))
    def regret(axis):
        v = [p[axis] for t,p in profiles]
        return [(x-min(v))/max(max(v)-min(v),1e-18) for x in v]
    scores = [(1-share)*a+share*b for a,b in zip(regret('weighted_squares'),regret('noise_V'))]
    return profiles[scores.index(min(scores))][0]


class Fusion(Adaptive):
    anchor = None

    def start(self,index,protected):
        # Retain exploration of unvisited footprints and alternating broad starts.
        if self.anchor and self.starts%2:
            g,stack,pour = self.next_cell
            if self.visits[g] and (self.visits[self.next_cell] or self.starts>=2*len(self.groups)):
                old = self.anchor['model']
                split = self.anchor.get('split',{})
                edge = split.get('edge_in_U1',0.)
                loss = {'fs':edge,'magnet':split.get('L1',0.),'card':split.get('U1',0.)-edge}
                available = {k for k in loss if any(m[k]!=old[k] for f in self.groups for m in f)}
                driver = max((k for k in loss if k in available),key=loss.get,default='fs')
                def part(m):
                    return m[driver] if driver=='fs' else m[driver]['mpn']
                choices = [(self.visits[k],self.summary[k]['loss_W'],k,i,m)
                           for i,family in enumerate(self.groups) for m in family
                           if part(m)!=part(old) and self.summary[k:=digest(m)]]
                if choices:
                    _,_,k,i,m = min(choices,key=lambda x:x[:4])
                    self.next_cell = i,stack,pour
                    self.visits[self.next_cell] += 1
                    self.visits[i] += 1
                    self.visits[k] += 1
                    self.starts += 1
                    hint = dict(self.pilots[k]['intent'],graded=True,quiet=True,driver=driver)
                    return ((f'g{index:05}',m,hint,self.seed+101*index,None,stack,max(self.widths),pour),
                            'parts',None,protected)
        return super().start(index,protected)

    def select(self,records,layouts,bank,completed,active,attempted,warm,full,reserve):
        # Geometry and assignment share the same frontier, worker pool and clock.
        self.coverage(records,layouts,active)
        elite,n,rate = evidence(records,layouts,self.axes,completed,active)
        missing,fits = gaps(self.sites,records,layouts,completed,active)
        self.anchor = min((records[k] for k in elite),key=lambda r:r['metrics'].get('cycle_loss_W',r['metrics']['loss_W']),default=None)
        busy = {x['name'] for x in active}
        if full:
            cross = self.assignment(records,layouts,set(elite),busy,attempted,warm)
            if cross:
                b,_,k = cross
                return cross,dict(action='assign',site=b['site_id'],parent_key=k,
                                  pitch=pitch_for(records,b['name'],self.axes))
            return None,dict(action='start')
        jobs = completed+active
        attempts = Counter(x['decision']['site'] for x in jobs if x['decision']['action']=='start')
        waiting = Counter(x['decision']['site'] for x in active)
        i = min(range(len(self.sites)),key=lambda i:(len(fits[i]),waiting[i],attempts[i]))
        info = dict(action='start',cell=self.next_cell,site=i,reason='diversity')
        if missing:
            _,i,h = min(missing,key=lambda z:(bool(attempts[z[1]]),z[0][0],len(fits[z[1]])+waiting[z[1]],
                                              z[0][3]+attempts[z[1]]/sqrt(len(jobs)+1),z[1:]))
            info.update(site=i,target=h,unshifted=bool(attempts[i]%2),reason='coverage')
        options = [k for k in sorted(elite) if records[k]['layout'] not in busy]
        if not options or n['start']<max(len(self.sites),2*len(self.groups)):
            return None,info
        weight = priorities(records,layouts,self.axes,elite,n['edit'])
        pending = Counter(x['decision']['action'] for x in active)
        trials = Counter(x['decision'].get('parent_key') for x in jobs if x['decision']['action']=='edit')
        # Give a descending lineage a further step while measured gains last.
        progress = {}
        for x in completed:
            k = key_of(x)
            prior = x['decision'].get('parent_key')
            if k in elite and prior in records and x['decision']['action']=='edit':
                a,b = (records[t]['metrics'] for t in (prior,k))
                progress[k] = max(0.,*(1-b[t]/max(a[t],1e-15) for t in ('loss_W','noise_V','copper_W')))
        def merit(k):
            p = physical(records[k])
            return (weight[k]+sqrt(elite[k]))*(1+p['copper']+p['electric']+progress.get(k,0.))/(1+trials[k])
        key = max(options,key=merit)
        r = records[key]
        base = layouts[r['layout']]
        mix = physical(r)
        warm_keys = {k for k in options if records[k]['layout'] in warm}
        variant = self.assignment(records,layouts,warm_keys,busy,attempted,warm)
        fraction = len(missing)/sum(len(site['cases']) for site in self.sites)
        scores = {'edit':rate('edit')*(1+mix['copper']+mix['electric'])/(1+pending['edit']),
                  'start':rate('start')*(1+fraction)/(1+pending['start'])}
        if variant:
            part = physical(records[variant[2]])
            scores['assign'] = rate('assign')*(1+part['switch']+part['coil'])/(1+pending['assign'])
            count = sum(v['layout']==variant[0]['name'] for v in records.values())
            scores['assign'] *= (1-fraction/2)/count
        action = max(scores,key=scores.get)
        if variant and reserve and (not missing or n['assign']<n['start']):
            action = 'assign'
        elif missing and (not fits[i] or n['start']<=n['edit']+n['assign']):
            action = 'start'
        elif n['edit']**2<=len(jobs):
            action = 'edit'
        elif variant and n['assign']**2<n['start']:
            action = 'assign'
        if action=='start':
            return None,info
        if action=='assign':
            b,_,donor = variant
            return variant,dict(action=action,reason='shared_field',rates=scores,site=b['site_id'],
                                warm=b['name'] in warm,parent_key=donor,pitch=pitch_for(records,b['name'],self.axes))
        donors = sorted(k for k in elite if layouts[records[k]['layout']]['site_id']!=base['site_id']
                        and signature(records[k]['model'])==signature(r['model']))
        def value(op):
            pressure = mix['copper'] if op in ('cluster','paths','descent') else 0.
            if op in ('joint','tighten','descent'):
                pressure += mix['electric']
            return rate(op)+pressure+int(not n[op] and op in ('joint','rotate','paths','cluster','descent','shoulder'))
        self.context = base,r,donors and donors[0],n,value,records,layouts
        return None,dict(site=base['site_id'],action='edit',parent_key=key,reason='host_extreme',
                         rates=scores,physical=mix)

    def edit(self,job,decision,protected):
        task,op,method,guard = super().edit(job,decision,protected)
        parent = task[4]
        p = physical(self.context[1])
        parent['field_trade'] = p['electric']
        if p['electric']>p['copper']:
            parent['target'] = 0
            if op=='descent':
                parent['descent']['target'] = 'noise_V'
        return task,op,method,guard
