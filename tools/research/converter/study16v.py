# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Matched M16o.9 host workloads. A pilot uses a separate seed and voltages."""
from pathlib import Path
import sys
from study16q import fixtures,search,timed,require,read,save,SPECS

SEEDS = [1292111,1292123,1292171]
RAILS = dict(boost=(6.1,9.25,1.14),crossing=(8.85,15.6,1.47))


def manifest(pilot=None):
    jobs = {}
    for i,seed in enumerate(SEEDS if pilot is None else [1292001]):
        for j,(rail,(low,high,current)) in enumerate(RAILS.items()):
            sites,hosts = fixtures(rail,seed,host_seed=seed*10+j)
            if pilot is not None:
                low += .15
                high -= .25
            spec = dict(SPECS[rail],vin_V=[low,high],current_out_A=current,
                        load_cases=[[low,.78*current],[high,.78*current]])
            arms = ['regrow','fusion','portfolio']
            n = (i+j)%3
            for arm in (['portfolio'] if pilot is not None else arms[n:]+arms[:n]):
                jobs[f'{rail}-{seed}-{arm}'] = dict(arm=arm,rail=rail,sites=sites,hosts=hosts,
                    revision=2,spec=spec,options=dict(
                        workers=3,batch=3,variants=4,budget=256,seed=seed,
                        relax=8 if arm=='regrow' else 10,evaluation='modules' if arm=='regrow' else arm,
                        seconds=(120 if j==0 else 150) if pilot is None else (42 if j==0 else 52)))
    return jobs


def run(root,pilot):
    root.mkdir(exist_ok=True,parents=True)
    jobs = manifest(pilot)
    path = root/'manifest.json'
    if path.exists():
        require(read(path)==jobs,'changed study')
    save(path,jobs)
    for name,j in jobs.items():
        d = root/name
        if (d/'timing.json').exists():
            continue
        require(not d.exists(),'partial run')
        sites = [dict(s,cases=[h for h in j['hosts'] if h['site']==i],revision=j['revision'])
                 for i,s in enumerate(j['sites'])]
        result,clock = timed(lambda:search(j['spec'],d,sites=sites,**j['options']))
        save(d/'timing.json',dict(clock,limit_s=j['options']['seconds']))
        print(name,len(result['records']),len(result['front']),flush=True)


if __name__=='__main__':
    run(Path(sys.argv[1]),0 if 'pilot' in sys.argv else None)
