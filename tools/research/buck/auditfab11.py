# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exhaustive manufacturing control. Compare operating points as well as extrema."""
import csv
from itertools import combinations,product
from pathlib import Path
import sys
import numpy as np
from check11 import brute
from optimize11 import VIEWS,DIRECTIONS,BUILDS,CARDS,collect,rank,jobs,options,read,write


def direct_points(data,q,indices=None,labels=None):
    """Read direct solves without the optimizer's envelope and screening code."""
    result,flags = {},set()
    for i,case in enumerate(data):
        if indices is not None and i not in indices:
            continue
        for r in case['direct']['points']:
            if labels is not None and r['card'] not in labels:
                continue
            key = (i,r['card'],r['vin'])
            flags.update(r['reasons'])
            m = dict(r)
            if not q.integrated:
                m.update(r['loops'][q.key])
                if m['crossings']!=1:
                    flags.add('multiple crossings')
                if m['phase_deg']<=0 or (m['gain_dB'] is not None and m['gain_dB']<=0):
                    flags.add('nonpositive margin')
            if key in result:
                raise ValueError('duplicate reference point')
            result[key] = {k:m[k] for k in DIRECTIONS if k in m}
    builds = range(len(BUILDS)) if indices is None else indices
    cards = [c.label for c in CARDS] if labels is None else labels
    if set(result)!=set(product(builds,cards,(11,13,15))):
        raise ValueError('incomplete reference points')
    return result,sorted(flags)


def extreme(rows):
    keys = next(iter(rows.values())).keys()
    result = {}
    for k in keys:
        values = [v[k] for v in rows.values()]
        op = min if k in ('headroom_A','phase_deg','gain_dB') else max
        if None in values:
            result[k] = None
        elif np.isfinite(values).all():
            result[k] = op(values)
        else:
            raise ArithmeticError('invalid control value')
    return result


def signs(pairs):
    """Report strict disagreement counts, including a tie on only one solver."""
    if not pairs:
        return [0,0,0.]
    a,b = np.array(pairs).T
    different = np.sign(a)!=np.sign(b)
    return [int(different.sum()),len(pairs),float(np.max(abs(b[different]),initial=0))]


def export(out,records,control,views):
    with (out/'buck-m11-builds.csv').open('w',newline='') as f:
        w = csv.writer(f,lineterminator='\n')
        axes = ['loss_W','ripple_V','max_C','headroom_A']
        w.writerow(['candidate','board_sha256','release','flags','reference_fronts','screen_fronts',
                    *DIRECTIONS,*['nominal_'+k for k in axes],*['parts_only_'+k for k in axes],
                    *['screen_'+k for k in axes],*['screen_driver_'+k for k in axes]])
        for k,r in records.items():
            fronts = ['|'.join(n for n,v in views.items() if k in v[t]) for t in ('reference','fast')]
            w.writerow([k,r['sha'],False,'|'.join(r['reasons']),*fronts,
                        *[control[k].get(x) for x in DIRECTIONS],
                        *[r[mode][x] for mode in ('nominal','nominal_board','metrics') for x in axes],
                        *['/'.join(map(str,r['drivers'][x])) for x in axes]])


