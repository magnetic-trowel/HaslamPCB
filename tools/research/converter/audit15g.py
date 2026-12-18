# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent full-case aggregation, pair ordering and blind policy replay."""
from collections import Counter
from itertools import combinations
from pathlib import Path
import csv
import sys
import numpy as np
from kit13 import read,save,digest
from audit15 import vector
from audit14b import FIELDS,brute,ordering,SIGNS
from refine15g import decision,objectives
from catalog13 import require
from board15 import file_hash


def stats(x):
    x = list(x)
    if not x:
        return None
    require(np.isfinite(x).all(),'nonfinite comparison')
    return dict(n=len(x),median=float(np.median(x)),p95=float(np.percentile(x,95)),maximum=float(max(x)))


def replay(names,adaptive,direct,certify=False,workers=4):
    """Only reveal a reference after a promotion. Never reassess deferred boards."""
    known = {}
    actions = {}
    for i in range(0,len(names),workers):
        batch = {}
        for n in names[i:i+workers]:
            log = adaptive[n]
            seen = []
            for item in log.get('history',[]):
                seen.append(item)
                if decision(seen,known,certify=certify)[0]!='refine':
                    break
            action,by = decision(seen,known,exhausted=True,certify=certify)
            time = seen[-1]['elapsed'] if seen else log['seconds']
            if action=='defer':
                actions[n] = (action,by,len(seen),time)
                continue
            control = direct(n)
            if 'error' in control:
                actions[n] = ('unresolved',None,len(seen),time)
                continue
            stressed = [x for x in control['rows'] if x['stress']==1.25]
            point = (*vector(stressed),-min(x['efficiency'] for x in stressed))
            proof = next((k for k,v in known.items() if max(a-b for a,b in zip(v,point))<0),None)
            if proof:
                actions[n] = ('dominated',proof,len(seen),time)
            else:
                actions[n] = ('direct',None,len(seen),time)
                if not control['flags']:
                    batch[n] = objectives(control['metrics'])
        known.update(batch)
    return actions


def compare(approx,truth):
    report = {}
    for d in (2,3,4):
        a,b = set(brute(approx,d)),set(brute(truth,d))
        report[str(d)] = dict(reference=sorted(b),recovered=len(a&b),missed=sorted(b-a),extra=sorted(a-b))
    return report


