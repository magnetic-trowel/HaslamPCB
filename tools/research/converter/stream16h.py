# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded asynchronous geometry search and timed electrical crossover."""
from contextlib import ExitStack
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor,wait,FIRST_COMPLETED
from statistics import median
from time import perf_counter
import sys

from adaptive16g import archive,utility
from joint16 import digest,read,save,require,signature,vector,solve,schedule
from portfolio16e import propose


LOCAL = ('cluster','reinforce','bypass','flow','relieve','settle','all','slide')


def relative(records,ledger,axes):
    """Only compare geometry under the same model, switching point and stack.
    Use relative ordering within each cohort, not absolute efficiency across
    operating points. Prefer direct paired parent evidence when available.
    """
    groups = defaultdict(dict)
    keys = list(dict.fromkeys([*axes,'loss_W','max_C','copper_W','emi_J']))
    if any('radius' in r for r in records.values()) and 'edge_shift_s' not in keys:
        keys.append('edge_shift_s')
    for k,r in records.items():
        if r['status']=='verified':
            group = digest(r['model']),ledger[r['layout']]['stack']
            groups[group][r['layout']] = k,vector(r['metrics'],keys)
    merit,paired = {},{}
    for group in groups.values():
        for name,(k,u) in group.items():
            def effect(v):
                return sum(int(a<b)-int(a>b) for a,b in zip(u,v,strict=True))/len(u)
            values = [effect(v) for other,(_,v) in group.items() if other!=name]
            merit[k] = sum(values)/max(1,len(values))
            parent = ledger[name]['parent']
            if parent in group:
                paired[k] = effect(group[parent][1])
                merit[k] = (merit[k]+paired[k])/2
    return merit,paired


def learning(records,ledger,axes):
    merit,paired = relative(records,ledger,axes)
    credit,n,cost = Counter(),Counter(),Counter()
    for x in ledger.values():
        a = x['strategy']
        n[a] += 1
        cost[a] += x['route_s']+x.get('seconds',0.)
    scores = defaultdict(list)
    for k,value in merit.items():
        name = records[k]['layout']
        x = ledger[name]
        if x['strategy'] in (*LOCAL,'rewire','branch','shoulder','paths','tighten','joint') and (x.get('mutation') or {}).get('method')!=x['strategy']:
            continue
        scores[name].append(value)
    for name,v in scores.items():
        credit[ledger[name]['strategy']] += sum(v)/len(v)
    return dict(credit=credit,trials=n,worker_s=cost,merit=merit,paired=paired)


def finalist(records,layouts,bank,families,pilots,axes,limit,busy,attempted,level=4):
    """Choose a missing entry from the finalist geometry by circuit matrix."""
    if limit<2 or not bank['front']:
        return
    done = defaultdict(set)
    for x in records.values():
        done[x['layout']].add(digest(x['model']))
    def metric(k):
        return vector(records[k]['metrics'],axes)
    leaders = sorted(bank['front'],key=metric)
    extremes = [min(leaders,key=lambda k:metric(k)[i]) for i in range(len(axes))]
    side = [min(v,key=metric) for v in bank['methods'].values() if v]
    order = list(dict.fromkeys(extremes+leaders+side))
    donors = [digest(records[k]['model']) for k in order]
    for k in order:
        r = records[k]
        name = r['layout']
        if name in busy or len(done[name])>=limit:
            continue
        m = r['model']
        options = [x for x in families[signature(m)] if digest(x) not in done[name]
                   and (name,digest(x)) not in attempted]
        def rank(x):
            key = digest(x)
            pilot = pilots[key]
            loss = pilot.get('cycle_loss_W',max((v['loss_W'] for v in pilot.get('rows',[])),default=float('inf')))
            if level>=5:
                original = layouts[name]['model']
                fields = ('fs','C','L')
                # Rotate the first perturbation, then maximize coverage.
                tried = {a for y in records.values() if y['layout']==name for a in fields
                         if y['model'][a]!=original[a]}
                changed = {a for a in fields if x[a]!=original[a]}
                pivot = fields[sum(name.encode())%3]
                return (not bool(changed-tried),len(changed),pivot not in changed,loss,key)
            # First isolate switching frequency at identical passive values,
            # then transfer a frontier model or the best eligible pilot.
            return (x['L']!=m['L'] or x['C']!=m['C'],key not in donors,
                    donors.index(key) if key in donors else len(donors),loss,key)
        if options:
            return layouts[name],min(options,key=rank),k


