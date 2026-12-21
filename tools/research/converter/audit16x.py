# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Unseen host transfer. One cold extraction per saved geometry."""
from pathlib import Path
import sys
from study16x import read,save,require,fixtures,group,run,timed,resources,ERRORS
from joint16 import export


def verify(args):
    d,k,sites,hosts = args
    path = d/(k+'.audit')
    def check():
        export(d,k)
        result = group(d,[k],sites,hosts,audit=True,all_modes=True,full_sample=True,accelerate=False)
        result['resources'] = resources(d,k)
        return result
    try:
        result,clock = timed(check)
        save(path,dict(result,clock=clock))
        return d.name,k,len(result['rows']),round(clock['wall_s'],1)
    except ERRORS as exc:
        save(path,dict(rows=[],error=type(exc).__name__))
        return d.name,k,type(exc).__name__,str(exc)[:100]


def plan(root):
    jobs = []
    files = sorted(root.glob('*/frozen.json'))
    require(len(files)==12,'incomplete matched search')
    for p in files:
        d = p.parent
        j = read(p)
        sites,hosts = fixtures(j['rail'],j['seed'],host_seed=101*j['seed']+int(j['rail']=='boost'))
        require(j['sites']==sites and j['host'] not in hosts,'bad holdout')
        save(d/'holdout.json',dict(sites=sites,hosts=hosts))
        for k in j['keys']:
            if k==j['key'] and j['version']==11:
                continue
            if not (d/(k+'.audit')).exists():
                jobs.append((d,k,sites,hosts))
    return jobs


if __name__=='__main__':
    run(verify,plan(Path(sys.argv[1])),int(sys.argv[2]))
