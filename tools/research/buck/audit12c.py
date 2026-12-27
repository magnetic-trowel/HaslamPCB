# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit the frozen selective decisions against exhaustive, cold direct controls."""
import csv
import json
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from pathlib import Path
from time import perf_counter
import sys
import numpy as np
from auditstress11 import reference,signs,exact
from catalog9b import Choice
from fresh12 import options,scenarios,digest,write
from run12 import read,check
from design12 import AXES,METRICS,select
from optimize11 import VIEWS
from verify12 import verify,refine


def cold(out,name):
    from screen12 import prior_cache,Fabricated
    from prism import interactions,geometry
    item = read(out/(name+'.json'))
    cache = out/'cache'
    mesh = Fabricated(out/(name+'.kicad_pcb'),Choice(**item['choice']),scenarios()[1][0]).mesh
    normal = geometry(mesh)[2]
    old = prior_cache(cache/(item['parent']+'.npz'))
    timings = {}
    for partial in (bool(int(name[1:])%2),not bool(int(name[1:])%2)):
        start = perf_counter()
        matrix = interactions(mesh,normal,1,old if partial else None)
        timings['update' if partial else 'cold'] = perf_counter()-start
        if partial:
            updated = matrix
        else:
            complete = matrix
    with np.load(cache/(name+'.npz'),allow_pickle=False) as actual:
        diff = max(np.max(abs(actual['matrix']-complete)),np.max(abs(updated-complete)))
    return dict(edit=item['edit'],parent=item['parent'],retained=old['retained'],faces=old['faces'],
                max_abs=float(diff),**timings)


def controls_for_run(source,out,pool):
    locked = read(out/'seeds.json')
    if digest(source/'manifest.json')!=locked['source']:
        raise ValueError('control source changed')
    m = read(source/'manifest.json')
    check(source,m,'run.json')
    if read(source/'run.json')['scenarios']!=read(out/'run.json')['scenarios']:
        raise ValueError('changed controls')
    controls = {}
    for n in locked['names']:
        check(source,m,n+'.json')
        data = read(source/(n+'.json'))
        if any(data[k]!=pool[n][k] for k in ('choice','stack','sha')):
            raise ValueError('control board mismatch')
        controls[n] = data['direct']
    children = sorted(pool.keys()-controls.keys())
    # Neither selection nor the screen can see these withheld child results.
    for n in children:
        if 'direct' in pool[n]:
            controls[n] = pool[n]['direct']
    tasks = [(out,n) for n in children if n not in controls]
    if tasks:
        with ProcessPoolExecutor(4) as executor:
            for n,c in executor.map(verify,tasks):
                write(out/(n+'.holdout'),c)
                controls[n] = c
    return controls,children


def fronts(rows):
    return {v:exact(rows,axes) for v,axes in VIEWS.items()}


def compare(truth,checked):
    ids = [k for k in truth if not truth[k]['reasons']]
    full = fronts(truth)
    tested = fronts(checked)
    comparisons = {v:dict(size=len(f),missed=sorted(f-tested[v]),extra=sorted(tested[v]-f))
                   for v,f in full.items()}
    limits = {}
    for axis in AXES:
        levels = sorted({truth[k]['metrics'][axis] for k in ids})
        failures = 0
        for value in levels:
            expected = {k for k in full['thermal'] if truth[k]['metrics'][axis]<=value}
            candidates = {k:(None,v['metrics'],None) for k,v in checked.items()
                          if not v['reasons'] and v['metrics'][axis]<=value}
            failures += (select(candidates,None)[1] if candidates else set())!=expected
        limits[axis] = [failures,len(levels)]
    return dict(views=comparisons,limits=limits)


