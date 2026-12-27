# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Audit decisions, including targets which cross a limit or change direction."""
import csv
import json
from pathlib import Path
import numpy as np
from time import perf_counter
from verify8c import (population,read,point,FULL,FINE,AXES,HIGH,LOW,eligible,
                      selection,targets,skyline,match,Corner)
from spice8c import check,coupled


def flags(left,right):
    if 'blocked' in left or 'blocked' in right:
        return ['blocked']
    issues = set()
    if left['pass_limits']!=right['pass_limits']:
        issues.add('crossing')
    limits = dict(loss_W=(.02,0),ripple_V=(.05,.00025),cap_A=(.03,.005),
                  phase_deg=(0,1),peak_A=(.01,.005),wide_V=(.05,.00025))
    for x,y in zip(left['points'],right['points'],strict=True):
        if x['vin']!=y['vin']:
            raise ValueError('misaligned lines')
        for k,(rel,absolute) in limits.items():
            if abs(x[k]-y[k])>max(rel*y[k],absolute):
                issues.add(k)
        for k,limit in [('ripple_V',.015),('peak_A',2.4),('phase_deg',45),('gain_dB',6)]:
            if x[k] is None or y[k] is None or abs(y[k]-x[k])>=abs(y[k]-limit):
                issues.add('borderline')
    return sorted(issues)


def spice(out,rows,selected):
    ac = [check(L=4.4e-6*a,C=33e-6*a,fs=f) for a,f in ((.8,4e5),(1.,5e5),(1.2,6e5))]
    network = []
    for r in rows:
        if r['id'] in selected:
            for p in read(out,r,'audit')['points']:
                for k in (1,10,40,52,200):
                    network.append(dict(id=r['id'],vin=p['vin'],**coupled(p,k)))
    if max(x['max_relative'] for x in ac)>1e-8 or max(max(x['V'],x['A']) for x in network)>1e-8:
        raise ArithmeticError('SPICE disagreement')
    (out/'spice.json').write_text(json.dumps(dict(ac=ac,network=network),allow_nan=False))


def finish(source,out):
    rows = population(source)
    data = json.loads((out/'components.json').read_text())
    summary,d = data['summary'],data['records']
    fast,full = d['fast'],d['full']
    selected = selection(fast)
    if set(summary['targets'])!=set.union(*(targets(v) for v in d.values())):
        raise ValueError('stale targets')
    by_id = {r['id']:r for r in rows}
    results = {}
    start = perf_counter()
    for key in summary['targets']:
        r = by_id[key]
        a,b = [read(out,r,t) for t in ('check','deep')]
        lo,hi = point(a,FINE,True),point(b,FINE,True)
        mid = point(b,FULL,True)
        results[key] = dict(check=lo,deep=hi,mid=mid,mesh=flags(lo,hi),
                            harmonics=flags(mid,hi),first=flags(full[key],hi))
    review_seconds = perf_counter()-start
    mixed = {**full,**{k:v['deep'] for k,v in results.items()}}
    changed = sorted(set(eligible(mixed))^set(eligible(full)))
    front = skyline(eligible(mixed))
    # Never treat the mixed-resolution diagnostic as an exhaustive fine front.
    extra = sorted(front-set(results))
    scenarios = {}
    for name,c in [('slow',HIGH),('fast',LOW)]:
        values = {r['id']:point(read(out,r,'audit'),FULL,True,c) for r in rows}
        scenarios[name] = dict(passing=len(eligible(values)),front=sorted(skyline(eligible(values))),
            missed=sorted(set(eligible(values))-selected),records=values)
    report = dict(results=results,changed=changed,new_targets=extra,review_seconds=review_seconds,
                  mixed=match(eligible(full),eligible(mixed)),mixed_front=sorted(front),
                  scenarios=scenarios)
    (out/'refined.json').write_text(json.dumps(report,allow_nan=False))
    with (out/'buck-components.csv').open('w',newline='') as file:
        w = csv.writer(file,lineterminator='\n')
        keys = [*AXES,'wide_V','peak_A','phase_deg','gain_dB','fc_Hz','pass_limits']
        w.writerow(['id','sha256','kind','blocked','selected','front','mesh_flags','harmonic_flags']+
                   [s+'_'+k for s in ('screen','reference','check','deep','slow','fast_clock') for k in keys])
        for r in rows:
            k = r['id']
            item = results.get(k,{})
            entries = [fast[k],full[k],item.get('check',{}),item.get('deep',{}),
                       *[v['records'][k] for v in scenarios.values()]]
            w.writerow([k,r['sha256'],r['kind'],full[k].get('blocked',''),int(k in selected),
                        int(k in summary['front']),'|'.join(item.get('mesh',[])),
                        '|'.join(item.get('harmonics',[]))]+[v.get(key,'') for v in entries for key in keys])
    return report


if __name__=='__main__':
    import sys
    source,out = map(Path,sys.argv[1:3])
    if '--spice' in sys.argv:
        spice(out,population(source),json.loads((out/'components.json').read_text())['summary']['front'])
    else:
        result = finish(source,out)
        print(result['mixed'],result['new_targets'])
