# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Constrained equal-evaluation M7 search and reproducible finite control."""
import json
from pathlib import Path
from time import perf_counter
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from adjoint7 import gradient,moved
from geometry7 import Design,BOUNDS,digest
from control7 import prepare,solve
from optimize6 import frontier

START = Design(8.03,.57,.73)
STEPS = np.array([.14,.1,.22])
METHODS = ('trust','random','coordinate')


def score(row):
    # Search preference only. Never scalarize the returned frontier.
    if row['status']!='feasible':
        return np.inf
    return float(np.array(row['objectives']) @ [100.,.2,1.,.05])


def proposals(method,evaluate,budget):
    if method not in METHODS or budget<1:
        raise ValueError("invalid method or budget")
    rng = np.random.default_rng(705)
    d = START
    best = score(evaluate(d))
    seen = {d}
    radius = 1.
    slope = None
    for j in range(budget-1):
        if method=='trust' and slope is None:
            try:
                value,J = gradient(d)
                # AC input conductance and loaded pickup energy.
                slope = np.array([1.,.1]) @ (J/value[:,None])*STEPS
            except ValueError as e:
                if str(e) not in ('mesh event','outside routing window'):
                    raise
                # A mesh or active bound invalidates the differential model.
                slope = np.zeros(3)
        for trial in range(60):
            if method=='random':
                x = rng.uniform(*BOUNDS.T)
            else:
                k = (j+trial)%6
                direction = np.eye(3)[k//2]*(1 if k%2==0 else -1)
                if method=='trust' and not trial and np.linalg.norm(slope)>1e-12:
                    direction = -slope/np.linalg.norm(slope)
                step = radius*STEPS*direction/(1+trial//6)
                x = np.clip(d.vector()+step,*BOUNDS.T)
            candidate = moved(d,x).snap()
            if candidate not in seen:
                break
        else:
            raise ArithmeticError("no distinct projected trial")
        seen.add(candidate)
        current = score(evaluate(candidate))
        if current<best:
            d,best = candidate,current
            radius = min(1.5,radius*1.25)
            # Rebuild the local model after every accepted remesh.
            slope = None
        elif method=='trust':
            radius = max(.15,.5*radius)
            # Poll another direction after a rejected model step.
            slope = np.zeros(3)
    return best


def search(root,budget=7,resume=False):
    root.mkdir(exist_ok=resume)
    ledger,ids,methods = {},{},{}
    for method in (*METHODS,'topology'):
        series = []
        def evaluate(d):
            if d not in ids:
                key = f'g{len(ids):03}'
                path = root/(key+'.kicad_pcb')
                if resume and (root/(key+'.record')).is_file():
                    prior = json.loads((root/(key+'.record')).read_text())
                    e = prior['evidence']
                    if (Design(**e['design'])!=d or digest(path)!=e['digest']
                            or prior['screen']['digest']!=e['digest']):
                        raise ValueError("stale candidate")
                    ids[d],ledger[key] = key,prior
                    series.append(key)
                    return prior['screen']
                start = perf_counter()
                evidence = prepare(path,d)
                elapsed = perf_counter()-start
                row = solve(path,evidence)
                ids[d] = key
                ledger[key] = dict(evidence=evidence,prepare_s=elapsed,screen=row)
                (root/(key+'.record')).write_text(json.dumps(ledger[key],allow_nan=False))
                print(key,method,d,score(row),flush=True)
            key = ids[d]
            series.append(key)
            return ledger[key]['screen']
        if method=='topology':
            for d in (Design(route='front'),Design(route='parallel'),
                      Design(route='double',via=.45),Design(x=8.15,angle=90)):
                evaluate(d)
        else:
            proposals(method,evaluate,budget)
        methods[method] = series
    manifest = dict(methods=methods,ids=list(ledger))
    (root/'search.json').write_text(json.dumps(manifest,indent=2))


def reference(task):
    root,key = task
    path = root/(key+'.kicad_pcb')
    evidence = json.loads((root/(key+'.record')).read_text())['evidence']
    direct = solve(path,evidence,'monolithic',True)
    (root/(key+'.full')).write_text(json.dumps(direct,allow_nan=False))
    return key,direct['seconds']


def control(root,workers):
    manifest = json.loads((root/'search.json').read_text())
    start = perf_counter()
    with ProcessPoolExecutor(workers) as pool:
        for item in pool.map(reference,[(root,k) for k in manifest['ids']]):
            print(item,flush=True)
    print('full wall',perf_counter()-start)


if __name__=='__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    parser.add_argument('--workers',type=int,default=4)
    parser.add_argument('--control',action='store_true')
    parser.add_argument('--resume',action='store_true')
    parser.add_argument('--budget',type=int,default=7)
    args = parser.parse_args()
    if args.control:
        control(args.root,args.workers)
    else:
        search(args.root,args.budget,args.resume)
