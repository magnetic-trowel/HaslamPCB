# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Paired exhaustive electrothermal controls on the locked challenge set."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import perf_counter
import sys
from stress11 import read,write,jobs,digest,decode
from adaptfab11 import geometry,Coupled,cycle_field,prism_sources,run_points,local_mesh


def paired(j,stage):
    p,cards = decode(stage)
    start = perf_counter()
    b,assembly = geometry(j,p)
    field = cycle_field(*assembly[0])
    def project(order):
        return prism_sources(assembly,order,solver=lambda *args:field)
    result = dict(common=perf_counter()-start,sha=j[1],board=j[0].stem,stage=stage,release=False)
    t = perf_counter()
    solver = Coupled(b,b.thermal(),j[-1],assembly,sources=project(4))
    _,states,fields = run_points(solver,cards[:4])
    solver.thermal = local_mesh(solver.thermal,fields,.6,.9)
    result['setup'] = perf_counter()-t
    data = []
    for c in cards:
        t = perf_counter()
        rows = run_points(solver,[c],states)[0]['points']
        data.append(dict(seconds=perf_counter()-t,points=rows))
    result['fast'] = data
    del solver,fields
    t = perf_counter()
    control = Coupled(b,b.thermal(True,.6),j[-1],assembly,True,sources=project(8))
    result['reference'] = run_points(control,cards)[0]['points']
    result['reference_s'] = perf_counter()-t
    if digest(j[0])!=j[1]:
        raise ValueError('board changed')
    return result


def worker(task):
    out,j,i,stage = task
    path = out/f'{j[0].stem}.{i}.sweep'
    try:
        t = perf_counter()
        data = paired(j,stage)
        write(path,data)
        print(path.stem,round(perf_counter()-t,2),flush=True)
    except Exception as e:
        print('FAILED',path.stem,type(e).__name__,str(e)[:140],flush=True)
        return path.stem


if __name__=='__main__':
    out,discrete,integrated = map(Path,sys.argv[1:4])
    plan = read(out/'plan.json')
    tasks = [(out,j,i,s) for j in jobs(discrete,integrated) for i,s in enumerate(plan['stages'])]
    tasks.sort(key=lambda t:not t[1][-1].integrated)
    if '--retry' in sys.argv:
        tasks = [t for t in tasks if not (out/f'{t[1][0].stem}.{t[2]}.sweep').exists()]
    with ProcessPoolExecutor(3) as pool:
        failed = list(filter(None,pool.map(worker,tasks)))
    if failed:
        raise RuntimeError(failed)