def evaluate(out,ledger):
    batch = read(out/'batch.json')
    names = batch['names']
    boards = {n:read(out/(n+'.route')) for n in names}
    ac = {n:read(out/(n+'.ac')) for n in names}
    cold = {n:read(out/(n+'.cold')) for n in names}
    require(len(set(b['copper'] for b in boards.values()))==len(names),'duplicate')
    budgets = read(out/'budgets.json')
    for n,r in boards.items():
        require(r['sha']==ac[n]['sha']==cold[n]['sha']==file_hash(out/(n+'.kicad_pcb')),'stale layout')
        if 'rows' in cold[n]:
            require(cold[n]['faces']==budgets[n]['faces'],'independent mesh mismatch')
        expected = {(v,s) for v in r['model']['lines'] for s in (1.,1.25)}
        for log in (ac[n],cold[n]):
            if 'error' not in log:
                rows = log['rows']
                require(len(rows)==len(expected) and {(x['vin'],x['stress']) for x in rows}==expected,'case gap')
    truth = {n:vector(c['rows']) for n,c in cold.items() if 'rows' in c}
    eligible = {n:v for n,v in truth.items() if not cold[n]['flags']}
    common = [n for n in truth if 'rows' in ac[n]]
    pairs = [(n,boards[n]['parent']) for n in common if boards[n]['parent'] in common]
    def point(step):
        return tuple(s*step['metrics'][k] for k,s in zip(FIELDS,SIGNS))
    histories = {n:ac[n]['history'] for n in common}
    def level(j):
        return {n:point(h[j]) for n,h in histories.items() if len(h)>j}
    def errors(x,y):
        return {k:stats(abs(v[j]-y[n][j]) for n,v in x.items()) for j,k in enumerate(FIELDS)}
    stages = {}
    for i in range(3):
        x = level(i)
        stages[str(i)] = dict(count=len(x),errors=errors(x,truth),
            step=errors(x,level(i-1)) if i else None,
            faces=stats(histories[n][i]['faces'] for n in x),
            estimate_bytes=stats(histories[n][i]['estimate'] for n in x),
            direction=ordering(x,truth,combinations(x,2)),
            edits=ordering(x,truth,[(a,b) for a,b in pairs if a in x and b in x]),
            fronts=compare(x,truth))
    final = {n:vector(ac[n]['rows']) for n in common}
    op_final = {n:v for n,v in final.items() if n in eligible}
    def worst(axis):
        n = max(final,key=lambda k:abs(final[k][axis]-truth[k][axis]))
        return dict(name=n,flags=cold[n]['flags'],reference=truth[n][axis],adaptive=final[n][axis])
    reports = {}
    for label,certify in [('explore',False),('certify',True)]:
        selected = replay(names,ac,cold.__getitem__,certify)
        verified = {n:v for n,v in truth.items() if selected[n][0]=='direct'}
        op = {n:v for n,v in verified.items() if n in eligible}
        invalid = []
        for n,(action,by,_,_) in selected.items():
            if by and n in truth and not (by in op and all(a<b for a,b in zip(truth[by],truth[n]))
                    and cold[by]['metrics']['efficiency']>cold[n]['metrics']['efficiency']):
                invalid.append(n)
        reports[label] = dict(actions=Counter(x[0] for x in selected.values()),
            levels=Counter(str(x[2]) for x in selected.values()),failed_witnesses=invalid,
            adaptive_worker_s=sum(x[3] for x in selected.values()),
            full_recheck_upper_worker_s=sum(cold[n]['seconds'] for n,x in selected.items() if x[0]!='defer'),
            all=compare(verified,truth),operating=compare(op,eligible))
        require(not invalid,'failed pruning witness '+label)
        if not certify:
            exploratory = selected
    checks = []
    for n in common:
        d = {(x['vin'],x['stress'],x.get('current_A')):x for x in cold[n]['rows']}
        checks.extend((x,d[x['vin'],x['stress'],x.get('current_A')]) for x in ac[n]['rows'])
    def memory(n):
        # Include the previous dense kernel only when it fits alongside
        # the new allocation. Interactions.stage evicts it otherwise.
        stored = peak = 0
        for step in histories[n]:
            current = step['estimate']
            if current+stored<=4<<30:
                current += stored
            peak = max(current,peak)
            stored = step['cache_bytes']
        return peak
    complete = level(2)
    level0,level1 = level(0),level(1)
    def group(names):
        return dict(count=len(names),ac_bytes=stats(memory(n) for n in names),
            cold_bytes=stats(budgets[n]['bytes'] for n in names),
            allocation_ratio=stats(memory(n)/budgets[n]['bytes'] for n in names),
            ac_s=sum(ac[n]['seconds'] for n in names),cold_s=sum(cold[n]['seconds'] for n in names))

    updates = [x for h in histories.values() for x in h[1:]]
    with ledger.open('w',newline='',encoding='utf8') as f:
        w = csv.writer(f,lineterminator='\n')
        w.writerow(['name','parent','copper','stack','width_mm','fill_mm2','extension_mm','cold_error',
                    'ac_error','flags','action','witness','levels','cold_s','ac_s','cold_faces','ac_faces',
                    *[p+k for p in ('cold_','ac_') for k in FIELDS]])
        for n,b in boards.items():
            c,a = cold[n],ac[n]
            w.writerow([n,b['parent'],b['copper'],b['stack'],b['width'],b['fills_mm2'],b.get('spread_mm'),
                        c.get('error'),a.get('error'),' | '.join(c.get('flags',[])),*exploratory[n][:3],
                        c['seconds'],a['seconds'],c.get('faces'),a['history'][-1]['faces'] if 'history' in a else None,
                        *[m.get(k) for m in (c.get('metrics',{}),a['history'][-1]['metrics'] if n in histories else {}) for k in FIELDS]])
    return dict(memory_time=dict(all=group(common),
                parents=group([n for n in common if not boards[n]['parent']]),
                spread=group([n for n in common if boards[n]['parent']]),
                large=group([n for n in common if boards[n].get('spread_mm',0)>=24])),
        attempts=batch['attempts'],unique=len(names),models=len(set(digest(b['model']) for b in boards.values())),
        positions=len(set(digest(b['pos']) for b in boards.values())),stacks=Counter(b['stack'] for b in boards.values()),
        widths=sorted(set(b['width'] for b in boards.values())),
        spread=Counter(str(b.get('spread_mm')) for b in boards.values()),
        solved=len(truth),operating=len(eligible),matched=len(common),edits=len(pairs),
        failures=Counter(str((cold[n].get('error'),ac[n].get('error'))) for n in names),
        cases=len(checks),mode_changes=sum(x['mode']!=y['mode'] for x,y in checks),
        case_errors={k:stats(abs(x[k]-y[k]) for x,y in checks) for k in (*FIELDS,'copper_W','efficiency','ac_increment_W')},
        stages=stages,policy=reports,final=compare(final,truth),
        eligible_errors=errors(op_final,truth),worst_temperature=worst(2),
        improves={k:sum(abs(v[j]-truth[n][j])<abs(level0[n][j]-truth[n][j]) for n,v in complete.items())
                  for j,k in enumerate(FIELDS)},
        step_coverage={k:sum(abs(v[j]-truth[n][j])<=abs(v[j]-level1[n][j]) for n,v in complete.items())
                       for j,k in enumerate(FIELDS)},
        direction=ordering(final,truth,combinations(common,2)),edit_direction=ordering(final,truth,pairs),
        steps_contract={k:sum(abs(v[j]-level1[n][j])<abs(level1[n][j]-level0[n][j]) for n,v in complete.items())
                        for j,k in enumerate(FIELDS)},
        cache_hits=sum(x['reused'] for x in updates)/sum(x['pairs'] for x in updates),
        seconds={mode:stats(log[n]['seconds'] for n in common) for mode,log in [('ac',ac),('cold',cold)]},
        cold_worker_s=sum(x['seconds'] for x in cold.values()),ac_worker_s=sum(x['seconds'] for x in ac.values()),
        faces_ratio=stats(histories[n][-1]['faces']/cold[n]['faces'] for n in common),
        broad_ratio=stats(histories[n][-1]['faces']/cold[n]['faces'] for n in common if boards[n].get('spread_mm',0)>=24))


