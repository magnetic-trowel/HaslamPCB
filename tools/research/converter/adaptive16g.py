# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Online allocation of geometry and component trials on the same worker budget."""
from collections import Counter,defaultdict
from math import log,sqrt
from kit13 import digest
from joint16 import prune,vector


def source(row):
    if row['strategy'] in MOVES and not row.get('mutation'):
        return 'fallback'
    return (row.get('mutation') or {}).get('method',row['strategy'])


def radii(records,scores,axes):
    if not any('radius' in records[k] for k in scores):
        return None
    return {k:tuple(records[k].get('radius',{}).get(a,0.) for a in axes) for k in scores}


def archive(records,ledger,axes):
    """Carry verified extremes of every successful method across generations."""
    groups = defaultdict(dict)
    all_scores = {}
    for k,r in records.items():
        if r['status']=='verified':
            all_scores[k] = vector(r['metrics'],axes)
            row = ledger[r['layout']]
            groups[source(row)][k] = all_scores[k]
            if digest(r['model'])!=row['model']:
                groups['electrical'][k] = all_scores[k]
    leaders = sorted(prune(all_scores,radii(records,all_scores,axes))) if all_scores else []
    return dict(front=leaders,methods={a:sorted(prune(v)) for a,v in groups.items()})


def rates(records,ledger,axes,bank):
    """Assign physical progress to edits only on matched parent circuits.

    Compare component changes on identical copper. Charge failed requests
    and fallbacks to their requested operator. No quality reward for a
    method that failed and used a different mutation.
    """
    n,cost,reward = Counter(),Counter(),Counter()
    lookup = {(r['layout'],digest(r['model'])):k for k,r in records.items()}
    leaders = set(bank['front'])
    for name,x in ledger.items():
        a = x['strategy']
        n[a] += 1
        cost[a] += x.get('route_s',0.)+x.get('seconds',0.)
    for k,r in records.items():
        name = r['layout']
        x = ledger[name]
        extra = x['model']!=digest(r['model'])
        a = 'electrical' if extra else x['strategy']
        if extra:
            n[a] += 1
            cost[a] += r['trial_s']
            cost[x['strategy']] -= r['trial_s']
        if r['status']!='verified' or (not extra and a in MOVES and source(x)!=a):
            continue
        reward[a] += int(k in leaders)
        parent = lookup.get((name if extra else x.get('parent'),x['model']))
        if parent and records[parent]['status']=='verified':
            m = records[parent]['metrics']
            keys = list(dict.fromkeys([*axes,'loss_W','max_C','copper_W','emi_J']))
            u,v = vector(r['metrics'],keys),vector(m,keys)
            reward[a] += sum(int(b<c)-int(b>c) for b,c in zip(u,v))/len(keys)
    return n,cost,reward


MOVES = ('shove','bypass','reinforce','flow','relieve','settle','slide','all')


def utility(a,n,cost,reward):
    total = sum(n.values())
    if not n[a]:
        return float('inf')
    mean = sum(cost.values())/max(1,total)
    # One average trial of regularization keeps cheap electrical probes
    # from crowding out physically different placements.
    return reward[a]*mean/max(.001,cost[a]+mean)+sqrt(2*log(total+1)/n[a])


def schedule(jobs,records,axes,layouts,ledger,protected,widths,bank):
    n,cost,reward = rates(records,ledger,axes,bank)
    choices = bank['front']
    used = Counter((x.get('parent'),x['strategy']) for x in ledger.values())
    epoch = len(ledger)//len(jobs)
    tasks = []
    for i,(name,m,demand,seed,_,stack,width,pour) in enumerate(jobs):
        method = parent = None
        options = ['fresh','reserve']
        if choices:
            options += list(MOVES)
            if not protected:
                options += ['controller','exchange','evolve']
        a = max(options,key=lambda k:utility(k,n,cost,reward))
        if choices and i==0 and len(jobs)>1:
            a = 'reserve' if epoch%2 else 'fresh'
        if choices and i==1 and epoch%3==1:
            a = 'shove'
        n[a] += 1
        if choices and (a not in ('fresh','reserve') or (i==0 and epoch%3)):
            # Sample the method-local archive as well as the global front.
            islands = list(bank['methods'].values())
            pool = islands[(epoch+i)%len(islands)] if i and (epoch+i)%3==0 else choices
            axis = (n[a]-1)%len(axes) if i else 0
            def priority(k):
                r = records[k]
                v = vector(r['metrics'],axes)
                return (used[r['layout'],a] if i else 0,v[axis],v,k)
            chosen = records[min(pool,key=priority)]
            base = layouts[chosen['layout']]
            m,demand,stack = chosen['model'],chosen['intent'],base['stack']
            if a not in ('fresh','reserve'):
                used[base['name'],a] += 1
                parent = dict(base,intent=demand,model=m,relax=3,
                              stalls=base.get('stalls',0)+used[base['name'],a]-1)
                pour = base['pour']
            if a in MOVES:
                method = a
                width = max(widths)
        if a=='reserve':
            width = max(widths)
            demand = dict(demand,reserve_width=True)
        tasks.append(((name,m,demand,seed,parent,stack,width,pour),a,method,protected))
    return tasks


def crossovers(ordered,records,ledger,bank,axes,limit,counts,pilots):
    """One or more compatible donor trials, sharing only geometry extraction."""
    if len(ordered)==1 or limit==1:
        return ordered,1
    n,cost,reward = rates(records,ledger,axes,bank)
    donors = Counter(digest(records[k]['model']) for k in bank['front'])
    valid = Counter(digest(r['model']) for r in records.values() if r['status']=='verified')
    def rank(m):
        k = digest(m)
        p = pilots[k]
        loss = p.get('cycle_loss_W',max((x['loss_W'] for x in p.get('rows',[])),default=float('inf')))
        return (not donors[k],-donors[k]/max(1,valid[k]),not p.get('positive_margin',False),loss,counts[k])
    others = sorted(ordered[1:],key=rank)
    if len(ledger)%3==0:
        others.sort(key=lambda x:counts[digest(x)])
    # Give the electrical strategy an initial sample, then compete with
    # observed geometry strategies. Still revisit it after long dry spells.
    number = 1
    if not n['electrical'] or len(ledger)%4==1:
        number = 2
    elif utility('electrical',n,cost,reward)>=max(
            (utility(a,n,cost,reward) for a in n if a!='electrical'),default=0.):
        number = limit
    return [ordered[0],*others],min(len(ordered),limit,number)
