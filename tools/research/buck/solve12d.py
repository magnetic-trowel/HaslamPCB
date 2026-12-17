# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""One full-resolution process solve, shared by selection and verification."""
from time import perf_counter
import numpy as np
from adaptfab11 import thermal_geometry,Fabricated,margins
from fresh12 import Coupled,scenarios,options,points,envelope,digest
from heat12d import Mixer,CompactHeat,thermal
from field12d import project
from screen12 import prior_cache


def simulate_batch(solver,cards,*,order=(13,11,15)):
    states = {}
    rows = []
    counts = []
    d = solver.d
    networks = options(d)
    operating = getattr(solver,'application',None) or {}
    cases = operating.get('cases')
    sweep = [(x.vin_V,dict(operating=x,ambient=x.ambient_C)) for x in cases] if cases else [(v,{}) for v in order]
    for card in cards:
        for vin,params in sweep:
            initial = states.get(vin,states.get(sweep[0][0]))
            capture = {}
            mix = Mixer(initial is None)
            try:
                point = solver.point(card,vin,initial=initial,probe=capture,acceleration=mix,**params)
            except (ArithmeticError,ValueError):
                # Neither an extrapolation nor a truncated warmup may reject a circuit.
                point = solver.point(card,vin,probe=capture,**params)
            counts.extend(mix.counts)
            states[vin] = capture['state']
            args = point.pop('loop_args')
            loops = {} if d.integrated else {q.key:margins(*args,card.network(q),operating=params.get('operating')) for q in networks}
            rows.append(dict(point,card=card.label,vin=vin,loops=loops))
    return dict(points=rows,harmonic_evaluations=sum(counts),iterations=len(counts))


def stage(job,index,cache_dir=None,parent=None,*,kernel=None,snapshot=None,scenario=None,application=None):
    start = perf_counter()
    path,sha,_,d = job
    if digest(path)!=sha:
        raise ValueError('board changed')
    p,cards = scenarios()[index] if scenario is None else scenario
    b = thermal_geometry(Fabricated(path,d,p,snapshot=snapshot))
    cache,prior = {},None
    if parent and cache_dir is not None:
        file = cache_dir/(parent+'.npz')
        cache = prior_cache(file)
        with np.load(file,allow_pickle=False) as saved:
            prior = saved['mass'],saved['factor']
    setup = perf_counter()-start
    sources,(mass,factor),stats = project(b.mesh,b.drives,p.er,cache,prior,
                                         **({'kernel':kernel} if kernel else {}))
    if cache_dir is not None:
        np.savez(cache_dir/(path.stem+'.npz'),xyz=b.mesh.xyz,thickness=b.mesh.thickness,
                 matrix=cache['matrix'],mass=mass,factor=factor)
    stats.update(setup_s=setup,retained=cache['retained'],faces=cache['faces'])
    del prior,cache,mass,factor
    t = perf_counter()
    mesh = thermal(b)
    stats.update(mesh_s=perf_counter()-t,nodes=mesh.shape[1])
    solver = Coupled(b,mesh,d,None,True,sources=CompactHeat(sources),application=application)
    t = perf_counter()
    batch = simulate_batch(solver,cards)
    stats.update(iteration_s=perf_counter()-t,iterations=batch['iterations'],
                 harmonic_evaluations=batch['harmonic_evaluations'])
    cases = application.get('cases') if application else None
    rows = [(index,r) for r in points({'batch':batch},d,'batch',cards,
                                      **({'cases':cases} if cases else {}))]
    if digest(path)!=sha:
        raise ValueError('board changed')
    return dict(seconds=perf_counter()-start,rows=rows,stats=stats,
                results={q.key:envelope(rows,q) for q in options(d)})


def complete(job,stressed):
    base = stage(job,0)
    rows = base['rows']+stressed['rows']
    d = job[-1]
    return dict(seconds=base['seconds'],rows=rows,stats=base['stats'],
                results={q.key:envelope(rows,q) for q in options(d)})
