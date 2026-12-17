# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Load-driven thermal meshes with electrical feedback and matched controls."""
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from pathlib import Path
from time import perf_counter
import sys
import numpy as np
import shapely as sh
from coupled11 import Coupled,extrude,cycle_field,prism_sources,margins,options
from thermal86 import Native,triangulate
from fab11 import Fabricated
from sample11 import samples,manifest
from corners11 import jobs,write,digest


def marking(model,fields,fraction):
    """Mark cells by normalized dissipation. Keep a halo and a sparse far field."""
    if not 0<fraction<=1 or not fields:
        raise ValueError('need heat fields and a positive marking fraction')
    f = model.faces
    score = np.zeros(len(f))
    for grid in fields:
        power = np.zeros_like(score)
        for T,k in zip(grid,model.sheet,strict=True):
            grad = np.einsum('ni,nij->nj',T[f],model.grads)
            power += (grad**2).sum(1)*k*model.area
        power += model.h*1e-6*model.area*(grid[:,f].mean(2)**2).sum(0)
        if not np.isfinite(power).all() or power.sum()<=0:
            raise ArithmeticError('invalid heat indicator')
        score = np.maximum(score,power/power.sum())
    order = np.argsort(-score,kind='stable')
    count = np.searchsorted(np.cumsum(score[order]),fraction*score.sum())+1
    hot = np.zeros(len(model.tri.simplices)+1,bool)
    ids = model.tri.find_simplex(model.tri.points[f[order[:count]]].mean(1))
    if min(ids)<0:
        raise ArithmeticError('lost thermal elements')
    hot[ids] = True
    for _ in range(2):
        hot[model.tri.neighbors[np.flatnonzero(hot)]] = True
        hot[-1] = False
    return hot


def local_mesh(model,fields,pitch,fraction):
    domain = model.domain
    hot = marking(model,fields,fraction)
    origin = np.array(domain.outline.bounds[:2])
    def keep(grid):
        far = (np.floor((grid-origin)/pitch).astype(int)%3==1).all(axis=1)
        return hot[model.tri.find_simplex(grid)]|far
    tri = triangulate(domain.lines,domain.outline,pitch,holes=domain.holes,keep_grid=keep)
    return Native(domain,tri,h=model.h)


def run_points(solver,cards,initial=None,*,lines=(11,13,15)):
    rows,states,fields = [],{},[]
    for c in cards:
        for vin in lines:
            key = c.label,vin
            capture = {}
            p = solver.point(c,vin,probe=capture,initial=initial.get(key) if initial else None)
            states[key] = capture['state']
            fields.append(capture['board'])
            args = p.pop('loop_args')
            loops = {} if solver.d.integrated else {q.key:margins(*args,c.network(q)) for q in options(solver.d)}
            rows.append(dict(p,card=c.label,vin=vin,loops=loops))
    return dict(points=rows,nodes=solver.thermal.shape[1]),states,fields


def thermal_geometry(domain):
    # Triangulation nodes interfaces on a 1 nm grid. Measure FEM coverage
    # against the same snapped contours, retaining the original topology test.
    def snap(g):
        return sh.set_precision(sh.set_precision(g,1e-6),0.)
    domain.foils = list(map(snap,domain.foils))
    domain.pads = list(map(snap,domain.pads))
    domain.holes = snap(domain.holes)
    domain.lines = [g.boundary for g in [domain.outline,*domain.foils,*domain.pads,domain.holes]]
    return domain


def geometry(j,process):
    path,sha,_,d = j
    if digest(path)!=sha:
        raise ValueError('board changed')
    domain = thermal_geometry(Fabricated(path,d,process))
    return domain,extrude(domain.mesh,domain.drives,1,band=78e6,eps_r=process.er,grant=4<<30,assembly=True)


def compare(j,process,cards,*,pitch=.6,fraction=.9,reference=True):
    path,sha,stack,d = j
    if digest(path)!=sha or not 0<pitch<1.5:
        raise ValueError('board mismatch or invalid target pitch')
    start = perf_counter()
    domain,assembly = geometry(j,process)
    field = cycle_field(*assembly[0])
    common = perf_counter()-start
    def project(order):
        return prism_sources(assembly,order,solver=lambda *args:field)
    t = perf_counter()
    coarse = domain.thermal()
    fast = Coupled(domain,coarse,d,assembly,sources=project(4))
    base,states,fields = run_points(fast,cards)
    base['seconds'] = perf_counter()-t
    t = perf_counter()
    fast.thermal = local_mesh(coarse,fields,pitch,fraction)
    refined,_,_ = run_points(fast,cards,states)
    refined['seconds'] = perf_counter()-t
    result = dict(board=path.stem,sha=sha,choice=asdict(d),process=asdict(process),pitch=pitch,
                  fraction=fraction,coarse=base,adaptive=refined,common=common,release=False)
    if reference:
        t = perf_counter()
        control = Coupled(domain,domain.thermal(True,pitch),d,assembly,True,sources=project(8))
        truth,_,_ = run_points(control,cards)
        truth['seconds'] = perf_counter()-t
        result['reference'] = truth
    if digest(path)!=sha:
        raise ValueError('board changed')
    return result


def worker(task):
    out,j,i,p,cards = task
    name = j[0].stem
    try:
        t = perf_counter()
        result = compare(j,p,cards)
        result.update(index=i,cards=[asdict(c) for c in cards])
        write(out/f'{name}.{i}.scan',result)
        print(name,i,round(perf_counter()-t,2),flush=True)
    except Exception as e:
        print('FAILED',name,i,type(e).__name__,str(e)[:150],flush=True)
        return name,i


if __name__=='__main__':
    out,discrete,integrated = map(Path,sys.argv[1:4])
    out.mkdir(exist_ok=True)
    builds,cards = samples()
    write(out/'samples.json',manifest(builds,cards))
    tasks = [(out,j,i,p,cards) for j in jobs(discrete,integrated) for i,p in enumerate(builds)]
    if '--retry' in sys.argv:
        tasks = [t for t in tasks if not (out/f'{t[1][0].stem}.{t[2]}.scan').exists()]
    with ProcessPoolExecutor(3) as pool:
        failed = list(filter(None,pool.map(worker,tasks)))
    if failed:
        raise RuntimeError(failed)
