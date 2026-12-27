# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exhaustive saved-copper control, independent aggregation, ordering and frontier audit."""
import csv
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from collections import Counter
from math import isfinite
from pathlib import Path
from time import perf_counter
from kit13 import read,save,digest
from catalog13 import require
from layout14 import compile_jobs,file_hash,job,copper
from replay13 import decode,Inputs
from fresh12 import inspect
from layout14 import process_stage

FIELDS = ('loss_W','ripple_V','max_C','headroom_A')
SIGNS = (1,1,1,-1)


def cold(task):
    """Replay the saved geometry without a parent, screening result or prior field."""
    out,model,name = task
    path = out/(name+'.kicad_pcb')
    record = read(out/(name+'.json'))
    board,app = job(model,record,path)
    require(file_hash(path)==record['sha'] and copper(path)==record['copper'],'board mismatch')
    require(inspect(path,app['parts'],record['stack'])==record['warnings'],'saved DRC changed')
    start = perf_counter()
    # Reverse both continuation orders to expose accidental state dependence.
    app['cases'] = list(reversed(app['cases']))
    rows = []
    for i,raw in enumerate(app['builds']):
        process,cards = decode(raw,Inputs())
        part = process_stage(board,i,(process,cards[::-1]),app)
        rows.extend(part['rows'])
    elapsed = perf_counter()-start
    save(out/(name+'.cold'),dict(sha=record['sha'],seconds=elapsed,rows=rows))
    return elapsed


def key(row):
    i,p = row
    return i,p['card'],p['vin'],p['current_A']


def extrema(rows):
    # Do not import the production envelope, dominance or ranking functions.
    return tuple(max(sign*r[axis] for _,r in rows) for axis,sign in zip(FIELDS,SIGNS))


def brute(values,d):
    return sorted(k for k,a in values.items() if not any(
        all(b[i]<=a[i] for i in range(d)) and any(b[i]<a[i] for i in range(d))
        for b in values.values()))


def ordering(approx,exact,pairs):
    counts = {k:Counter() for k in FIELDS}
    for a,b in pairs:
        for j,axis in enumerate(FIELDS):
            delta = exact[a][j]-exact[b][j]
            if not delta:
                counts[axis]['ties'] += 1
                continue
            pred = approx[a][j]-approx[b][j]
            counts[axis]['same' if pred*delta>0 else 'changed'] += 1
    return counts


def models_for(out):
    data = read(out/'input.json')
    require(digest(data['packet'])==data['report']['packet_sha256'],'packet mismatch')
    from catalog13 import selection
    refs = selection()
    for name in data['report']['eligible']:
        require(all(data['packet'][k][name]==refs[k][name] for k in refs),'stale controller')
    return compile_jobs(data['packet']['request'],data['report']['eligible'])


def replay(out,workers):
    models = models_for(out)
    names = read(out/'search.json')['names']
    tasks = [(out,models[read(out/(n+'.json'))['card']],n) for n in names]
    start = perf_counter()
    with ProcessPoolExecutor(workers) as executor:
        times = list(executor.map(cold,tasks))
    save(out/'cold.json',dict(wall_s=perf_counter()-start,solver_s=sum(times),boards=len(times)))


