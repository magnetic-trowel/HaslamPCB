# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent finite-grid verification of adaptive electrothermal ranking."""
from itertools import combinations
from pathlib import Path
from dataclasses import asdict
import csv
import json
import sys
import numpy as np
from adaptfab11 import samples,jobs,digest,write,options
from optimize11 import points,envelope,VIEWS,DIRECTIONS
from decide11 import resolve,project
from check11 import brute
from auditfab11 import extreme,signs
from replay11 import read


def unpack(data,q,method):
    result = {}
    for i,block in enumerate(data):
        for r in block[method]['points']:
            key = (i,r['card'],r['vin'])
            if key in result:
                raise ValueError('repeated case')
            result[key] = dict(r,**r['loops'].get(q.key,{}))
    return result


def independent(data,q):
    result = unpack(data,q,'reference')
    failures = set()
    for r in result.values():
        failures.update(r['reasons'])
        if not q.integrated:
            if r['crossings']!=1:
                failures.add('multiple crossings')
            if r['phase_deg']<=0 or (r['gain_dB'] is not None and r['gain_dB']<=0):
                failures.add('nonpositive margin')
    return dict(metrics=extreme({k:{x:y for x,y in r.items() if x in DIRECTIONS}
                                 for k,r in result.items()}),reasons=sorted(failures))


def collect(out,boards,processes,cards):
    modes = ('coarse','adaptive','reference')
    records = {m:{} for m in modes}
    errors = {k:[] for k in DIRECTIONS}
    direction = {k:[] for k in DIRECTIONS}
    timings,nodes,hashes = {},[],{}
    balance,residual = [],[]
    for path,sha,_,d in boards:
        name = path.stem
        if name in hashes or digest(path)!=sha:
            raise ValueError('board mismatch')
        hashes[name] = sha
        data = [read(out/f'{name}.{i}.scan') for i in range(len(processes))]
        timings[name] = {m:sum(b[m]['seconds'] for b in data) for m in modes}
        timings[name]['common'] = sum(b['common'] for b in data)
        for i,b in enumerate(data):
            if (b['board']!=name or b['sha']!=sha or b['choice']!=asdict(d) or
                    b['index']!=i or b['process']!=asdict(processes[i]) or b['pitch']!=.6 or b['fraction']!=.9 or
                    b['cards']!=json.loads(json.dumps([asdict(c) for c in cards]))):
                raise ValueError('stale study '+name)
            nodes.append([b[m]['nodes'] for m in modes])
            for m in modes:
                for r in points(b,d,m,cards):
                    balance.append(r['balance_W'])
                    residual.append(r['residual_K'])
        for q in options(d):
            key = name+'/'+q.key
            raw = [unpack(data,q,m) for m in modes]
            for m,values in zip(modes[:2],raw[:2]):
                records[m][key] = envelope([(k[0],r) for k,r in values.items()],q)
            records['reference'][key] = independent(data,q)
            for case,ref in raw[-1].items():
                i,label,vin = case
                for axis in DIRECTIONS:
                    if ref.get(axis) is None:
                        continue
                    vals = [x[case][axis] for x in raw]
                    errors[axis].append([abs(v-vals[-1]) for v in vals[:2]])
                    for j in [(0,label,vin),(i,cards[0].label,vin)]:
                        if case!=j and raw[-1][j][axis] is not None:
                            direction[axis].append((vals[1]-raw[1][j][axis],vals[-1]-raw[-1][j][axis]))
    if not nodes:
        raise ValueError('no samples')
    summary = {}
    for k,a in errors.items():
        if not a:
            continue
        e = np.asarray(a)
        summary[k] = dict(max=e.max(0).tolist(),mean=e.mean(0).tolist(),
                          p95=np.percentile(e,95,axis=0).tolist(),improved=int((e[:,1]<e[:,0]).sum()),
                          comparisons=len(e),direction=signs(direction[k]))
    return records,dict(hashes=hashes,nodes=np.mean(nodes,0).tolist(),balance=max(balance),
                        residual=max(residual),errors=summary,timings=timings)


def compare_fronts(rows,views,report):
    truth = rows['reference']
    eligible = {k:r['metrics'] for k,r in truth.items() if not r['reasons']}
    def verify(board):
        return {k:r for k,r in truth.items() if k.split('/')[0]==board}
    checked,todo = resolve(rows['coarse'],rows['adaptive'],views,verify)
    rows['checked'] = checked
    pilots = ['p00-0','p07-1','i00-000-0','i00-003-1']
    pilot,plan = resolve(rows['coarse'],rows['adaptive'],views,verify,pilots=pilots)
    rows['pilot'] = pilot
    report['pilot_review'] = sorted(set().union(*plan.values()))
    report['pilots'] = pilots
    report['views'] = {}
    for name,axes in views.items():
        expected = brute(eligible,axes)
        entry = dict(reference=sorted(expected),review=todo[name])
        for mode,r in rows.items():
            if mode=='reference':
                continue
            actual = set(project(r,axes)['front'])
            entry[mode] = dict(missed=sorted(expected-actual),extra=sorted(actual-expected))
        report['views'][name] = entry
    report['direction'] = {}
    report['feasibility'] = {}
    for m,results in rows.items():
        if m=='reference':
            continue
        report['feasibility'][m] = sum(v['reasons']!=truth[k]['reasons'] for k,v in results.items())
        report['direction'][m] = {}
        for axis in DIRECTIONS:
            ids = [k for k,r in truth.items() if r['metrics'].get(axis) is not None]
            a,b = [{k:r[k]['metrics'][axis] for k in ids} for r in (results,truth)]
            report['direction'][m][axis] = signs([(a[i]-a[j],b[i]-b[j]) for i,j in combinations(ids,2)])
    report['review'] = sorted(set().union(*todo.values()))


def export(out,rows,report):
    views = report['views']
    with (out/'buck-m11-adaptive.csv').open('w',newline='') as f:
        w = csv.writer(f,lineterminator='\n')
        w.writerow(['id','board_sha256','release','reference_views','reviewed','pilot_reviewed','reasons',
                    *[m+'_'+k for m in rows for k in ('loss_W','ripple_V','max_C','headroom_A','phase_deg')],
                    'adaptive_temperature_driver'])
        for key,r in rows['reference'].items():
            name = key.split('/')[0]
            w.writerow([key,report['hashes'][name],False,
                        '|'.join(k for k,v in views.items() if key in v['reference']),
                        name in report['review'],name in report['pilot_review'],'|'.join(r['reasons']),
                        *[s[key]['metrics'].get(k) for s in rows.values()
                          for k in ('loss_W','ripple_V','max_C','headroom_A','phase_deg')],
                        '/'.join(map(str,rows['adaptive'][key]['drivers']['max_C']))])
    write(out/'audit.json',report)


def audit(out,boards):
    rows,report = collect(out,boards,*samples())
    compare_fronts(rows,VIEWS,report)
    export(out,rows,report)
    print(len(rows['reference']),len(report['review']),report['nodes'])
    for k,v in report['views'].items():
        print(k,len(v['reference']),len(v['review']),[(len(v[m]['missed']),len(v[m]['extra']))
                          for m in ('coarse','adaptive','checked','pilot')])
    print(report['errors']['max_C'],report['direction']['adaptive'])
    if any(v[m]['missed'] or v[m]['extra'] for v in report['views'].values() for m in ('checked','pilot')):
        raise ValueError('unresolved Pareto mismatch')


if __name__=='__main__':
    out,discrete,integrated = map(Path,sys.argv[1:4])
    audit(out,jobs(discrete,integrated))
