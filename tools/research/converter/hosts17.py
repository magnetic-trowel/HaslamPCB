# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Frozen policy controls on new host geometry, with separate all-mode profile replay."""
from pathlib import Path
import sys
from study16aa import block,read,save,new,require
from study16q import fixtures
from compare16y import summarize,run
from compare16aa import replay,duty
from compare16z import audit,stats
from study16d import timed


def prepare(source,*,wait=False):
    factor = read(source/'freeze.json')['host_factor'] if (source/'freeze.json').exists() else 919
    for name,j in read(source/'manifest.json').items():
        seed = j['options']['seed']
        ref,hosts = fixtures(j['rail'],seed,host_seed=seed*factor)
        require(ref==j['sites'],'different anchors')
        d = source/name
        if wait:
            from time import sleep
            while not (d/'timing.json').exists():
                sleep(8)
        archive = read(d/'joint.json')
        eligible = new.compatible(d,archive,ref,hosts,4,diverse=True)
        # Keep selection independent of objective values on the new hosts.
        choices = {i:[k for k,ids in eligible.items() if i in ids] for i in range(len(hosts))}
        i = max(choices,key=lambda a:(len(choices[a]),-hosts[a]['tolerance_mm']))
        keys = list(new.compatible(d,archive,ref,[hosts[i]],4,diverse=True))
        require(keys,'no feasible starts')
        yield dict(name=name+'-new',source=name,seed=seed,rail=j['rail'],spec=j['spec'],sites=ref,
                   host=hosts[i],eligible_hosts=sum(bool(x) for x in choices.values()),total_hosts=len(hosts),
                   keys=keys[:2],extra=keys[2:])


def main(source,limit,*,wait=False):
    root = source/'hosts'
    root.mkdir(exist_ok=True)
    path = root/'plan.json'
    if not path.exists():
        jobs = []
        for j in prepare(source,wait=wait):
            print('fits',j['name'],j['eligible_hosts'],flush=True)
            jobs.append(j)
            save(root/'matches.json',jobs)
        save(path,dict(jobs=jobs,limit=limit))
    plan = read(path)
    require(plan['limit']==limit,'changed budget')
    versions = ('12','14')
    for i in (0,2):
        tasks = [(source,root,j,v,limit) for n,j in enumerate(plan['jobs'][i:i+2])
                 for v in ((12,14) if (n+i//2)%2 else (14,12))]
        if not all((root/(j['name']+'-'+str(v))/'race.json').exists() for _,_,j,v,_ in tasks):
            block(tasks)
    result,_ = summarize(root,arms=versions)
    save(root/'summary.json',stats(root,result['cases'],versions))
    checks = []
    for name,c in result['cases'].items():
        for v,arm in c['arms'].items():
            for k in sorted(set(arm['leaders'].values())):
                checks.append((root/(name+'-'+v),k))
    _,clock = timed(lambda:run(replay,checks,3))
    save(root/'cold-clock.json',clock)
    audit(root,checks)
    duty(root,checks)


if __name__=='__main__':
    main(Path(sys.argv[1]),int(sys.argv[2]),wait='--wait' in sys.argv)
