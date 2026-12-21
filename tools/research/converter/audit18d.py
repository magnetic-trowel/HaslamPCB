# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Direct re-extraction and ngspice tests on held-out layouts and each family winner."""
from collections import Counter
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from sys import argv
import cell18d as cell
import pair18d as pair
import spice18
import cellcheck18b
from kit13 import digest,read,save
from catalog13 import require
from layout14 import file_hash
from pareto10 import prune
from study16d import timed


def cohort(base):
    small = 'spec' in read(base/'input.json')
    if small:
        return read(base/'ledger.json'),{}
    return read(base/'winding.json'),read(base/'winding-plans.json')


def candidates(base,boards,plans):
    axes = cell.AXES_C if not plans else pair.OBJECTIVES
    items = {}
    for k,b in boards.items():
        for t,x in b.get('alternatives',{}).items():
            if 'metrics' not in x:
                continue
            if plans:
                d = plans[k[0]]['choices'][t]
                chip,design = d['part'],d['design']
                winding = design['winding']
                family = chip+'/'+str(winding['series'])+'x'+'/'+winding['construction']
            else:
                chip,design = x['part'],x
                family = chip+'/'+str(x['uH'])
            items[k+'|'+t] = dict(part=chip,group=family,metrics=x['metrics'],design=design)
    scores = {k:[x['metrics'][a] for a in axes] for k,x in items.items()}
    require(scores,'no viable population')
    front = sorted(prune(scores),key=lambda k:(scores[k],k))
    best = {}
    for k in sorted(scores,key=scores.get):
        best.setdefault(items[k]['group'],k)
    return items,front,best


def check(task):
    base,k,b,plan,t,s = task
    path = base/b['board']
    require(file_hash(path)==b['layout']['sha'],'invalid board')
    x = b['alternatives'][t]
    if not plan:
        f = cell.field(path,True,cell.ports(x['part']))
        y = cell.score(s,b['layout'],f,x['part'],x['uH'])
        tests = [cellcheck18b.verify(r) for r in y['states']]
        tests = [{a:v for a,v in z.items() if a!='mode'} for z in tests]
    else:
        ti = k[0] in 'tuvw'
        d = plan['choices'][t]
        j = plan['jobs'][d['part']]
        vo = s['vout_V']
        y,f = pair.solve(base,b,plan,ti,True,t)
        require('metrics' in y,'lost direct candidate')
        design = d['design']
        tests = [spice18.verify(j['model'],design,r,vo,1024,f['R'])['relative'] for r in y['rows']]
    axis = 'cycle_loss_W' if plan else 'loss_W'
    return dict(key=k+'|'+t,loss_delta_W=y['metrics'][axis]-x['metrics'][axis],
                cases=len(tests),max_error={a:max(z[a] for z in tests) for a in tests[0]})


def run(base,workers):
    boards,plans = cohort(base)
    cfg = read(base/'input.json')
    s = cfg['job']['request'] if plans else cfg['spec']
    items,front,best = candidates(base,boards,plans)
    from select18e import select
    ranking = select(base,boards,items,s,pair.OBJECTIVES if plans else cell.AXES_C)
    leaders = set(best.values()) | set(ranking['leaders'].values())
    if plans:
        for axis in ('area_mm2','max_C'):
            leaders.add(min(front,key=lambda k:items[k]['metrics'][axis]))
    sample = sorted({k.split('|')[0] for k in items},key=digest)[:12]
    for k in sample:
        choices = [key for key in items if key.startswith(k+'|')]
        leaders.add(min(choices,key=digest))
    jobs = [(base,k,boards[k],plans.get(k[0]),t,s) for k,t in (key.split('|') for key in sorted(leaders))]
    summary = dict(selection=ranking,spec=s,attempts=len(boards),routed=sum('layout' in x for x in boards.values()),
        eligible_boards=len({k.split('|')[0] for k in items}),assignments=len(items),
        distinct=len({x['layout']['copper'] for x in boards.values() if 'layout' in x}),
        failures=Counter(x['reason'] for x in boards.values() if 'reason' in x),
        rejected=Counter(k.split(':')[0]+' '+x['reason'] for b in boards.values()
                        for k,x in b.get('alternatives',{}).items() if 'reason' in x),
        front=front,leaders={k:dict(items[key],key=key) for k,key in best.items()},release=False)
    def probe():
        with ProcessPoolExecutor(workers) as pool:
            return list(pool.map(check,jobs))
    checks,clock = timed(probe)
    summary.update(checks=checks,audit_clock=clock,spice_cases=sum(z['cases'] for z in checks),
        max_error={k:max(z['max_error'][k] for z in checks) for k in checks[0]['max_error']},
        max_delta_W=max(abs(z['loss_delta_W']) for z in checks))
    save(base/'audit.json',summary)
    print(base.name,len(items),front[0],summary['spice_cases'],summary['max_error'],flush=True)


if __name__=='__main__':
    for name in argv[3:]:
        run(Path(argv[1])/name,int(argv[2]))
