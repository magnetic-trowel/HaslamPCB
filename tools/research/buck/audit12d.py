# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Cold QR, full KKT and independently aggregated controls for M12d."""
from itertools import combinations
from collections import Counter
from pathlib import Path
import csv
import sys
from auditstress11 import reference,signs,exact
from audit12c import fronts
from run12 import read,write,check
from verify12 import refine,near_limit
from optimize11 import VIEWS
from fresh12 import options,digest,scenarios
from catalog9b import Choice
from design12 import METRICS,AXES,select


def compare(rows,truth):
    measured,control = fronts(rows),fronts(truth)
    comparisons = {k:dict(size=len(v),missed=sorted(v-measured[k]),extra=sorted(measured[k]-v))
                   for k,v in control.items()}
    limits = {}
    for axis in AXES:
        levels = sorted({r['metrics'][axis] for r in truth.values() if not r['reasons']})
        different = rescued = calls = 0
        for level in levels:
            expected = {k for k in control['thermal'] if truth[k]['metrics'][axis]<=level}
            borderline = {k.split('/')[0] for k,v in rows.items() if near_limit(v['metrics'],{axis:level})}
            def ranking(guard):
                eligible = {}
                for k,r in rows.items():
                    if guard and k.split('/')[0] in borderline:
                        r = truth[k]
                    if not r['reasons'] and r['metrics'][axis]<=level:
                        eligible[k] = (None,r['metrics'],None)
                return select(eligible,None)[1] if eligible else set()
            different += ranking(False)!=expected
            rescued += ranking(True)!=expected
            calls += len(borderline)
        limits[axis] = dict(levels=len(levels),raw_changes=different,guarded_changes=rescued,board_checks=calls)
    return dict(views=comparisons,limits=limits)


def audit(archive,source,out,repairs):
    run = read(out/'benchmark.json')
    if digest(source/'manifest.json')!=run['source']:
        raise ValueError('different geometry run')
    m = read(archive/'manifest.json')
    if read(source/'seeds.json')['source']!=digest(archive/'manifest.json'):
        raise ValueError('changed seed archive')
    changed = {n for n,_,_ in read(repairs/'changed.json')}
    scenarios_cached = scenarios()
    conditions = {(i,c.label,v) for i,(_,cards) in enumerate(scenarios()) for c in cards for v in (11,13,15)}
    pool,truth,measured = {},{},{}
    sums = Counter()
    max_error = dict.fromkeys(METRICS,0.)
    deltas = {k:[] for k in METRICS}
    for n in run['names']:
        old = read(source/(n+'.json'))
        data = read(out/(n+'.json'))
        if old['sha']!=data['sha'] or digest(source/(n+'.kicad_pcb'))!=data['sha'] or old['choice']!=data['choice']:
            raise ValueError('changed design')
        if n in changed:
            control = read(repairs/(n+'.json'))
        elif 'parent' in old:
            control = old['direct'] if 'direct' in old else read(source/(n+'.holdout'))
        else:
            check(archive,m,n+'.json')
            seed = read(archive/(n+'.json'))
            if seed['sha']!=old['sha']:
                raise ValueError('different base geometry')
            control = seed['direct']
        pool[n] = data
        data['fast']['resolved'] = True
        sums.update(dict(stress=data['fast']['seconds'],nominal=data['direct']['seconds'],
                         QR=control['seconds'],previous_screen=old['fast']['seconds']))
        for stage in ('direct','fast'):
            sums.update(data[stage]['stats'])
        for d in options(Choice(**data['choice'])):
            k = n+'/'+d.key
            truth[k],b = reference(control['rows'],d)
            measured[k],a = reference(data['direct']['rows'],d)
            if a.keys()!=conditions or b.keys()!=conditions or truth[k]['reasons']!=measured[k]['reasons']:
                raise ValueError('different coverage or eligibility')
            if measured[k]['metrics']!=data['direct']['results'][d.key]['metrics']:
                raise ValueError('envelope mismatch')
            for marker,row in a.items():
                i,_,v = marker
                base = i,scenarios_cached[i][1][0].label,v
                for axis in METRICS:
                    if row.get(axis) is not None:
                        x,y = row[axis],b[marker][axis]
                        max_error[axis] = max(max_error[axis],abs(x-y))
                        if marker!=base and a[base][axis] is not None:
                            deltas[axis].append((x-a[base][axis],y-b[base][axis]))
    ordering = {}
    for axis in METRICS:
        ids = [k for k,r in truth.items() if r['metrics'].get(axis) is not None]
        ordering[axis] = signs([tuple(z[i]['metrics'][axis]-z[j]['metrics'][axis] for z in (measured,truth))
                                for i,j in combinations(ids,2)])
    def evaluate(todo):
        return {n:pool[n]['direct'] for n in todo}
    def picks(group):
        candidates = {k:(None,r['metrics'],None) for k,r in group.items() if not r['reasons']}
        return {p or 'balanced':select(candidates,p)[0] for p in (None,'efficiency','ripple','temperature')}
    result = dict(run=run,stats=sums,designs=len(truth),conditions=len(conditions)*len(truth),
                  repaired=sorted(changed),max_error=max_error,ordering=ordering,
                  changes={a:signs(v) for a,v in deltas.items()},reference=picks(truth))
    for label,views in [('primary',()),('extended',list(VIEWS.values()))]:
        included,report = refine(pool,evaluate,views=views)
        group = {k:r for k,r in measured.items() if k.split('/')[0] in included}
        result[label] = dict(compare(group,truth),rounds=report['rounds'],picks=picks(group),
                             worker_s=sums['stress']+sum(v['seconds'] for v in included.values()))
    with (out/'ledger.csv').open('w',newline='') as f:
        w = csv.writer(f,lineterminator='\n')
        w.writerow(['candidate']+[s+'_'+k for s in ('optimized','reference') for k in METRICS])
        for k in truth:
            w.writerow([k]+[z[k]['metrics'].get(a) for z in (measured,truth) for a in METRICS])
    write(out/'audit.json',result)


if __name__=='__main__':
    audit(*map(Path,sys.argv[1:]))
