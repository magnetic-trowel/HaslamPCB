# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""M6.5b. Candidate-wise refinement with empirical decision intervals."""
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext
from dataclasses import asdict
from itertools import groupby
import json
from pathlib import Path
from time import perf_counter
import numpy as np
from coupon6 import Fixture,ROUTES
from rules6 import aggregate,corner,check_artwork,Limits
from optimize6 import IDS,dominates,frontier
from sweep6 import LINES,POPS,evaluate

SPANS = (2.5,.8,.65)
# Engineering allowances in W, K, pickup V and cost. These pilot values
# schedule work only. They are not error bounds or altered part ratings.
PILOT = ((.003,.35,.002,0.),(.001,.1,.00075,0.))
# Additional allowances for constraints in K, A, V and ripple V.
CHECK = ((.35,.04,.25,.0005),(.1,.015,.10,.0002))


def observation(row):
    """Worst check over lines, preserving rating and its original guard."""
    checks = {}
    for c in row['corners']:
        for name,test in c['checks'].items():
            if name not in checks or checks[name][0]<test['value']:
                checks[name] = (test['value'],*test['interval'],test['limit'],c['vin'])
    return dict(status=row['status'],objectives=row['objectives'],checks=checks,
                witness=row['witness'])


def envelope(history,scale):
    """Forecast from adjacent levels. At the cap retain their measured hull."""
    level = len(history)-1
    if not 0<=level<len(SPANS) or not np.isfinite(scale) or scale<=0:
        raise ValueError("invalid refinement history or pickup normalization")
    latest = history[-1]
    old = history[max(0,level-1)]
    if set(old['checks'])!=set(latest['checks']):
        raise ValueError("constraint set changed across meshes")
    capped = level==len(SPANS)-1
    samples = [latest,old]
    if capped:
        samples.append(latest['screen'])
    x = np.array([s['objectives'] for s in samples],float)
    if x.shape!=(len(samples),4) or not np.isfinite(x).all() or np.ptp(x[:,3]):
        raise ValueError("inconsistent objective samples")
    if capped:
        lo,hi = x.min(0),x.max(0)
    else:
        floor = np.array(PILOT[level])/[1.,1.,scale,1.]
        radius = np.maximum(floor,abs(x[0]-x[1]))
        lo,hi = x[0]-radius,x[0]+radius
    crossing,failed = [],[]
    limits = {}
    for name in latest['checks']:
        tests = np.array([s['checks'][name] for s in samples])
        if not np.isfinite(tests).all() or np.ptp(tests[:,3]):
            raise ValueError("inconsistent ratings")
        value,a,b,limit,_ = tests[0]
        if capped:
            a,b = tests[:,1].min(),tests[:,2].max()
        else:
            unit = 3 if name=='ripple_V' else {'C':0,'A':1,'V':2}[name[-1]]
            radius = max(CHECK[level][unit],abs(value-tests[1,0]))
            a,b = a-radius,b+radius
        limits[name] = [a,b]
        if a>limit:
            failed.append(name)
        elif b>limit:
            crossing.append(name)
    status = 'infeasible' if failed else 'unresolved' if crossing else 'feasible'
    return dict(status=status,lo=lo.tolist(),hi=hi.tolist(),limits=limits,
                failed=failed,crossing=crossing)


def decide(boxes):
    """Only an eligible pessimistic vector can defeat an optimistic one."""
    eligible = sorted(k for k,b in boxes.items() if b['status']=='feasible')
    possible = sorted(k for k,b in boxes.items() if b['status']!='infeasible')
    excluded = {}
    certain = []
    for k in possible:
        b = boxes[k]
        witness = next((j for j in eligible if j!=k and
                        dominates(boxes[j]['hi'],b['lo'])),None)
        if witness is not None:
            excluded[k] = witness
        elif b['status']=='feasible' and not any(
                j!=k and dominates(boxes[j]['lo'],b['hi']) for j in possible):
            certain.append(k)
    return dict(review=sorted(set(possible)-set(excluded)),interior=certain,
                excluded=excluded)


def challenge_box(sample):
    """Fine-screen check on every proposed early exit.

    The 1% discrepancy gate is relative to full order. Invert it around
    the measurement. Retain the absolute temperature gate in kelvin.
    """
    def interval(x,thermal=False):
        if not np.isfinite(x) or (not thermal and x<0):
            raise ValueError("invalid screen value")
        return (x-.02,x+.02) if thermal else (x/1.01,x/.99)
    x = sample['objectives']
    lo,hi = zip(*(interval(v,i==1) if i!=3 else (v,v) for i,v in enumerate(x)))
    limits = {}
    failed,crossing = [],[]
    for name,(value,a,b,limit,_) in sample['checks'].items():
        lower,upper = interval(value,name.endswith('_C'))
        # Preserve the existing guard on top of the screen discrepancy.
        lower -= value-a
        upper += b-value
        limits[name] = [lower,upper]
        if lower>limit:
            failed.append(name)
        elif upper>limit:
            crossing.append(name)
    status = 'infeasible' if failed else 'unresolved' if crossing else 'feasible'
    return dict(status=status,lo=list(lo),hi=list(hi),limits=limits,
                failed=failed,crossing=crossing)


