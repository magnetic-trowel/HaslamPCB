# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent finite-mesh decision audit. No control data enter adaptive65."""
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
import numpy as np
from coupon6 import Fixture
from optimize6 import read
from qualify6 import oracle
from rules6 import Limits,corner


def independent_sets(boxes):
    """Vectorized all-pairs test, independent of the running decisions."""
    keys = [k for k,b in boxes.items() if b['status']!='infeasible']
    if not keys:
        return [],[]
    lo,hi = (np.array([boxes[k][side] for k in keys]) for side in ('lo','hi'))
    ok = np.array([boxes[k]['status']=='feasible' for k in keys])
    def beats(left,right):
        gap = left[:,None,:]-right[None,:,:]
        m = np.all(gap<=0,axis=2)&np.any(gap<0,axis=2)
        np.fill_diagonal(m,False)
        return m
    keep = ~np.any(beats(hi,lo)&ok[:,None],axis=0)
    secure = ok & ~np.any(beats(lo,hi),axis=0)
    return sorted(np.array(keys)[keep].tolist()),sorted(np.array(keys)[secure].tolist())


def guarded_fronts(records,values,states,review,interior):
    """Independently vary ambiguous ratings without changing the limits."""
    from itertools import product
    guarded = sorted(k for k,v in states.items() if v=='unresolved')
    if len(guarded)>12:
        raise ArithmeticError("too many ambiguous combinations for exhaustive audit")
    objectives = dict(values)
    for k in guarded:
        points = [p['full'] for p in records[k]['points'].values()]
        objectives[k] = [max(r['metrics'][2]+sum(r['power_W'].values()) for r in points),
                         max(max(r['temperature_C'].values()) for r in points),
                         max(r['metrics'][1] for r in points)/Limits().victim_scale_V,
                         5*k.count('A')+2*k.count('B')]
    fronts = []
    for flags in product((False,True),repeat=len(guarded)):
        keys = list(values)+[k for k,admit in zip(guarded,flags) if admit]
        x = np.array([objectives[k] for k in keys])
        d = x[:,None,:]-x[None,:,:]
        lost = (np.all(d>=0,axis=2)&np.any(d>0,axis=2)).any(axis=1)
        fronts.append({k for k,drop in zip(keys,lost) if not drop})
    if not set.union(*fronts)<=set(review) or not set(interior)<=set.intersection(*fronts):
        raise ArithmeticError("conditional frontier outside reported sets")
    print('guarded',guarded,'sizes',list(map(len,fronts)),
          'intersection and union',len(set.intersection(*fronts)),len(set.union(*fronts)))


