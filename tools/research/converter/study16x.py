# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Matched single-worker refinement, then independent cold transfer to fresh hosts."""
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
import sys,shutil
from study16d import timed
from study16q import fixtures
from flow16x import EXTRA,resources
from hierarchy16w import evolve,ERRORS
from attach16r import group,read,save,require,Fitter,envelope

SECONDS = 105


def seed(source,name):
    d = source/name
    j = read(source/'manifest.json')[name]
    a = read(d/'joint.json')
    for key in sorted(a['ranked'],key=lambda k:a['records'][k]['metrics']['loss_W']):
        r = read(d/(a['records'][key]['layout']+'.route'))
        fit = Fitter(envelope(d/(r['name']+'.kicad_pcb'),r,read(d/(key+'.json'))['model']))
        for h in sorted(j['hosts'],key=lambda h:(h['site']!=r['site_id'],h['tolerance_mm'])):
            if fit.fit(j['sites'][h['site']],h):
                return dict(key=key,layout=r['name'],host=h,sites=j['sites'],spec=j['spec'],
                            rail=j['rail'],seed=j['options']['seed'])


def race(job):
    source,d,j,version = job
    d.mkdir(exist_ok=True)
    k = j['key']
    for f in ('input.json','policy.json',k+'.json',j['layout']+'.route',j['layout']+'.kicad_pcb'):
        shutil.copyfile(source/f,d/f)
    bank = {k:dict(fast=dict(v=[0]))}
    _,clock = timed(lambda:evolve(d,j['sites'],[j['host']],[bank],100,{},axes=EXTRA if version==11 else (),seconds=SECONDS))
    rows = read(d/'power-trials.json')['trials']
    require((d/'host-0-copper.json').exists(),'failed parent')
    result = dict(j,version=version,clock=clock,limit=SECONDS,keys=list(bank),trials=rows)
    save(d/'frozen.json',result)
    return d.name,len(bank),round(clock['wall_s']),round(clock['peak_RSS_MiB'])


def search(source,root):
    root.mkdir(exist_ok=True,parents=True)
    jobs = []
    for i,name in enumerate(sorted(k for k in read(source/'manifest.json') if k.endswith('-portfolio'))):
        j = seed(source,name)
        for v in ((10,11) if i%2 else (11,10)):
            d = root/(name+'-'+str(v))
            if not (d/'frozen.json').exists():
                jobs.append((source/name,d,j,v))
    return jobs


def run(fn,jobs,n):
    with ProcessPoolExecutor(n) as pool:
        pending = [pool.submit(fn,job) for job in jobs]
        for f in as_completed(pending):
            print(f.result(),flush=True)


if __name__=='__main__':
    run(race,search(Path(sys.argv[1]),Path(sys.argv[2])),int(sys.argv[3]))
