# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Reproducible fresh host and bank selections. No inherited transformer layouts."""
from pathlib import Path
from random import Random
from sys import argv
from study18c import CASES
from kit13 import read,save
from power18c import prepare
from pair18d import run
from study16d import timed


def setup(out,s,count,seed,fixtures=None):
    job = prepare(s,model_only=True)
    out.mkdir(parents=True,exist_ok=False)
    save(out/'input.json',dict(job=job,seed=seed,count=count))
    ledger = {}
    for i in range(count):
        rng = Random(seed+i)
        x,a,b,n = fixtures[i] if fixtures else (rng.randint(38,42),rng.randint(23,47),rng.randint(22,48),2+i%3)
        host = s.get('host') or dict(seam=[[x-1,10],[x,18],[x,52],[x+1,60]],
          keepouts=[[[18,12],[24,12],[19,18]],[[55,58],[62,52],[62,58]]],
          ports=dict(J1=[14,a],J2=[66,b]))
        ledger[f'h{i:04d}'] = dict(host=host,gap=s.get('corridor_mm',4.),units=n)
    save(out/'ledger.json',ledger)


if __name__=='__main__':
    fixtures = read(Path(__file__).with_name('fixtures18d.json'))
    for name,lo,hi,v,p,seed in CASES:
        out = Path(argv[1])/name
        spec = dict(vin_V=[lo,hi],vout_V=v,rated_W=p,isolated=True,ambient_C=25,
                    profile=[dict(power_W=.1,fraction=.95),dict(power_W=p,fraction=.05)])
        setup(out,spec,len(fixtures[name]),seed+500017,fixtures[name])
        _,clock = timed(lambda:run(out,int(argv[2]),len(fixtures[name])))
        save(out/'winding-clock.json',clock)
