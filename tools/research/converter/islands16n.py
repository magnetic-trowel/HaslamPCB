# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Asynchronous islands with measured, per-axis progress and matched grid deltas."""
from collections import Counter,defaultdict
from math import log,sqrt
from joint16 import vector,digest,signature


def paired(a,b,axes):
    """Evidence for retiring b from the *breeding* set only.

    Require dominance on the primary sample, matched grid changes and
    corresponding component excursions. Keep incomparable experiments.
    """
    if a.get('pitch_mm')!=b.get('pitch_mm') or a['model']!=b['model']:
        return False
    u,v = a.get('uncertainty',{}),b.get('uncertainty',{})
    if not u or not v or u['corner']!=v['corner'] or len(u['runs'])!=2 or len(v['runs'])!=2:
        return False
    aa,bb = vector(a['metrics'],axes),vector(b['metrics'],axes)
    if not any(x<y for x,y in zip(aa,bb)):
        return False
    for key,x,y in zip(axes,aa,bb):
        if x>y:
            return False
        for sample in ('grid','coarse'):
            if key not in u.get(sample,{}) or key not in v.get(sample,{}):
                if key in ('noise_V','phase_deg'):
                    return False
                continue
            shift = (u[sample][key]-a['metrics'][key])-(v[sample][key]-b['metrics'][key])
            if abs(shift)>y-x:
                return False
        for left,right in zip(u['runs'],v['runs']):
            if 'unresolved' in left or 'unresolved' in right or left['ratio']!=right['ratio']:
                return False
            if key in left and key in right:
                if abs((left[key]-a['metrics'][key])-(right[key]-b['metrics'][key]))>y-x:
                    return False
    return True


def reserve(records,keys,axes):
    groups = defaultdict(list)
    for k in keys:
        r = records[k]
        groups[digest(r['model']),r.get('pitch_mm')].append(k)
    return {k:j for group in groups.values() for k in group
            for j in sorted(group) if k!=j and paired(records[j],records[k],axes)}


def choose(index,records,ledger,layouts,bank,inflight,axes,protected):
    # A strided assignment keeps distinct populations alive while allowing
    # a faster, productive island to borrow slots from a stalled neighbor.
    groups = defaultdict(list)
    for k in bank['front']:
        groups[ledger[records[k]['layout']]['island']].append(k)
    pulls,cost,gains = Counter(),Counter(),Counter()
    best = {}
    stagnant = Counter()
    by_layout = defaultdict(list)
    for k,r in records.items():
        if r['status']=='verified':
            by_layout[r['layout']].append(vector(r['metrics'],axes))
    for name,item in ledger.items():
        island = item['island']
        pulls[island] += 1
        cost[island] += item['route_s']+item.get('seconds',0.)
        improved = False
        for i in range(len(axes)):
            if not by_layout[name]:
                continue
            new = min(row[i] for row in by_layout[name])
            old = best.get((island,i),new)
            gains[island,i] += max(0.,old-new)/max(abs(old),abs(new),1e-15)
            improved |= new<old
            best[island,i] = min(old,new)
        stagnant[island] = 0 if improved else stagnant[island]+1
    for row in inflight:
        if 'island' in row:
            pulls[row['island']] += 1
    def reward(h):
        n = pulls[h]
        if n==0:
            return float('inf')
        # Normalize each axis by total progress across the populations.
        gain = sum(gains[h,i]/max(sum(gains[j,i] for j in range(3)),1e-15)
                   for i in range(len(axes)))
        return gain*sum(cost.values())/max(cost[h],1e-6)+sqrt(2*log(index+1)/n)
    island = index%3 if index<9 or index%4==0 else max(range(3),key=reward)
    local = groups[island]
    if not local or index%6==0 or stagnant[island]>=max(3,int(sqrt(pulls[island]))) and index%2:
        return island,None,None,None
    skip = reserve(records,local,axes)
    pool = [k for k in local if k not in skip]
    # Periodically exploit the best normalized rate on the chosen island.
    axis = (pulls[island]+island)%len(axes)
    if index%3==1 and any(gains[island,i] for i in range(len(axes))):
        axis = max(range(len(axes)),key=lambda i:gains[island,i]/
                   max(sum(gains[h,i] for h in range(3)),1e-15))
    busy = {x.get('parent') for x in inflight}
    def rank(k):
        r = records[k]
        return r['layout'] in busy,vector(r['metrics'],axes)[axis],k
    key = min(pool,key=rank)
    donors = [k for j in groups if j!=island for k in groups[j] if
              signature(records[k]['model'])==signature(records[key]['model']) and
              layouts[records[k]['layout']]['pos']!=layouts[records[key]['layout']]['pos']]
    if donors and not protected and (index%7==3 or index%11==5):
        return island,key,'migrate',min(donors,key=rank)
    # Prefer continuation on the two conductor islands. Preserve perturbations
    # that can escape a fixed graph in every population.
    methods = (('descent','paths','descent','joint'),('descent','shoulder','descent','cluster'),
               ('tighten','descent','branch','joint'))
    return island,key,methods[island][pulls[island]%4],None


def schedule_island(job,index,records,ledger,layouts,bank,active,widths,protected,axes):
    name,m,demand,seed,_,stack,width,pour = job
    h,key,action,donor = choose(index,records,ledger,layouts,bank,active,axes,protected)
    parent = method = None
    if key is None:
        action = 'fresh' if index%2 else 'graded'
        if not protected:
            demand = dict(demand,graded=action=='graded',reserve_width=True,quiet=True,early=h!=0)
    else:
        rec = records[key]
        m,demand = rec['model'],rec['intent']
        base = layouts[rec['layout']]
        stack,pour,width = base['stack'],base['pour'],max(widths)
        count = sum(x['island']==h and x['strategy']==action for x in ledger.values())
        parent = dict(base,model=m,intent=demand,relax=10,target=count%3)
        if donor:
            other = layouts[records[donor]['layout']]
            parent.update(donor=dict(pos=other['pos'],angles=other.get('angles',{})),donor_name=other['name'])
            demand = dict(demand,graded=True,reserve_width=True,quiet=True)
        else:
            method = action
        if action=='descent':
            parent['descent'] = dict(mode='hybrid',iterations=12+6*(count%3),block=5,
                                      target='noise_V' if count%4==3 else 'loss_W')
            parent['graph_step'] = count%3
    return (name,m,dict(demand,island=h),seed,parent,stack,width,pour),action,method,protected