def verify_selection(out):
    """Compare real forward-order verification with the reverse-order control."""
    batch = read(out/'batch.json')
    names = batch['names']
    schedule = read(out/'selection.json')
    require(schedule['order']==digest(names) and list(schedule['results'])==names,'incomplete run')
    live = schedule['results']
    ac = {n:read(out/(n+'.ac')) for n in names}
    cold = {n:read(out/(n+'.cold')) for n in names}
    expected = replay(names,ac,cold.__getitem__,schedule['certify'],schedule.get('batch_size',schedule['workers']))
    direct = {}
    truth = {n:vector(c['rows']) for n,c in cold.items() if 'rows' in c}
    for n,x in live.items():
        require(x['sha']==ac[n]['sha']==cold[n]['sha']==file_hash(out/(n+'.kicad_pcb')),'stale selection')
        if x['action']=='direct':
            direct[n] = tuple(x['metrics'][k]*s for k,s in zip(FIELDS,SIGNS))
    report = dict(forward_actions=Counter(x['action'] for x in live.values()),
        decision_mismatch=[n for n,x in live.items() if (x['action'],x.get('by'),x['levels'])!=expected[n][:3]],
        flag_mismatch=[n for n in direct if live[n]['flags']!=cold[n].get('flags')],
        seconds=schedule['elapsed'],workers=schedule['workers'],
        screen_worker_s=sum(x['adaptive_s'] for x in live.values()),
        verification_worker_s=sum(x['seconds'] for x in live.values()),
        max_errors={k:max(abs(direct[n][j]-truth[n][j]) for n in direct if n in truth)
                    for j,k in enumerate(FIELDS)},
        all=compare(direct,truth),
        operating=compare({n:v for n,v in direct.items() if not live[n]['flags']},
                          {n:v for n,v in truth.items() if not cold[n]['flags']}))
    save(out/'verified.json',report)
    require(not report['decision_mismatch'] and not report['flag_mismatch'],'selection mismatch')
    return report


if __name__=='__main__':
    out = Path(sys.argv[1])
    if '--selection' in sys.argv:
        verify_selection(out)
    else:
        save(out/'audit.json',evaluate(out,out/'ledger.csv'))
