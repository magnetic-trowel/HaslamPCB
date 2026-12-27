# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare AMR to independently triangulated QR controls, retaining every ID."""
from pathlib import Path
import csv
import json
import numpy as np
from auditloops10 import read,error,metrics,skyline,KINDS,write
from pareto10 import prune,shortlist


def audit(root):
    rows = read(root,20)
    for k,r in rows.items():
        for name,ext in [('base','1.ref'),('amr','1.1.amr'),('reference','0.7.ref')]:
            sample = json.loads((root/(k+'.'+ext)).read_text())
            if sample['sha']!=r['sha']:
                raise ValueError('stale '+k)
            r[name] = sample
    results = {}
    ledger = []
    for kind in KINDS:
        group = {k:r for k,r in rows.items() if k.startswith(kind+'-')}
        def vectors(key):
            return {k:metrics(r,key) for k,r in group.items()}
        a,b,c = map(vectors,('amr','reference','base'))
        kept,chosen = prune(a),shortlist(a,2)
        if kept!=skyline(a):
            raise ArithmeticError('inconsistent dominance')
        exact = skyline(b)
        verified = prune({k:b[k] for k in chosen})
        directions = []
        for j in range(3):
            def delta(v):
                return np.diff(np.array(list(v.values()))[:,j].reshape(-1,2),axis=1).ravel()
            x,y = delta(a),delta(b)
            directions.append(dict(correct=int(sum(x*y>0)),total=int(sum(y!=0)),
                              max_missed=float(max(abs(y[x*y<=0]),default=0))))
        results[kind] = dict(reference=len(exact),predicted=len(kept),shared=len(kept&exact),
                             missing=sorted(exact-kept),refined=len(chosen),recovered=len(verified&exact),
                             extra=sorted(verified-exact),direction=directions)
        for k,r in group.items():
            step = r['amr']['history'][0]
            ledger.append([k,r['sha'],step['before'],step['faces'],*step['marks'],
                           error(r,'base','reference'),error(r,'amr','reference'),
                           r['amr']['seconds'],r['reference']['seconds'],
                           *a[k][:3],*b[k][:3],r['area'],k in kept,k in chosen,k in exact])
    with (root/'adaptive.csv').open('w',newline='') as f:
        w = csv.writer(f,lineterminator='\n')
        w.writerow(['id','sha256','initial_faces','adaptive_faces','contacts','narrow','heat','jump',
                    'base_error','adaptive_error','adaptive_s','reference_s',
                    'R_ohm','L_H','M_H','ref_R_ohm','ref_L_H','ref_M_H','area_mm2','predicted','refine','front'])
        w.writerows(ledger)
    write(root/'adaptive.json',results)
    for code in ('base','amr'):
        v = [error(r,code,'reference') for r in rows.values()]
        print(code,np.percentile(v,[50,95,100]))
    print('work',sum(r['amr']['seconds'] for r in rows.values()),sum(r['reference']['seconds'] for r in rows.values()))
    return results


if __name__=='__main__':
    import sys
    for name,r in audit(Path(sys.argv[1])).items():
        print(name,r)
