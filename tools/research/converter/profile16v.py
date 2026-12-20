# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Compare sequential and shared full rechecks on identical host assignments."""
from pathlib import Path
from time import perf_counter
import sys
import numpy as np
from joint16 import read,save,require
from attach16r import group


def profile(root):
    result = {}
    jobs = read(root/'manifest.json')
    for j,(name,job) in enumerate(jobs.items()):
        if job['arm']!='portfolio':
            continue
        d = root/name
        records = read(d/'joint.json')['records']
        layouts = {}
        for k,r in records.items():
            if r['status']=='verified':
                layouts.setdefault(r['layout'],[]).append(k)
        parent = max(layouts,key=lambda k:len(read(d/(k+'.route'))['fits']))
        keys = layouts[parent]
        fits = read(d/(parent+'.route'))['fits']
        hosts = [[h for h in job['hosts'] if h['site']==i][x] for i,x in fits[:3]]
        trials = {}
        for reuse in ([True,False] if j%2 else [False,True]):
            start = perf_counter()
            if reuse:
                rows = group(d,keys[:1],job['sites'],hosts,all_modes=True,only_full=True)['rows']
            else:
                rows = [group(d,keys[:1],job['sites'],[h],all_modes=True)['rows'][0] for h in hosts]
            trials[reuse] = dict(seconds=perf_counter()-start,results=[x['full'] for x in rows])
        for x,y in zip(trials[False]['results'],trials[True]['results'],strict=True):
            require(x['flags']==y['flags'] and np.allclose(x.get('v',[]),y.get('v',[]),rtol=1e-10,atol=1e-12),
                    'batched confirmation mismatch')
        result[name] = dict(key=keys[0],cases=len(hosts),old=trials[False]['seconds'],new=trials[True]['seconds'])
        print(name,result[name],flush=True)
        save(root/'profile.json',result)


def shared(root):
    """Exercise compatible variants even when the frozen subset contains no siblings."""
    data = {}
    for name,job in read(root/'manifest.json').items():
        if job['arm']!='portfolio' or job['rail'] in data:
            continue
        d = root/name
        archive = read(d/'joint.json')
        layouts = {}
        for k in archive['ranked']:
            layouts.setdefault(archive['records'][k]['layout'],[]).append(k)
        layout = max(layouts,key=lambda k:len(layouts[k]))
        keys = layouts[layout][:2]
        route = read(d/(layout+'.route'))
        sites = job['sites']
        hosts = [[h for h in job['hosts'] if h['site']==i][x] for i,x in route['fits'][:2]]
        grouped = group(d,keys,sites,hosts)
        require(grouped.get('reused',0)==len(hosts) and len(keys)==2,'missing shared network')
        errors = []
        for key in keys:
            single = group(d,[key],sites,hosts)
            for a,b in zip([x for x in grouped['rows'] if x['key']==key],single['rows'],strict=True):
                require(a['fast']['flags']==b['fast']['flags'] and a['pose']==b['pose'],'shared result changed')
                if not a['fast']['flags']:
                    errors.append(float(np.max(np.abs(np.subtract(a['fast']['v'],b['fast']['v'])))))
        require(errors and max(errors)<1e-10,'shared metric drift')
        data[job['rail']] = dict(name=name,keys=keys,hosts=len(hosts),max_error=max(errors))
    save(root/'shared.json',data)


if __name__=='__main__':
    if 'shared' not in sys.argv:
        profile(Path(sys.argv[1]))
    shared(Path(sys.argv[1]))
