# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Matched measured compute including fitting, extraction and loaded simulation."""
import sys
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,as_completed
from collections import defaultdict
import numpy as np
from scipy.stats import qmc
from joint16 import read,save,require,digest
from study16r import manifest
from study16d import timed
from benchmark16o import collect
from remap16q import FIELDS,score,hypervolume
from attach16r import group
from audit14b import brute


def worker(task):
    d,keys,job = task
    keys = sorted(keys)
    path = d/(keys[0].split('-')[0]+'.placed')
    token = digest([job,keys,[read(d/(k+'.reference'))['sha'] for k in keys]])
    if path.exists():
        output = read(path)
        require(output['token']==token,'stale placement')
        return len(output['rows'])
    output = group(d,keys,job['sites'],job['hosts'],job['arm']=='regrow',audit=True)
    save(path,dict(output,token=token))
    return len(output['rows'])


def run(root,jobs,workers):
    tasks = []
    for name,j in jobs.items():
        d = root/name
        layouts = defaultdict(list)
        for row in collect(d,j)['rows']:
            if row['online']:
                layouts[row['layout']].append(row['key'])
        tasks.extend((d,keys,j) for keys in layouts.values())
    print(len(tasks),'layouts',flush=True)
    with ProcessPoolExecutor(workers) as pool:
        n = 0
        for i,f in enumerate(as_completed([pool.submit(worker,t) for t in tasks]),1):
            n += f.result()
            if i%10==0 or i==len(tasks):
                print(i,n,flush=True)


def load_run(d,job):
    run = collect(d,job)
    events = []
    seen = set()
    elapsed = direct = geom = setup = 0.
    for row in sorted(run['rows'],key=lambda r:r['t']):
        if not row['online'] or row['layout'] in seen:
            continue
        layout = row['layout']
        seen.add(layout)
        info = read(d/(layout+'.placed'))
        geom += info['geometry_s']
        setup += info['extraction_s']
        elapsed += info['geometry_s']+info['extraction_s']+info.get('fast_setup',0.)
        direct += info.get('control_setup',0.)
        for x in info['rows']:
            elapsed += x['fast_s']
            direct += x['control_s']
            events.append(dict(x,elapsed=elapsed))
    run.update(events=events,elapsed=elapsed,control_s=direct,geometry_s=geom,
               extraction_s=setup,screen_s=elapsed-geom-setup,hosts=[])
    return run


def outcome(x):
    return dict(key=x['key'],control=x['control']['v'],reduced=x['fast']['v'],
                online=x['fast']['v'],published=True)


def report(root,jobs,runs=None,*,arms=2):
    if runs is None:
        runs = {name:load_run(root/name,j) for name,j in jobs.items()}
    points = 1.1*qmc.Sobol(len(FIELDS),seed=957333,scramble=True).random_base2(15)
    for tag in sorted({n.rsplit('-',1)[0] for n in runs}):
        pair = {r['arm']:r for n,r in runs.items() if n.startswith(tag+'-')}
        require(len(pair)==arms,'unpaired')
        cutoff = min(r['elapsed'] for r in pair.values())
        for i,host in enumerate(jobs[next(iter(pair.values()))['name']]['hosts']):
            pools = {}
            for arm,r in pair.items():
                events = [x for x in r['events'] if x['host']==i]
                truth = [x for x in events if not x['control']['flags']]
                both = [outcome(x) for x in truth if not x['fast']['flags']]
                scored = score(both,i)
                scored.pop('online')
                scored.pop('isolated_hits')
                front = brute({x['key']:x['control']['v'] for x in truth},len(FIELDS))
                estimated = brute({x['key']:x['fast']['v'] for x in events if not x['fast']['flags']},len(FIELDS))
                scored.update(front=front,estimated=estimated,hits=len(set(front)&set(estimated)),
                              flags_changed=sum(bool(x['control']['flags'])!=bool(x['fast']['flags']) for x in events),
                              placements=len(events),eligible=len(truth),cutoff=cutoff)
                r['hosts'].append(scored)
                pools[arm] = [dict(control=x['control']['v']) for x in truth]
                pools[arm+'-matched'] = [dict(control=x['control']['v']) for x in truth
                                     if x['elapsed']<=cutoff and not x['fast']['flags']]
            hv = hypervolume(points,pools)
            for a,r in pair.items():
                r['hosts'][-1].update(coverage=hv[a],matched=hv[a+'-matched'],
                                      matched_n=len(pools[a+'-matched']))
    save(root/'loaded.json',dict(axes=FIELDS,runs=runs))


if __name__=='__main__':
    root = Path(sys.argv[1])
    jobs = manifest()
    require(read(root/'manifest.json')==jobs,'changed benchmark')
    if sys.argv[2]!='report':
        _,profile = timed(lambda:run(root,jobs,int(sys.argv[2])))
        save(root/'verification-time.json',profile)
    report(root,jobs)
