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


def schedule_portfolio(jobs,records,axes,layouts,ledger,protected,pours):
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
    for job in jobs:
        name,m,demand,seed,parent,stack,width,pour = job
        options = list(STRATEGIES)
        if protected:
            options = ['fresh','local','combined']
        if not front:
            options = ['fresh','local']
        # Keep an independent start even after a long series of successful edits.
        a = 'fresh' if len(plans)==0 and len(jobs)>1 else choose(options,counts,cost,reward)
        counts[a] += 1
        if a in ('fresh','local'):
            parent = None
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
        job,method,_ = next(it) if a in ('local','combined') else (j,None,protected)
        result.append((job,a,method,protected))
    return result


def propose(task):
    out,job,strategy,method,protected = task
    name,m,demand,seed,parent,stack,width,pour = job
    start = perf_counter()
    if strategy in ('controller','exchange'):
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
