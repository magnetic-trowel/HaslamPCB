# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reproduce the two-load study or resume on immutable saved inputs."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys
from audit14 import prepare,ROOT,read,save
from buck16b import setup,restore,generate,batch,evolve,publish,retry,AXES


def problem(folder,rail):
    rated = read(ROOT/'rails14.json')[rail]
    _,data = prepare(folder,rated)
    r = data['request']
    v = rated['vout_nominal_V']
    amps = rated['current_out_A'] if 'current_out_A' in rated else rated['power_out_W']/v
    for j,vin in enumerate(rated['vin_V']):
        r['scenarios']['part'+str(j)] = dict(input='input',output='output',vin_V=vin,
                                              vout_V=v,current_A=.75*amps)
    r['assumptions'] = ['Steady 75% and rated load at 25 C']
    save(folder/'request.json',r)


def run(root,action,workers):
    with ProcessPoolExecutor(workers) as pool:
        for rail,n,count in [('original',160,40),('industrial',56,12)]:
            out = root/(rail+'-run')
            if action=='route':
                folder = root/(rail+'-job')
                problem(folder,rail)
                h,models = setup(folder,out)
                generate(pool,out,h,models,n)
                continue
            h,models = restore(out)
            if action in ('fast','cold'):
                batch(pool,out,models,read(out/'gen0.json')['names'],action=='cold')
            elif action=='evolve':
                evolve(pool,out,h,models,n,count,AXES)
            elif action=='control':
                batch(pool,out,models,read(out/'screen.json')['names'],True)
                retry(out,models,read(out/'screen.json')['names'],True)
                publish(out,models)
                from audit16b import audit
                audit(out)
            else:
                raise ValueError('unknown experiment')


if __name__=='__main__':
    run(Path(sys.argv[1]),sys.argv[2],int(sys.argv[3]))