def audit(source,out):
    names = [n for n in read(out/'run.json')['names'] if n]
    pool = {n:read(out/(n+'.json')) for n in names}
    decision = read(out/'selection.json')
    controls,children = controls_for_run(source,out,pool)
    ref,fast = {},{}
    maxima = {a:0. for a in METRICS}
    changes = {a:[] for a in METRICS}
    builds = scenarios()
    expected = {(i,c.label,v) for i,(_,cs) in enumerate(builds) for c in cs for v in (11,13,15)}
    for n,r in pool.items():
        if digest(out/(n+'.kicad_pcb'))!=r['sha']:
            raise ValueError('changed board')
        c = controls[n]
        if 'direct' in r and r['direct']['results']!=c['results']:
            raise ValueError('cold reference mismatch')
        for d in options(Choice(**r['choice'])):
            k = n+'/'+d.key
            ref[k],b = reference(c['rows'],d)
            fast[k],a = reference(r['fast']['rows'],d)
            if b.keys()!=expected or a.keys()!={key for key in expected if key[0]==1}:
                raise ValueError('scenario gap')
            for marker,p in a.items():
                baseline = (1,builds[1][1][0].label,marker[2])
                for axis in METRICS:
                    if p.get(axis) is None:
                        continue
                    x,y = p[axis],b[marker][axis]
                    maxima[axis] = max(maxima[axis],abs(x-y))
                    if marker!=baseline and b[baseline][axis] is not None:
                        changes[axis].append((x-a[baseline][axis],y-b[baseline][axis]))
    ordering,gaps = {},{}
    for axis in METRICS:
        ids = [k for k,v in ref.items() if v['metrics'].get(axis) is not None]
        gaps[axis] = max((abs(fast[k]['metrics'][axis]-ref[k]['metrics'][axis]) for k in ids),default=None)
        ordering[axis] = signs([tuple(m[i]['metrics'][axis]-m[j]['metrics'][axis] for m in (fast,ref))
                                for i,j in combinations(ids,2)])
    def evaluate(todo):
        return {n:controls[n] for n in todo}
    def subset(names):
        return {k:v for k,v in ref.items() if k.split('/')[0] in names}
    chosen,replay = refine(pool,evaluate)
    if replay['rounds']!=decision['rounds']:
        raise ValueError('changed selection')
    broad,_ = refine(pool,evaluate,views=list(VIEWS.values()))
    def picks(rows):
        data = {k:(None,v['metrics'],None) for k,v in rows.items() if not v['reasons']}
        return {p or 'balanced':select(data,p)[0] for p in (None,'efficiency','ripple','temperature')}
    fronts_all = fronts(ref)
    with (out/'m12c.csv').open('w',newline='') as stream:
        w = csv.writer(stream,lineterminator='\n')
        w.writerow(['candidate','parent','verified','extended','fronts']+
                   [s+'_'+a for s in ('screen','direct') for a in METRICS])
        for k in ref:
            n = k.split('/')[0]
            w.writerow([k,pool[n].get('parent'),n in chosen,n in broad,
                        '|'.join(v for v,f in fronts_all.items() if k in f)]+
                       [z[k]['metrics'].get(a) for z in (fast,ref) for a in METRICS])
    report = dict(designs=len(ref),layouts=len(pool),verified=len(chosen),extended=len(broad),
                  selected=compare(ref,subset(chosen)),all_views=compare(ref,subset(broad)),
                  picks=picks(subset(chosen)),direct=picks(ref),screen=picks(fast),
                  max_point_error=maxima,envelope_gap=gaps,ordering=ordering,
                  changes={k:signs(v) for k,v in changes.items()},
                  children_on_front={v:sorted({k.split('/')[0] for k in f}&set(children)) for v,f in fronts_all.items()},
                  screen_s=sum(r['fast']['seconds'] for r in pool.values()),
                  paired_direct_s=sum(r['seconds'] for r in controls.values()),
                  paired_selected_s=sum(controls[n]['seconds'] for n in chosen),
                  paired_extended_s=sum(controls[n]['seconds'] for n in broad),
                  incremental={n:cold(out,n) for n in children})
    write(out/'m12c-audit.json',report)


if __name__=='__main__':
    audit(*map(Path,sys.argv[1:]))
