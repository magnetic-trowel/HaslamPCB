# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Re-extract every M12c geometry cold or incrementally, independent of prior scores."""
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
import sys
from time import perf_counter
from catalog9b import Choice
from fresh12 import digest,write
from run12 import read,check
from solve12d import stage,complete


def evaluate(task):
    source,out,n,index = task
    data = read(source/(n+'.json'))
    path = source/(n+'.kicad_pcb')
    job = path,data['sha'],data['stack'],Choice(**data['choice'])
    target = out/(n+'.json')
    if index==1:
        fast = stage(job,1,out/'cache',data.get('parent'))
        record = {k:data[k] for k in ('sha','name','stack','choice')}
        write(target,dict(record,fast=fast))
        return n,fast['seconds']
    record = read(target)
    direct = complete(job,record['fast'])
    write(target,dict(record,direct=direct))
    return n,direct['seconds']


def run(source,out,workers=3):
    started = perf_counter()
    out.mkdir(parents=True)
    (out/'cache').mkdir()
    m = read(source/'manifest.json')
    check(source,m,'run.json')
    names = [n for n in read(source/'run.json')['names'] if n]
    for n in names:
        check(source,m,n+'.kicad_pcb')
        check(source,m,n+'.json')
    old = {n:read(source/(n+'.json')) for n in names}
    pending = set(names)
    timings = {}
    with ProcessPoolExecutor(workers) as executor:
        while pending:
            batch = [n for n in names if n in pending and old[n].get('parent') not in pending]
            if not batch:
                raise ValueError('missing generation')
            batch.sort(key=lambda n:-old[n]['fast']['faces'])
            todo = [executor.submit(evaluate,(source,out,n,1)) for n in batch]
            for future in as_completed(todo):
                n,seconds = future.result()
                pending.remove(n)
                print(n,1,round(seconds,2),flush=True)
        timings['stress_wall_s'] = perf_counter()-started
        t = perf_counter()
        todo = [executor.submit(evaluate,(source,out,n,0)) for n in
                sorted(names,key=lambda n:-old[n]['fast']['faces'])]
        for future in as_completed(todo):
            n,seconds = future.result()
            print(n,0,round(seconds,2),flush=True)
        timings['nominal_wall_s'] = perf_counter()-t
    write(out/'benchmark.json',dict(names=names,workers=workers,source=digest(source/'manifest.json'),
                                    wall_s=perf_counter()-started,**timings))


if __name__=='__main__':
    run(Path(sys.argv[1]),Path(sys.argv[2]))
