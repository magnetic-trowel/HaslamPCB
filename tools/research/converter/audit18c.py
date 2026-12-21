# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Cold comparison, all-pairs dominance, field convergence and independent SPICE decks."""
from pathlib import Path
from time import perf_counter
from concurrent.futures import ProcessPoolExecutor
from collections import Counter
import sys
import numpy as np
from study16d import timed
from layout14 import file_hash
from report17 import ranking
from kit13 import read,save,digest
from catalog13 import require
import assembly18c as geom
import buck18c as buck
import power18c as fly


def check_one(task):
    base,name,config,key,b,spice,fine = task
    path = base/b['board']
    layout = b['layout']
    require(file_hash(path)==layout['sha'],'changed board')
    small = name=='cell'
    part = b.get('part')
    if not small:
        job = config['job']
        ds = config['options'][b['key']]
        count = ds[0]['units']
        p = geom.components(count,job['request']['vout_V'],ds[0]['winding']['construction'])
        geom.validate(path,p,b['host'],b['gap'])
    def solve(direct,refine=False):
        start = perf_counter()
        if small:
            f = buck.field(path,direct,buck.drives(part),span=.9 if refine else 1.2)
        else:
            f = geom.field(path,job['model'],count,direct,span=.95 if refine else 1.6)
        built = perf_counter()
        if small:
            m,rows = buck.evaluate(config['spec'],part,b['top_ohm'],layout,f)
            z = {key:dict(metrics=m,rows=rows)}
        else:
            z = {key+':'+k:y for k,y in fly.evaluate_board(job,ds,layout,f,direct).items() if 'metrics' in y}
        end = perf_counter()
        return z,f,dict(field_s=built-start,score_s=end-built)
    fast,g,t0 = solve(False)
    full,f,t1 = solve(True)
    saved = {key:b} if small else {key+':'+i:y for i,y in b['alternatives'].items() if 'metrics' in y}
    require(fast.keys()==full.keys()==saved.keys(),'eligibility changed')
    report = dict(tag=key,fast=t0,direct=t1,spice=[],mesh={},part=part,
                  share_error=0 if small else float(max(abs(g['weights']-f['weights']))),
                  metrics={k:x['metrics'] for k,x in full.items()})
    for k,x in fast.items():
        for a,v in x['metrics'].items():
            require(np.isclose(v,saved[k]['metrics'][a],atol=1e-12,rtol=1e-8),'nonrepeatable score')
    if fine:
        try:
            refined,f2,_ = solve(True,True)
            axis = 'loss_W' if small else 'cycle_loss_W'
            report['mesh'] = {k:refined[k]['metrics'][axis]-x['metrics'][axis] for k,x in full.items() if k in refined}
            if not small:
                report['share_change'] = float(max(abs(f2['weights']-f['weights'])))
            report['removed'] = sorted(set(full)-set(refined))
        except (ValueError,ArithmeticError,MemoryError) as exc:
            report['mesh_issue'] = str(exc)[:100]
    if spice and full:
        if small:
            from cellcheck18b import verify
            for row in full[key]['rows']:
                report['spice'].append(verify(row))
        else:
            from spice18 import verify
            tag = min(full,key=lambda k:full[k]['metrics']['cycle_loss_W'])
            d = ds[int(tag.split(':')[1])]
            rows = full[tag]['rows']
            for row in (rows[1],rows[-2]):
                verdict = verify(job['model'],d,row,job['request']['vout_V'],768,f['R'])
                report['spice'].append(dict(mode=row['mode'],**verdict['relative']))
    return report


def study(root,name,workers):
    base = root/name
    summary = read(base/'summary.json')
    config,ledger = read(base/'input.json'),read(base/'ledger.json')
    small = name=='cell'
    axes = buck.AXES_C if small else fly.OBJECTIVES
    keys = sorted([k for k,b in ledger.items() if 'layout' in b],key=lambda k:digest([name,k]))
    require(summary['front'],'empty frontier')
    leaders = {k.split(':')[0] for k in summary['front'][:5]}
    probes = {k for i,k in enumerate(keys) if i%12==0}|leaders
    tasks = [(base,name,config,k,ledger[k],k in probes or (not small and i%4==0),
              i<4 or k in leaders) for i,k in enumerate(keys)]
    directory = base/'direct'
    directory.mkdir(exist_ok=True)
    fingerprint = digest([config,summary,ledger])
    stamp = directory/'stamp.json'
    if stamp.exists():
        require(read(stamp)==fingerprint,'different input')
    save(stamp,fingerprint)
    todo = [t for t in tasks if not (directory/(t[3]+'.json')).exists()]
    def work():
        with ProcessPoolExecutor(workers) as pool:
            for i,r in enumerate(pool.map(check_one,todo)):
                save(directory/(r['tag']+'.json'),r)
                if i%20==0:
                    print(name,i,len(todo),flush=True)
    _,clock = timed(work)
    raw = [read(directory/(k+'.json')) for k in keys]
    left,right = {},{}
    states = []
    for x in raw:
        b = ledger[x['tag']]
        states.extend(x['spice'])
        for k,m in x['metrics'].items():
            if small:
                if b['part'] not in config['decision']['candidates'] or m['margin_V']<0:
                    continue
                ref = b['metrics']
            else:
                ref = b['alternatives'][k.split(':')[1]]['metrics']
            left[k] = [ref[a] for a in axes]
            right[k] = [m[a] for a in axes]
    compare = ranking(left,right)
    # No optimizer pruning code in the reference membership test.
    a = np.asarray(list(right.values()))
    front = {k for k,v in right.items() if not ((a<=v).all(1)&(a<v).any(1)).any()}
    guard = [ledger[k]['layout']['quality'] for k in keys]
    z = dict(search=read(base/'clock.json'),clock=clock,cached=len(tasks)-len(todo),
        distinct=len({ledger[k]['layout']['copper'] for k in keys}),routed=len(keys),
        eligible=len(right),fast_front=len(summary['front']),full_front=len(front),
        hits=len(front.intersection(summary['front'])),comparison=compare,
        axes=axes,max_error={s:max(abs(left[k][i]-right[k][i]) for k in right) for i,s in enumerate(axes)},
        timings={kind:{q:sum(x[kind][q] for x in raw) for q in ('field_s','score_s')} for kind in ('fast','direct')},
        spice_modes=Counter(x['mode'] for x in states),
        spice_max={k:max(x[k] for x in states) for k in states[0] if k!='mode'},
        share_error=max(x['share_error'] for x in raw),
        share_change=max(x.get('share_change',0.) for x in raw),
        mesh_issues=[x['mesh_issue'] for x in raw if 'mesh_issue' in x],
        mesh_removed=[k for x in raw for k in x.get('removed',[])],
        mesh={k:v for x in raw for k,v in x['mesh'].items()},
        winners=summary['front'][:5],failures=summary['failures'],
        pours=sum(x['plane_mm2']>0 for x in guard),wide=sum(x['wide_mm']>.2 for x in guard),
        neck_fraction=sum(x['neck_mm'] for x in guard)/sum(x['length_mm'] for x in guard))
    save(base/'checks.json',z)
    print(name,z['eligible'],len(front),z['hits'],z['spice_max'],flush=True)


if __name__=='__main__':
    for name in sys.argv[3:]:
        study(Path(sys.argv[1]),name,int(sys.argv[2]))
