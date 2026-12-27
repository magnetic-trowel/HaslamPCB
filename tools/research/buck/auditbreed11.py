# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify search decisions against every direct result, including discarded boards."""
import csv
from itertools import combinations
from pathlib import Path
import sys
from check11 import brute
from replay11 import population,read,write
from clock11 import digest,options,grid
from adaptive11 import fronts,vector
from breed11 import parents as select_parents


def metrics(r):
    return dict(r['robust']['metrics'],partial_USD=r['partial_USD'])


def audit(out,discrete,integrated,prior):
    boards = population(out,discrete,integrated)
    seed = read(out/'seed.json')
    history = read(out/'generations.json')
    div,views = seed['divisions'],seed['views']
    archive,fast,direct,seen,parents,fine,endpoint = {},{},{},{},{},{},{}
    local,probes = {},{}
    spent = skipped = 0
    proof = {}
    for name,j in boards.items():
        if digest(j[0])!=j[1]:
            raise ValueError('changed board')
        lazy = read(out/(name+'.lazy'))
        control = read(out/(name+'.direct'))
        replay = lazy if lazy['complete'] else read(out/(name+'.replay'))
        if not lazy['complete']:
            skipped += 1
            if replay['divisions']!=div:
                raise ValueError('wrong replay grid')
        if any(x['sha']!=j[1] for x in (lazy,control,replay)) or control['divisions']!=div:
            raise ValueError('wrong solver inputs')
        keys = [k for step in lazy['steps'] for k in step]
        interior = {k for k in grid(div) if '/' in k}
        if len(set(keys))!=len(keys) or not set(keys)<=interior or lazy['complete']!=(set(keys)==interior):
            raise ValueError('invalid coverage')
        for q,r,s,t in zip(options(j[3]),lazy['rows'],replay['rows'],control['rows'],strict=True):
            key = name+'/'+q.key
            if any(x['key']!=q.key for x in (r,s,t)) or s['cases']!=t['cases'] or t['cases']!=9*len(grid(div)):
                raise ValueError('choice or case mismatch')
            if r['cases']!=9*(33+len(keys)) or s['reasons']!=t['reasons']:
                raise ValueError('incorrect coverage or electrical decision')
            spent += r['cases']
            seen[key],fast[key],direct[key] = r,s,t
            if lazy['complete']:
                archive[key] = r
            else:
                proof[key] = lazy['proof'][q.key]
        if name.startswith('g'):
            c = read(out/(name+'.child'))
            parents[name] = c['parent']
            if boards[c['parent'].split('/')[0]][1]!=c['parent_sha']:
                raise ValueError('parent hash mismatch')
        else:
            old = read(prior/(name+'.ref'))
            if old['sha']!=j[1]:
                raise ValueError('different endpoint control')
            endpoint.update({name+'/'+r['key']:r for r in old['rows']})
        if name in ('i00-000-0','i00-000-1','p00-0','p07-1'):
            f = read(out/(name+'.fine'))
            l = read(out/(name+'.local'))
            if any(x['sha']!=j[1] or x['divisions']!=4*div for x in (f,l)):
                raise ValueError('wrong fine grid')
            probes[name] = sum(map(len,l['steps']))
            local.update({name+'/'+r['key']:r for r in l['rows']})
            fine.update({name+'/'+r['key']:r for r in f['rows']})
    if set(parents.values())-archive.keys():
        raise ValueError('unverified parent')
    ids = set(seed['ids'])
    for i,g in enumerate(history):
        pool = {k:r for k,r in direct.items() if k.split('/')[0] in ids}
        if select_parents(pool,views,dict(discrete=4,integrated=2),i)!=g['parents']:
            raise ValueError('exhaustive and lazy parent orders differ')
        ids.update(g['ids'])
    for k,witnesses in proof.items():
        for name,axes in views.items():
            v = vector(seen[k],axes)
            if v is not None:
                w = vector(archive[witnesses[name]],axes)
                if w==v or any(a>b for a,b in zip(w,v,strict=True)):
                    raise ValueError('invalid pruning proof')
    a,b = [{k:metrics(r) for k,r in rows.items()} for rows in (fast,direct)]
    results,errors,directions,changes,resolution = {},{},{},{},{}
    actual = fronts(archive,views)
    for name,axes in views.items():
        target = brute({k:v for k,v in b.items() if not direct[k]['reasons']},axes)
        initial = brute({k:v for k,v in b.items() if k in endpoint and not direct[k]['reasons']},axes)
        results[name] = dict(full=len(target),missed=len(target-actual[name].keys()),
                             extra=len(actual[name].keys()-target),seed=len(initial),
                             new=len(target-endpoint.keys()),displaced=len(initial-target))
    for axis in sorted(set().union(*[r.keys() for r in b.values()])):
        if any((a[k].get(axis) is None)!=(b[k].get(axis) is None) for k in b):
            raise ValueError('missing evidence')
        ids = [k for k,v in b.items() if v.get(axis) is not None]
        errors[axis] = max(abs(a[k][axis]-b[k][axis]) for k in ids)
        def sign(v,i,j):
            x,y = v[i][axis],v[j][axis]
            return int(x>y)-int(x<y)
        directions[axis] = [sum(sign(a,i,j)!=sign(b,i,j) for i,j in combinations(ids,2)),len(ids)*(len(ids)-1)//2]
        for source,dest in ((fine,resolution),(endpoint,changes)):
            delta = [abs(metrics(source[k])[axis]-b[k][axis]) for k in ids if k in source]
            if delta:
                dest[axis] = [sum(x>0 for x in delta),max(delta)]
    delta = {x:max(abs(metrics(local[k])[x]-metrics(r)[x]) for k,r in fine.items() if x in metrics(r))
             for x in ('ripple_V','fc_Hz')}
    report = dict(boards=len(boards),designs=len(b),skipped=skipped,spent=spent,total=sum(r['cases'] for r in direct.values()),
                  local_error=delta,local_probes=probes,
                  seed_wall=seed['wall'],evolution_wall=sum(g['wall'] for g in history),
                  fronts=results,error=errors,direction=directions,interior=changes,fine=resolution)
    with (out/'buck-m11-evolution.csv').open('w',newline='') as f:
        w = csv.writer(f,lineterminator='\n')
        w.writerow(['candidate','board_sha256','parent','screen_cases','fronts','reasons','release',
                    *errors,'ripple_driver','crossover_driver'])
        for k,r in direct.items():
            name = k.split('/')[0]
            w.writerow([k,boards[name][1],parents.get(name),seen[k]['cases'],
                        '|'.join(n for n,v in actual.items() if k in v),'|'.join(r['reasons']),False,
                        *[b[k].get(x) for x in errors],
                        *['/'.join(map(str,r['robust']['drivers'].get(x,()))) for x in ('ripple_V','fc_Hz')]])
    write(out/'audit.json',report)
    print(report)
    if any(x['missed'] or x['extra'] for x in results.values()) or any(x[0] for x in directions.values()):
        raise ValueError('ranking mismatch')


if __name__=='__main__':
    audit(*map(Path,sys.argv[1:5]))
