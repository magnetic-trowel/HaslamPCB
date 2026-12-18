# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Clock refinement fixture. Each board owns its field and harmonic cache."""
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from itertools import product
from pathlib import Path
from time import perf_counter
import json
import sys
from corners11 import (jobs,corners,Choice,Grid,build,digest,extract,BAND,reduce,cycle_field,
                       cases,simulate,evaluate,summarize,write,compensation_sweep)
from real8c import margins


def grid(divisions):
    if divisions<2 or divisions & (divisions-1):
        raise ValueError('power of two clock divisions required')
    base = corners()
    result = {k:(k,c,i) for k,c,i in base}
    for j in range(1,divisions):
        for key,c,_ in base[1:17]:
            label = f'{j}/{divisions}-'+key[1:]
            result[label] = label,replace(c,fs=400000+200000*j/divisions),(j,divisions)
    return result


def options(d):
    return [d] if d.integrated else [replace(d,series=r,shunt=c)
                                    for r,c in product((820,1000,1200),(68,100))]


def reference_sweep():
    """Each KKT power solve serves all networks at exactly one operating point."""
    cache = {}
    def point(r,c,n,reference,*,network,population,integrated_hz):
        if not reference or integrated_hz:
            raise ValueError('discrete reference only')
        key = r.get('point_id',id(r)),r['vin'],c,n,population,r.get('sense_tau_s')
        if key not in cache:
            probe = {}
            v = simulate(r,c,n,True,probe=probe,network=network,population=population)
            cache[key] = v,probe['loop_args']
        else:
            v,args = cache[key]
            v = v | margins(*args,network)
        return dict(v,watts=v['watts'].copy())
    return point


class Board:
    def __init__(self,job,reference):
        path,sha,stack,self.d = job
        if digest(path)!=sha or self.d.clock!=500:
            raise ValueError('board mismatch')
        self.ref = reference
        field = extract(path,self.d,1.5,band=BAND,solver=reduce if reference else cycle_field)
        idx,model = field['routing']
        field['routing'] = idx,Grid(model)
        self.bounds = cases(self.d,field)

    def batch(self,scenarios):
        solver = simulate if self.d.integrated else reference_sweep() if self.ref else compensation_sweep()
        return [summarize(evaluate(q,build(q),self.bounds,128,self.ref,point_solver=solver,
                                   scenarios=scenarios),scenarios) for q in options(self.d)]


def exhaustive(task):
    out,job,divisions = task
    path,sha,_,_ = job
    t = perf_counter()
    board = Board(job,True)
    scenarios = list(grid(divisions).values())
    rows = board.batch(scenarios)
    seconds = perf_counter()-t
    if digest(path)!=sha:
        raise ValueError('changed board')
    write(out/(path.stem+'.direct'),dict(sha=sha,divisions=divisions,seconds=seconds,rows=rows))
    print(path.stem,round(seconds,2),flush=True)


if __name__=='__main__':
    out,discrete,integrated = map(Path,sys.argv[1:4])
    out.mkdir(exist_ok=True)
    with ProcessPoolExecutor(4) as pool:
        list(pool.map(exhaustive,[(out,j,8) for j in jobs(discrete,integrated)]))
