# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Paired standalone and conditioned search on new interface banks."""
from pathlib import Path
from random import Random
import sys
from joint16 import require,save,read,search
from study16d import timed
from stage15 import SPECS

SEEDS = [717007,717011,717047]
RAILS = dict(boost=(6.35,9.45,1.07),crossing=(8.95,15.2,1.44))
WINDOW = dict(boost=64,crossing=88)


def fixtures(rail,seed,*,host_seed=None):
    rng = Random(seed)
    sites = []
    hosts = []
    for i,delta in enumerate([0,1.5,3.,4.5]):
        cy = rng.randint(31,39)
        left,right = [15+delta,cy],[65-delta,cy]
        anchors = dict(J1=left,J2=right) if rail=='boost' else dict(J1=right,J2=left)
        lo,hi = cy-18,cy+18
        free = [[11,lo],[69,lo],[69,hi],[11,hi]]
        sites.append(dict(anchors=anchors,free_mm=free))
        generator = rng if host_seed is None else Random(host_seed+100*i)
        for j in range(10):
            # New local obstructions and boundary connections per host.
            x = generator.uniform(22,51)
            y = hi-generator.uniform(2,15)
            w = generator.uniform(3,11)
            z = lo+generator.uniform(1,11)
            hosts.append(dict(site=i,free_mm=[[11,lo],[69,lo],[69,hi],[x+w,hi],[x+w,y],
                             [x,y],[x,hi],[11,hi]],sensitive_mm=[[19,z],[generator.uniform(30,61),z]],
                             clearance_mm=generator.uniform(.1,.35),tolerance_mm=[.05,.5,2.,4.,7.][j%5],
                             sink=generator.randrange(8),feed=generator.randrange(8),foil_um=generator.uniform(18,70),
                             cooling=generator.uniform(12,55),slot=generator.randrange(7)))
    return sites,hosts


def manifest(pilot=False):
    jobs = {}
    for i,seed in enumerate([716999] if pilot else SEEDS):
        for j,(rail,(low,high,current)) in enumerate(RAILS.items()):
            sites,hosts = fixtures(rail,seed)
            spec = dict(SPECS[rail],vin_V=[low,high],current_out_A=current,
                        load_cases=[[low,.73*current],[high,.73*current]])
            for arm in (['modules'] if pilot else ['hybrid','modules'][::(-1)**(i+j)]):
                jobs[f'{rail}-{seed}-{arm}'] = dict(rail=rail,arm=arm,sites=sites,hosts=list(hosts),spec=spec,
                    options=dict(workers=3,batch=3,variants=4,budget=256,relax=8,evaluation=arm,
                                 seed=seed,seconds=32 if pilot else WINDOW[rail]))
    return jobs


def holdout(job):
    # Reuse the search interfaces with independently sampled host geometry.
    seed = job['options']['seed']
    sites,hosts = fixtures(job['rail'],seed,host_seed=10*seed+list(RAILS).index(job['rail']))
    for h in hosts:
        i = h['site']
        dy = job['sites'][i]['anchors']['J1'][1]-sites[i]['anchors']['J1'][1]
        for p in h['free_mm']+h['sensitive_mm']:
            p[1] += dy
    return hosts


def run(root,pilot):
    root.mkdir(exist_ok=True,parents=True)
    jobs = manifest(pilot)
    path = root/'manifest.json'
    if path.exists():
        require(read(path)==jobs,'changed jobs')
    save(path,jobs)
    (root/'thermal-ports').touch()
    for name,j in jobs.items():
        d = root/name
        if (d/'timing.json').exists():
            continue
        require(not d.exists(),'partial campaign')
        sites = j['sites'] if j['arm']=='modules' else None
        result,clock = timed(lambda:search(j['spec'],d,sites=sites,**j['options']))
        save(d/'timing.json',dict(clock,limit_s=j['options']['seconds']))
        print(name,len(result['records']),[len(v) for v in result.get('site_fronts',{}).values()],flush=True)


if __name__=='__main__':
    run(Path(sys.argv[1]),sys.argv[2:]==['pilot'])