def audit(out,boards):
    boards = list(boards)
    records,times = collect(out,boards)
    direct,eligible,nominal,parts = {},{},{},{}
    errors,variation,components = [{k:[] for k in DIRECTIONS} for _ in range(3)]
    setup,fast,reference,balance,residual,loops = [],[],[],[],[],[]
    count = 0
    for path,sha,stack,d in boards:
        data = [read(out/f'{path.stem}.{i}.pair') for i in range(len(BUILDS))]
        for case in data:
            setup.append(case['setup']+case['common'])
            fast.append(case['fast']['seconds'])
            reference.append(case['direct']['seconds'])
            for method in ('fast','direct'):
                for r in case[method]['points']:
                    residual.append(r['residual_K'])
                    balance.append(r['balance_W'])
                    loops.append(r['iterations'])
        for q in options(d):
            key = path.stem+'/'+q.key
            r = records[key]
            truth,flags = direct_points(data,q)
            count += len(truth)
            direct[key] = extreme(truth)
            if r['reasons']!=flags:
                raise ValueError(('different feasibility',key,r['reasons'],flags))
            if not flags:
                eligible[key] = direct[key]
            base,bad = direct_points(data,q,[0],['nominal'])
            if not bad:
                nominal[key] = extreme(base)
            base,bad = direct_points(data,q,[0])
            if not bad:
                parts[key] = extreme(base)
            test = {(i,a['card'],a['vin']):dict(a,**a['loops'].get(q.key,{}))
                    for i,case in enumerate(data) for a in case['fast']['points']}
            for marker,p in truth.items():
                i,label,vin = marker
                for axis,value in p.items():
                    x = test[marker][axis]
                    if (x is None)!=(value is None):
                        raise ValueError('missing metric')
                    if x is None:
                        continue
                    errors[axis].append(abs(x-value))
                    for base,group in [((0,label,vin),variation),((i,'nominal',vin),components)]:
                        if marker!=base and truth[base][axis] is not None:
                            group[axis].append((x-test[base][axis],value-truth[base][axis]))
    directions,drift,extra = {},{},{}
    for axis in DIRECTIONS:
        ids = [k for k in records if direct[k].get(axis) is not None]
        a = {k:records[k]['metrics'][axis] for k in ids}
        b = {k:direct[k][axis] for k in ids}
        directions[axis] = signs([(a[i]-a[j],b[i]-b[j]) for i,j in combinations(ids,2)])
        drift[axis] = max(abs(a[k]-b[k]) for k in ids)
        extra[axis] = max(abs(b[k]-parts[k][axis]) for k in ids if k in parts)
    views = {}
    for name,axes in VIEWS.items():
        target = brute(eligible,axes)
        screened = set(rank(records,axes)['front'])
        views[name] = dict(reference=sorted(target),fast=sorted(screened),missed=sorted(target-screened),
                           extra=sorted(screened-target),nominal_misses=len(target-brute(nominal,axes)),
                           parts_only_misses=len(target-brute(parts,axes)))
    export(out,records,direct,views)
    from searchfab11 import replay,search
    lazy = {}
    for method in ('fast','direct'):
        r = replay(out,boards,VIEWS,method)
        for name,v in views.items():
            if r['fronts'][name]!=v['reference' if method=='direct' else 'fast']:
                raise ValueError('lazy search lost candidates')
        lazy[method] = dict(skipped=len(boards)*len(BUILDS)-sum(map(len,r['visited'].values())),
                            solver_seconds=r['seconds'])
    # Measure a caller requesting each view on its own, in the original
    # board order. A partial witness remains valid only for that request.
    for name,axes in VIEWS.items():
        single = search(boards,{name:axes},order=(1,0,2),
                        provider=lambda j,i:read(out/f'{j[0].stem}.{i}.pair'))
        if single['fronts'][name]!=views[name]['fast']:
            raise ValueError('single-view pruning mismatch')
        lazy[name] = dict(skipped=len(boards)*len(BUILDS)-sum(map(len,single['visited'].values())),
                          solver_seconds=single['seconds'])
    report = dict(boards=len(boards),candidates=len(records),eligible=len(eligible),points=count,
                  error={k:max(x) for k,x in errors.items()},envelope_error=drift,
                  manufacturing_impact=extra,rank=directions,process={k:signs(x) for k,x in variation.items()},
                  component={k:signs(x) for k,x in components.items()},max_balance_W=max(balance),
                  max_residual_K=max(residual),iterations=max(loops),seconds=dict(common=sum(setup),
                  fast=sum(fast),reference=sum(reference)),views=views,lazy=lazy)
    write(out/'audit.json',report)
    for name,v in views.items():
        print(name,{k:len(x) if isinstance(x,list) else x for k,x in v.items()})
    print({k:v for k,v in report.items() if k!='views'})
    return report


if __name__=='__main__':
    out,discrete,integrated = map(Path,sys.argv[1:4])
    audit(out,jobs(discrete,integrated))
