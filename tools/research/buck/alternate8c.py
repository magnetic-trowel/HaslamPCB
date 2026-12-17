# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Same-package XGL4030-562MEC substitution after the slow-clock failure."""
from dataclasses import replace
import json
import sys
from pathlib import Path
from time import perf_counter
from verify8c import (Corner,HIGH,LOW,population,read,point,FAST,FULL,FINE,
                      AXES,eligible,skyline,compare,targets,selection,run,match)
from finish8c import flags


def alternate(c):
    return replace(c,nominal_uH=5.6,dcr=.0347 if c.dcr==.0315 else .0315)


def worst(sample,n,ref):
    cases = [point(sample,n,ref,alternate(c)) for c in (Corner(),HIGH,LOW)]
    if any('blocked' in x for x in cases):
        return dict(blocked='outside capacitor temperature rating')
    worst = {k:max(v[k] for v in cases) for k in (*AXES,'peak_A','wide_V')}
    return dict(worst,phase_deg=min(v['phase_deg'] for v in cases),
                pass_limits=all(v['pass_limits'] for v in cases),
                points=[r for v in cases for r in v['points']])


def study(source,out):
    rows = population(source)
    result,seconds = {},{}
    for name,tier,n,ref in [('screen','screen',FAST,False),('full','audit',FULL,True)]:
        samples = {r['id']:read(out,r,tier) for r in rows}
        worst(next(iter(samples.values())),n,ref)
        start = perf_counter()
        result[name] = {k:worst(v,n,ref) for k,v in samples.items()}
        seconds[name] = perf_counter()-start
        print(name,seconds[name],len(eligible(result[name])),flush=True)
    a,b = result.values()
    summary = compare(rows,a,b)
    keys = targets(a)|targets(b)
    summary.update(front=sorted(skyline(eligible(b))),targets=sorted(keys),seconds=seconds)
    (out/'substitution.json').write_text(json.dumps(dict(summary=summary,records=result),allow_nan=False))
    print(summary['front'],len(keys),flush=True)


def review(source,out):
    data = json.loads((out/'substitution.json').read_text())
    full = data['records']['full']
    selected = selection(data['records']['screen'])
    keys = set(data['summary']['targets'])|set(eligible(full))|set(eligible(data['records']['screen']))
    refined,issues = {},{}
    start = perf_counter()
    rows = population(source)
    while keys:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(2) as pool:
            jobs = [pool.submit(run,source,out,r['id'],r['sha256'],['check','deep'])
                    for r in rows if r['id'] in keys]
            if any(job.result() for job in jobs):
                raise ArithmeticError('missing mesh')
        for r in rows:
            k = r['id']
            if k not in keys:
                continue
            x,y = (read(out,r,t) for t in ('check','deep'))
            a,b,c = worst(x,FINE,True),worst(y,FULL,True),worst(y,FINE,True)
            issues[k] = dict(mesh=flags(a,c),harmonics=flags(b,c),initial=flags(full[k],c))
            refined[k] = c
            print(k,issues[k]['mesh'],flush=True)
        mixed = {**full,**refined}
        keys = skyline(eligible(mixed))-set(refined)
    summary = dict(issues=issues,seconds=perf_counter()-start,
                   front=sorted(skyline(eligible(mixed))),passing=len(eligible(mixed)),
                   changed=sorted(set(eligible(mixed))^set(eligible(full))),
                   shortlist=match(eligible({k:mixed[k] for k in selected}),eligible(mixed)))
    (out/'substitution-review.json').write_text(json.dumps(dict(summary=summary,records=refined),
                                                          allow_nan=False))


if __name__=='__main__':
    (review if '--review' in sys.argv else study)(*map(Path,sys.argv[1:3]))
