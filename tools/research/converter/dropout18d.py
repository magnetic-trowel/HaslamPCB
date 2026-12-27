# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Retain both reset hypotheses and refine the low-line time step."""
from concurrent.futures import ProcessPoolExecutor
from sys import argv
from pathlib import Path
from transient18d import bind,verify,read,save


def probe(task):
    x,s,reset,step = task
    d = bind(x)
    d['law']['output_reset'] = reset
    z = verify(s,d,s['vin_V'][0],step)
    return dict(z,controller=x['part'],uH=x['design']['uH'],output_reset=reset,
                within_clock=z['max_rate_Hz']<=d['law']['clock'])


if __name__=='__main__':
    base = Path(argv[1])/'cell'
    a = read(base/'audit.json')
    tasks = [(a['leaders'][g],a['spec'],reset,step) for g in read(base/'transients.json')
             for reset in (False,True) for step in (10e-9,5e-9)]
    checks = []
    with ProcessPoolExecutor(int(argv[2])) as pool:
        for z in pool.map(probe,tasks):
            checks.append(z)
            print(z['controller'],z['output_reset'],z['final_range_V'],z['within_clock'],flush=True)
            save(base/'dropout.json',checks)
