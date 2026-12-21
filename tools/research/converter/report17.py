# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Paired rankings by rail. Brute-force controls and strict signs, without an epsilon."""
from collections import Counter
from itertools import combinations
from pathlib import Path
import sys
import numpy as np
from compare16x import brute
from pareto10 import prune
from study17 import read,save,require


def stats(seq):
    x = np.asarray(list(seq))
    return dict(n=len(x),median=float(np.median(x)),p95=float(np.percentile(x,95)),maximum=float(max(x)))


def ranking(left,right):
    require(left.keys()==right.keys() and left,'unpaired cohort')
    hits = Counter()
    for a,b in combinations(left,2):
        x = np.sign(np.subtract(left[a],left[b]))
        y = np.sign(np.subtract(right[a],right[b]))
        for i,(u,v) in enumerate(zip(x,y)):
            hits[str(i)] += int(u==v)
    fast = set(prune(left))
    direct = brute(right)
    require(fast==brute(left),'front algorithm mismatch')
    return dict(n=len(left),pairs=len(left)*(len(left)-1)//2,matches=hits,front=len(direct),
                recalled=len(fast&direct),extras=len(fast-direct),misses=sorted(direct-fast),
                regrets=[min(right[k][i] for k in fast)-min(z[i] for z in right.values())
                         for i in range(len(next(iter(right.values()))))])


def study(root):
    report = {}
    for name in read(root/'manifest.json'):
        d = root/name
        j = read(d/'joint.json')
        ledger = read(d/'ledger.json')
        times = [read(f)['seconds'] for f in d.glob('round-*.json') if read(f)['front']]
        first = min((d/(k+'.json')).stat().st_mtime for k in j['ranked'])-(d/'input.json').stat().st_mtime
        report[name] = dict(first_ranked_file_s=first,records=len(j['records']),ledger_status=Counter(x['status'] for x in ledger.values()),clock=read(d/'timing.json'),attempts=len(ledger),
              routed=len(list(d.glob('*.route'))),ranked=len(j['ranked']),front=len(j['front']),
              first_nonempty_round_s=min(times) if times else None,
              layouts=len({j['records'][k]['layout'] for k in j['ranked']}),
              controllers=Counter(j['records'][k]['model']['card']['mpn'] for k in j['ranked']))
    return report


def analyze(root):
    plan = read(root/'check-plan.json')
    trials = [read(root/'checks'/(j['name']+'-'+j['key']+'.json')) for j in plan]
    require([x['task'] for x in trials]==plan,'mismatched controls')
    valid = [x for x in trials if 'error' not in x]
    require(len({x['task']['copper'] for x in valid})==len(valid),'repeated copper')
    points = [p for x in valid for p in x['points']]
    rows = [z for p in points for z in p['loads']]
    summary = dict(campaigns=study(root),planned=len(plan),completed=len(valid),
                   failures=[x for x in trials if 'error' in x],audit_clock=read(root/'audit-clock.json'),
                   controllers=Counter(x['controller'] for x in valid),stacks=Counter(x['stack'] for x in valid),
                   modes=Counter(x['mode'] for x in rows),traces=len(rows),corners=len(points),
                   residual_W=max(x['energy_residual_W'] for x in rows),
                   timings={k:stats(x[k] for x in valid) for k in ('fast_s','full_s','spice_s','setup_s')},
                   with_setup_ratio=sum(x['setup_s']+x['full_s'] for x in valid)/sum(x['setup_s']+x['fast_s'] for x in valid),
                   speed_ratio=sum(x['full_s'] for x in valid)/sum(x['fast_s'] for x in valid),
                   cycle_error=stats(abs(p['fast']['cycle']['efficiency']-p['full']['cycle']['efficiency']) for p in points),
                   closure_W=stats(x['spice']['closure_W'] for x in rows),
                   fast={k:stats(abs(x['full'][k]-x['fast'][k]) for x in rows) for k in rows[0]['full']},
                   spice={k:stats(x['spice']['error'][k] for x in rows) for k in rows[0]['spice']['error']},
                   convergence={k:stats(abs(x['spice']['measured'][k]-x['coarse']['measured'][k])
                                         for x in rows if 'coarse' in x) for k in rows[0]['spice']['error']},
                   rails={})
    for rail in ('boost','crossing'):
        cohort = {x['task']['name']+'/'+x['task']['key']:x['points'][0] for x in valid
                  if x['task']['name'].startswith(rail)}
        def vectors(mode,thermal=False):
            out = {}
            for key,p in cohort.items():
                x = p[mode]
                out[key] = ([x['cycle']['loss_W'],x['ripple'],x['temp']] if thermal else
                            [x['conduction']['loss_W'],x['ripple'],x['peak']])
            return out
        winner = max(cohort,key=lambda k:cohort[k]['full']['cycle']['efficiency'])
        summary['rails'][rail] = dict(fast=ranking(vectors('fast',True),vectors('full',True)),
              spice=ranking(vectors('full'),vectors('spice')),best_low_line=winner,
              energy=cohort[winner]['full']['cycle'])
    save(root/'results.json',summary)
    return summary


if __name__=='__main__':
    print(analyze(Path(sys.argv[1]))['rails'])
