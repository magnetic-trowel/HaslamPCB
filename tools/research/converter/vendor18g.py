# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent cold-start and steady-state challenges, unmodified TI archives."""
from vendor18f import simulate,MODELS,ThreadPoolExecutor,Path,save,argv
from concurrent.futures import as_completed

if __name__=='__main__':
    root = Path(argv[1])
    cold = argv[2] in ('cold','startup40')
    rescue = argv[2]=='startup40'
    config = {}
    retry = argv[2] in ('retry','mid')
    if retry or argv[2]=='winner':
        from caps18g import capacitor
        from kit13 import read
        from audit18f import resolve
        base = root/'modern'
        b,x = resolve(read(base/'ledger.json'),read(base/'summary.json')['leader'])
        d = x['design']
        if d['part']!='TPS628437DRLR' or d['uH']!=1:
            raise ValueError('no matching vendor bench')
        cap = capacitor(d['C2'],1.8)
        config = dict(cout=cap['typ'],esr=cap['esr'])
    rows = []
    with ThreadPoolExecutor(3 if config else 4) as pool:
        tasks = [pool.submit(simulate,(root,p,v,i,cold,
                 dict(**config,regularized=retry or rescue,step=dt,duration=.000080 if argv[2]=='mid' else .000030 if retry else .0014 if cold else .000080 if config else .000035,timeout=220 if rescue else 480 if cold else 95,
                      tol=.01 if dt in (120e-9,40e-9) else .005)))
                 for dt in ([120e-9] if rescue else [120e-9,60e-9] if cold else [120e-9] if retry else [40e-9])
                 for v in ([2,4.3] if cold else [3.15] if argv[2]=='mid' else [2] if retry else [2,3.15,3.6,4.3])
                 for i in ([5] if cold or argv[2]=='mid' else [5,25,50]) for p in (['TPS62840'] if rescue else ['TPS628437'] if config else MODELS)]
        for future in as_completed(tasks):
            x = future.result()
            rows.append(x)
            print(x,flush=True)
            save(root/(argv[2]+'.json'),rows)
