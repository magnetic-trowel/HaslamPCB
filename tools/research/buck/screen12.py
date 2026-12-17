# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Stress-first field screen. Only scalar magnetic integrals survive a layout edit."""
from pathlib import Path
from time import perf_counter
import sys
import numpy as np

from adaptfab11 import thermal_geometry,extrude,local_mesh
from fab11 import Fabricated
from fresh12 import scenarios,options,envelope,points,digest,Coupled,run_points,write


def prior_cache(path):
    if path is None:
        return {}
    with np.load(path,allow_pickle=False) as data:
        keys = {(1,tri.tobytes(),float(t)):i for i,(tri,t) in
                enumerate(zip(data['xyz'],data['thickness'],strict=True))}
        return dict(indices=keys,matrix=data['matrix'])


def screen(job,cache_dir,parent=None):
    start = perf_counter()
    path,sha,_,d = job
    if digest(path)!=sha:
        raise ValueError('board changed')
    p,cards = scenarios()[1]
    prior = prior_cache(cache_dir/(parent+'.npz') if parent else None)
    domain = thermal_geometry(Fabricated(path,d,p))
    mesh = domain.mesh
    t = perf_counter()
    assembly = extrude(mesh,domain.drives,1,band=78e6,eps_r=p.er,grant=4<<30,assembly=True,cache=prior)
    extraction = perf_counter()-t
    retained,faces = prior['retained'],prior['faces']
    np.savez(cache_dir/(path.stem+'.npz'),xyz=mesh.xyz,thickness=mesh.thickness,matrix=prior['matrix'])
    del prior
    solver = Coupled(domain,domain.thermal(),d,assembly)
    _,states,fields = run_points(solver,cards[:2])
    solver.thermal = local_mesh(solver.thermal,fields,.6,.9)
    batch = run_points(solver,cards,states)[0]
    rows = [(1,r) for r in points({'screen':batch},d,'screen',cards)]
    if digest(path)!=sha:
        raise ValueError('board changed')
    return dict(seconds=perf_counter()-start,rows=rows,results={q.key:envelope(rows,q) for q in options(d)},
                extraction_s=extraction,retained=retained,faces=faces)


def save_screen(out,cache_dir,data,routes,d,*,snapshot=None):
    from solve12d import stage
    name = data['name']
    job = out/(name+'.kicad_pcb'),data['sha'],data['stack'],d
    data['fast'] = stage(job,1,cache_dir,data.get('parent'),snapshot=snapshot)
    data['fast'].update(resolved=True,**{k:data['fast']['stats'][k] for k in ('faces','retained')})
    write(out/(name+'.routes'),routes)
    write(out/(name+'.json'),data)
    print(name,'screen',round(data['fast']['seconds'],2),file=sys.stderr,flush=True)
    return name
