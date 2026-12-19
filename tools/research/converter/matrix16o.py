# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Complete a bounded layout × configuration bank. Replay without future labels."""
from collections import defaultdict,Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import permutations
from pathlib import Path
from random import Random
from shutil import copyfile
import sys

from adaptive16g import radii
from audit14b import brute
from joint16 import read,save,solve,signature,digest,vector,require,prune
from noise16i import AXES
from audit16o import control
from scheduler16o import Scheduler


def build(root):
    # Select by physical family, seed and launch order alone, before scoring.
    banks = defaultdict(list)
    for name,job in read(root/'manifest.json').items():
        if job['arm']!='starts':
            continue
        d = root/name
        items = read(d/'ledger.json')
        for layout,item in sorted(items.items()):
            if 'copper' not in item:
                continue
            r = read(d/(layout+'.route'))
            banks[job['rail'],signature(r['model'])].append((layout,name,r))
    jobs = []
    for (rail,sig),items in sorted(banks.items()):
        rows = []
        for layout,name,r in sorted(items,key=lambda a:a[:2]):
            if r['copper'] not in {x[2]['copper'] for x in rows}:
                rows.append((layout,name,r))
            if len(rows)==4:
                break
        require(len(rows)==4,'need four distinct layouts per signature')
        d = root/'matrix'/(rail+'-'+sig[:10])
        d.mkdir(parents=True,exist_ok=True)
        src = root/rows[0][1]
        for fn in ('input.json','pilots.json'):
            copyfile(src/fn,d/fn)
        pilot = read(d/'pilots.json')
        options = [m for m in read(d/'input.json')['options'] if signature(m)==sig
                   and pilot[digest(m)]['status']!='incompatible']
        # Spread columns over different component choices without layout scores.
        models = []
        while options and len(models)<4:
            def rank(m):
                distinct = sum(all(m[a]!=v[a] for v in models) for a in ('L','C','fs'))
                return -distinct,digest(m)
            m = min(options,key=rank)
            options.remove(m)
            models.append(m)
        require(len(models)==4,'need four compatible columns')
        for i,(layout,name,r) in enumerate(rows):
            copyfile(root/name/(layout+'.kicad_pcb'),d/(f'b{i}.kicad_pcb'))
            new = dict(r,name=f'b{i}',origin=[name,layout])
            save(d/(f'b{i}.route'),new)
            jobs.append((d,new,models))
    require(jobs,'empty matrix')
    return jobs


def evaluate(job):
    d,r,models = job
    path = d/(r['name']+'.cells')
    if path.exists():
        data = read(path)
        require(data['sha']==r['sha'] and data['models']==digest(models),'changed matrix')
        records = data['records']
    else:
        data = solve((d,r,models,AXES,{},{},set()))
        records = data['records']
        require(len(records)==len(models),'missing matrix cell')
        save(path,dict(records=records,sha=r['sha'],models=digest(models)))
    control((d,list(records)))
    return d.name,records


def replay(d,records):
    names = sorted({r['layout'] for r in records.values()})
    columns = {digest(r['model']):r['model'] for r in records.values()}
    require(len(names)==len(columns)==4 and len(records)==16,'incomplete matrix')
    layouts = {n:read(d/(n+'.route')) for n in names}
    models = list(columns.values())
    s = Scheduler({signature(models[0]):models},read(d/'pilots.json'),AXES,4,1,[],None,[],'adaptive')
    controls = {k:read(d/(k+'.reference')) for k in records}
    truth = {k:vector(v['fine'],AXES) for k,v in controls.items() if v['flags']==[]}
    exact = set(brute(truth,len(AXES)))
    require(exact,'no eligible matrix cells')
    runs = []
    # One assignment per row, all 24 distinct start matchings. Evaluation
    # counts are fixed here. Live runs separately charge actual worker time.
    for i,diagonal in enumerate(permutations(sorted(columns))):
        initial = [n+'-'+key[:12] for n,key in zip(names,diagonal)]
        rest = sorted(set(records)-set(initial))
        Random(314167+i).shuffle(rest)
        for mode in ('shuffle','scheduler'):
            order = list(initial)
            while len(order)<16:
                known = {k:records[k] for k in order}
                scores = {k:vector(r['metrics'],AXES) for k,r in known.items() if r['status']=='verified'}
                frontier = prune(scores,radii(known,scores,AXES)) if scores else []
                choice = s.assignment(known,layouts,frontier,set(),set(),set()) if mode=='scheduler' else None
                if choice:
                    row,m,_ = choice
                    k = row['name']+'-'+digest(m)[:12]
                else:
                    k = next(k for k in rest if k not in known)
                require(k not in known,'repeat')
                order.append(k)
            runs.append(dict(mode=mode,start=i,order=order,
                hits=[len(exact.intersection(order[:k])) for k in (4,8,12,16)]))
    return dict(controller=models[0]['card']['mpn'],front=sorted(exact),
                cells={k:dict(valid=k in truth,error=controls[k].get('error'),metrics=controls[k]['fine']) for k in records},
                origins={k:v['origin'] for k,v in layouts.items()},runs=runs)


if __name__=='__main__':
    root = Path(sys.argv[1])
    banks = defaultdict(dict)
    jobs = build(root)
    with ProcessPoolExecutor(int(sys.argv[2])) as pool:
        for name,records in pool.map(evaluate,jobs):
            banks[name].update(records)
            print(name,len(banks[name]),flush=True)
    result = {name:replay(root/'matrix'/name,records) for name,records in banks.items()}
    save(root/'matrix.json',result)
