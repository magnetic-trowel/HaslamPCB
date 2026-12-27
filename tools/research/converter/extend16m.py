# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Continue a joint search from online leaders without consulting audit results."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from shutil import copyfile
from subprocess import SubprocessError
from time import perf_counter
from collections import Counter
import sys
from joint16 import solve,read,save,vector,GEOSException
from evolve16d import refine

MODES = ('gradient','anneal','hybrid')
TARGETS = ('loss_W','loss_W','noise_V','loss_W','noise_V','max_C')


def front(records,axes):
    values = {k:vector(v['metrics'],axes) for k,v in records.items() if v['status']=='verified'}
    return [k for k,a in values.items() if not any(b!=a and all(x<=y for x,y in zip(b,a))
                                                    for b in values.values())]


def publish(records,axes):
    from adaptive16g import radii
    from pareto10 import prune
    values = {k:vector(v['metrics'],axes) for k,v in records.items() if v['status']=='verified'}
    return sorted(prune(values,radii(records,values,axes)))


def run(job):
    source,out,mode,seconds,iterations,seed,protected = job
    archive = read(source/'joint.json')
    policy = read(source/'policy.json')
    if policy.get('relax')!=9 or seconds<=0 or iterations<1:
        raise ValueError('expected a level 9 archive and positive budgets')
    protected = set(protected).union(policy.get('protected',[]))
    axes = archive['axes']
    if set(axes)!={'loss_W','max_C','noise_V','headroom_A','phase_deg','ripple_V'}:
        raise ValueError('continuation requires the six interference and power axes')
    eligible = {k:v for k,v in archive['records'].items() if v['status']=='verified'}
    if not eligible:
        raise ValueError('no verified seed')
    seeds = list(dict.fromkeys(min(eligible,key=lambda k:vector(eligible[k]['metrics'],[a])) for a in axes))
    out.mkdir(parents=True,exist_ok=False)
    copyfile(source/'input.json',out/'input.json')
    save(out/'policy.json',dict(policy,protected=sorted(protected)))
    records = {k:eligible[k] for k in seeds}
    # Self-contained restart archive. Leave held-out controls at the source.
    for k,rec in records.items():
        for suffix in ('.route','.kicad_pcb','.local.npz'):
            f = source/(rec['layout']+suffix)
            copyfile(f,out/f.name)
        copyfile(source/(k+'.json'),out/(k+'.json'))
    roots = {k:source for k in seeds}
    log = []
    rejected = Counter()
    seen = {read(source/(v['layout']+'.route'))['copper'] for v in records.values()}
    start = perf_counter()
    i = 0
    while perf_counter()-start<seconds:
        target = TARGETS[i%len(TARGETS)]
        ranked = sorted(front(records,axes),key=lambda k:records[k]['metrics'][target])
        # Periodic restarts from different parts of the live Pareto archive.
        parent = ranked[(i//4)%len(ranked) if i%4==3 else 0]
        rec = records[parent]
        m = rec['model']
        directory = roots[parent]
        stem = directory/rec['layout']
        r = read(stem.with_suffix('.route'))
        r.update(intent=rec['intent'],relax=9,descent=dict(mode=mode,iterations=iterations,
                 block=6,target='loss_W' if target=='max_C' else target))
        name = f'd{i:05d}'
        while (out/(name+'.route')).exists():
            name = 'd'+name
        i += 1
        path = out/(name+'.kicad_pcb')
        t = perf_counter()
        try:
            g = refine(path,stem.with_suffix('.kicad_pcb'),r,m,'descent',seed+i,
                       r['intent'].get('heat',[]),protected,r['width'])
        except (ArithmeticError,ValueError,GEOSException,SubprocessError) as exc:
            rejected[type(exc).__name__] += 1
            if i<4:
                print(out.name,str(exc)[:90],flush=True)
            continue
        if g['copper'] in seen:
            rejected['duplicate'] += 1
            continue
        seen.add(g['copper'])
        r.update(g)
        for key in ('skeleton','refine_keys'):
            r.pop(key,None)
        r.update(name=name,model=m,compensation=rec['compensation'],parent=rec['layout'],
                 strategy='descent',requested='descent',seed=seed+i,route_s=perf_counter()-t)
        save(out/(name+'.route'),r)
        result = solve((out,r,[m],axes,{},{},set()))
        elapsed = perf_counter()-start
        if elapsed>seconds:
            rejected['late'] += 1
            break
        if not result['records']:
            rejected[result['status']] += 1
            continue
        k,v = next(iter(result['records'].items()))
        records[k] = v
        roots[k] = out
        log.append(dict(id=k,parent=parent,target=target,seconds=elapsed,route_s=r['route_s'],
                        work=g['mutation']['work'],parts=g['mutation']['moved'],prediction=g['prediction']))
        if len(log)%10==1:
            print(out.name,len(log),round(elapsed,1),v['status'],flush=True)
        save(out/'progress.json',log)
    save(out/'joint.json',dict(axes=axes,records=records,seeds=seeds,front=publish(records,axes),breeding=front(records,axes),
         log=log,rejected=dict(rejected),attempts=i,seconds=seconds,elapsed=perf_counter()-start,
         iterations=iterations,mode=mode,seed=seed))
    return out.name,len(log),dict(rejected)


if __name__=='__main__':
    root = Path(sys.argv[1])
    seconds,iterations = map(int,sys.argv[2:4])
    jobs = [(root/rail,root/('long-'+rail+'-'+mode),mode,seconds,iterations,491035,set())
            for rail in sys.argv[4:] for mode in MODES]
    if not jobs:
        raise ValueError('supply at least one archive name')
    with ProcessPoolExecutor(len(jobs)) as pool:
        for result in pool.map(run,jobs):
            print(result,flush=True)