def plan(job,index,records,ledger,layouts,bank,stats,inflight,widths,protected,level=4,edit_only=False,parent_key=None):
    name,m,demand,seed,_,stack,width,pour = job
    parent = method = None
    active = Counter(x['strategy'] for x in inflight if x['strategy']!='electrical')
    n = stats['trials']+active
    options = ['fresh','graded']
    if bank['front']:
        options.extend(LOCAL)
        if level>=6:
            options.extend(['shoulder','branch'])
        if not protected:
            if level in (5,7,8,9):
                options.append('rewire')
            options.extend(['evolve','exchange','controller'])
    if level>=7 and bank['front']:
        options.append('paths')
    if level>=8 and bank['front']:
        options.append('tighten')
    if level>=9 and bank['front']:
        options.append('joint')
    a = max(options,key=lambda x:utility(x,n,stats['worker_s'],stats['credit']))
    if index%4==0:
        a = 'graded' if (index//4)%2 else 'fresh'
    if bank['front'] and index%7==1:
        a = 'cluster'
    if level>=6 and bank['front'] and index%5==2:
        a = 'shoulder' if index%2 else 'branch'
    if level>=7 and bank['front'] and index%6==3:
        a = 'paths'
    if level>=8 and bank['front']:
        if index%6==5:
            a = 'joint' if level>=9 and index%12==5 else 'tighten'
        elif index%12==6:
            # Grow an unwidened lineage with the local operators available
            # to M16j. It can still win the common archive on any axis.
            a = ('bypass','settle','branch','shoulder')[(index//12)%4]
    if level==5 and not protected and bank['front'] and index%6==2:
        a = 'rewire'
    if edit_only and bank['front'] and a in ('fresh','graded'):
        a = ('paths','joint','cluster','tighten')[(index//4)%4]
    if bank['front'] and (a not in ('fresh','graded') or (index%4==0 and index%12)):
        islands = list(bank['methods'].values())
        pool = islands[index%len(islands)] if index%5==3 else bank['front']
        if level>=8 and index%12==6:
            seeds = [k for k in records if records[k]['status']=='verified' and
                     layouts[records[k]['layout']].get('lineage')=='unshifted']
            pool = seeds or pool
        used = Counter(x['parent'] for x in [*ledger.values(),*inflight] if x['strategy']==a)
        def score(k):
            r = records[k]
            x = r['metrics']
            merit = stats['merit'][k]
            # Keep low-resistance and low-loop alternatives alive.
            keys = ('loss_W','copper_W','emi_J','max_C')
            if level>=5:
                keys += ('noise_V','harmonics_V')
            key = keys[n[a]%len(keys)]
            return (used[r['layout']],-merit if index%2 else x[key],x[key],x['loss_W'],k)
        chosen = records[parent_key or min(pool,key=score)]
        base = layouts[chosen['layout']]
        m,demand,stack = chosen['model'],chosen['intent'],base['stack']
        if a not in ('fresh','graded'):
            parent = dict(base,model=m,intent=demand,relax=level,
                          stalls=base.get('stalls',0)+used[base['name']])
            if level>=8:
                parent['target'] = sum(used.values())%3
            if a=='paths':
                # The six-slot cadence preserves seed parity. Alternate by visit.
                parent['path_grade'] = bool(sum(used.values())%2)
            pour = base['pour']
    if a in (*LOCAL,'shoulder','branch','paths','tighten','joint'):
        method = a
        width = max(widths)
    if level>=7 and not protected and a in ('fresh','graded','evolve'):
        # Retain a placement and routing island using the M16j policy.
        if level==7 or index%8!=0:
            demand = dict(demand,early=True,reserve_width=True,graded=a!='fresh',quiet=True)
    if a in ('graded','rewire'):
        width = max(widths)
        demand = dict(demand,graded=True,reserve_width=True,quiet=level>=5)
    return (name,m,demand,seed,parent,stack,width,pour),a,method,protected


def candidate(out,task,axes,known,quotes,audit,level=4,interfaces=None):
    job,strategy,method,protected = task
    name,m,_,_,parent,stack,width,pour = job
    item = dict(model=digest(m),parent=parent and parent['name'],stack=stack,
                width=width,pour=pour,strategy=strategy)
    if level==10:
        item.update(island=job[2]['island'],donor=parent and parent.get('donor_name'))
    r = propose((out,*task))
    if not r:
        item.update(status='routing_failure',**read(out/(name+'.failed')))
        return None,item,{}
    if 'site' in job[2]:
        from module16q import fits
        compatible = fits(out/(name+'.kicad_pcb'),r,m,job[2]['site'])
        r['site_id'] = job[2]['site_id']
        if 'family_site' in job[2]:
            from clearance16r import coverage
            if interfaces:
                from host16p import envelope
                from clearance16r import Fitter
                fitter = Fitter(envelope(out/(name+'.kicad_pcb'),r,m))
                from fusion16u import ports
                r['fits'],r['ports'] = ports(interfaces,fitter)
                r['served'] = [h for i,h in r['fits'] if i==r['site_id']]
                if not r['fits']:
                    return None,dict(item,status='host_conflict',route_s=r['route_s']),{}
            else:
                r['served'] = coverage(out/(name+'.kicad_pcb'),r,m,job[2]['family_site'])
            r['shared_field'] = True
            item['served'] = r['served']
            if not compatible and (r['served'] or r.get('fits')) and job[2]['family_site'].get('revision',2)>=2:
                item['retargeted'] = True
                compatible = True
        if not compatible:
            return None,dict(item,status='host_conflict',route_s=r['route_s']),{}
    if level>=8:
        r['lineage'] = (parent.get('lineage','unshifted') if parent and r.get('parent') else
                        'early' if job[2].get('early') else 'unshifted')
    r.update(settle=True,relax=level)
    save(out/(name+'.route'),r)
    if level>=8 and (r.get('mutation') or {}).get('method')==strategy and 'prediction' in r:
        item['prediction'] = r['prediction']
    if level>=8:
        item['lineage'] = r['lineage']
    item.update(copper=r['copper'],route_s=r['route_s'],style=r['style'],sha=r['sha'],
                parent=r['parent'],mutation=r.get('mutation'),requested=r['requested'])
    key = name+'-'+digest(m)[:12]
    result = solve((out,r,[m],axes,known,quotes,{key} if audit else set()))
    group = result.pop('records')
    result.pop('revisions',None)
    item.update(result)
    r['solve_s'] = item['seconds']
    return r,item,group


def stream(out,families,pilots,records,layouts,ledger,known,counts,axes,budget,workers,
           variants,seed,widths,pours,stacks,protected,quotes,rng,audit_rate,start,seconds,level=4,evaluation='legacy',sites=None):
    """Commit immutable completed tasks on the coordinator. No worker can
    see another's unverified result. Overruns never become parents or witnesses.
    """
    def elapsed():
        return perf_counter()-start
    def expired():
        return seconds is not None and elapsed()>=seconds
    def state():
        return archive(records,ledger,axes),learning(records,ledger,axes)
    scheduler = None
    if sites:
        from module16q import Modules
        if any('cases' in site for site in sites):
            from regrow16r import Regrow as Modules
        if evaluation in ('unified','adaptive_host','fusion','portfolio'):
            from unified16s import Unified as Modules
            if evaluation=='adaptive_host':
                from adaptive16t import Adaptive as Modules
            if evaluation in ('fusion','portfolio'):
                from fusion16u import Fusion as Modules
                if evaluation=='portfolio':
                    from portfolio16v import Portfolio as Modules
        scheduler = Modules(sites,families,pilots,axes,variants,seed,widths,pours,stacks,evaluation)
    elif evaluation!='legacy':
        if evaluation=='hybrid':
            from hybrid16p import Hybrid as Scheduler
        else:
            from scheduler16o import Scheduler
        scheduler = Scheduler(families,pilots,axes,variants,seed,widths,pours,stacks,evaluation)
    bank,stats = state()
    futures,attempted,seen = {},set(),set()
    completed,late,crosses = [],[],[]
    launches = index = 0
    last = 0.
    affinity = {}
    resident = defaultdict(list)
    with ExitStack() as stack:
        if level>=5:
            pools = [stack.enter_context(ProcessPoolExecutor(1)) for _ in range(workers)]
        else:
            pool = stack.enter_context(ProcessPoolExecutor(workers))
        while True:
            while len(futures)<workers and not expired():
                active = list(futures.values())
                busy = {x['name'] for x in active}
                if level>=5:
                    free = sorted(set(range(workers))-{x['worker'] for x in active})
                duration = [v['duration'] for v in completed if v['strategy']!='electrical']
                reserve = (seconds is not None and duration and
                           seconds-elapsed()<=max(.2*seconds,2*median(duration)))
                # Interleave one crossover per wave and reserve the tail for
                # the newest missing entries. No untimed work enters ranking.
                final = index>=budget or reserve
                cross = None
                decision = {}
                if scheduler:
                    warm = {name for w in free for name in resident[w]}
                    cross,decision = scheduler.select(records,layouts,bank,completed,active,
                                                      attempted,warm,index>=budget,reserve)
                elif final or launches%(workers+1)==workers or (bank['front'] and not attempted):
                    if level>=5:
                        warm = {name for w in free for name in resident[w]}
                        cross = finalist(records,layouts,bank,families,pilots,axes,variants,
                                         busy | (layouts.keys()-warm),attempted,level)
                    if not cross:
                        cross = finalist(records,layouts,bank,families,pilots,axes,variants,busy,attempted,level)
                if cross:
                    r,m,k = cross
                    name = r['name']
                    attempted.add((name,digest(m)))
                    meta = dict(strategy='electrical',parent=name,name=name,model=digest(m),donor=k)
                    if level>=7:
                        r = dict(r,refine_keys=[key for key,v in records.items() if v['layout']==name
                                 and v.get('pitch_mm')==.48 and v['status']=='verified'])
                    if sites:
                        r['promotion_mm'] = decision['pitch']
                    fn,args = solve,((out,r,[m],axes,{},quotes,set()),)
                elif index<budget:
                    # Include parent and independent sampling slots from the
                    # existing joint generator without a submission barrier.
                    slot = index%4
                    job = list(schedule(families,pilots,records,layouts,axes,slot+1,index-slot,
                                        seed,widths,pours,stacks))[-1]
                    if scheduler and decision['action']=='start':
                        task = scheduler.start(index,protected)
                        if evaluation in ('fusion','portfolio'):
                            decision['cell'] = scheduler.next_cell
                    elif evaluation in ('unified','adaptive_host','fusion','portfolio'):
                        task = scheduler.edit(job,decision,protected)
                    elif level==10:
                        from islands16n import schedule_island
                        task = schedule_island(job,index,records,ledger,layouts,bank,active,widths,protected,axes)
                    else:
                        task = plan(job,index,records,ledger,layouts,bank,stats,active,widths,protected,level,edit_only=bool(scheduler),
                                    parent_key=decision.get('parent_key'))
                    if sites:
                        request = list(task[0])
                        i = decision['site']
                        site = sites[i]
                        demand = request[2].copy()
                        if evaluation in ('unified','adaptive_host','fusion','portfolio'):
                            demand.update(continuous=True,early=True,reserve_width=True,
                                          island=i,protected=sorted(protected),limit=max(widths))
                        if evaluation in ('fusion','portfolio'):
                            demand['fusion'] = True
                            if evaluation=='portfolio':
                                demand['portfolio'] = True
                                if decision.get('plain'):
                                    demand.update(continuous=False,early=False,reserve_width=False)
                            if decision.get('unshifted'):
                                demand.update(early=False,reserve_width=False)
                        if evaluation=='adaptive_host' and decision['action']=='start' and not demand.get('graded'):
                            demand.update(early=False,reserve_width=False)
                        if 'cases' in site:
                            demand['family_site'] = site
                            if 'target' in decision:
                                from clearance16r import target
                                site = target(site,site['cases'][decision['target']])
                        request[2] = dict(demand,site=site,site_id=i)
                        task = (tuple(request),*task[1:])
                    (name,m,_,_,parent,*_),a,_,_ = task
                    meta = dict(strategy=a,parent=parent and parent['name'],name=name,model=digest(m))
                    if level==10:
                        meta.update(island=task[0][2]['island'])
                    fn,args = candidate,(out,task,axes,known.copy(),quotes,rng.random()<audit_rate)
                    index += 1
                else:
                    break
                if level>=5:
                    if not cross:
                        args += (level,)
                        if evaluation in ('fusion','portfolio'):
                            args += (sites,)
                    preferred = next((w for w in free if name in resident[w]),affinity.get(name))
                    worker = preferred if preferred in free else free[0]
                    meta['worker'] = affinity[name] = worker
                    pool = pools[worker]
                if decision:
                    meta['decision'] = decision
                meta['start'] = elapsed()
                futures[pool.submit(fn,*args)] = meta
                launches += 1
            if not futures:
                break
            ready,_ = wait(futures,return_when=FIRST_COMPLETED)
            for future in ready:
                x = futures.pop(future)
                result = future.result()
                x['finish'] = elapsed()
                x['duration'] = x['finish']-x['start']
                if seconds is not None and x['finish']>seconds:
                    late.append(x)
                    continue
                name = x['name']
                if x['strategy']=='electrical':
                    group = result.pop('records')
                    x.update(status=result['status'],seconds=result['seconds'])
                    if level>=7:
                        x['promoted'] = sorted(result.get('revisions',{}))
                        for key,update in result.get('revisions',{}).items():
                            save(out/(key+'.json'),dict(read(out/(key+'.json')),**update))
                            update.pop('external')
                            records[key].update(update)
                            known[key] = vector(update['metrics'],axes)
                    crosses.append(x)
                else:
                    r,item,group = result
                    if evaluation=='portfolio' and r and x['decision']['action']=='edit':
                        actual = (r.get('mutation') or {}).get('method')
                        if not r.get('parent'):
                            x['decision'].update(action='start',reason='reseed',requested=x['strategy'])
                            x['decision'].pop('parent_key',None)
                            x.update(strategy='reseed',parent=None)
                        elif actual and actual!=x['strategy']:
                            x['decision']['requested'] = x['strategy']
                            x['strategy'] = actual
                    ledger[name] = item
                    if r:
                        ident = (signature(r['model']),r['stack'],r['copper'],digest(r.get('angles',{})),x['model'])
                        if ident in seen:
                            item['status'] = 'duplicate_layout'
                            group = {}
                        else:
                            seen.add(ident)
                            layouts[name] = r
                if level>=5 and group:
                    cache = resident[x['worker']]
                    if name not in cache:
                        cache.append(name)
                        del cache[:-2]
                    if evaluation in ('fusion','portfolio'):
                        snapshot = next((v['resident_sha'] for v in group.values() if 'resident_sha' in v),[])
                        cache[:] = [k for k,b in layouts.items() if b['sha'] in snapshot]
                for k,v in group.items():
                    require(k not in records,'repeated assignment')
                    records[k] = v
                    counts[digest(v['model'])] += 1
                    if v['status']=='verified':
                        known[k] = vector(v['metrics'],axes)
                completed.append(x)
                last = x['finish']
                bank,stats = state()
                if len(completed)%4==0:
                    print(out.name,len(ledger),len(crosses),len(known),flush=True,file=sys.stderr)
    require(len(completed)+len(late)==launches,'lost worker result')
    save(out/'ledger.json',ledger)
    save(out/'timeline.json',dict(completed=completed,late=late,finalists=crosses,submitted=launches))
    save(out/f'bank-{len(ledger):04}.json',dict(bank,**stats))
    save(out/f'round-{len(ledger):04}.json',dict(seconds=last,front=bank['front'],accepted=sorted(ledger),
         strategies=dict(Counter(x['strategy'] for x in ledger.values()))))
