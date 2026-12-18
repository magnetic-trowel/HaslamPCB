# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare a frozen control, the unchanged-wire children and their independent meshes."""
import csv
import sys
from itertools import combinations
from collections import Counter
from pathlib import Path
from statistics import median
from kit13 import read,save
from catalog13 import require
from audit15b import audit,controls
from audit15c import population
from audit15d import details
from audit14b import brute,ordering,FIELDS,SIGNS
from switch15 import metrics
from sweep15 import sweep
from winners15d import export
from meshes15e import recover
from spread15e import geometry


def vector(m):
    return tuple(s*m[k] for s,k in zip(SIGNS,FIELDS))


def differences(rows,keys):
    out = {}
    for k in keys:
        delta = [b[k]-a[k] for a,b in rows]
        out[k] = dict(lower=sum(x<0 for x in delta),median_change=median(delta),
                      max_abs=max(map(abs,delta)),median_abs=median(map(abs,delta)))
    return out


def compare_meshes(d,names,rows,reference):
    approx,full,failures = {},{},Counter()
    errors = []
    estimates = []
    retry = plane = 0
    for n in names:
        a = read(d/(n+'.adaptive'))
        if (d/(n+'.retrymesh')).exists():
            retry += 1
            a = read(d/(n+'.retrymesh'))
        if (d/(n+'.plane')).exists():
            plane += 1
            a = read(d/(n+'.plane'))
        require(a['grant']==4<<30 and a['sha']==read(d/(n+'.json'))['sha'],'stale comparison')
        if a.get('failure') or a.get('diagnostic'):
            reason = a.get('failure','transition')
            failures[reason] += 1
            rows[n]['adaptive_status'] = reason
            continue
        estimate = max(x['estimate'] for x in a['history'])
        require(estimate<=a['grant'],'over budget')
        estimates.append(estimate)
        approx[n],full[n] = vector(a['metrics']),vector(reference[n])
        errors.append((reference[n],a['metrics']))
        rows[n].update(adaptive_status='solved',adaptive_faces=a['faces'],estimated_workspace=estimate,
                       adaptive_s=a['seconds'],**{'adaptive_'+k:v for k,v in a['metrics'].items()})
    fronts = {}
    for j,k in enumerate(('power','thermal','protection'),2):
        ref = set(brute(full,j))
        predicted = set(brute(approx,j))
        fronts[k] = dict(exact=len(ref),overlap=len(predicted&ref),missing=sorted(ref-predicted),
                         extra=sorted(predicted-ref))
    return dict(attempted=len(names),paired=len(full),retries=retry,plane_retries=plane,failures=failures,
                max_estimate=max(estimates),errors=differences(errors,(*FIELDS,'efficiency')),
                order=ordering(approx,full,combinations(full,2)),fronts=fronts)