def audit(report,records):
    if (report['pending'] or report['status']!='provisional' or report['hardware_validated']
            or report['limits']!=vars(Limits())):
        raise ValueError("need a completed default experiment")
    front,values,states = oracle(records,Limits())
    histories = report['histories']
    boxes = report['boxes']
    valid = {k for k,v in states.items() if v!='invalid'}
    if (set(histories)!=valid or set(boxes)!=valid or
            sorted(set(records)-valid)!=report['invalid']):
        raise ValueError("candidate coverage")
    if independent_sets(boxes)!=(report['review'],report['interior']):
        raise ArithmeticError("interval skyline disagreement")
    if not set(report['interior'])<=set(front)<=set(report['review']):
        raise ArithmeticError("invalid review coverage")
    if not {k for k,v in states.items() if v=='unresolved'}<=set(report['review'])|set(report['excluded']):
        raise ArithmeticError("missing guarded candidate")
    if report['nominal']!=front:
        raise ArithmeticError(("direct front disagreement",sorted(set(front)^set(report['nominal']))))
    guarded_fronts(records,values,states,report['review'],report['interior'])
    matched = []
    estimates = []
    pilot_errors = []
    heat = []
    seconds = []
    errors = []
    outside = []
    disagreements = []
    missed = []
    bad_checks = []
    modes = {}
    for route in ('thin','wide'):
        job = Fixture(route,span=.65)
        for k in sorted(valid):
            if not k.startswith(route+'-'):
                continue
            r = records[k]
            h = histories[k]
            last = h[-1] if len(h)==3 else report['checks'][k]
            if last['span_mm']!=.65 or last['digest']!=job.digest:
                raise ValueError("missing fine-mesh challenge")
            if (r.get('span_mm')!=.65 or r.get('lands')!='sheet-v1' or len(h)>3 or
                    [s['span_mm'] for s in h]!=[2.5,.8,.65][:len(h)] or
                    any(s['digest']!=job.digest for s in h)):
                raise ValueError("mesh or board mismatch")
            if k in front and len(h)!=3:
                raise ArithmeticError("unrefined finalist")
            pop = k.split('-')[1]
            mask = route,tuple(c!='0' for c in pop)
            if mask not in modes:
                job.configure(pop)
                args = job.assembly[0]
                modes[mask] = len(args[0])-len(args[2])
            checks = []
            for i,line in enumerate(('11','13','15')):
                pair = r['points'][line]
                b,s = pair['full'],pair['screen']
                if (b['modes']!=modes[mask] or s['modes']>=b['modes'] or
                        b['vin']!=float(line) or b['residual_K']>=.002 or
                        abs(b['thermal_W'])>=1e-8 or abs(b['balance_W'])>=1e-4):
                    raise ValueError("invalid full reference")
                seconds.append([s['seconds'],b['seconds']])
                checks.append(corner(b,pop,Limits())['checks'])
                errors.append(max(abs(np.array(s['metrics'])/b['metrics']-1)))
                heat.append(max(abs(s['temperature_C'][p]-t) for p,t in b['temperature_C'].items()))
                if len(h)==3:
                    if last['modes']!=modes[mask]:
                        raise ValueError("projected finalist")
                    matched.append(max(abs(np.array(last['metrics'][i])/b['metrics']-1)))
            if len(h)==3:
                if last['status']!=states[k]:
                    raise ArithmeticError(("full check status",k))
                if k in values:
                    np.testing.assert_allclose(last['objectives'],values[k],rtol=1e-10)
            if set(boxes[k]['limits'])!=set(checks[0]):
                raise ValueError("incomplete rating intervals")
            for name,(lo,hi) in boxes[k]['limits'].items():
                left,right = np.max([c[name]['interval'] for c in checks],axis=0)
                if left<lo-1e-12 or right>hi+1e-12:
                    bad_checks.append((k,name))
            if last['status']!=states[k]:
                disagreements.append(k)
            if k in values:
                x = np.array(values[k])
                estimates.append(abs(np.array(last['objectives'])/x-1))
                pilot_errors.append(abs(np.array(h[0]['objectives'])/x-1))
                # The independent ledger sums in another order. Ignore
                # last-bit differences only for the interval coverage test.
                eps = 8*np.spacing(x)
                if np.any(x+eps<boxes[k]['lo']) or np.any(x-eps>boxes[k]['hi']):
                    outside.append(k)
            if k in report['excluded'] and k in values:
                witness = report['excluded'][k]
                if witness not in values or not all(a<=b for a,b in zip(values[witness],values[k])) or values[witness]==values[k]:
                    missed.append((k,witness))
            if boxes[k]['status']=='infeasible' and states[k]!='infeasible':
                missed.append((k,'constraint'))
    if len(seconds)!=480 or not np.isfinite(seconds).all() or np.min(seconds)<=0:
        raise ArithmeticError("missing or invalid timing")
    print('full decisions',Counter(states.values()),'front',len(front))
    print('review',len(report['review']),'interior',len(report['interior']))
    print('level counts',Counter(len(h) for h in histories.values()))
    print('wall seconds',report['seconds'],'full batch summed screen/full seconds',np.sum(seconds,axis=0))
    print('fine screen max relative and K',max(errors),max(heat),'repeated max relative',max(matched))
    print('all feasible objective max relative',np.max(estimates,axis=0))
    print('pilot objective max relative',np.max(pilot_errors,axis=0))
    print('rating intervals outside boxes',bad_checks)
    print('full reference screen XOR',sorted(set(front)^set(raw_front(records))))
    print('outside empirical objective boxes',outside,'status differences',disagreements,
          'wrong exclusion witnesses',missed)
    if (max(errors)>=.01 or max(heat)>=.02 or max(matched)>1e-8 or missed or disagreements or outside
            or bad_checks or not np.isfinite(errors+heat+matched).all()):
        raise ArithmeticError("control discrepancy")
    return states,values


def raw_front(records):
    # Independently score the fixed finest screen under the same rules.
    swapped = {k:dict(v,points={line:dict(full=p['screen']) for line,p in v['points'].items()})
               for k,v in records.items()}
    return oracle(swapped,Limits())[0]


def cold(records):
    """Independent ambient-start controls at previously sensitive witnesses."""
    job = Fixture('wide',span=.65)
    for pop,vin in [('ABAA',15),('BABA',15),('0BB0',11),('0B0B',11)]:
        job.configure(pop)
        ref = records['wide-'+pop]['points'][str(vin)]['full']
        # No Anderson mixing, Jacobian reuse, or screen initialization.
        row = job.point(float(vin),'full',plain=True)
        error = max(abs(np.array(row['metrics'])/ref['metrics']-1))
        delta = max(abs(row['temperature_C'][k]-v) for k,v in ref['temperature_C'].items())
        print('cold',pop,vin,'relative',error,'K',delta,'pickup V',row['metrics'][1],
              'second input RMS A',row['metrics'][8],'s',row['seconds'],flush=True)
        if not (error<.0001 and delta<.005):
            raise ArithmeticError("cold control mismatch")


def table(path,report,states,values):
    with Path(path).open('x',encoding='utf-8',newline='') as out:
        w = csv.writer(out,lineterminator='\n')
        w.writerow(['candidate','full_status','tier_at_0.65_mm','full_front','review','interior',
                    'dominated_by','uncertain_checks','board_W','peak_C','victim_ratio','cost'])
        for k,v in sorted(states.items()):
            h = report['histories'].get(k)
            box = report['boxes'].get(k,{})
            tier = ('full' if len(h)==3 else 'screen') if h else ''
            w.writerow([k,v,tier,int(k in report['nominal']),
                        int(k in report['review']),int(k in report['interior']),
                        report['excluded'].get(k,''),' '.join(box.get('crossing',[])),
                        *values.get(k,['']*4)])


if __name__=='__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('adaptive',type=Path)
    parser.add_argument('reference',type=Path)
    parser.add_argument('--csv')
    parser.add_argument('--cold',action='store_true')
    args = parser.parse_args()
    report = json.loads(args.adaptive.read_text())
    records = read(args.reference)
    states,values = audit(report,records)
    if args.cold:
        cold(records)
    if args.csv:
        table(args.csv,report,states,values)
    for path in (args.adaptive,args.reference):
        print(path.name,hashlib.sha256(path.read_bytes()).hexdigest())
