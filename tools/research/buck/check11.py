# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent exhaustive comparisons on the same finite population."""
import json
import sys
from itertools import combinations
from pathlib import Path
from study11 import load_results,VIEWS,values,rank


def brute(v,axes):
    def better(a,b):
        delta = [(a[k]-b[k])*(1 if op=='min' else -1) for k,op in axes.items()]
        return max(delta)<=0 and min(delta)<0
    complete = {k:r for k,r in v.items() if all(r.get(x) is not None for x in axes)}
    return {k for k,r in complete.items() if not any(better(s,r) for s in complete.values())}


def audit(out,discrete,integrated):
    fast,t,paths,old = load_results(out,discrete,integrated)
    full,u,_,_ = load_results(out,discrete,integrated,True)
    study = json.loads((out/'study.json').read_text())
    process = study['process']
    if any(x['reasons'] for x in list(fast.values())+list(full.values())):
        raise ValueError('this control expects all electrical screens to pass')
    a,b,p,n = [values(rows,process,mode) for rows,mode in
               [(fast,'robust'),(full,'robust'),(full,'paired'),(full,'nominal')]]
    axes = list(full[next(iter(old))]['robust']['metrics'])
    def maximum(x,y,k):
        return max(abs(x[i][k]-y[i][k]) for i in x if x[i].get(k) is not None)
    error = {k:maximum(a,b,k) for k in axes}
    if any((a[i].get(k) is None)!=(b[i].get(k) is None) for i in b for k in axes):
        raise ValueError('missing metric')
    mapped = dict(loss_W='loss_W',ripple_V='filtered_V',peak_A='peak_A',phase_deg='phase_deg',
                  headroom_A='trip_margin_A',wide_V='wide_V',gain_dB='gain_dB',fc_Hz='min_cross_Hz')
    baseline = {k:max(abs(p[i][k]-x[name]) for i,x in old.items()) for k,name in mapped.items()}
    changes,direction,fronts = {},{},{}
    for k in axes:
        decline = k in ('efficiency','headroom_A','phase_deg','gain_dB','fc_Hz')
        delta = [(p[i][k]-x[k])*(1 if decline else -1) for i,x in b.items() if x.get(k) is not None]
        if min(delta)<0:
            raise ValueError('nested envelope regression')
        changes[k] = [sum(x>0 for x in delta),max(delta)]
        pairs = list(combinations([i for i in b if b[i].get(k) is not None],2))
        def sign(v,pair):
            x,y = (v[i][k] for i in pair)
            return int(x>y)-int(x<y)
        direction[k] = [sum(sign(a,q)!=sign(b,q) for q in pairs),len(pairs)]
    for name,obj in VIEWS.items():
        target = brute(b,obj)
        actual = set(study['views'][name]['front'])
        paired,nominal = brute(p,obj),brute(n,obj)
        if actual!=set(rank(fast,process,objectives=obj)['front']):
            raise ValueError('stale study')
        fronts[name] = dict(full=len(target),boards=len({full[i]['board'] for i in target}),
                            missed=len(target-actual),extra=len(actual-target),
                            paired=len(paired),paired_misses=len(target-paired),
                            nominal=len(nominal),nominal_misses=len(target-nominal))
    times = {s:[sum(v[i] for i in paths if i.startswith(s)) for v in (t,u)] for s in ('p','i')}
    report = dict(error=error,paired_error=baseline,changes=changes,direction=direction,
                  fronts=fronts,seconds=times,boards=len(paths),candidates=len(b),cases=len(b)*297)
    print(report)
    (out/'audit.json').write_text(json.dumps(report,allow_nan=False,indent=2))
    if any(x['missed'] or x['extra'] for x in fronts.values()):
        raise ValueError('front changed')


if __name__=='__main__':
    audit(*map(Path,sys.argv[1:4]))
