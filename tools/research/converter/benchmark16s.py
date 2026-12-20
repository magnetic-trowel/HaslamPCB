# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Paired search replay with charged final widening and independent loaded verification."""
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
from collections import defaultdict
from time import perf_counter
import sys
from study16s import manifest,timed
from joint16 import read,save,require,digest
from benchmark16o import collect
from benchmark16r import report
from attach16r import challengers,group
from width16r import alternative
from report16r import report as summarize
from winners16r import leaders,render


def replay(task):
    d,keys,j,child = task
    key = keys[0]
    path = d/(key+('.sibling' if child else '.loaded'))
    token = digest([j,keys,child,[read(d/(k+'.reference'))['sha'] for k in keys]])
    if path.exists():
        require(read(path)['token']==token,'changed replay')
        return
    info = dict(token=token,keys=keys,rows=[],widen_s=0.)
    if child:
        start = perf_counter()
        change = alternative(d,key)
        info.update(change=change,widen_s=perf_counter()-start)
        if change['status']!='candidate':
            save(path,info)
            return
        keys = [change['key']]
    info.update(group(d,keys,j['sites'],j['hosts'],audit=True))
    save(path,info)


def tasks(root,jobs,runs):
    main = defaultdict(list)
    for name,r in runs.items():
        layouts = defaultdict(list)
        for row in sorted(r['rows'],key=lambda x:x['t']):
            if row['online']:
                layouts[row['layout']].append(row['key'])
        for keys in layouts.values():
            main[name].append((root/name,sorted(keys),jobs[name],False))
    return main


def challenge(main):
    extra = defaultdict(list)
    for name,work in main.items():
        d,_,j,_ = work[0]
        banks = [{} for h in j['hosts']]
        for _,keys,_,_ in work:
            for x in read(d/(keys[0]+'.loaded'))['rows']:
                if not x['fast']['flags']:
                    banks[x['host']][x['key']] = x
        for k in sorted(challengers(banks)):
            extra[name].append((d,[k],j,True))
    return extra


def dispatch(work,workers):
    # Interleave campaigns to spread contention over both arms.
    tasks = [t for i in range(max(map(len,work.values()),default=0))
             for group in work.values() for t in group[i:i+1]]
    print(len(tasks),'tasks',flush=True)
    with ProcessPoolExecutor(workers) as pool:
        for i,f in enumerate(as_completed([pool.submit(replay,t) for t in tasks]),1):
            f.result()
            if i%10==0 or i==len(tasks):
                print(i,len(tasks),flush=True)


def accumulate(run,work,*,batch_screen=False):
    geom = setup = fast = direct = widen = 0.
    events = []
    changes = {}
    for d,keys,j,child in work:
        info = read(d/(keys[0]+('.sibling' if child else '.loaded')))
        if child:
            changes[keys[0]] = info['change']
        widen += info['widen_s']
        geom += info.get('geometry_s',0.)
        setup += info.get('extraction_s',0.)
        fast += info.get('fast_setup',0.)
        direct += info.get('control_setup',0.)
        if batch_screen:
            fast += sum(x['fast_s'] for x in info['rows'])
        for x in info['rows']:
            if not batch_screen:
                fast += x['fast_s']
            direct += x['control_s']
            events.append(dict(x,elapsed=widen+geom+setup+fast+direct,child=child))
    run.update(events=events,hosts=[],changes=changes,widen_s=widen,geometry_s=geom,
               extraction_s=setup,screen_s=fast,control_s=direct,elapsed=widen+geom+setup+fast+direct)


def run(root,workers):
    jobs = manifest()
    require(read(root/'manifest.json')==jobs,'unexpected input')
    runs = {k:collect(root/k,j) for k,j in jobs.items()}
    main = tasks(root,jobs,runs)
    if workers:
        _,time = timed(lambda:dispatch(main,workers))
        save(root/'parent-time.json',time)
    extra = challenge(main)
    if workers:
        _,time = timed(lambda:dispatch(extra,workers))
        save(root/'sibling-time.json',time)
    for name,r in runs.items():
        accumulate(r,main[name]+extra[name])
    report(root,jobs,runs)
    summarize(root,('regrow','unified'))
    leaders(root,'unified')
    render(root,'M16o.6')


if __name__=='__main__':
    run(Path(sys.argv[1]),int(sys.argv[2]))
