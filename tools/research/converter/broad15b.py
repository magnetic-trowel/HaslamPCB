# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Routed current diffusion, finite-thickness slab loss and thermal feedback."""
from time import perf_counter
import numpy as np
from board15 import StageBoard,thermal_geometry,thermal
from field12d import project
from energy15f import verified_kernel
from catalog13 import require
from stage15 import ASSUMPTIONS
from switch15 import operating

BAND = 64e6


def field_options(record):
    # A large plane adds many interior circulation modes. Keep the search
    # and direct reference on identical meshes. Audit discretization separately.
    if 'spread_mm' not in record:
        return {}
    if record.get('adaptive'):
        return dict(span=record['span_mm'],adaptive=True,grant=4<<30,resolved_mm=record.get('resolved_mm',0.))
    return dict(span=record['span_mm'],grant=10<<30)


def extract(path,m,direct=False,span=1.5,band=BAND,*,repair_seams=False,density=False,grant=4<<30,adaptive=False,resolved_mm=0.,assembly=None):
    start = perf_counter()
    history = []
    if adaptive:
        from adaptive15e import adapt
        from package15b import drives
        def domain(pitch):
            return StageBoard(path,m['kind'],pitch,True,repair_seams=repair_seams)
        d = domain(span)
        def build(pitch):
            return (d if pitch==span else domain(pitch)).mesh
        d.mesh,history = adapt(build,drives(m['kind']),band,grant,span,resolved_mm=resolved_mm)
    else:
        d = StageBoard(path,m['kind'],span,True,repair_seams=repair_seams)
    d = thermal_geometry(d)
    return assemble(d,direct,band,grant,density,history,start,assembly)


def assemble(d,direct,band,grant,density,history,start,assembly,*,cache=None,reuse=None):
    evidence = {}
    if assembly is None:
        assembly = dict(kernel=verified_kernel(evidence))
    sources,_,stats = project(d.mesh,d.drives,d.process.er if hasattr(d,"process") else 4.2,{} if cache is None else cache,order=100000 if direct else 8,
                              band=band,grant=grant,**assembly)
    evidence.update(check=stats['energy'],check_s=stats['energy_s'],tau_min_s=stats['tau_min_s'])
    f = sources.model
    # Static flux derivative for the series inductor path. Use the instantaneous
    # high-frequency inductance at the commutations.
    L = f.L.copy()
    L[4,4] += np.dot(f.g[:,4]**2,f.tau)
    a = sources.factors[:,:4,:5]
    heat = a.transpose(0,2,1) @ a
    require(np.allclose(heat.sum(axis=0),f.R,atol=1e-9,rtol=1e-8),'DC loss mismatch')
    t = perf_counter()
    if reuse is None:
        mesh = thermal(d)
    else:
        # Within one geometry the thermal operator stays fixed. Each magnetic
        # triangulation still needs its own conservative source transfer.
        from copy import copy
        require(reuse.domain is d,'thermal cache domain mismatch')
        mesh = copy(reuse)
        mesh.transfer = d.transfer(mesh.tri)
    return dict(energy=evidence,integrals_s=stats['integrals_s'],mesh_history=history,domain=d if density else None,R=f.R,L=L,heat=heat,thermal=mesh,contacts=list(d.contacts),
                sources=sources,thickness=d.mesh.thickness,field_s=t-start,thermal_s=perf_counter()-t,
                faces=len(a),modes=len(f.tau),cycles=stats['cycles'])


from haslam.physics import electrothermal as _thermal
from haslam.physics.electrothermal import prepare_heat


def spectrum(phases,events,fs,band,*,filtered=True):
    return _thermal.spectrum(phases,events,fs,band,filtered=filtered,edge_s=ASSUMPTIONS['edge_s'])


def joule(field,rho,phases,events,fs,dc):
    return _thermal.joule(field,rho,phases,events,fs,dc,edge_s=ASSUMPTIONS['edge_s'])


def coupled(m,f,vin,stress,direct=False,tol=.002,*,retry_transition=False,crossing_only=False):
    return _thermal.coupled(m,f,vin,stress,direct,tol,operating=operating,edge_s=ASSUMPTIONS['edge_s'],
                            retry_transition=retry_transition,crossing_only=crossing_only)


def simulate(m,f,stresses,direct=False,*,retry_transition=False):
    from stage15 import operating_cases
    rows = []
    for t in stresses:
        for v,i in operating_cases(m):
            row = coupled(dict(m,io=i),f,v,t,direct,retry_transition=retry_transition)
            # Coupling and efficiency also need the rated-only operating current.
            row['current_A'] = i
            rows.append(row)
    return rows
