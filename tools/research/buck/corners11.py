# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""M11 electrical fixture. Preserve extremizing conditions for every metric."""
from dataclasses import replace,asdict
from itertools import product
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import json
from time import perf_counter
import numpy as np
from joint10 import cases,compensation_sweep
from search9b import SCENARIOS,HIGH,LOW,evaluate
from evolve10 import Choice,build,digest,extract,inspect,write,BAND,cycle_field,reduce
from real8c import simulate


def corners():
    # fs, L, input and output tolerance move independently of the residual card.
    result = [SCENARIOS[0]]
    for clock,l,ci,co,card in product(range(2),repeat=5):
        c = replace((LOW,HIGH)[card],fs=(400e3,600e3)[clock],l_scale=(.8,1.2)[l],
                    c_in=(.9,1.1)[ci],c_out=(.8,1.2)[co])
        result.append((f'{clock}{l}{ci}{co}{card}',c,2*clock))
    return result


class Grid:
    """Cache impedance only for the exact harmonic grid of one immutable board."""
    def __init__(self,field):
        self.field = field
        self.cache = {}

    def impedance(self,f):
        key = tuple(f)
        if key not in self.cache:
            self.cache[key] = self.field.impedance(f)
        return self.cache[key]


def summarize(result,scenarios=None):
    rows = result['cases']
    scenarios = corners() if scenarios is None else scenarios
    expected = set(product({r['boundary'] for r in rows},(11,13,15),[x[0] for x in scenarios]))
    if len(expected)!=9*len(scenarios) or len(rows)!=len(expected) or expected!={(r['boundary'],r['vin'],r['scenario']) for r in rows}:
        raise ValueError('missing or duplicate operating conditions')
    aux = result['auxiliary']
    d = Choice(**result['choice'])
    axes = dict(loss_W=max,ripple_V=max,wide_V=max,peak_A=max,efficiency=min,headroom_A=min)
    if not d.integrated:
        axes.update(phase_deg=min,gain_dB=min,fc_Hz=min)
    for r in rows:
        r['headroom_A'] = (min(aux['high_trip_min_A']-r['peak_A'],
                               aux['low_trip_min_A']-r['peak_A']+r['ripple_A'])
                           if d.integrated else r['trip_min_A']-r['sensed_peak_A'])
    def envelope(subset):
        metrics,drivers = {},{}
        for k,op in axes.items():
            if any(r[k] is None for r in subset):
                metrics[k] = None
                continue
            v = op(subset,key=lambda r:r[k])
            metrics[k] = float(v[k])
            drivers[k] = [v['boundary'],v['vin'],v['scenario']]
        return dict(metrics=metrics,drivers=drivers,
                    flags=sorted({reason for r in subset for reason in r['reasons']}))
    nominal = [r for r in rows if r['scenario']=='nominal']
    old = [r for r in rows if r['scenario'] in ('nominal','00001','11110')]
    if not nominal:
        return dict(key=d.key,choice=asdict(d),cases=len(rows),robust=envelope(rows),
                    reasons=result['reasons'],partial_USD=result['partial_USD'])
    return dict(key=d.key,choice=asdict(d),cases=len(rows),nominal=envelope(nominal),
                paired=envelope(old),robust=envelope(rows),reasons=result['reasons'],
                warnings=result['warnings'],divider_V=aux['divider_V'],partial_USD=result['partial_USD'])


def jobs(discrete,integrated):
    for i in range(18):
        a = json.loads((discrete/f'p{i:02d}.json').read_text())
        for r in a['pair']:
            yield discrete/(r['id']+'.kicad_pcb'),r['sha'],a['stack'],Choice(**a['choice'])
    for i in range(4):
        a = json.loads((integrated/f'i00-{i:03d}.json').read_text())
        for r in a['rows']:
            yield integrated/(r['id']+'.kicad_pcb'),r['sha256'],a['stack'],Choice(**a['choice'])


def run(task):
    out,reference,path,sha,stack,d = task
    if digest(path)!=sha or d.clock!=500:
        raise ValueError('wrong board or unsupported frequency')
    warnings = inspect(path,build(d),stack)
    start = perf_counter()
    field = extract(path,d,1.5,band=BAND,solver=reduce if reference else cycle_field)
    if not reference:
        indices,model = field['routing']
        field['routing'] = indices,Grid(model)
    bounds = cases(d,field)
    setup = perf_counter()-start
    solver = simulate if reference or d.integrated else compensation_sweep()
    options = [d] if d.integrated else [replace(d,series=r,shunt=c)
                                         for r,c in product((820,1000,1200),(68,100))]
    rows = [summarize(evaluate(q,build(q),bounds,128,reference,point_solver=solver,
                               scenarios=corners())) for q in options]
    if digest(path)!=sha:
        raise ValueError('board changed')
    data = dict(board=path.stem,sha=sha,stack=stack,base=asdict(d),reference=reference,
                library_warnings=warnings,rows=rows,setup=setup,seconds=perf_counter()-start)
    write(out/(path.stem+('.ref' if reference else '.run')),data)
    print(path.stem,round(data['seconds'],2),flush=True)


if __name__=='__main__':
    import sys
    out,discrete,integrated = map(Path,sys.argv[1:4])
    out.mkdir(exist_ok=True)
    ref = '--reference' in sys.argv
    tasks = [(out,ref,*j) for j in jobs(discrete,integrated)]
    if '--serial' in sys.argv:
        for i in (0,33,36,43):
            for control in ([False,True] if i%2==0 else [True,False]):
                run((out,control,*tasks[i][2:]))
        sys.exit(0)
    if '--sample' in sys.argv:
        tasks = [t for t in tasks if t[2].stem in ('p00-0','p01-1','p02-0','p03-1','p04-0','p05-1','i00-000-0','i00-001-1')]
    with ProcessPoolExecutor(4) as pool:
        list(pool.map(run,tasks))
