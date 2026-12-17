# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Cross-check all fresh candidates, including those rejected by the numerical screen."""
from itertools import combinations
from collections import Counter
import csv
import json

from auditstress11 import reference,exact,signs
from design12 import METRICS,AXES,select
from catalog9b import Choice
from optimize11 import VIEWS,options
from pareto10 import prune
from fresh12 import scenarios,digest,write


def frontiers(fast,truth):
    views = {}
    for name,axes in VIEWS.items():
        expected = exact(truth,axes)
        vectors = {k:[v['metrics'][a]*(1 if op=='min' else -1) for a,op in axes.items()]
                   for k,v in fast.items() if not v['reasons']
                   and all(v['metrics'].get(a) is not None for a in axes)}
        screen = prune(vectors)
        views[name] = dict(reference=sorted(expected),missed=sorted(expected-screen),
                           extra=sorted(screen-expected))
    return views


def limit_checks(fast,truth,views):
    """Probe exact decision boundaries. No limit is added to the human brief."""
    eligible = {k:v['metrics'] for k,v in truth.items() if not v['reasons']}
    exact_front = views['thermal']['reference']
    checks = {}
    for axis in AXES:
        # An upper limit on a minimized objective retains every dominator of
        # every survivor. Filter the independent unconstrained front as oracle.
        limits = sorted({v[axis] for v in eligible.values()})
        previous = set()
        different = 0
        for limit in limits:
            pool = {k:(None,m,None) for k,m in eligible.items() if m[axis]<=limit}
            expected = {k for k in exact_front if eligible[k][axis]<=limit}
            if select(pool,None)[1]!=expected or not previous<=expected:
                raise ValueError('constrained frontier mismatch')
            previous = expected
            screen = {k:[v['metrics'][a] for a in AXES] for k,v in fast.items()
                      if not v['reasons'] and v['metrics'][axis]<=limit}
            different += prune(screen)!=expected
        checks[axis] = dict(limits=len(limits),fast_front_changes=different)
    return checks


def audit(out,names):
    fast,truth = {},{}
    times = Counter()
    errors = {k:0. for k in METRICS}
    delta = {k:[] for k in METRICS}
    builds = scenarios()
    expected = {(i,c.label,vin) for i,(_,cs) in enumerate(builds) for c in cs for vin in (11,13,15)}
    attempts = 0
    for name in names:
        data = json.loads((out/(name+'.json')).read_text())
        if data['name']!=name or digest(out/(name+'.kicad_pcb'))!=data['sha']:
            raise ValueError('board mismatch')
        d = Choice(**data['choice'])
        attempts += len(data['errors'])
        for method in ('fast','direct'):
            times[method] += data[method]['seconds']
        times['generation_and_retries'] += data['route_s']
        for q in options(d):
            key = name+'/'+q.key
            if key in truth:
                raise ValueError('duplicate candidate')
            for method,stored in [('fast',fast),('direct',truth)]:
                result,values = reference(data[method]['rows'],q)
                if values.keys()!=expected:
                    raise ValueError('wrong conditions')
                archived = data[method]['results'][q.key]
                if result['metrics']!=archived['metrics'] or result['reasons']!=archived['reasons']:
                    raise ValueError('envelope aggregation mismatch')
                stored[key] = result
                if method=='fast':
                    screen = values
            for marker,row in values.items():
                i,_,v = marker
                base = i,builds[i][1][0].label,v
                for axis in METRICS:
                    if row.get(axis) is None:
                        continue
                    a,b = screen[marker][axis],row[axis]
                    errors[axis] = max(errors[axis],abs(a-b))
                    if marker!=base and values[base][axis] is not None:
                        delta[axis].append((a-screen[base][axis],b-values[base][axis]))
    ordering = {}
    for axis in METRICS:
        ids = [k for k,r in truth.items() if r['metrics'].get(axis) is not None]
        ordering[axis] = signs([tuple(group[i]['metrics'][axis]-group[j]['metrics'][axis]
                                     for group in (fast,truth)) for i,j in combinations(ids,2)])
    views = frontiers(fast,truth)
    picks = {}
    for method,group in [('fast',fast),('direct',truth)]:
        pool = {k:(None,r['metrics'],None) for k,r in group.items() if not r['reasons']}
        if pool:
            if method=='direct' and select(pool,None)[1]!=set(views['thermal']['reference']):
                raise ValueError('interface frontier mismatch')
            picks[method] = {p or 'balanced':select(pool,p)[0]
                             for p in (None,'efficiency','temperature','ripple')}
    result = dict(times=times,attempts_before_success=attempts,layouts=len(names),designs=len(truth),
                  conditions=len(expected)*len(truth),rejected=sum(bool(v['reasons']) for v in truth.values()),
                  feasibility_disagreements=[k for k in truth if truth[k]['reasons']!=fast[k]['reasons']],
                  max_error=errors,ordering=ordering,changes={k:signs(rows) for k,rows in delta.items()},
                  views=views,picks=picks,limit_checks=limit_checks(fast,truth,views))
    with (out/'comparison.csv').open('w',newline='',encoding='utf8') as f:
        writer = csv.writer(f,lineterminator='\n')
        writer.writerow(['candidate','reasons','fronts']+[m+'_'+k for m in ('direct','fast') for k in METRICS])
        for k,v in truth.items():
            writer.writerow([k,'|'.join(v['reasons']),'|'.join(n for n,x in views.items() if k in x['reference'])]
                            +[r[k]['metrics'].get(a) for r in (truth,fast) for a in METRICS])
    write(out/'audit.json',result)
    return result
