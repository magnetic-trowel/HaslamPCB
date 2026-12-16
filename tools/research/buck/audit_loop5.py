# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Finite M5 routed audit. No feasibility or continuous-front claims."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
import numpy as np
from joint5 import Joint,PCB

LINES = (11.,13.,15.)
# bottom return and final U1 supply leg widths in mm
CASES = {'base':(.4,.4),'wide':(.6,.4),'near':(.601,.4),
         'feed':(.4,.55),'both':(.6,.55),'exposed':(.35,.4,.35)}


def route(path,dimensions):
    data = PCB.read_bytes()
    if len(dimensions)==3:
        dimensions,shift = dimensions[:2],dimensions[2]
        data = data.replace(b'(at 0 1) (size 0.8 0.7) (layers "F.Cu") (net 7',
                            f'(at 0 {1+shift}) (size 0.8 0.7) (layers "F.Cu") (net 7'.encode())
        data = data.replace(b'(start 10 14.6) (end 15 14.6)',
                            f'(start 10 {14.6+shift}) (end 15 {14.6+shift})'.encode())
    for tag,width in zip((b'(start 13.6 13.15) (end 13 19.4)',b'(start 16 9.4) (end 17.7 9.4)'),dimensions,strict=True):
        old = tag+b' (width 0.4)'
        if data.count(old)!=1:
            raise ValueError("unexpected joint fixture")
        data = data.replace(old,tag+f' (width {width})'.encode())
    path.write_bytes(data)


def summary(row):
    return dict(vin=row['vin'],metrics=row['metrics'].tolist(),
                devices=list(row['devices_C'].values()),seconds=row['seconds'],
                iterations=row['iterations'],balance=row['electrical_balance_W'],
                thermal=row['thermal_balance_W'])


def controls(names):
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/PCB.name
        for name in names:
            route(path,CASES[name])
            t = perf_counter()
            engine = Joint(path)
            setup = perf_counter()-t
            for v in LINES:
                row = summary(engine.run(v,'full'))
                print(json.dumps(dict(row,name=name,digest=engine.digest,setup=setup),
                                 allow_nan=False),flush=True)


def objectives(rows):
    # Board watts exclude source harness and receiver termination. Form the
    # total before taking the max. BOM and disturbance scale are fixed.
    if len(rows)!=len(LINES) or {r['vin'] for r in rows}!=set(LINES):
        raise ValueError("incomplete operating corners")
    values = []
    for row in rows:
        m,t = np.asarray(row['metrics']),np.asarray(row['devices'])
        if (m.shape!=(19,) or t.shape!=(7,) or not np.isfinite(m).all()
                or not np.isfinite(t).all() or min(m)<=0
                or not abs(row['balance'])<1e-4 or not abs(row['thermal'])<1e-8):
            raise ArithmeticError("unresolved operating point")
        values.append((m[2]+sum(m[12:]),max(t),m[1]))
    return np.max(values,axis=0)


def pareto(values):
    """Strict minimization in three dimensions. Preserve exact ties."""
    return sorted(k for k,x in values.items() if not any(
        np.all(y<=x) and np.any(y<x) for y in values.values()))


def certified(estimates,controls):
    """Every predicted dominance must have a direct witness before exclusion."""
    if (not controls or set(estimates)!=set(controls) or
            any(np.shape(x)!=(3,) or not np.isfinite(x).all()
                for group in (controls,estimates) for x in group.values())):
        raise ValueError("incomplete direct controls")
    remaining = set(controls)
    for key,x in estimates.items():
        for other,y in estimates.items():
            if np.all(y<=x) and np.any(y<x):
                a,b = controls[other],controls[key]
                if np.all(a<=b) and np.any(a<b):
                    remaining.remove(key)
                    break
    return pareto({k:controls[k] for k in remaining})


def audit(records):
    from loop5 import DesignLoop
    from qualify_joint5 import spice,check
    control = {(r['name'],r['vin']):r for r in records}
    if len(control)!=len(records) or set(control)!={(n,v) for n in CASES for v in LINES}:
        raise ValueError("incomplete or duplicate full controls")
    fast,exact = {},{}
    costs = []
    with TemporaryDirectory() as tmp:
        loop = DesignLoop()
        path = Path(tmp)/PCB.name
        for name,dims in CASES.items():
            route(path,dims)
            estimates = []
            loop.update(path)
            t = perf_counter()
            fresh = Joint(path)
            setup = perf_counter()-t
            for a,b in zip(fresh.assembly[0][:4],loop._job.assembly[0][:4],strict=True):
                np.testing.assert_allclose(a,b,rtol=1e-12,atol=1e-22)
            if (fresh.transfer!=loop._job.transfer).nnz:
                raise ArithmeticError("transfer differs from fresh assembly")
            print(name,loop.retained,loop.faces,'setup',setup,loop.setup,flush=True)
            times = []
            for vin in LINES:
                ref = control[name,vin]
                if ref['digest']!=fresh.digest:
                    raise ValueError("stale full controls")
                old = fresh.run(vin,accelerated=False)
                row = loop.run(vin)
                if row['fallback']:
                    raise ArithmeticError("unexpected fallback")
                estimates.append(summary(row))
                check('vs baseline',row['metrics'],old['metrics'],.0001)
                check('vs full',row['metrics'],np.array(ref['metrics']))
                dt = max(abs(np.array(ref['devices'])-list(row['devices_C'].values())))
                ds = max(abs(row['state']-old['state']))
                if max(dt,ds)>.01:
                    raise ArithmeticError("temperature discrepancy")
                print(vin,row['iterations'],row['seconds'],old['seconds'],dt,ds,flush=True)
                times.append((row['seconds'],old['seconds'],ref['seconds']))
            costs.append((loop.setup,setup,*np.sum(times,axis=0)))
            fast[name] = objectives(estimates)
            exact[name] = objectives([control[name,v] for v in LINES])
            print(name,fast[name],exact[name],flush=True)
        # Run independent transient checks after the timed sweep.
        for name,vin in (('base',11.),('near',13.),('exposed',15.)):
            route(path,CASES[name])
            loop.update(path)
            trial = loop.run(vin)
            fine = spice(loop.run(vin,'final',capture=True))
            check('screen vs SPICE',trial['metrics'],fine)
            check('full vs SPICE',np.array(control[name,vin]['metrics']),fine)
    verified = certified(fast,exact)
    print('screen',pareto(fast),'direct',pareto(exact),'verified',verified)
    print('median setup incremental/fresh, solves fast/old/full',np.median(costs[1:],axis=0))
    cost = np.array(costs[1:])
    print('median edit plus three lines, fast/baseline',
          np.median(cost[:,:2]+cost[:,2:4],axis=0))
    # Independent scalar enumeration, separate from vectorized ranking.
    oracle = sorted(k for k,x in exact.items() if not any(
        all(a<=b for a,b in zip(y,x)) and any(a<b for a,b in zip(y,x))
        for y in exact.values()))
    if verified!=oracle:
        raise ArithmeticError("audited front mismatch")
    if pareto(fast)!=oracle:
        raise ArithmeticError("screen frontier changed on the M5 regression set")


if __name__=='__main__':
    import sys
    if len(sys.argv)==1:
        controls(CASES)
    else:
        audit([json.loads(line) for line in Path(sys.argv[1]).read_text(
            encoding='utf-8-sig').splitlines() if line.strip()])
