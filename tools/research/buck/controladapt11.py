# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent dense timing, resolution and tolerance holdouts."""
from pathlib import Path
from time import perf_counter
import sys
from adaptfab11 import jobs,write,samples,Coupled,geometry,local_mesh,run_points,manifest
from resolution11 import Full,Quadrature
from replay11 import read


def timed(j,p,cards,reference):
    start = perf_counter()
    b,a = geometry(j,p)
    if reference:
        direct = Coupled(b,b.thermal(True,.6),j[-1],a,True)
        points = run_points(direct,cards)[0]
    else:
        fast = Coupled(b,b.thermal(),j[-1],a)
        _,seed,fields = run_points(fast,cards)
        fast.thermal = local_mesh(fast.thermal,fields,.6,.9)
        points = run_points(fast,cards,seed)[0]
    return perf_counter()-start,points['points']


def timing(out,boards):
    builds,cards = samples()
    results = []
    for n,(k,i) in enumerate([('p00-0',1),('p07-1',0),('i00-000-0',2),('i00-003-1',1)]):
        item = dict(board=k,index=i)
        control = read(out/f'{k}.{i}.scan')
        for ref in (bool(n%2),not bool(n%2)):
            mode = 'reference' if ref else 'adaptive'
            elapsed,points = timed(boards[k],builds[i],cards,ref)
            item[mode] = elapsed
            item[mode+'_error'] = {metric:max(abs(a[metric]-b[metric]) for a,b in
                                      zip(points,control[mode]['points'],strict=True))
                                      for metric in ('loss_W','max_C','ripple_V')}
        print(item,flush=True)
        results.append(item)
    write(out/'timing.json',results)


def resolution(out,boards):
    builds,cards = samples()
    card = max(cards,key=lambda c:c.clock)
    for k,i in [('p00-0',1),('p07-1',0),('i00-000-0',2),('i00-003-1',1)]:
        j = boards[k]
        b,a = geometry(j,builds[i])
        field = Full(a)
        result = {}
        for pitch in (1.5,.9,.6,.4,.3):
            thermal = b.thermal(True,pitch)
            solver = Coupled(b,thermal,j[-1],a,True,sources=field,hot_model=Quadrature)
            v = solver.point(card,15)
            v.pop('loop_args')
            result[str(pitch)] = dict(v,nodes=thermal.shape[1])
            del solver,thermal
        write(out/f'{k}.depth',dict(index=i,sha=j[1],label=card.label,results=result))
        print(k,[round(x['max_C'],4) for x in result.values()],flush=True)


def holdout(out,boards):
    # Independent seed. Cross each stratified process draw with the same
    # stratified device population so input differences cannot bias ranking.
    builds,cards = samples(91107,4,64)
    write(out/'holdout.json',manifest(builds,cards))
    for name in ('p00-0','i00-001-1'):
        j = boards[name]
        for i,p in enumerate(builds):
            b,a = geometry(j,p)
            solver = Coupled(b,b.thermal(),j[-1],a)
            _,states,fields = run_points(solver,cards,lines=(15,))
            solver.thermal = local_mesh(solver.thermal,fields,.6,.9)
            local = run_points(solver,cards,states,lines=(15,))[0]
            del solver
            control = Coupled(b,b.thermal(True,.6),j[-1],a,True)
            fine = run_points(control,cards,lines=(15,))[0]
            del control
            result = dict(index=i,sha=j[1],adaptive=local,reference=fine)
            write(out/f'{name}.{i}.hold',result)
            print(name,i,max(x['max_C'] for x in fine['points']),flush=True)


if __name__=='__main__':
    out,discrete,integrated = map(Path,sys.argv[1:4])
    control = {'resolution':resolution,'timing':timing,'holdout':holdout}[sys.argv[4]]
    control(out,{j[0].stem:j for j in jobs(discrete,integrated)})
