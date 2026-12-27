# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Recheck representatives using dense QR, legacy heat assembly and cold nonlinear starts."""
import sys
from math import isfinite
from collections import Counter
from pathlib import Path
from time import perf_counter
from audit14b import models_for,key
from layout14 import job,file_hash
from replay13 import Inputs,decode
from kit13 import read,save
from adaptfab11 import geometry
from coupled11 import Coupled


def control(out,name,model):
    t = perf_counter()
    record = read(out/(name+'.json'))
    board,app = job(model,record,out/(name+'.kicad_pcb'))
    baseline = read(out/(name+'.cold'))
    if file_hash(board[0])!=baseline['sha'] or baseline['sha']!=record['sha']:
        raise ValueError('stale control')
    oracle = {key(s):s[1] for s in baseline['rows']}
    delta = Counter()
    rows = []
    for i,build in enumerate(app['builds']):
        process,cards = decode(build,Inputs())
        domain,assembly = geometry(board,process)
        solver = Coupled(domain,domain.thermal(True,.6),model['choice'],assembly,True,application=app)
        for c in cards:
            for x in app['cases']:
                v = solver.point(c,x.vin_V,ambient=x.ambient_C,operating=x)
                v.pop('loop_args')
                ref = oracle[i,c.label,x.vin_V,x.current_A]
                if v['reasons']!=ref['reasons']:
                    raise ValueError('different feasibility')
                for axis in ('efficiency','loss_W','ripple_V','max_C','headroom_A','peak_A','copper_W'):
                    if not isfinite(v[axis]-ref[axis]):
                        raise ValueError('nonfinite comparison')
                    delta[axis] = max(delta[axis],abs(v[axis]-ref[axis]))
                rows.append((i,dict(v,card=c.label,vin=x.vin_V)))
        del solver,domain,assembly
    if len(rows)!=len(oracle):
        raise ValueError('incomplete QR coverage')
    return dict(sha=record['sha'],seconds=perf_counter()-t,max_abs=delta,rows=rows)


def check(out,names):
    models = models_for(out)
    for name in names:
        model = models[read(out/(name+'.json'))['card']]
        result = control(out,name,model)
        save(out/(name+'.qr'),result)
        print(name,result['seconds'],result['max_abs'],flush=True)


if __name__=='__main__':
    check(Path(sys.argv[1]),sys.argv[2:])
