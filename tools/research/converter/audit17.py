# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Cold all-mode and switched nodal controls per previously unseen routed module."""
from pathlib import Path
from time import perf_counter
from concurrent.futures import ProcessPoolExecutor,as_completed
from collections import defaultdict
import sys
import numpy as np
from joint16 import file_hash,require,digest,read,save
from recover16e import checked
from broad15b import simulate,prepare_heat
from surface16k import compress
from duty16aa import energy
from spice17 import check
from study16d import timed


def select(root,names=None):
    seen = set()
    tasks = []
    for name in (read(root/'manifest.json') if names is None else names):
        d = root/name
        j = read(d/'joint.json')
        by = defaultdict(list)
        for k in sorted(j['ranked'],key=lambda x:digest([x,1703])):
            by[j['records'][k]['layout']].append(k)
        candidates = []
        for layout,keys in by.items():
            copper = read(d/(layout+'.route'))['copper']
            if copper not in seen:
                candidates.append((layout,keys[0],copper))
                seen.add(copper)
        for i,(layout,k,copper) in enumerate(candidates):
            tasks.append(dict(name=name,key=k,layout=layout,copper=copper,refine=i<3))
    return tasks


def measure(d,task):
    key = task['key']
    a = read(d/(key+'.json'))
    m = a['model']
    r = read(d/(a['layout']+'.route'))
    path = d/(r['name']+'.kicad_pcb')
    require(r['copper']==task['copper'] and file_hash(path)==r['sha'],'stale board')
    start = perf_counter()
    full = checked(path,m)
    require(full['cycles']==full['modes'],'not all modes')
    setup = perf_counter()-start
    # One common low-line point for ranking, additional boundary probes
    # for the same preselected convergence subset.
    line = min(m['lines'])
    lines = [line]
    if task['refine']:
        lines = sorted(set([line,max(m['lines'])]+([m['vo']] if m['kind']=='four' else [])))
    result = dict(controller=m['card']['mpn'],stack=r['stack'],setup_s=setup,points=[])
    modes = {}
    for label,direct in [('fast',False),('full',True)]:
        t = perf_counter()
        f = dict(full)
        if not direct:
            compress(f,8)
            prepare_heat(f)
        diode = m['kind']=='diode'
        model = dict(m,lines=lines,load_cases=[[v,.1/m['vo']] for v in lines],
                     forced_pwm_profile=not diode,diode_profile=diode)
        rows = simulate(model,f,[1.],direct,retry_transition=True)
        require(not any(x.get('transition_unresolved') for x in rows),'unresolved transition')
        modes[label] = {(x['vin'],x['current_A']==m['io']):x for x in rows}
        result[label+'_s'] = perf_counter()-t
    start = perf_counter()
    for v in lines:
        point = dict(vin=v,loads=[])
        for rated in (False,True):
            x = modes['full'][v,rated]
            y = modes['fast'][v,rated]
            obs = check(m,full,x,512)
            z = dict(mode=x['mode'],amps=x['current_A'],spice=obs,energy_residual_W=abs(x['residual_W']))
            for name,row in [('fast',y),('full',x)]:
                z[name] = {k:row[k] for k in ('loss_W','ripple_V','max_C','peak_A','min_A')}
                z[name]['conduction_W'] = row['loss_W']-row['ac_increment_W']-row['edge_W']
                if 'profile' in m:
                    from profile17b import losses
                    from light17c import stage
                    swing = {'buck':v,'crossing':(v*v+m['vo']**2)**.5}.get(row['mode'],m['vo'])
                    z[name]['estimated_W'] = losses(row['loss_W'],v,row['frequency_Hz'],swing,
                            row['peak_A']-row['min_A'],row['edge_W'],stage(m,v))[1]
            if task['refine']:
                z['coarse'] = check(m,full,x,256)
            point['loads'].append(z)
        for name in ('fast','full','spice'):
            values = [x['spice']['measured'] if name=='spice' else x[name] for x in point['loads']]
            def weighted(metric):
                return energy(.1,m['vo']*m['io'],*(x[metric] for x in values),.95)
            point[name] = dict(conduction=weighted('conduction_W'),ripple=max(x['ripple_V'] for x in values),
                               peak=max(x['peak_A'] for x in values))
            if name!='spice':
                point[name].update(cycle=weighted('estimated_W' if 'profile' in m else 'loss_W'),temp=max(x['max_C'] for x in values))
        result['points'].append(point)
    result['spice_s'] = perf_counter()-start
    return result


def worker(job):
    root,task = job
    path = root/'checks'/(task['name']+'-'+task['key']+'.json')
    if path.exists():
        require(read(path)['task']==task,'changed check')
        return 'cached'
    try:
        result = measure(root/task['name'],task)
    except (ValueError,ArithmeticError,MemoryError) as exc:
        result = dict(error=str(exc)[:220])
    save(path,dict(task=task,**result))
    return result.get('error','ok')


def execute(root,workers,limit):
    tasks = select(root)
    (root/'checks').mkdir(exist_ok=True)
    if limit:
        tasks = [x for x in tasks if x['refine']][:limit]
    else:
        save(root/'check-plan.json',tasks)
    print(len(tasks),'planned')
    def run():
        from collections import Counter
        counts = Counter()
        with ProcessPoolExecutor(workers) as pool:
            for i,f in enumerate(as_completed([pool.submit(worker,(root,j)) for j in tasks])):
                result = f.result()
                counts[result] += 1
                if i%20==0 or result not in ('cached','ok'):
                    print(i,result,flush=True)
        return counts
    counts,clock = timed(run)
    print(counts,clock)
    save(root/('pilot-clock.json' if limit else 'audit-clock.json'),dict(clock,counts=counts))


if __name__=='__main__':
    execute(Path(sys.argv[1]),int(sys.argv[2]),int(sys.argv[3]) if len(sys.argv)>3 else None)
