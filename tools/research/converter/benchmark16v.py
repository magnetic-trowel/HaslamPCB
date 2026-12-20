# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Equal search budgets and independent attachment on unseen hosts."""
from collections import Counter,defaultdict
from pathlib import Path
from time import perf_counter
import sys
from study16v import manifest,fixtures,timed
from audit16o import audit as cold
from audit16s import check
from benchmark16s import collect,dispatch,challenge,accumulate,report,summarize,leaders,render
from joint16 import read,save,require,vector
from attach16r import recommend
from portfolio16v import choose
from fusion16u import queue

ARMS = ('regrow','fusion','portfolio')


def select(d,arm,size):
    archive = read(d/'joint.json')
    if arm=='portfolio':
        return choose(d,archive,size)
    # Use the published M16o.8 blind-library rule for both controls.
    pools = defaultdict(dict)
    for k in archive['ranked']:
        r = archive['records'][k]
        i = read(d/(r['layout']+'.route'))['site_id']
        pools[i][k] = vector(r['metrics'],archive['axes'])
    selected = []
    for i,pool in sorted(pools.items()):
        selected.extend([recommend(pool),min(pool,key=lambda k:(pool[k][0],k))])
    # Do not penalize control arms when their two picks coincide.
    return list(dict.fromkeys(selected+archive['ranked']))[:size]


def plan(root,jobs):
    banks = {}
    main = defaultdict(list)
    for name,j in jobs.items():
        d = root/name
        path = d/'frozen.json'
        if not path.exists():
            start = perf_counter()
            keys = select(d,j['arm'],8)
            archive = read(d/'joint.json')
            groups = defaultdict(list)
            for k in keys:
                groups[archive['records'][k]['layout']].append(k)
            order = list(queue(d,archive,groups)) if j['arm']=='fusion' else list(groups)
            save(path,dict(groups=[groups[k] for k in order],seconds=perf_counter()-start))
        banks[name] = read(path)
    # Freeze all choices before generating any new host conditions.
    blind = {}
    for name,j in jobs.items():
        seed = j['options']['seed']
        sites,hosts = fixtures(j['rail'],seed,host_seed=seed*43+int(j['rail']=='crossing'))
        require(j['sites']==sites and not any(h in j['hosts'] for h in hosts),'bad holdout')
        blind[name] = dict(j,hosts=hosts)
        for keys in banks[name]['groups']:
            main[name].append((root/name,keys,blind[name],False))
    save(root/'holdout.json',blind)
    return main,blind,banks


def diagnostics(root,runs,banks):
    result = {}
    for arm in ARMS:
        totals = Counter()
        for name,r in runs.items():
            if r['arm']!=arm:
                continue
            d = root/name
            totals['selection_s'] += banks[name]['seconds']
            for keys in banks[name]['groups']:
                totals['keys'] += len(keys)
                totals['reused'] += read(d/(keys[0]+'.loaded')).get('reused',0)
            totals['shoulders'] += sum(v['status']=='candidate' for v in r['changes'].values())
            for i,h in enumerate(r['hosts']):
                events = [x for x in r['events'] if x['host']==i]
                a = check(events)
                require(a['hits']==h['hits'],'independent frontier disagreement')
                totals.update(a)
                totals['frozen'] += int(any(not x['child'] and not x['control']['flags'] for x in events))
                totals.update({'prefix_'+k:v for k,v in check([x for x in events if x['elapsed']<=h['cutoff']]).items()})
            records = read(d/'joint.json')['records']
            seen = set()
            for x in read(d/'timeline.json')['completed']:
                k = x['name']+'-'+x['model'][:12]
                rec = records.get(k,{})
                if rec.get('status')!='verified':
                    continue
                if x['decision'].get('reason')=='complement':
                    totals['complement'] += 1
                if x['decision']['action']=='edit' and x['decision'].get('parent_key') in records:
                    totals['edits'] += 1
                    old = records[x['decision']['parent_key']]['metrics']
                    for metric in ('loss_W','noise_V','max_C','copper_W'):
                        totals[metric] += int(rec['metrics'][metric]<old[metric])
                if rec['layout'] not in seen:
                    seen.add(rec['layout'])
                    totals.update(rec['intent'].get('section_coverage',{}))
                    b = read(d/(rec['layout']+'.route'))
                    work = (b.get('mutation') or {}).get('work',{})
                    for key in ('coupling_trials','corridors','diverted','offsets','kept_pose'):
                        totals[key] += work.get(key,0)
        result[arm] = totals
    save(root/'diagnosis.json',result)


def run(root,workers):
    jobs = manifest()
    require(read(root/'manifest.json')==jobs,'study changed')
    main,blind,banks = plan(root,jobs)
    def stage(label,fn):
        path = root/(label+'-time.json')
        if workers and not path.exists():
            _,clock = timed(fn)
            save(path,clock)
    stage('cold',lambda:cold(root,workers,backend='reverse_cholesky'))
    runs = {name:collect(root/name,j) for name,j in jobs.items()}
    stage('parent',lambda:dispatch(main,workers))
    extra = challenge(main)
    stage('sibling',lambda:dispatch(extra,workers))
    for name,r in runs.items():
        accumulate(r,main[name]+extra[name],batch_screen=True)
        r['elapsed'] += banks[name]['seconds']
        for x in r['events']:
            x['elapsed'] += banks[name]['seconds']
    report(root,blind,runs,arms=len(ARMS))
    summarize(root,ARMS)
    # The generic report assumes an exhaustive library. Here only frozen
    # layout groups were tested against the unseen hosts.
    summary = read(root/'summary.json')
    for arm,s in summary['arms'].items():
        s['fit_tests'] = sum(len(main[n])*len(blind[n]['hosts']) for n in main if jobs[n]['arm']==arm)
    save(root/'summary.json',summary)
    diagnostics(root,runs,banks)
    leaders(root,'portfolio',jobs=blind)
    render(root,'M16o.9')


if __name__=='__main__':
    run(Path(sys.argv[1]),int(sys.argv[2]))
