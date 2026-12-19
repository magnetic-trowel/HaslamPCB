# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""One verified archive for fresh starts, topology changes and incremental edits."""
from collections import Counter
from math import log,sqrt
from time import perf_counter
from random import Random

from geometry16 import route
from evolve16d import select,improve_route
from displace16e import reconnect
from kit13 import save

STRATEGIES = ('fresh','local','controller','exchange','evolve','combined')


def choose(options,counts,cost,credit):
    total = sum(counts.values())
    mean = sum(cost.values())/max(total,1)
    def utility(a):
        if not counts[a]:
            return float('inf')
        return mean*credit[a]/max(cost[a],.001)+sqrt(2*log(total+1)/counts[a])
    return max(options,key=utility)


def schedule_portfolio(jobs,records,axes,layouts,ledger,protected,pours,settle=False,relax=0,widths=()):
    from joint16 import vector,prune
    valid = {k:vector(r['metrics'],axes) for k,r in records.items() if r['status']=='verified'}
    front = sorted(prune(valid)) if valid else []
    counts,cost,reward = Counter(),Counter(),Counter()
    for item in ledger.values():
        a = item['strategy']
        counts[a] += 1
        cost[a] += item.get('route_s',0.)+item.get('seconds',0.)
    # One credit per surviving physical layout plus the fraction of previous
    # layouts it improves on every requested dimension. No scalar objective.
    credited = set()
    for k in front:
        name = records[k]['layout']
        if name in credited:
            continue
        credited.add(name)
        a = ledger[name]['strategy']
        better = sum(all(x<=y for x,y in zip(valid[k],v)) and v!=valid[k] for v in valid.values())
        reward[a] += 1+better/len(valid)
    plans = []
    moves = ('settle','relieve','bypass') if settle and front else ()
    # Keep geometry leaders available even if a different board wins on
    # every electrical objective. Only the user's axes decide publication.
    breeders = list(front)
    if moves and relax:
        moves = ('flow','relieve','bypass','settle')
        if relax==2:
            moves = ('reinforce','bypass','relieve','flow','settle')
    if moves:
        for axis in ('signal_mm','internal_mm','steps'):
            k = min(valid,key=lambda k:(records[k]['metrics'][axis],valid[k]))
            if k not in breeders:
                breeders.append(k)
    used = Counter((x.get('parent'),x['strategy']) for x in ledger.values())
    for job in jobs:
        name,m,demand,seed,parent,stack,width,pour = job
        options = list(STRATEGIES)
        if protected:
            options = ['fresh','local','combined']
        if not front:
            options = ['fresh','local']
        # Keep an independent start even after a long series of successful edits.
        a = 'fresh' if len(plans)==0 and len(jobs)>1 else choose(options+list(moves),counts,cost,reward)
        if moves and len(plans)==int(len(jobs)>1):
            a = choose(moves,counts,cost,reward)
        if relax==2 and front and len(jobs)>2:
            # A physically promising circuit gets a new placement from scratch.
            # Preserve the original open-ended starts in alternate batches.
            epoch = len(ledger)//len(jobs)
            if not plans and epoch%2:
                best = records[min(front,key=lambda k:(valid[k],k))]
                base = layouts[best['layout']]
                m,demand,stack,pour = best['model'],best['intent'],base['stack'],base['pour']
                width = max(widths)
            elif len(plans)==2 and epoch%2==0:
                a = 'fresh'
            elif len(plans)==1 and epoch%3==1:
                a = 'bypass'
        counts[a] += 1
        if a in ('fresh','local'):
            parent = None
        elif a in moves:
            rng = Random(seed)
            axis = dict(reinforce='loss_W',flow='loss_W',settle='signal_mm',relieve='steps',bypass='internal_mm')[a]
            pool = breeders if counts[a]%2 else front
            k = min(pool,key=lambda k:(used[records[k]['layout'],a],
                    records[k]['metrics'][axis] if counts[a]%2 else rng.random(),valid[k]))
            if relax==2:
                # Cycle the actual objective extremes. Avoid selecting a remote
                # geometric outlier just because it has a short signal net.
                axis_index = (counts[a]-1)%len(axes)
                k = min(front,key=lambda k:(used[records[k]['layout'],a],
                        valid[k][axis_index],valid[k]))
            chosen = records[k]
            parent = layouts[chosen['layout']]
            used[parent['name'],a] += 1
            m,demand = chosen['model'],chosen['intent']
            parent = dict(parent,intent=demand)
            if relax:
                failures = sum(x.get('parent')==parent['name'] and x['strategy'] in moves
                               and x.get('status')!='extracted' for x in ledger.values())
                parent.update(relax=relax,stalls=parent.get('stalls',0)+failures+used[parent['name'],a]-1)
            stack,pour,width = parent['stack'],parent['pour'],max(width,parent['width'])
            if relax==2:
                width = max(widths)
                parent['stalls'] = max(parent['stalls'],int(not (parent.get('mutation') or {}).get('moved')))
        elif a in ('controller','exchange'):
            pool = [k for k in front if not layouts[records[k]['layout']].get('angles',{}).get('U1')]
            k = Random(seed).choice(pool or front)
            chosen = records[k]
            parent = layouts[chosen['layout']]
            m,demand,stack = chosen['model'],chosen['intent'],parent['stack']
            pour = parent['pour'] if pours!='auto' or a=='exchange' else False
        elif not parent:
            chosen = records[Random(seed).choice(front)]
            parent = layouts[chosen['layout']]
            m,demand = chosen['model'],chosen['intent']
        plans.append(((name,m,demand,seed,parent,stack,width,pour),a))
    edits = select([j for j,a in plans if a in ('local','combined')],records,axes,layouts,protected)
    it = iter(edits)
    result = []
    for j,a in plans:
        job,method,_ = next(it) if a in ('local','combined') else (j,a if a in moves else None,protected)
        result.append((job,a,method,protected))
    return result


def propose(task):
    out,job,strategy,method,protected = task
    name,m,demand,seed,parent,stack,width,pour = job
    start = perf_counter()
    if strategy in ('controller','exchange','rewire','migrate'):
        r,errors = reconnect(out,job,strategy)
        if r is None:
            r = route((out,name,m,demand,seed,None,stack,width,pour))
            if r:
                r.update(displacement_failures=errors)
    elif method:
        r = improve_route((out,job,method,protected))
    else:
        # The M16c generator consumes an unrotated parent.
        if parent:
            parent = dict(parent)
            parent.pop('skeleton',None)
        r = route((out,name,m,demand,seed,parent,stack,width,pour))
    if r:
        r.update(strategy=strategy,requested=r.get('requested',strategy),route_s=perf_counter()-start)
        save(out/(name+'.route'),r)
    else:
        from kit13 import read
        failure = out/(name+'.failed')
        save(failure,dict(read(failure),route_s=perf_counter()-start))
    return r
