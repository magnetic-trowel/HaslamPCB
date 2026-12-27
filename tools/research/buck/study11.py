# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Re-rank archived electrical evidence under an explicit production profile."""
import csv
import json
import sys
from dataclasses import asdict,replace
from pathlib import Path
from itertools import product
from time import perf_counter
from catalog9b import records
from corners11 import jobs,digest,Choice,build
from process11 import measure,envelope,margins
from robust11 import select

POWER = dict(loss_W='min',ripple_V='min')
VIEWS = dict(power=POWER,production=dict(POWER,partial_USD='min',headroom_A='max',edge='max',hole_space='max'),
             loop=dict(POWER,phase_deg='max',gain_dB='max'))


def load_results(out,discrete,integrated,reference=False):
    rows,times,paths,prior = {},{}, {},{}
    for path,sha,stack,d in jobs(discrete,integrated):
        board = path.stem
        data = json.loads((out/(board+('.ref' if reference else '.run'))).read_text())
        if (board in paths or data['board']!=board or data['sha']!=digest(path) or sha!=data['sha']
                or data['base']!=asdict(d) or data['stack']!=stack or data['reference']!=reference):
            raise ValueError('stale board '+board)
        paths[board] = path
        times[board] = data['seconds']
        expected = [d] if d.integrated else [replace(d,series=s,shunt=c)
                                              for s,c in product((820,1000,1200),(68,100))]
        if not d.integrated:
            pair = json.loads((discrete/(board.split('-')[0]+'.json')).read_text())['pair']
            control = next(p for p in pair if p['id']==board)['full']['rows']
            for old in control:
                prior[board+'/'+Choice(**old['choice']).key] = old
        for q,r in zip(expected,data['rows'],strict=True):
            if q.key!=r['key'] or asdict(q)!=r['choice'] or r['cases']!=297:
                raise ValueError('incomplete sweep')
            rows[board+'/'+q.key] = dict(r,board=board,sha=sha)
    return rows,times,paths,prior


def fabrication(paths,variation=None,requirements=None):
    result = {}
    for board,path in paths.items():
        raw = measure(path)
        v = envelope(raw,**(variation or {}))
        slack = margins(v,requirements or {})
        result[board] = dict(raw=raw,values=v,slack=slack)
    return result


def values(rows,process,mode):
    result = {}
    for key,r in rows.items():
        sourcing = records(build(Choice(**r['choice'])))
        if sourcing['partial_USD']!=r['partial_USD']:
            raise ValueError('changed catalog')
        p = process[r['board']]
        result[key] = dict(r[mode]['metrics'],**p['values'],partial_USD=r['partial_USD'],
                           divider_low_V=min(r['divider_V']),divider_high_V=max(r['divider_V']),
                           missing_paste=len(p['raw']['missing_paste']),unselected=sourcing['unselected'],
                           shortages=len(sourcing['shortage']),stock_unknown=len(sourcing['stock_unknown']))
    return result


def rank(rows,process,*,objectives,minimum=None,maximum=None,mode='robust'):
    failures = {k:r['reasons'] for k,r in rows.items()}
    v = values(rows,process,mode)
    low = dict(minimum or {})
    for k,r in rows.items():
        for name,x in process[r['board']]['slack'].items():
            v[k]['slack_'+name] = x
            low['slack_'+name] = 0
    return select(v,objectives,minimum=low,maximum=maximum,failures=failures)


def export(out,rows,process,views):
    v = values(rows,process,'robust')
    fields = sorted(set().union(*(x.keys() for x in v.values())))
    metrics = ('loss_W','ripple_V','headroom_A','phase_deg')
    with (out/'buck-m11.csv').open('w',newline='') as f:
        w = csv.writer(f,lineterminator='\n')
        w.writerow(['id','board_sha256','release','violations','fronts',*fields,
                    *[mode+'_'+k for mode in ('nominal','paired','driver') for k in metrics]])
        for key,r in rows.items():
            w.writerow([key,r['sha'],False,'|'.join(r['reasons']),
                        '|'.join(name for name,x in views.items() if key in x['front']),
                        *[v[key].get(k) for k in fields],
                        *[r[m]['metrics'].get(k) for m in ('nominal','paired') for k in metrics],
                        *['/'.join(map(str,r['robust']['drivers'].get(k,()))) for k in metrics]])


def study(out,discrete,integrated,profile=None):
    rows,times,paths,_ = load_results(out,discrete,integrated)
    start = perf_counter()
    params = dict(profile or {})
    process = fabrication(paths,params.pop('variation',None),params.pop('requirements',None))
    measured = perf_counter()
    views = {k:rank(rows,process,objectives=v) for k,v in VIEWS.items()}
    if profile is not None:
        if set(params)-{'objectives','minimum','maximum'}:
            raise ValueError('unknown profile field')
        views['custom'] = rank(rows,process,**params)
    report = dict(process=process,profile=profile,views=views,release=False,
                  measurement_s=measured-start,ranking_s=perf_counter()-measured,solver_s=sum(times.values()))
    print({k:len(v['front']) for k,v in views.items()},report['measurement_s'],report['ranking_s'])
    (out/'study.json').write_text(json.dumps(report,allow_nan=False))
    export(out,rows,process,views)


if __name__=='__main__':
    study(*map(Path,sys.argv[1:4]),json.loads(Path(sys.argv[4]).read_text()) if len(sys.argv)>4 else None)
