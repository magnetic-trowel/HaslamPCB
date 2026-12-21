# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Matched EPQ7 assignments, with both windings series-connected."""
from pathlib import Path
from subprocess import TimeoutExpired
from concurrent.futures import ProcessPoolExecutor
from sys import argv
from fly18d import LT,TI
from assembly18c import route,require
from power18c import evaluate_board,OBJECTIVES
from study16d import timed
from kit13 import read,save
from pareto10 import prune
from magnet18d import parts,field,variants,limit
from layout14 import file_hash


def solve(base,b,plan,ti,direct=False,only=None):
    path = base/b['board']
    require(file_hash(path)==b['layout']['sha'],'changed copper')
    j = next(iter(plan['jobs'].values()))
    n = b['units']
    f = field(path,j['model'],n,ti,0 if plan.get('ep') else b['series'],direct)
    from score18 import Project
    projection = Project(f,direct)
    result = {}
    for tag,x in plan['choices'].items():
        if only and tag!=only:
            continue
        d,part = x['design'],x['part']
        if d['units']!=n:
            continue
        y = evaluate_board(plan['jobs'][part],[d],b['layout'],f,direct,projection=projection)['0']
        if 'metrics' in y:
            # Stress the shared core-loss prior and the assumed sleep transition.
            duty = plan['jobs'][part]['request']['profile']
            rows = {(r['vin_V'],r['power_W']):r for r in y['rows']}
            def upper(r):
                return r['loss_W']+r['core_W']+max(0.,r['saved_bias_W'])
            y['metrics']['stress_loss_W'] = max(sum(x['fraction']*upper(rows[v,x['power_W']])
                for x in duty) for v in {key[0] for key in rows})
            y['peak_margin_A'] = limit(part)-max(z['peak_A'] for z in y['rows'])
            if max(z['frequency_Hz'] for z in y['rows'])>d['winding'].get('max_Hz',300000):
                y = dict(reason='magnetic frequency')
            elif plan.get('ep') and max(z['peak_A'] for z in y['rows'])>2.:
                y = dict(reason='primary evidence range')
            elif y['peak_margin_A']<0:
                y = dict(reason='insufficient guaranteed peak current')
        if only:
            return y,f
        y.pop('rows',None)
        result[tag] = y
    return result


def work(task):
    base,key,orig,plan,ti,seed = task
    j = next(iter(plan['jobs'].values()))
    n = orig['units'] if 'units' in orig else int(orig['key'].split('/')[-1])
    b = dict(series=plan['series'],units=n,host=orig['host'],gap=orig['gap'])
    d = next(x['design'] for x in plan['choices'].values() if x['design']['units']==n)
    p = parts(d,j['request']['vout_V'],TI[0] if ti else LT[0])
    b['template'] = d
    path = base/(key+'.kicad_pcb')
    for i in range(3):
        try:
            b['layout'] = route(path,p,b['host'],b['gap'],seed+i*1000003,
                (1.,1.6,2.2,3.)[(seed+i)%4],None,seed%3!=0)
            b.update(board=path.name,retry=i)
            b['alternatives'] = solve(base,b,plan,ti)
            return b
        except (ValueError,ArithmeticError,TimeoutExpired) as exc:
            if i==2:
                return dict(reason='DRC timeout' if isinstance(exc,TimeoutExpired) else str(exc))


def run(base,workers,count):
    cfg = read(base/'input.json')
    plans = {}
    for q in range(1,4):
        for group,prefix in [(LT,'abc'),(TI,'tuv')]:
            plan = variants(cfg,group,q)
            plans[prefix[q-1]] = dict(plan,series=q)
    for group,prefix in [(LT,'d'),(TI,'w')]:
        plans[prefix] = dict(variants(cfg,group,1,True),series=1,ep=True)
    save(base/'winding-plans.json',plans)
    ledger = read(base/'ledger.json')
    out,scores = {},{}
    tasks = []
    for k,b in list(ledger.items())[:count]:
        if 'host' not in b:
            continue
        for ti,group in enumerate(['abcd','tuvw']):
            viable = [prefix for prefix in group if plans[prefix]['choices']]
            if viable:
                prefix = viable[(int(k[1:])//3+int(k[1:])%3)%len(viable)]
                tasks.append((base,prefix+'Z'+k,b,plans[prefix],ti,cfg['seed']+int(k[1:])))
    with ProcessPoolExecutor(workers) as pool:
        for i,(task,b) in enumerate(zip(tasks,pool.map(work,tasks))):
            key = task[1]
            out[key] = b
            for t,x in b.get('alternatives',{}).items():
                if 'metrics' in x:
                    scores[key+'|'+t] = [x['metrics'][a] for a in OBJECTIVES]
            if i%12==0:
                print(base.name,key,len(scores),b.get('reason'),flush=True)
                save(base/'winding.json',out)
    save(base/'winding.json',out)
    save(base/'winding-leaders.json',dict(front=sorted(prune(scores),key=scores.get),release=False))


if __name__=='__main__':
    for name in argv[4:]:
        base = Path(argv[1])/name
        _,clock = timed(lambda:run(base,int(argv[2]),int(argv[3])))
        save(base/'winding-clock.json',clock)