def ledger(out,summary,exact,screen):
    """Compact replay evidence, including excluded but feasible boards."""
    selection = read(out/'selection.json')
    rows = []
    for name,values in exact.items():
        r = read(out/(name+'.json'))
        t = summary['paired_solver_s'][name]
        row = {k:r[k] for k in ('name','card','stack','generation','parent','edit','seed',
                                 'width','radius','copper','placement')}
        row.update(witness=selection['witnesses'].get(name),route_s=r['route_s'],
                   stress_s=t[0],complete_s=t[1],direct_s=t[2])
        for prefix,v in [('screen',screen[name]),('direct',values)]:
            for axis,x,sign in zip(FIELDS,v,SIGNS):
                row[prefix+'_'+axis] = x*sign
        for k,report in summary['fronts'].items():
            row[k] = name in report['ids']
        rows.append(row)
    with (out/'ledger.csv').open('w',newline='',encoding='utf8') as f:
        writer = csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def summarize(out):
    search = read(out/'search.json')
    selected = read(out/'selection.json')
    ids = set(search['names'])
    checked = set(selected['complete_s'])
    skipped = set(selected['witnesses'])
    require(not checked & skipped and checked | skipped == ids,'incomplete dispositions')
    models = models_for(out)
    fast,exact,partial,online = {},{},{},{}
    errors,completed_errors,extremes = Counter(),Counter(),{}
    layout_ids,placements,widths,edits = set(),set(),set(),Counter()
    per_card,stacks,changes = Counter(),Counter(),[]
    parent_pairs = []
    repeated = nominal = direct_s = stressed_s = route_s = retry_s = 0
    paired = {}
    direct_efficiency = {}
    for n in search['names']:
        record = read(out/(n+'.json'))
        model = models[record['card']]
        control = read(out/(n+'.cold'))
        require(control['sha']==record['sha']==file_hash(out/(n+'.kicad_pcb')),'stale direct comparison')
        direct = {key(r):r[1] for r in control['rows']}
        expected = {(i,c.label,x.vin_V,x.current_A)
                    for i,build in enumerate(model['app']['builds'])
                    for c in decode(build,Inputs())[1] for x in model['app']['cases']}
        require(set(direct)==expected and len(direct)==len(control['rows']),'wrong coverage')
        direct_s += control['seconds']
        stressed_s += record['fast']['seconds']
        route_s += record['route_s']
        actual = record['fast']['rows']
        verified = n in selected['complete_s']
        if verified:
            full = read(out/(n+'.full'))
            require(full['sha']==control['sha'],'stale completion')
            actual = full['rows']
            nominal += selected['complete_s'][n]
        covered = expected if verified else {k for k in expected if k[0]==1}
        require({key(r) for r in actual}==covered and len(actual)==len(covered),'missing samples')
        for sample in actual:
            r,s = sample[1],direct[key(sample)]
            require(r['reasons']==s['reasons'],'different constraint decisions')
            for axis in (*FIELDS,'efficiency','peak_A','copper_W','cu_C'):
                delta = abs(r[axis]-s[axis])
                require(isfinite(delta),'nonfinite error')
                require(isfinite(delta),'nonfinite matched error')
                errors[axis] = max(errors[axis],delta)
            repeated += 1
        paired[n] = (record['fast']['seconds'],selected['complete_s'].get(n,0),control['seconds'])
        direct_efficiency[n] = min(row['efficiency'] for row in direct.values())
        scores = extrema(control['rows'])
        stressed = extrema(record['fast']['rows'])
        def invalid(r):
            if r['reasons'] or model['choice'].integrated:
                return bool(r['reasons'])
            loop = r['loops'][model['choice'].key]
            return loop['crossings']!=1 or loop['phase_deg']<=0 or (
                loop['gain_dB'] is not None and loop['gain_dB']<=0)
        if any(invalid(r) for r in direct.values()):
            require(not verified or any(invalid(r) for i,r in actual),'invalid candidate')
            continue
        if verified:
            online[n] = extrema(actual)
            for axis,x,y in zip(FIELDS,online[n],scores):
                require(isfinite(x-y),'nonfinite completed error')
                completed_errors[axis] = max(completed_errors[axis],abs(x-y))
        fast[n] = stressed
        exact[n] = scores
        partial[n] = extrema([r for r in control['rows'] if r[0]==1])
        layout_ids.add(record['copper'])
        placements.add(record['placement'])
        widths.add(record['width'])
        edits[record['edit']] += 1
        per_card[record['card']] += 1
        stacks[record['stack']] += 1
        if record['parent']:
            parent_pairs.append((record['parent'],n))
            stats = record['fast']['stats']
            changes.append(stats['retained']/stats['faces'])
    parents = [(a,b) for a,b in parent_pairs if a in exact]
    checks = {}
    for view,count in [('power',2),('thermal',3),('protection',4)]:
        truth = set(brute(exact,count))
        predicted = set(selected['fronts'][view])
        screen = set(brute(fast,count))
        checks[view] = dict(size=len(truth),ids=sorted(truth),
                            missing=sorted(truth-predicted),extra=sorted(predicted-truth),
                            stress_only_missing=len(truth-screen),stress_only_extra=len(screen-truth))
        require(predicted==truth,'front mismatch '+view)
    with (out/'alternatives.csv').open(encoding='utf8',newline='') as f:
        exported = list(csv.DictReader(f))
    require(len(exported)==len(online) and {r['board'] for r in exported}==set(online),
            'incomplete or infeasible exported alternatives')
    for r in exported:
        require(all(r[v]==str(r['board'] in report['ids']) for v,report in checks.items()),
                'incorrect export label')
    for k,w in selected['witnesses'].items():
        if k in exact:
            require(w in online and direct_efficiency[w]>direct_efficiency[k] and all(a<b for a,b in zip(exact[w],exact[k])),'bad witness '+k)
    rest = [p for p in out.glob('*.failed')]
    rejected = Counter()
    for path in rest:
        failed = read(path)
        retry_s += failed['elapsed_s']
        rejected[failed['errors'][-1][1]] += 1
    elapsed = stressed_s+nominal
    best = min(exact,key=lambda n:exact[n][0])
    winner = read(out/'efficiency.json')['board']
    require(winner in exact and direct_efficiency[winner]>=max(direct_efficiency[k] for k in exact)-1e-10,
            'wrong efficiency recommendation')
    baseline = [n for n in exact if read(out/(n+'.json'))['edit']=='control']
    require(len(layout_ids)>=search['target'],'short of distinct feasible designs')
    for n in sorted({best,*baseline,*[min(exact,key=lambda k:exact[k][i]) for i in range(4)]}):
        row = read(out/(n+'.json'))
        points = read(out/(n+'.cold'))['rows']
        extremes[n] = dict(card=row['card'],edit=row['edit'],stack=row['stack'],
                           min_efficiency=min(x['efficiency'] for _,x in points),
                           metrics={k:x*s for k,x,s in zip(FIELDS,exact[n],SIGNS)},
                           copper=row['copper'],sha=row['sha'])
    summary = dict(controls=baseline,best_loss=best,examples=extremes,
        applications=len(exact),unique_copper=len(layout_ids),placements=len(placements),
        widths=sorted(widths),edits=edits,stacks=stacks,per_card=per_card,rejected=rejected,
        mean_reused_faces=sum(changes)/len(changes) if changes else None,
        full_points=sum(len(read(out/(n+'.cold'))['rows']) for n in search['names']),
        checked_points=repeated,matched_max_abs=errors,completed_max_abs=completed_errors,
        fronts=checks,attempts=search['attempts'],generations=search['generations'],
        verified=len(online),skipped=len(selected['witnesses']),
        worker_seconds=dict(stressed=stressed_s,completion=nominal,exhaustive=direct_s,
                            placement_routing=route_s,failed_attempts=retry_s),
        winner=winner,paired_solver_s=paired,
        order_stress_vs_full=ordering(fast,exact,combinations(exact,2)),
        order_matched_stress=ordering(fast,partial,combinations(exact,2)),
        order_mutations=ordering(fast,exact,parents),
        order_completed=ordering(online,exact,combinations(online,2)))
    ledger(out,summary,exact,fast)
    save(out/'audit.json',summary)
    return summary


if __name__=='__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--workers',type=int,default=3)
    args = parser.parse_args()
    replay(args.folder,args.workers)
    print(summarize(args.folder)['fronts'])
