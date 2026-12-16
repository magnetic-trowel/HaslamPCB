# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Time fresh M4.5 fields and audit against the independent JSONL sweep."""
import argparse
from itertools import combinations
import json
from pathlib import Path
from time import perf_counter
from bench4 import peak
import numpy as np

from cases45 import CASES
from design45 import Engine, LEVELS, front, geometry, search


def read_control(path,endpoints=None):
    expected = {(k,13.) for k in CASES} | {('offset',11.),('offset',15.)}
    files = [path]
    if endpoints:
        files.append(endpoints)
        expected.update((k,v) for k in CASES for v in (11.,15.))
    records = {}
    for line in (s for file in files for s in Path(file).read_text(encoding='utf-8-sig').splitlines()):
        if not line.strip():
            continue
        row = json.loads(line)
        key = row['name'],row['vin']
        if (key not in expected or key in records or 'error' in row
                or row['geometry']!=vars(CASES[key[0]]) or len(row['values'])!=5
                or not np.all(np.isfinite(row['values'])) or min(row['values'])<=0
                or abs(row['balance'])>=1e-4):
            raise ValueError(("invalid or duplicate control",key))
        records[key] = row
    if set(records)!=expected:
        raise ValueError(("incomplete control",expected-set(records)))
    return records


def oracle(values):
    # Independent exhaustive comparison. Equal candidates cannot drop one another.
    names = list(values)
    z = np.array([values[k][:2] for k in names])
    diff = z[:,None,:]-z[None,:,:]
    dominated = ((diff<=0).all(2) & (diff<0).any(2)).any(0)
    return sorted(k for k,drop in zip(names,dominated) if not drop)


def audit(reference,run):
    exact = oracle(reference)
    if run['invalid'] or run['unresolved'] or set(run['records'])!=set(reference):
        raise ArithmeticError("failed or missing layout")
    for stage in run['stages'].values():
        if not set(exact)<=set(stage['retained']):
            raise ArithmeticError("deferred a Pareto winner")
        for loser,winner in stage['witness'].items():
            if oracle({loser:reference[loser],winner:reference[winner]})!=[winner]:
                raise ArithmeticError(("invalid dominance witness",loser,winner))
    if run['front']!=exact:
        raise ArithmeticError(("estimated and control fronts differ",run['front'],exact))
    return exact


def benchmark(lines=(13.,)):
    engine = Engine()
    start = perf_counter()
    engine.score(CASES['nominal'],'screen')
    startup = perf_counter()-start
    start = perf_counter()
    for _ in range(100):
        for layout in CASES.values():
            geometry(layout)
    check = (perf_counter()-start)/(100*len(CASES))
    # No field or state sharing across the control, staged run or full sweeps.
    start = perf_counter()
    run = search(CASES,lines)
    elapsed = perf_counter()-start
    rows = {}
    for level in LEVELS:
        e = Engine()
        rows[level] = {k:{v:e.score(layout,level,v) for v in lines} for k,layout in CASES.items()}
    extra = {v:e.score(CASES['offset'],'final',v) for v in (11.,15.)} if len(lines)==1 else {}
    return dict(startup=startup,check=check,seconds=elapsed,staged=run,all_levels=rows,
                extra=extra,lines=lines,peak_MiB=peak()/2**20)


def verify(records,bench):
    lines = bench['lines']
    control = {k:np.max([records[k,v]['values'] for v in lines],axis=0) for k in CASES}
    base = sum(records[k,v]['seconds'] for k in CASES for v in lines)
    result = dict(front=audit(control,bench['staged']),seconds=bench['seconds'],
                  direct=base,speedup=base/bench['seconds'],peak_MiB=bench['peak_MiB'],
                  startup=bench['startup'],geometry=bench['check'],levels={})
    result['retained'] = {k:v['retained'] for k,v in bench['staged']['stages'].items()}
    result['control_objectives'] = {k:v[:2].tolist() for k,v in control.items()}
    for level,rows in bench['all_levels'].items():
        times = np.array([sum(r['seconds'] for r in group.values()) for group in rows.values()])
        predictions = {k:np.max([r['values'] for r in group.values()],axis=0) for k,group in rows.items()}
        samples = [abs(np.asarray(r['values'])/records[k,float(v)]['values']-1)
                   for k,group in rows.items() for v,r in group.items()]
        for key,history in bench['staged']['records'].items():
            if level in history:
                for v,row in history[level].items():
                    samples.append(abs(np.asarray(row['values'])/records[key,float(v)]['values']-1))
        errors = np.max(samples,axis=0)
        if not np.all(errors<.01):
            raise ArithmeticError((level,"1% observable gate",errors))
        differences = []
        for i,j in combinations(CASES,2):
            if front({k:predictions[k] for k in (i,j)})!=oracle({k:control[k] for k in (i,j)}):
                differences.append([i,j])
        result['levels'][level] = dict(median=np.median(times),max=times.max(),
                                      errors=errors.tolist(),front=front(predictions),
                                      disagreeing_pairs=differences)
    # Audit every subset of the ten candidates against independent dominance.
    final = bench['all_levels']['final']
    finalists = {k:np.max([r['values'] for r in group.values()],axis=0)
                 for k,group in final.items()}
    count = 0
    for size in range(1,len(CASES)+1):
        for subset in combinations(CASES,size):
            predicted = front({k:finalists[k] for k in subset})
            expected = oracle({k:control[k] for k in subset})
            if predicted!=expected:
                raise ArithmeticError(("subset changed",subset,predicted,expected))
            count += 1
    result['subsets'] = count
    for v in lines:
        exact = oracle({k:records[k,v]['values'] for k in CASES})
        predicted = front({k:final[k][v]['values'] for k in CASES})
        if predicted!=exact:
            raise ArithmeticError(("line frontier",v,predicted,exact))
        result[f"front_{v:g}V"] = exact
    for line,row in bench['extra'].items():
        errors = abs(np.array(row['values'])/records['offset',float(line)]['values']-1)
        if not row['cached'] or not np.all(errors<.01):
            raise ArithmeticError(("line or cache mismatch",line,errors))
        result[str(line)] = dict(seconds=row['seconds'],errors=errors.tolist())
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('control',help='JSONL produced by audit45.py')
    parser.add_argument('--save',help='new path for per-candidate benchmark JSON')
    parser.add_argument('--endpoints',help='additional JSONL from lines45.py to audit worst cases')
    args = parser.parse_args()
    records = read_control(args.control,args.endpoints)
    bench = benchmark((11.,13.,15.) if args.endpoints else (13.,))
    if args.save:
        with open(args.save,'x',encoding='utf-8') as f:
            json.dump(bench,f,indent=2,allow_nan=False)
    print(json.dumps(verify(records,bench),indent=2,allow_nan=False))
