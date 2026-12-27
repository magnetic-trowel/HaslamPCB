# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Cold board assembly and all 18 operating points, alternated by board."""
from pathlib import Path
from time import perf_counter
import sys
from coupled11 import Coupled,extrude,sweep
from fab11 import Fabricated,BUILDS
from corners11 import jobs,digest,write
from replay11 import read


def timed(j,index,reference):
    path,sha,_,d = j
    if sha!=digest(path):
        raise ValueError('changed board')
    start = perf_counter()
    p = BUILDS[index]
    domain = Fabricated(path,d,p)
    m = domain.thermal(reference)
    assembly = extrude(domain.mesh,domain.drives,1,band=78e6,eps_r=p.er,grant=4<<30,assembly=True)
    common = perf_counter()-start
    solver = Coupled(domain,m,d,assembly,reference)
    setup = perf_counter()-start
    points = sweep(solver)
    return dict(common=common,setup=setup,seconds=perf_counter()-start),points


def timing(out,boards):
    results = []
    for i,(name,index) in enumerate([('p00-0',1),('p07-1',0),('i00-000-0',1),('i00-003-1',2)]):
        row = dict(board=name,index=index)
        control = read(out/f'{name}.{index}.pair')
        for ref in (bool(i%2),not bool(i%2)):
            method = 'direct' if ref else 'fast'
            t,points = timed(boards[name],index,ref)
            row[method] = t
            for x,y in zip(points,control[method]['points'],strict=True):
                if any(abs(x[k]-y[k])>1e-9 for k in ('max_C','loss_W','ripple_V','peak_A')):
                    raise ValueError('different operating point')
        print(name,row['fast']['seconds'],row['direct']['seconds'],flush=True)
        results.append(row)
    write(out/'timing.json',results)


if __name__=='__main__':
    out,discrete,integrated = map(Path,sys.argv[1:4])
    timing(out,{j[0].stem:j for j in jobs(discrete,integrated)})
