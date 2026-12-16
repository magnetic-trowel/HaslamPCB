# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay the geometry ledger without trusting cached aggregate rankings."""
import csv
import json
from pathlib import Path
from adaptive65 import decide,observation
from geometry7 import POP,PORT_KEY,Design,digest,inspect
from rules6 import Limits,corner,aggregate
from optimize6 import frontier
from sweep6 import LINES


def summary(rows,vias):
    if [p['vin'] for p in rows]!=list(LINES):
        raise ValueError("incomplete line coverage")
    result = aggregate([corner(r,POP,Limits()) for r in rows],POP)
    result['objectives'][-1] += vias
    return observation(result)


def hull(samples):
    if len({tuple(sorted(s['checks'])) for s in samples})!=1:
        raise ValueError("contact change")
    lo,hi = [],[]
    for vals in zip(*(s['objectives'] for s in samples),strict=True):
        lo.append(min(vals))
        hi.append(max(vals))
    failed,crossing = [],[]
    for k in samples[0]['checks']:
        tests = [s['checks'][k] for s in samples]
        limit = tests[0][3]
        if min(t[1] for t in tests)>limit:
            failed.append(k)
        elif max(t[2] for t in tests)>limit:
            crossing.append(k)
    status = 'infeasible' if failed else 'unresolved' if crossing else 'feasible'
    return dict(lo=lo,hi=hi,status=status,failed=failed,crossing=crossing)


def rank(root):
    manifest = json.loads((root/'search.json').read_text())
    keys = manifest['ids']
    if not keys or len(set(keys))!=len(keys) or set(keys)!=set().union(*manifest['methods'].values()):
        raise ValueError("missing geometry trial")
    boxes,rows,seen = {},{},set()
    for k in keys:
        if not k.startswith('g') or not k[1:].isdigit():
            raise ValueError("invalid geometry id")
        path = root/(k+'.kicad_pcb')
        record = json.loads((root/(k+'.record')).read_text())
        e = record['evidence']
        drc = json.loads((root/(k+'.json')).read_text())
        design = Design(**e['design'])
        if (design.snap()!=design or design in seen or digest(path)!=e['digest']
                or inspect(path)!=e['vias'] or drc['unconnected_items']
                or any(v['severity']=='error' for v in drc['violations'])
                or tuple(tuple(tuple(p) for p in g) for g in e['ports'])!=PORT_KEY):
            raise ValueError("unqualified geometry")
        seen.add(design)
        stages = {}
        for tier,span in [('screen',.9),('full',.9),('fine',.65)]:
            r = record['screen'] if tier=='screen' else json.loads((root/(k+'.'+tier)).read_text())
            mode = 'composed' if tier=='screen' else 'monolithic'
            if (r['digest']!=e['digest'] or r['span']!=span or r['mode']!=mode
                    or r['full']!=(tier!='screen')):
                raise ValueError("stale tier")
            stages[tier] = summary(r['rows'],e['vias'])
            if tier=='fine':
                stages['fine_screen'] = summary(r['estimates'],e['vias'])
        boxes[k] = hull(list(stages.values()))
        rows[k] = dict(stages,design=e['design'],digest=e['digest'])
    membership = decide(boxes)
    fronts = {t:frontier({k:r[t] for k,r in rows.items()})
              for t in ('screen','full','fine_screen','fine')}
    return dict(membership,fronts=fronts,rows=rows,intervals=boxes,hardware_validated=False,
                status='provisional' if any(b['status']=='unresolved' for b in boxes.values())
                else 'finite_trials_only')


def table(path,result):
    with path.open('x',encoding='utf-8',newline='') as out:
        w = csv.writer(out,lineterminator='\n')
        w.writerow(['id','x_mm','width_mm','return_x_mm','route','C4_degrees','status',
                    'board_W','peak_C','pickup_ratio','cost','coarse_screen','coarse_full',
                    'fine_screen','fine_full','review','interior','sha256'])
        for k,r in result['rows'].items():
            d = r['design']
            w.writerow([k,d['x'],d['width'],d['via'],d['route'],d['angle'],r['fine']['status'],
                        *r['fine']['objectives'],*(int(k in f) for f in result['fronts'].values()),
                        int(k in result['review']),int(k in result['interior']),r['digest']])


if __name__=='__main__':
    import sys
    root = Path(sys.argv[1])
    result = rank(root)
    table(Path(sys.argv[2]),result)
    print(result['status'],result['fronts'],result['review'],result['interior'])
