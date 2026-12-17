# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reuse one extracted board multiport across pin-compatible component options."""
from dataclasses import replace
from time import perf_counter
from real8c import REFS,simulate,margins
from evolve10 import extract,BAND,cycle_field,reduce,evaluate,fixtures,Choice,build


def cases(d,field):
    extra = d.bank[d.inputs+2:]
    def point(p):
        t = dict(p['temperature_C'])
        for ref in extra:
            t[ref] = max(t['C6'],t['C7'])
        return dict(p,**field,temperature_C=t,refs=('U1','L1',*REFS,*extra))
    return [dict(id=b['id'],points=list(map(point,b['points']))) for b in fixtures()]


def compensation_sweep():
    """One field, one power stage. Only the averaged loop changes with R4/C10."""
    cache = {}
    def point(r,c,n,reference,*,network,population,integrated_hz):
        if integrated_hz or reference:
            raise ValueError('discrete screening only')
        key = id(r),c,n,population
        if key not in cache:
            probe = {}
            base = simulate(r,c,n,False,probe=probe,network=network,population=population)
            cache[key] = (r,base,probe['loop_args'])
        _,base,args = cache[key]
        return dict(base,watts=base['watts'].copy()) | margins(*args,network)
    return point


def solve(path,d,fast,span=None,*,legacy=False):
    t = perf_counter()
    field = extract(path,d,span or (2. if fast and legacy else 1.5),band=BAND,solver=cycle_field if fast else reduce)
    bounds = cases(d,field)
    setup = perf_counter()-t
    rows = []
    point_solver = compensation_sweep() if fast and not legacy else simulate
    for series in (820,1000,1200):
        for shunt in (68,100):
            choice = replace(d,series=series,shunt=shunt)
            a = evaluate(choice,build(choice),bounds,80 if fast and legacy else 128,not fast,
                         point_solver=point_solver)
            rows.append(dict(a,trip_margin_A=min(p['trip_min_A']-p['peak_A'] for p in a['cases'])))
    return dict(seconds=perf_counter()-t,setup=setup,rows=rows)