def analyze(base,d,rows):
    report = read(d/'result.json')
    old = read(base/'result.json')
    index = {x['name']:x for x in rows}
    require(set(old['names'])<=set(index),'lost incumbent')
    truth = {}
    pairs,edits = {},[]
    groups = {}
    new = set(report['names'])-set(old['names'])
    require(len(new)>=200,'insufficient new copper')
    for n,x in index.items():
        b = read(d/(n+'.json'))
        control = read(d/(n+'.cold'))
        truth[n] = dict(metrics(control['rows']),copper_W=max(y['copper_W'] for y in control['rows']))
        x.update(archive=n not in new,spread_mm=b.get('spread_mm'),pitch_mm=b.get('span_mm',1.5),
                 faces=b['faces'],full_max_copper_W=truth[n]['copper_W'])
        if n not in new:
            require(read(base/(n+'.cold'))==control,'changed control')
        elif 'spread_mm' in b:
            parent = b['parent']
            before = read(d/(parent+'.json'))
            require(all(b[k]==before[k] for k in ('stack','width','model','pos')),'changed circuit')
            def wiring(key,r):
                return list(map(sorted,geometry(d/(key+'.kicad_pcb'),r)[1]))
            require(wiring(n,b)==wiring(parent,before),'changed wiring')
            edits.append((parent,n))
            groups.setdefault(b['spread_mm'],[]).append((parent,n))
            if n in report['stages']['paired']['added']:
                pairs[n] = parent
    def compare(p):
        values = [(truth[a],truth[b]) for a,b in p]
        return dict(count=len(p),both_cooler_and_lower_copper=sum(b['max_C']<a['max_C'] and
                    b['copper_W']<a['copper_W'] for a,b in values),**differences(values,
                    ('max_C','loss_W','copper_W','efficiency','ripple_V')))
    sizes = {str(k):compare(p) for k,p in groups.items()}
    # Isolate the new sample so the cached controls cannot inflate agreement.
    fresh = sorted(new)
    solved = {n:vector(truth[n]) for n in fresh}
    screened = {n:vector(read(d/(n+'.json'))['screen']) for n in fresh}
    attempts_new = [index[n] for n in fresh]
    def timing(items):
        return {k:median(float(row[k]) for row in items) for k in ('route_s','search_s','direct_s')}
    timings = dict(archive=timing([index[n] for n in old['names']]),new=timing(attempts_new),
                   added=timing([index[n] for n in pairs]))
    leader = old['recommendation']['board']
    sweep = [dict(name=n,area_mm2=float(index[n]['area_mm2']),**truth[n])
             for n in [leader]+[b for a,b in edits if a==leader]]
    edit_ids = {n for pair in edits for n in pair}
    edit_pred = {n:vector(read(d/(n+'.json'))['screen']) for n in edit_ids}
    edit_truth = {n:vector(truth[n]) for n in edit_ids}
    prior = [(x['parent'],n) for n,x in index.items() if n not in new and x['parent'] and not x['reinforced']]
    # Width-only polish jobs have distinct failure semantics (no additional
    # clearance). Compare only the same placement and routing attempts.
    attempts = old['history'][-2]['attempts']
    route_fail = [p.stem for p in base.glob('b?????.failed')
                  if int(p.stem[1:])<attempts and not p.with_suffix('.route').exists()]
    retry = report['stages']['retry']
    require(retry['attempts']==len(route_fail),'missing failures')
    routed = [n for n in route_fail if (d/(n+'.route')).exists()]
    return dict(new=len(new),timings=timings,previous_winner=sweep,
                new_order=ordering(screened,solved,combinations(fresh,2)),
                growth_order=ordering(edit_pred,edit_truth,edits),new_eligible=sum(not index[n]['flags'] for n in new),
                parent_baseline=compare(prior),first_spreads=compare([(a,b) for b,a in pairs.items()]),
                all_spreads=compare(edits),same_pitch=compare([(a,b) for a,b in edits
                        if index[a]['pitch_mm']==index[b]['pitch_mm']]),sizes=sizes,
                route=dict(attempts=attempts,before=attempts-len(route_fail),recovered=len(routed),
                           after=attempts-len(route_fail)+len(routed),solved=len(retry['added'])),
                mesh=compare_meshes(d,[b for a,b in edits],index,truth))


def report(base,d,out,workers):
    source = read(d/'result.json')
    old = read(base/'result.json')
    names = [n for n in source['names'] if n not in old['names'] and 'spread_mm' in read(d/(n+'.json'))]
    recover(d,names,workers)
    audit(d,workers,resume=True)
    from audit15 import population_stamp
    stamp = population_stamp(d)
    if not (d/'controls.json').exists() or read(d/'controls.json').get('replay_stamp')!=stamp:
        controls(d)
    if not (d/'sweep.json').exists() or read(d/'sweep.json').get('replay_stamp')!=stamp:
        sweep(d,workers,768)
    result,rows = population(d)
    # Keep local process paths out of published evidence.
    rejected = Counter()
    for key,v in result['rejected'].items():
        rejected['KiCad DRC execution failed' if key.startswith('Command ') else key] += v
    result['rejected'] = rejected
    result['density'] = details(d,rows)
    summary = analyze(base,d,rows)
    winners = export(d)
    from render15d import render
    render(d)
    record = dict(against='a9e4e401',population=result,comparison=summary,winners=winners,release=False)
    for key in ['refined','serial']:
        if (d/(key+'.json')).is_file():
            record[key] = read(d/(key+'.json'))
    for name,entry in record.get('refined',{}).items():
        require(entry['sha']==read(d/(name+'.json'))['sha'],'stale refinement')
    require(not any(word in str(record).lower() for word in ['users'+chr(92),'users/','@']),'local identifier')
    out.mkdir(exist_ok=True,parents=True)
    save(out/'converter-m15e-audit.json',record)
    with (out/'converter-m15e-ledger.csv').open('w',newline='') as stream:
        writer = csv.DictWriter(stream,fieldnames=list(dict.fromkeys(k for row in rows for k in row)),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


if __name__=='__main__':
    report(*map(Path,sys.argv[1:4]),int(sys.argv[4]))
