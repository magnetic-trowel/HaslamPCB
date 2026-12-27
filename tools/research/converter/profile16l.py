# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Matched cold-worker replay of prior boards, independent of the search."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import shutil
import sys
from study16d import timed
from joint16 import read,save,solve,require
from noise16i import AXES


def execute(job):
    out,r,m = job
    data = solve((out,r,[m],AXES,{},{},set()))
    require(data['status']=='extracted','missing field')
    a = next(iter(data['records'].values()))
    require(a['status']=='verified' and not a['cache_hit'],'expected verified cold solve')
    return dict(solve_s=data['seconds'],field_s=data['field_s'],trial_s=a['trial_s'],
                metrics=a['metrics'],modes=data['modes'],updates=a['updates'])


def bench(root,previous,arms='kl',levels=(7,8)):
    results = []
    for rail in ('boost','crossing'):
        name = arms[0]+'-'+rail
        d = previous/name
        k = read(previous/'results.json')['campaigns'][name]['winners']['efficiency']['id']
        record = read(d/(k+'.json'))
        route = read(d/(record['layout']+'.route'))
        for i,arm in enumerate(arms+arms[::-1]):
            r = dict(route,relax=levels[arms.index(arm)])
            out = root/('profile-'+rail+str(i))
            out.mkdir(exist_ok=True)
            shutil.copyfile(d/(r['name']+'.kicad_pcb'),out/(r['name']+'.kicad_pcb'))
            with ProcessPoolExecutor(1) as pool:
                data,elapsed = timed(lambda:pool.submit(execute,(out,r,record['model'])).result())
            results.append(dict(rail=rail,arm=arm,key=k,**data,**elapsed))
            print(rail,arm,data['solve_s'],elapsed,flush=True)
            save(root/'profile.json',results)


if __name__=='__main__':
    bench(Path(sys.argv[1]),Path(sys.argv[2]))