def advance(histories,limits,checks=None):
    boxes = {k:(challenge_box(checks[k]) if checks and k in checks and len(h)<len(SPANS)
                else envelope(h,limits.victim_scale_V)) for k,h in histories.items()}
    result = decide(boxes)
    # Revisit previously parked candidates on every change of witness.
    queue = set(result['review'])
    queue.update(k for k,b in boxes.items() if b['status']=='unresolved')
    pending = sorted(k for k in queue if len(histories[k])<len(SPANS))
    return dict(result,boxes=boxes,pending=pending)


def simulate(job,pop,last,limits):
    start = perf_counter()
    if last:
        raw = evaluate(job,pop)
        if raw['status']!='solved':
            raise ArithmeticError((raw['status'],raw['reason']))
        def collect(tier):
            return observation(aggregate([corner(p[tier],pop,limits)
                                          for p in raw['points'].values()],pop))
        out = collect('full')
        out['screen'] = collect('screen')
        out['metrics'] = [p['full']['metrics'] for p in raw['points'].values()]
        out['modes'] = raw['points']['11']['full']['modes']
    else:
        job.configure(pop)
        cases = [corner(job.point(v,'screen'),pop,limits) for v in LINES]
        out = observation(aggregate(cases,pop))
    return dict(out,span_mm=job.span,digest=job.digest,seconds=perf_counter()-start)


def chunk(task):
    route,pops,level,limits = task
    # The extra stage checks parked layouts on the fine mesh, screen only.
    job = Fixture(route,span=SPANS[-1] if level==len(SPANS) else SPANS[level])
    return {route+'-'+pop:simulate(job,pop,level==len(SPANS)-1,limits) for pop in pops}


def tasks(keys,level,limits,workers):
    for route in ROUTES:
        pops = [p for p in POPS if route+'-'+p in keys]
        if workers==1 and pops:
            yield route,pops,level,limits
        elif pops:
            for _,group in groupby(pops,key=lambda p:tuple(c!='0' for c in p)):
                group = list(group)
                for i in range(0,len(group),4):
                    yield route,group[i:i+4],level,limits


def run(workers=1,limits=Limits(),budget=None):
    if workers<1 or (budget is not None and budget<0) or limits.victim_scale_V<=0:
        raise ValueError("invalid resource budget or pickup scale")
    start = perf_counter()
    for route in ROUTES:
        check_artwork(route)
    histories = {k:[] for k in IDS if not k.endswith('-0000')}
    pending = sorted(histories)
    checks = {}
    log = []
    with (ProcessPoolExecutor(workers) if workers>1 else nullcontext()) as pool:
        while True:
            # A budget counts full layouts. Finish cheaper stages first.
            level = min((len(histories[k]) for k in pending),default=len(SPANS))
            challenge = level==len(SPANS)
            if challenge:
                selected = [k for k,h in histories.items() if len(h)<len(SPANS) and k not in checks]
            else:
                selected = [k for k in pending if len(histories[k])==level]
            if level==len(SPANS)-1 and budget is not None:
                selected = selected[:budget]
                budget -= len(selected)
            if not selected:
                break
            work = tasks(set(selected),level,limits,workers)
            for batch in (pool.map if pool else map)(chunk,work):
                for k,sample in batch.items():
                    if challenge:
                        checks[k] = sample
                    else:
                        histories[k].append(sample)
            result = advance(histories,limits,checks)
            pending = result['pending']
            stage = 'check' if challenge else SPANS[level]
            log.append(dict(span=stage,ids=selected,elapsed=perf_counter()-start))
            print(stage,len(selected),'next',len(pending),log[-1]['elapsed'],flush=True)
    final = {k:h[-1] for k,h in histories.items() if len(h)==len(SPANS)}
    # Never select an uncertain constraint violation. This nominal skyline
    # is separate from membership under the measured mesh envelopes.
    front = frontier(final) if not pending else []
    return dict(result,histories=histories,checks=checks,rounds=log,limits=asdict(limits),workers=workers,
                seconds=perf_counter()-start,nominal=front,status='budget' if pending else 'provisional',
                invalid=sorted(set(IDS)-set(histories)),hardware_validated=False)


if __name__=='__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('output')
    parser.add_argument('--workers',type=int,default=1)
    parser.add_argument('--budget',type=int)
    args = parser.parse_args()
    with Path(args.output).open('x',encoding='utf-8') as out:
        report = run(args.workers,budget=args.budget)
        json.dump(report,out,allow_nan=False,separators=(',',':'))
    print(report['status'],len(report['nominal']),len(report['review']),report['seconds'])
