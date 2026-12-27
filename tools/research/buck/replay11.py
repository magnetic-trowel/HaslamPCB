# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit-only completion, resolution controls and matched serial solver timing."""
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import json
import sys
from time import perf_counter
from clock11 import jobs,Board,grid,write,digest
from breed11 import job


def read(path):
    return json.loads(path.read_text())


def population(out,discrete,integrated):
    seeds = read(out/'seed.json')
    boards = {j[0].stem:j for j in jobs(discrete,integrated)}
    if set(seeds['ids'])!=set(boards):
        raise ValueError('wrong seeds')
    for g in read(out/'generations.json'):
        for name in g['ids']:
            if name in boards:
                raise ValueError('duplicate board')
            boards[name] = job(out,read(out/(name+'.child')))
    return boards


def complete(task):
    out,j,div,ref = task
    name = j[0].stem
    start = perf_counter()
    rows = Board(j,ref).batch(list(grid(div).values()))
    dt = perf_counter()-start
    write(out/(name+('.fine' if ref else '.replay')),dict(sha=j[1],divisions=div,rows=rows,seconds=dt))
    print(name,div,round(dt,2),flush=True)


def timing(out,boards):
    from adaptive11 import screen,fronts
    from clock11 import exhaustive
    from tempfile import TemporaryDirectory
    seed = read(out/'seed.json')
    views,div = seed['views'],seed['divisions']
    results = []
    archive = {}
    with TemporaryDirectory() as tmp:
        for i,name in enumerate(('p00-0','p05-0','i00-000-0','i00-003-1')):
            j = boards[name]
            for ref in (bool(i%2),not bool(i%2)):
                if ref:
                    exhaustive((Path(tmp),j,div))
                    dt = read(Path(tmp)/(name+'.direct'))['seconds']
                else:
                    r = screen((j,None,fronts(archive,views),views,div))
                    if r['complete']:
                        archive.update({name+'/'+a['key']:a for a in r['rows']})
            results.append(dict(id=name,fast=r['seconds'],direct=dt,cases=r['rows'][0]['cases']))
    write(out/'timing.json',results)


if __name__=='__main__':
    out,discrete,integrated = map(Path,sys.argv[1:4])
    boards = population(out,discrete,integrated)
    if '--time' in sys.argv:
        timing(out,boards)
    else:
        div = read(out/'seed.json')['divisions']
        tasks = [(out,j,div,False) for name,j in boards.items() if not read(out/(name+'.lazy'))['complete']]
        tasks.extend((out,boards[k],4*div,True) for k in ('i00-000-0','i00-000-1','p00-0','p07-1'))
        with ProcessPoolExecutor(4) as pool:
            list(pool.map(complete,tasks))
