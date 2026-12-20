# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Audit one search. Compare against archived triples without repeating their optimization."""
from collections import defaultdict
from pathlib import Path
import sys
from scipy.stats import qmc
from study16u import manifest,timed,fixtures
from audit16o import audit as cold
from audit16s import audit,check
from benchmark16s import collect,dispatch,challenge,tasks,accumulate,report,summarize,leaders,render
from joint16 import read,save,require
from remap16q import FIELDS,hypervolume
from profile16t import profile
from diagnose16t import diagnose
from attach16r import recommend,group
from concurrent.futures import ProcessPoolExecutor


def compare(root,previous):
    jobs = read(root/'manifest.json')
    frozen = read(previous/'manifest.json')
    old = read(previous/'loaded.json')
    new = read(root/'loaded.json')
    require(old['axes']==new['axes']==list(FIELDS),'objective mismatch')
    samples = 1.1*qmc.Sobol(len(FIELDS),seed=957333,scramble=True).random_base2(15)
    out = {}
    for name,j in jobs.items():
        prefix = name.rsplit('-',1)[0]+'-'
        runs = {r['arm']:r for k,r in old['runs'].items() if k.startswith(prefix)}
        require(set(runs)=={'regrow','unified','adaptive'},'missing control')
        for r in runs.values():
            other = frozen[r['name']]
            require(all(other[k]==j[k] for k in ('hosts','sites','spec','revision')) and
                    all(other['options'][k]==v for k,v in j['options'].items() if k not in ('evaluation','relax')),
                    'unmatched comparison')
        runs['fusion'] = new['runs'][name]
        cutoff = min(r['elapsed'] for r in runs.values())
        rows = []
        for i in range(len(j['hosts'])):
            pool = {}
            for arm,r in runs.items():
                keep = [x for x in r['events'] if x['host']==i and not x['fast']['flags'] and not x['control']['flags']]
                for suffix,limit in (('',r['elapsed']),('-equal',cutoff)):
                    pool[arm+suffix] = [dict(control=x['control']['v']) for x in keep if x['elapsed']<=limit]
            for suffix in ('','-equal'):
                pool['triple'+suffix] = [x for arm in ('regrow','unified','adaptive') for x in pool[arm+suffix]]
            hv = hypervolume(samples,pool)
            rows.append(dict(hv=hv,n={k:len(v) for k,v in pool.items()}))
        out[name] = dict(hosts=rows,cutoff=cutoff,resources={a:{k:r[k] for k in
            ('wall_s','elapsed','peak_RSS_MiB','completed','late','screen_s','control_s')} for a,r in runs.items()})
    save(root/'comparison.json',out)


def reorder(root,previous):
    """Counterfactual prefix from unchanged measured costs, without re-running physics."""
    from fusion16u import queue
    out = root/'ordered'
    out.mkdir(exist_ok=True)
    jobs = read(root/'manifest.json')
    runs = read(root/'loaded.json')['runs']
    main = tasks(root,jobs,runs)
    extra = challenge(main)
    for name,r in runs.items():
        d = root/name
        archive = read(d/'joint.json')
        by_name = {archive['records'][t[1][0]]['layout']:t for t in main[name]}
        groups = {k:t[1] for k,t in by_name.items()}
        order = list(queue(d,archive,groups))
        before = r['elapsed']
        accumulate(r,[by_name[k] for k in order]+extra[name])
        require(abs(before-r['elapsed'])<1e-6,'lost work')
    save(out/'manifest.json',jobs)
    save(out/'loaded.json',dict(axes=FIELDS,runs=runs))
    compare(out,previous)


def blind_task(task):
    d,k,j = task
    # No loaded information in this choice. Reuse a site library as delivered.
    return group(d,[k],j['sites'],j['hosts'],audit=True)


def holdout(root,jobs,runs,workers):
    work = []
    banks = {}
    for name,j in jobs.items():
        seed = j['options']['seed']
        sites,hosts = fixtures(j['rail'],seed,host_seed=seed*37+int(j['rail']=='crossing'))
        require(sites==j['sites'] and all(h not in j['hosts'] for h in hosts),'holdout overlap')
        d = root/name
        archive = read(d/'joint.json')
        choices = defaultdict(dict)
        from joint16 import vector
        for row in runs[name]['rows']:
            if row['online']:
                i = read(d/(row['layout']+'.route'))['site_id']
                choices[i][row['key']] = vector(archive['records'][row['key']]['metrics'],archive['axes'])
        keys = sorted({k for bank in choices.values() for k in
                       (recommend(bank),min(bank,key=lambda k:bank[k][0]))})
        banks[name] = dict(keys=keys,hosts=hosts,rows=[])
        work.extend((d,k,dict(sites=sites,hosts=hosts)) for k in keys)
    with ProcessPoolExecutor(workers) as pool:
        for task,result in zip(work,pool.map(blind_task,work),strict=True):
            banks[task[0].name]['rows'].extend(result['rows'])
    save(root/'blind.json',banks)
    for b in banks.values():
        b['checks'] = [check([x for x in b['rows'] if x['host']==i]) for i in range(len(b['hosts']))]
    save(root/'blind.json',banks)


def run(root,workers,previous=None):
    jobs = manifest()
    require(read(root/'manifest.json')==jobs,'changed jobs')
    def stage(label,fn):
        path = root/(label+'-time.json')
        if workers and not path.exists():
            _,clock = timed(fn)
            save(path,clock)
    stage('cold',lambda:cold(root,workers,backend='reverse_cholesky'))
    runs = {k:collect(root/k,j) for k,j in jobs.items()}
    main = tasks(root,jobs,runs)
    stage('parent',lambda:dispatch(main,workers))
    extra = challenge(main)
    stage('sibling',lambda:dispatch(extra,workers))
    for name,r in runs.items():
        accumulate(r,main[name]+extra[name])
    report(root,jobs,runs,arms=1)
    summarize(root,('fusion',))
    audit(root)
    stage('blind',lambda:holdout(root,jobs,runs,workers))
    if previous:
        compare(root,previous)
        from report16u import report as attainment
        attainment(root)
        reorder(root,previous)
        attainment(root,ordered=True)
    leaders(root,'fusion')
    render(root,'M16o.8')
    profile(root,root)
    diagnose(root,('fusion',))


if __name__=='__main__':
    run(Path(sys.argv[1]),int(sys.argv[2]),Path(sys.argv[3]) if len(sys.argv)>3 else None)
