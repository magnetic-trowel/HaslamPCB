# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Minimax ranking of finite joint PCB and component scenarios."""
from dataclasses import asdict
from itertools import product
from pathlib import Path
import sys
import math
from coupled11 import CARDS
from clock11 import options
from replay11 import read,digest,write
from corners11 import jobs
from fab11 import BUILDS
from robust11 import select
from pareto10 import prune

POWER = dict(loss_W='min',ripple_V='min')
THERMAL = dict(POWER,max_C='min')
VIEWS = dict(power=POWER,thermal=THERMAL,protection=dict(THERMAL,headroom_A='max'),
             loop=dict(THERMAL,phase_deg='max',gain_dB='max'))
DIRECTIONS = dict(THERMAL,headroom_A='max',peak_A='min',copper_W='min',cu_C='min',
                  phase_deg='max',gain_dB='max')


def points(data,d,method,cards=CARDS,*,cases=None):
    """Require an exact rectangular sweep and a complete compensation set."""
    expected = set(product([c.label for c in cards],(11,13,15)))
    rows = data[method]['points']
    got = {(r['card'],r['vin']) for r in rows}
    if cases:
        expected = set(product([c.label for c in cards],[(x.vin_V,x.current_A) for x in cases]))
        got = {(r['card'],(r['vin'],r['current_A'])) for r in rows}
    if len(rows)!=len(expected) or got!=expected:
        raise ValueError('missing or duplicate condition')
    networks = set() if d.integrated else {q.key for q in options(d)}
    for r in rows:
        if set(r['loops'])!=networks:
            raise ValueError('wrong networks')
        if not all(math.isfinite(r[k]) for k in ('residual_K','balance_W')):
            raise ValueError('nonfinite balance')
        yield r


def envelope(rows,q):
    """Aggregate each axis separately and record its process, card and line witness."""
    metrics,drivers,flags = {},{},set()
    for i,r in rows:
        flags.update(r['reasons'])
        point = r
        if not q.integrated:
            loop = r['loops'][q.key]
            if loop['crossings']!=1:
                flags.add('multiple crossings')
            if loop['phase_deg']<=0 or (loop['gain_dB'] is not None and loop['gain_dB']<=0):
                flags.add('nonpositive margin')
            point = dict(r,**loop)
        for k,direction in DIRECTIONS.items():
            if q.integrated and k in ('phase_deg','gain_dB'):
                continue
            x = point[k]
            if x is None:
                metrics[k] = None
                drivers.pop(k,None)
                continue
            if not math.isfinite(x):
                raise ValueError('nonfinite metric')
            if k not in metrics or (metrics[k] is not None and
                    (x>metrics[k] if direction=='min' else x<metrics[k])):
                metrics[k] = x
                drivers[k] = [i,r['card'],r['vin'],r['hotspot']] if k=='max_C' else [i,r['card'],r['vin']]
                if 'current_A' in r:
                    drivers[k].append(r['current_A'])
    if not metrics:
        raise ValueError('empty scenario set')
    return dict(choice=asdict(q),reasons=sorted(flags),metrics=metrics,drivers=drivers)


def collect(out,boards,method='fast',suffix='pair',builds=BUILDS,cards=CARDS):
    records,times = {},{}
    for path,sha,stack,d in boards:
        name = path.stem
        if name in times or digest(path)!=sha:
            raise ValueError('duplicate or changed board')
        rows = []
        times[name] = 0
        for i,p in enumerate(builds):
            data = read(out/f'{name}.{i}.{suffix}')
            if data['sha']!=sha or data['index']!=i or data['board']!=name:
                raise ValueError('stale result')
            times[name] += data['setup']+data['common']+data[method]['seconds']
            rows.extend((i,r) for r in points(data,d,method,cards))
        for q in options(d):
            entry = envelope(rows,q)
            ideal = envelope([(i,r) for i,r in rows if i==0 and r['card']=='nominal'],q)
            manufactured = envelope([(i,r) for i,r in rows if i==0],q)
            records[name+'/'+q.key] = dict(entry,sha=sha,nominal=ideal['metrics'],
                                          nominal_board=manufactured['metrics'],release=False)
    return records,times


def rank(records,objectives,minimum=None,maximum=None,errors=None):
    metrics = {k:r['metrics'] for k,r in records.items()}
    ranking = select(metrics,objectives,minimum=minimum,maximum=maximum,
                     failures={k:r['reasons'] for k,r in records.items()})
    vectors = ranking['vectors']
    if errors is not None:
        if errors.keys()!=objectives.keys() or any(not math.isfinite(x) or x<0 for x in errors.values()):
            raise ValueError('error for every objective required')
        ranking['shortlist'] = sorted(prune(vectors,{k:[errors[x] for x in objectives] for k in vectors}))
    return ranking


def optimize(out,boards,profile=None,suffix='pair',builds=BUILDS,cards=CARDS):
    records,times = collect(out,boards,suffix=suffix,builds=builds,cards=cards)
    views = {k:rank(records,v) for k,v in VIEWS.items()}
    if profile is not None:
        views['custom'] = rank(records,**profile)
    result = dict(views=views,records=records,seconds=times,profile=profile,
                  builds=[asdict(p) for p in builds],cards=[asdict(c) for c in cards],release=False)
    write(out/'selection.json',result)
    return result


if __name__=='__main__':
    out,discrete,integrated = map(Path,sys.argv[1:4])
    profile = read(Path(sys.argv[4])) if len(sys.argv)>4 else None
    result = optimize(out,jobs(discrete,integrated),profile)
    print({k:len(v['front']) for k,v in result['views'].items()})
