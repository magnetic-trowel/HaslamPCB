# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Paired holdouts. Retain native sites, regenerate their host boundaries."""
from pathlib import Path
import sys
from study16q import fixtures
from study16y import read,save,require,block,new


def jobs(source,count,*,factor=307):
    manifest = read(source/'manifest.json')
    for seed in (1292123,1292171):
        for rail in ('boost','crossing'):
            name = f'{rail}-{seed}-portfolio'
            j = manifest[name]
            d = source/name
            archive = read(d/'joint.json')
            sites = j['sites']
            selected = []
            for attempt in range(4):
                generated,hosts = fixtures(rail,seed,host_seed=seed*factor+attempt*500)
                for h in hosts:
                    i = h['site']
                    dy = sites[i]['anchors']['J1'][1]-generated[i]['anchors']['J1'][1]
                    for field in ('free_mm','sensitive_mm'):
                        for p in h[field]:
                            p[1] += dy
                compatible = new.compatible(d,archive,sites,hosts,2)
                for i,h in enumerate(hosts):
                    keys = [k for k,v in compatible.items() if i in v]
                    if len(keys)==2:
                        selected.append((h,keys))
                if len(selected)>=count:
                    break
            require(len(selected)>=count,'insufficient compatible hosts')
            used = []
            for slot in range(count):
                idx = max(range(len(selected)),key=lambda i:sum(selected[i][0][f]!=old[f]
                          for old in used for f in ('site','feed','sink','slot')) if slot else 0)
                h,keys = selected.pop(idx)
                used.append(h)
                yield dict(source=name,name=name+'-h'+str(slot),sites=sites,host=h,keys=keys,
                           rail=rail,seed=seed,spec=j['spec'])


def main(source,root,limit,count):
    root.mkdir(exist_ok=True,parents=True)
    path = root/'plan.json'
    if not path.exists():
        save(path,dict(jobs=sorted(jobs(source,count),key=lambda j:j['name'][-1]),limit=limit))
    plan = read(path)
    require(plan['limit']==limit and len(plan['jobs'])==count*4,'changed plan')
    for i in range(0,len(plan['jobs']),2):
        tasks = [(source,root,j,v,limit) for a,j in enumerate(plan['jobs'][i:i+2])
                 for v in ((12,13) if (a+i//2)%2 else (13,12))]
        if not all((root/(j['name']+'-'+str(v))/'race.json').exists() for _,_,j,v,_ in tasks):
            print('Starting',i,flush=True)
            block(tasks)


if __name__=='__main__':
    main(Path(sys.argv[1]),Path(sys.argv[2]),float(sys.argv[3]),int(sys.argv[4]))
