# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Rebuild each circuit on its own board. No shared fields, pruning or pilot ranking."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from pathlib import Path
from time import perf_counter
import sys
from math import isfinite
from joint16 import read,save,digest,network,extract,simulate,diagnostics,export,file_hash,require,DEFAULT
from audit14b import brute,ordering
from audit15 import vector


def independent(job,*,capture=None,thermal=False):
    out,key = job
    record = read(out/(key+'.json'))
    base = read(out/(record['layout']+'.route'))
    m = record['model']
    require(m in read(out/'input.json')['options'] and network(m)==record['compensation'],'stale model')
    board = export(out,key)
    path = out/board['board']
    t = perf_counter()
    try:
        if 'strategy' in base:
            from recover16e import checked
            f = checked(path,m,density=capture is not None)
        else:
            f = extract(path,m,True,repair_seams=True)
        require(f['modes']==f['cycles'],'reduced control')
        if capture is not None:
            f.update(record_ports=True,record_moment=True)
            if thermal or (out.parent/'thermal-ports').exists():
                f['capture_heat'] = []
        rows = simulate(dict(m,lines=m['lines'][::-1]),f,[1.,1.25],True,retry_transition=True)
        if capture is not None:
            if 'capture_heat' in f:
                from boundary16q import snapshot
                snapshot(out,key,record,f,rows)
            capture.append(f)
        seconds = perf_counter()-t
        flags = diagnostics(m,rows,refinement=2)['flags']
        data = dict(values=vector(rows),flags=flags,seconds=seconds,field_s=f['field_s']+f['thermal_s'],
                    cases=len(rows),rows=rows)
    except (ValueError,ArithmeticError,MemoryError) as exc:
        data = dict(error=str(exc),seconds=perf_counter()-t)
    require(file_hash(path)==board['sha'] and base['copper']==board['copper'],'changed board')
    save(out/(key+'.cold'),dict(data,sha=board['sha']))
    data.pop('rows',None)
    return key,data


def audit(out,workers):
    result = read(out/'joint.json')
    ledger = read(out/'ledger.json')
    records = result['records']
    require(tuple(result['axes'])==DEFAULT,'audit expects default objectives')
    with ProcessPoolExecutor(workers) as pool:
        controls = dict(pool.map(independent,[(out,k) for k in records]))
    valid = {k:c['values'] for k,c in controls.items() if 'values' in c and not c['flags']}
    front = brute(valid,4)
    expected = set(result['ranked'])
    tested = {k:(v['metrics']['loss_W'],v['metrics']['ripple_V'],v['metrics']['max_C'],-v['metrics']['headroom_A'])
              for k,v in records.items() if v['status']=='verified'}
    common = sorted(set(valid)&set(tested))
    broken = []
    for k,r in records.items():
        by = r.get('by') or r.get('audit_of')
        if by and k in valid:
            if by not in valid or not all(x<=y for x,y in zip(valid[by],valid[k])) or valid[by]==valid[k]:
                broken.append(k)
    errors = {a:max((abs(tested[k][j]-valid[k][j]) for k in common),default=None) for j,a in enumerate(DEFAULT)}
    case_errors = dict.fromkeys(DEFAULT,0. if common else None)
    for k in common:
        data = read(out/(k+'.json'))
        lookup = {(x['vin'],x['stress'],x.get('current_A')):x for x in read(out/(k+'.cold'))['rows']}
        require(len(lookup)==len(data['rows'])==2*(len(data['model']['lines'])+len(data['model'].get('load_cases',[]))),'missing cases')
        for x in data['rows']:
            y = lookup[x['vin'],x['stress'],x.get('current_A')]
            for a in DEFAULT:
                error = abs(x[a]-y[a])
                require(isfinite(error),'nonfinite comparison')
                case_errors[a] = max(case_errors[a],error)
    header = read(out/'input.json')
    pilots = read(out/'pilots.json')
    require(common,'no matched operating candidates')
    require(set(front)==set(result['front']) and not broken and not expected-set(valid) and
            all(k in expected or records[k].get('by') for k in valid),'joint audit disagreement')
    return dict(spec=header['spec'],seed=header['seed'],layout_ledger=ledger,policy=read(out/'policy.json'),
                pilots={digest(m):dict(kind=m['kind'],fs=m['fs'],C=m['C'],L=m['L'],status=pilots[digest(m)]['status'])
                        for m in header['options']},
                sampled_checks=[k for k,x in records.items() if x.get('audit_of')],
                layouts=Counter(x['status'] for x in ledger.values()),
                circuits=Counter(r['status'] for r in records.values()),untested=len(result['untested_models']),
                families=Counter(r['model']['kind'] for r in records.values()),
                operating=Counter(records[k]['model']['kind'] for k in valid),
                styles=Counter(r['style'] for r in ledger.values() if 'style' in r),
                descendants=sum(r['parent'] is not None for r in ledger.values()),
                cases=sum(x.get('cases',0) for x in controls.values()),valid=len(valid),
                cold_solves=len(controls),common=len(common),cold_front=front,reported=result['front'],
                missed=sorted(set(front)-set(result['front'])),extra=sorted(set(result['front'])-set(front)),
                bad_witnesses=broken,unexpected_invalid=sorted(expected-set(valid)),
                unaccounted_valid=sorted(k for k in valid if k not in expected and not records[k].get('by')),
                max_errors=errors,max_corner_errors=case_errors,
                directions=ordering(tested,valid,combinations(common,2)),
                search_wall_s=result['seconds'],shared_worker_s=sum(x.get('seconds',0.) for x in ledger.values()),
                independent_worker_s=sum(c['seconds'] for c in controls.values()),
                saved_boards={k:dict(layout=v['layout'],status=v['status'],by=v.get('by'),
                                    metrics=v.get('metrics'),cold=controls[k]) for k,v in records.items()})


if __name__=='__main__':
    root = Path(sys.argv[1])
    for rail in sys.argv[3:]:
        report = audit(root/rail,int(sys.argv[2]))
        save(root/rail/'audit.json',report)
        print(rail,report['circuits'],report['missed'],report['extra'],flush=True)
