# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Fixed fresh briefs and new host reservations for M18b."""
from pathlib import Path
import sys
from provider18 import create,read,save,inspect,search,response,require
from study16d import timed

CASES = [('cell',2,4.3,1.81,.0905,1839903),('logic',18,30,5,5,1831231),
         ('stepup',9,15,12,4.2,1832083),('low',15,24,3.3,4.95,1833087)]


def prepare(folder,case):
    name,lo,hi,vo,p,seed = case
    small = name=='cell'
    if not folder.exists():
        profile = '5 mA 80%, 25 mA 15%, 50 mA 5%' if small else '95% at 0.1 W and 5% rated'
        text = f'Isolated flyback {lo} to {hi} V DC to {vo} V at {p} W. {profile}. 4 mm gap, 25 C ambient.'
        create(text,folder,demo=True,part='LT1615' if small else 'LT8302')
        j = read(folder/'flyback.json')
        r = j['request']
        r.update(vin_V=[lo,hi],vout_V=vo,rated_W=p)
        r['profile'][-1]['power_W'] = p
        sign = 1 if seed%4==3 else -1
        mid = 39+CASES.index(case)
        r['host'] = dict(seam=[[mid-sign,10],[mid+sign,28],[mid,43],[mid-sign,60]],
              keepouts=[[[18,11],[26,11],[19,20]],[[55,58],[64,51],[64,58]]],
              ports={'J1':[14,31+CASES.index(case)*3]})
        save(folder/'flyback.json',j)
    report,j,options = inspect(folder)
    require(report['status']=='research_ready',str(report))
    return j,options


def run(root,n,workers,only=None):
    for case in CASES:
        name,*_,seed = case
        if only and only!=name:
            continue
        folder = root/name
        out = folder/'out'
        if (out/'clock.json').exists():
            continue
        j,options = prepare(folder,case)
        a,clock = timed(lambda:search(out,j,options,budget=n if name!='cell' else max(n//2,1),
                                    seed=seed,workers=workers))
        save(out/'winner.json',response(out,a))
        save(out/'clock.json',clock)
        print(name,len(a['ranked']),len(a['front']),clock,flush=True)


if __name__=='__main__':
    run(Path(sys.argv[1]),int(sys.argv[2]),int(sys.argv[3]),*sys.argv[4:])
