# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Continue a frozen M15d population. Existing controls stay eligible throughout."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from shutil import copyfile
from time import perf_counter
import sys
from kit13 import read,save
from pipeline15b import route,tasks,solve,publish,summarize,file_hash,require
from spread15e import extend,proposals


def recover(task):
    folder,m,i,g,seed,parent,routing = task
    r = route(task)
    if r:
        return solve((folder,r['name'],{}))


def missed(base,out,h,old,pool):
    start = 0
    for step in old['history'][:-1]:
        g = step['generation']
        prior = {n:r for n,r in pool.items() if r['generation']<g}
        jobs = tasks(out,h['options'],start,step['attempts']-start,g,h['seed'],dict(h['routing'],incremental='density'),prior)
        for task in jobs:
            n = 'b%05d'%task[2]
            if not (base/(n+'.route')).exists():
                require((base/(n+'.failed')).exists(),'missing trial')
                yield (*task[:-1],h['routing'])
        start = step['attempts']


def resume(task):
    fn,job,name = task
    folder = job[0]
    if (folder/(name+'.json')).exists():
        return read(folder/(name+'.json'))
    if not (folder/(name+'.failed')).exists():
        return fn(job)


def study(base,out,workers):
    start = perf_counter()
    h = read(base/'input.json')
    old = read(base/'result.json')
    require(h['routing']['incremental']=='density' and h['routing']['pours']!='off','requires M15d control')
    h['routing']['incremental'] = 'spread'
    h['archive'] = old['names']
    if out.exists():
        require(read(out/'input.json')==h and not (out/'result.json').exists(),'wrong continuation')
    else:
        out.mkdir(parents=True)
        save(out/'input.json',h)
    pool = {}
    for n in old['names']:
        record = read(base/(n+'.json'))
        require(record['sha']==file_hash(base/(n+'.kicad_pcb'))==read(base/(n+'.cold'))['sha'],'stale archive')
        for ext in ('.cold','.kicad_pcb','.json'):
            copyfile(base/(n+ext),out/(n+ext))
        pool[n] = record
    seen = {x['copper'] for x in pool.values()}
    history = old['history'].copy()
    stats = {}
    count = old['attempts']
    with ProcessPoolExecutor(workers) as executor:
        def batch(label,fn,jobs):
            nonlocal count
            before = perf_counter()
            additions = []
            for i,r in enumerate(executor.map(resume,[(fn,j,'b%05d'%j[2]) for j in jobs]),1):
                if r and r['copper'] not in seen:
                    pool[r['name']] = r
                    seen.add(r['copper'])
                    additions.append(r['name'])
                if i%20==0:
                    print(label,i,len(additions),flush=True)
            count += len(jobs)
            stats[label] = dict(seconds=perf_counter()-before,attempts=len(jobs),added=additions)
            history.append(dict(generation=len(history),unique=len(pool),attempts=count))
            save(out/'progress.json',dict(history=history,stages=stats))
            print(label,history[-1],flush=True)
        failures = list(missed(base,out,h,old,pool))
        # Independent trials retain the original model, parent and seed.
        batch('retry',recover,failures)
        def grow(label,parents,levels):
            jobs = [(out,*args) for args in proposals(pool,parents,count,len(history),levels)]
            batch(label,extend,jobs)
        grow('paired',old['names'],[1.5,3.,6.,12.,48.])
        # Revisit the fronts after the first pass, including original parents.
        leaders = sorted(set(old['operating_fronts']['protection'])|set(summarize(pool)['protection']))
        roots = sorted({pool[n]['parent'] if 'spread_mm' in pool[n] else n for n in leaders})
        for index,level in enumerate([3.,8.,16.,48.]):
            tested = {r['parent'] for r in pool.values() if r.get('spread_mm')==level}
            grow('front'+str(index),[n for n in roots if n not in tested],[level])
        # Fill out the paired population after geometric or numerical rejections.
        for i,level in enumerate([2.,5.,10.,24.]):
            if len(pool)-len(old['names'])>=200:
                break
            done = {r['parent'] for r in pool.values() if 'spread_mm' in r}
            grow('repair'+str(i),[n for n in old['names'] if n not in done],[level])
    best = max((r for r in pool.values() if not r['witness']),key=lambda r:r['metrics']['efficiency'])
    result = dict(old,names=list(pool),fronts=summarize(pool),winner=best['name'],metrics=best['metrics'],
                  attempts=count,history=history,stages=stats,seconds=sum(x['seconds'] for x in stats.values()),
                  archive_wall_s=old['seconds'],continuation_s=perf_counter()-start)
    save(out/'result.json',result)
    publish(out)


if __name__=='__main__':
    study(Path(sys.argv[1]),Path(sys.argv[2]),int(sys.argv[3]))
