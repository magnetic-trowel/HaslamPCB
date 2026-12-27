# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Profile identical saved routes through old and new numerical kernels."""
from pathlib import Path
from time import perf_counter
import cProfile
import pstats
import sys
import numpy as np
from joint16 import read,save,require
from attach16r import group


def profile(source,output):
    output.mkdir(exist_ok=True,parents=True)
    jobs = read(source/'manifest.json')
    data = {}
    for name,j in jobs.items():
        d = source/name
        if not (d/'joint.json').exists():
            continue
        archive = read(d/'joint.json')
        k = next(k for k in archive['ranked'] if read(d/(archive['records'][k]['layout']+'.route'))['served'])
        route = read(d/(archive['records'][k]['layout']+'.route'))
        hosts = [h for h in j['hosts'] if h['site']==route['site_id']]
        h = hosts[route['served'][0]]
        times = {}
        for fast in ([False,True] if len(data)%2==0 else [True,False]):
            pr = cProfile.Profile()
            t = perf_counter()
            y = pr.runcall(group,d,[k],j['sites'],[h],audit=True,accelerate=fast)
            seconds = perf_counter()-t
            x, = y['rows']
            stats = pstats.Stats(pr)
            hot = sorted([(v[2],Path(f).name+':'+fun) for (f,_,fun),v in stats.stats.items()],
                         reverse=True)[:8]
            times['new' if fast else 'old'] = dict(elapsed=seconds,hot=hot,extract=y['extraction_s'],
                screen=x['fast_s'],control=x['control_s'],values=x['fast']['v'],flags=x['fast']['flags'])
        old,new = times['old'],times['new']
        require(old['flags']==new['flags'] and np.allclose(old['values'],new['values'],rtol=1e-7,atol=1e-10),
                'profile discrepancy')
        data[name] = dict(key=k,**times)
        save(output/'profile.json',data)
        print(name,old['elapsed'],new['elapsed'],flush=True)


if __name__=='__main__':
    profile(*map(Path,sys.argv[1:]))
