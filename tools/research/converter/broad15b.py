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
    sources,_,stats = project(d.mesh,d.drives,4.2,{} if cache is None else cache,order=100000 if direct else 8,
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


def spectrum(phases,events,fs,band,*,filtered=True):
    # Integrate each affine interval analytically. (F-jwI) times the integral
    # equals the difference of phase-rotated endpoint states.
    n = np.arange(1,1+int(band/fs))
    jw = 2j*np.pi*n
    J = np.zeros((len(n),5),complex)
    elapsed = 0.
    for phase,event in zip(phases,events,strict=True):
        duty,F,P,_,_,_,T,_,_ = phase
        x = np.r_[event['start'],1.]
        rhs = (T @ x)*np.exp(-jw[:,None]*duty)-x
        sol = np.linalg.solve(F-jw[:,None,None]*np.eye(4),rhs[:,:,None])[:,:,0]
        J += (sol @ P.T)*np.exp(-jw[:,None]*elapsed)
        elapsed += duty
    if not filtered:
        return fs*n,J*np.sqrt(2)
    return fs*n,J*(np.sqrt(2)*np.sinc(n*fs*ASSUMPTIONS['edge_s']))[:,None]


def prepare_heat(field,limit=24<<20):
    """Precompute symmetric quadratic loss forms once per reduced field."""
    field.pop('loss_forms',None)
    src = field.get('heater',field['sources'])
    a = src.factors[:,:4]
    n = a.shape[2]
    if n>48 or len(a)*n*(n+1)*4>limit:
        return
    i,j = np.tril_indices(n)
    batches = []
    for depth in np.unique(field['thickness']):
        ids = np.flatnonzero(field['thickness']==depth)
        gram = np.empty((len(ids),len(i)))
        for start in range(0,len(ids),128):
            v = a[ids[start:start+128]]
            gram[start:start+len(v)] = (v.transpose(0,2,1) @ v)[:,i,j]
        batches.append((depth,ids,gram))
    field['loss_forms'] = src,i,j,np.where(i==j,1.,2.),batches


def joule(field,rho,phases,events,fs,dc):
    src = field.get('heater',field['sources'])
    f = src.model
    hz,raw = spectrum(phases,events,fs,f.band,filtered=False)
    J = raw*np.sinc(hz*ASSUMPTIONS['edge_s'])[:,None]
    z = (2j*np.pi/rho)*hz[:,None]*f.tau
    X = np.column_stack((J,(J @ f.g.T)*z/(1+z)))
    # Remove the DC-resistance contribution already counted for these
    # harmonics, then insert modal loss with local slab skin correction.
    correction = np.einsum('kij,ij->k',field['heat'],(raw.conj().T @ raw).real)
    a = src.factors[:,:4]
    t = field['thickness']
    result = dc/rho-correction
    forms = field.get('loss_forms')
    if forms is not None and forms[0] is src:
        _,i,j,weights,batches = forms
        for depth,ids,gram in batches:
            h = depth*np.sqrt(2j*np.pi*hz*4e-7*np.pi/(rho*1.72e-8))/2
            moment = ((X.conj().T*(h/np.tanh(h)).real) @ X).real
            result[ids] += gram @ (moment[i,j]*weights)
        require(result.min()>-1e-10 and np.isfinite(result).all(),'invalid spectral heating')
        return result*rho
    for depth in np.unique(t):
        ids = t==depth
        h = depth*np.sqrt(2j*np.pi*hz*4e-7*np.pi/(rho*1.72e-8))/2
        scale = (h/np.tanh(h)).real
        v = a[ids].reshape(-1,X.shape[1])
        if X.shape[1]<=len(hz):
            moment = ((X.conj().T*scale) @ X).real
            w = ((v @ moment)*v).sum(axis=1)
        else:
            w = (np.square(v @ X.real.T)+np.square(v @ X.imag.T)) @ scale
        result[ids] += w.reshape(-1,4).sum(axis=1)
    require(result.min()>-1e-10 and np.isfinite(result).all(),'invalid spectral heating')
    return result*rho


def coupled(m,f,vin,stress,direct=False,tol=.002,*,retry_transition=False,crossing_only=False):
    observed = set()
    temps = np.full(3,25.)
    history = []
    for iteration in range(32):
        cu,coil,switch = 1+np.array([.00393,.00393,.004])*(temps-[20,25,25])
        model = dict(m,dcr=m['dcr']*coil,switch_factor=switch)
        def heating(*args):
            watts = joule(f,stress*cu,*args)
            if f.get('domain') is not None:
                f['distribution'] = watts
            return watts
        field = dict(f,R=f['R']*cu,heat=f['heat']*cu,broadband=heating)
        row = operating(model,field,vin,stress,direct,crossing_only=crossing_only)
        observed.add(row['mode'])
        target = np.array([row['foil_C'],row['temperature_C']['L1'],row['temperature_C']['U1']])
        err = float(max(abs(target-temps)))
        if err<tol:
            row.update(iterations=iteration+1,thermal_residual_C=err,
                       factors=dict(copper=cu,winding=coil,switch=switch))
            if 'element_peak' in f:
                # Proposal scores only. No combination of unrelated maxima is
                # ever used to report electrical loss or temperature.
                np.maximum(f['element_peak'],f['distribution'],out=f['element_peak'])
            if f.get('domain') is not None and ('hot' not in f or f['hot'][0]<row['max_C']):
                f['hot'] = (row['max_C'],f['distribution'],stress*cu,vin,stress)
            if 'capture_copper' in f:
                f['capture_copper'].append(f['distribution'].copy())
            if 'capture_heat' in f:
                mesh = f['thermal']
                f['capture_heat'].append(np.r_[mesh.transfer @ f['distribution'],
                                            [row['component_W'][k] for k in f['contacts']]])
            return row
        if not np.isfinite(target).all() or min(cu,coil,switch)<=0:
            break
        history = (history+[(target,target-temps)])[-4:]
        temps = target
        if len(history)>1:
            # Anderson acceleration, constrained to the positive-temperature branch.
            residual = np.column_stack([x[1] for x in history])
            q = np.linalg.lstsq(residual[:,:-1]-residual[:,[-1]],-residual[:,-1],rcond=1e-10)[0]
            trial = np.column_stack([x[0] for x in history]) @ np.r_[q,1-q.sum()]
            if np.all(trial>=25) and max(abs(trial-target))<=3*err:
                temps = trial
    # Near a pulse limit the cold and hot iterations can switch back and
    # forth between one and two switching bridges. Recompute this case
    # on the dual-bridge branch and flag the unresolved mode for exclusion.
    if retry_transition and 'crossing' in observed and len(observed)>1:
        row = coupled(m,f,vin,stress,direct,tol,crossing_only=True)
        return dict(row,transition_unresolved=True)
    raise ArithmeticError('thermal feedback unresolved')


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
