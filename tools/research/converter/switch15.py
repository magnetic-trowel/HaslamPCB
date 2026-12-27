# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Periodic affine state propagation for CCM boost and non-inverting bridge stages."""
import numpy as np
from scipy.linalg import expm
from numba import njit
from scipy.optimize import brentq
from stage15 import ASSUMPTIONS as A,states,modes,bridge_current
from catalog13 import require

I,V,W,ONE = np.eye(4)
NODES,WEIGHTS = np.polynomial.legendre.leggauss(8)
E = np.eye(5)
CI,CO = E[0]-E[2],E[3]-E[1]


@njit(cache=True)
def samples(F,d,x,nodes):
    # Affine generators can have Jordan blocks during freewheel.
    # Apply the Taylor series on scaled intervals, without diagonalizing.
    n = max(1,int(np.ceil(d*np.max(np.sum(np.abs(F),axis=1))/4)))
    X = np.empty((len(nodes),4))
    for j in range(len(nodes)):
        h = d*(nodes[j]+1)/(2*n)
        y = x.copy()
        for k in range(n):
            term = y.copy()
            for i in range(1,48):
                term = (F@term)*(h/i)
                y += term
                if np.max(np.abs(term))<1e-15:
                    break
        X[j] = y
    return X


def segment(m,R,L,vin,a,b,stress):
    # Port columns correspond to source current, load current, a*i, b*i, i.
    # Capacitor charge currents are source-a*i and b*i-load.
    io = m['io']
    k = np.array([0.,0.,a,b,1.])
    base = np.outer(k,I)+np.outer(E[1],io*ONE)
    g = R+A['source_ohm']*np.outer(E[0],E[0])
    g = g+stress*(A['esr_in']*np.outer(CI,CI)+A['esr_out']*np.outer(CO,CO))
    source = (vin*ONE-V-g[0]@base)/g[0,0]
    P = base+np.outer(E[0],source)
    ron = m['card']['ron_typ_ohm']
    diode = m['kind']=='diode' and b
    if m['kind']=='four':
        sw = ron[1-a]+ron[2+b]
    else:
        sw = 0 if diode else ron[b]
    drop = A['diode_V'] if diode else 0.
    sw *= m.get('switch_factor',1.)
    series = stress*(sw+m['dcr']+(A['diode_ohm'] if diode else 0))
    slope = (a*V-b*W-k@g@P-series*I-drop*ONE)/(m['L']+L[4,4])
    scale = .8 if stress>1 else 1.
    F = np.vstack([slope,CI@P/(A['cin_F']*scale),CO@P/(m['C']*scale),np.zeros(4)])
    return F,P,W-g[1]@P,sw*stress,diode


def operating(m,field,vin,stress,direct=False,*,crossing_only=False,circuit_only=False):
    if 'magnet' in m:
        # Piecewise-linear typical DC bias at the operating load. The
        # stressed build combines slow clock and low initial inductance.
        x,y = zip(*m['magnet']['typical_drop_fraction_by_A'])
        bias = bridge_current(m['kind'],vin,m['vo'],m['io'])
        require(bias<=x[-1],'outside magnetic characterization')
        scale = 1-m['magnet']['tolerance'] if stress>1 else 1.
        m = dict(m,L=m['L']*scale*(1-np.interp(bias,x,y)),
                 fs=m['clock_Hz'][0 if stress>1 else 1])
    fs = m['fs']
    R,L = field['R']*stress,field['L']
    # Source and load returns flow in opposite directions on the host.
    shared = field.get('host_return_ohm',0.)
    boundary = field.get('host_network')
    if boundary is not None:
        require(not shared,'duplicate external return')
        R = R.copy()
        R[:2,:2] += boundary.R
    if shared:
        require(np.isfinite(shared) and shared>0,'invalid host return')
        common = E[0]-E[1]
        R = R+shared*np.outer(common,common)
    kind = m['kind']
    seg = {(a,b):segment(m,R,L,vin,a,b,stress) for a,b in [(1,0),(1,1),(0,1)]}
    forced = m.get('forced_pwm_profile',False)
    if forced:
        from duty16aa import supports
        require(supports(m),'unverified reverse-current mode')
    def run(mode,q,detail=False):
        if mode=='dcm':
            on,off = q
            seq = [(on,1,0),(off,1,1),(1-on-off,0,0)]
        else:
            seq = states(kind,mode,q)
        # Augment the three dynamic states by a constant and output integral.
        M = np.eye(5)
        phases = []
        for duty,a,b in seq:
            F,P,out,sw,diode = seg[a,b]
            B = np.zeros((5,5))
            B[:4,:4],B[4,:4] = F/fs,out
            T = expm(B*duty)
            M = T@M
            phases.append((duty,F/fs,P,out,sw,diode,T[:4,:4],a,b))
        x = np.r_[np.linalg.solve(np.eye(3)-M[:3,:3],M[:3,3]),1.]
        mean = M[4,:4]@x
        if not detail:
            return (mean-m['vo'],x[0]) if mode=='dcm' else mean-m['vo']
        initial = x.copy()
        peak,low,high,valley = x[0],np.inf,-np.inf,x[0]
        heat = dict.fromkeys(field['contacts'],0.)
        rms = np.zeros((5,5))
        source = switch = 0.
        events = []
        for j,(d,F,P,out,sw,diode,T,a,b) in enumerate(phases):
            start = x.copy()
            last = phases[j-1]
            da,db = a-last[-2],b-last[-1]
            loop = np.array([0.,0.,da,db,0.])
            stray = float(loop@L@loop)
            switch += .5*fs*(stray*x[0]**2+A['edge_s']*(abs(x[0]) if forced else x[0])*(abs(da)*vin+abs(db)*m['vo']))
            # Unclamped boost node tracks VIN during the zero-current
            # interval. No output diode or inductor current in that interval.
            node = vin/m['vo'] if mode=='dcm' and not a else b
            events.append(dict(fraction=d,a=a,b=node,loop_H=stray,start=x[:3].tolist()))
            # Independent reference propagates each quadrature point directly.
            times = (NODES+1)*d/2
            avg = WEIGHTS*d/2
            if mode=='dcm' and not a and -d*F[1,1]>5:
                # The source RC transient can occupy a tiny fraction of a
                # skipped period. Split off the first 40 time constants.
                cuts = np.r_[np.arange(0,min(40.,-d*F[1,1]),4.)/(-F[1,1]),d]
                avg = np.outer(np.diff(cuts)/2,WEIGHTS).ravel()
                times = (cuts[:-1,None]+np.outer(np.diff(cuts)/2,NODES+1)).ravel()
                X = np.array([expm(F*u)@x for u in times])
            elif direct:
                X = np.array([expm(F*u)@x for u in times])
            else:
                X = samples(F,d,x,NODES)
            x = T@x
            require(np.isfinite(X).all(),'unstable trajectory')
            J = X@P.T
            rms += J.T@(avg[:,None]*J)
            source += avg@J[:,0]
            i2 = avg@(X[:,0]**2)
            heat['L1'] += i2*m['dcr']*stress
            heat['U1'] += i2*sw
            if diode:
                heat['D1'] += A['diode_V']*(avg@X[:,0])+i2*A['diode_ohm']*stress
            points = np.vstack((start,X,x))
            for k,axis in enumerate((out,I)):
                values = points@axis
                slope = points@(axis@F)
                limits = np.r_[0,times,d]
                extrema = [values.min(),values.max()]
                for idx in np.flatnonzero(slope[:-1]*slope[1:]<0):
                    u = brentq(lambda t:axis@F@expm(F*t)@start,limits[idx],limits[idx+1])
                    extrema.append(axis@expm(F*u)@start)
                if k:
                    peak,valley = max(peak,max(extrema)),min(valley,min(extrema))
                else:
                    low,high = min(low,min(extrema)),max(high,max(extrema))
        require(max(abs(x-initial))<1e-8,'period closure')
        heat['C1'] = A['esr_in']*stress*(CI@rms@CI)
        heat['C6'] = A['esr_out']*stress*(CO@rms@CO)
        cu = stress*np.einsum('kij,ij->k',field['heat'],rms)
        conduction = sum(heat.values())+cu.sum()
        load = mean*m['io']
        residual = vin*source-load-conduction-A['source_ohm']*rms[0,0]
        extra = {}
        if boundary is not None:
            watts = float(np.sum(boundary.R*rms[:2,:2]))
            residual -= watts
            extra.update(host_W=watts,host_R=boundary.R.tolist())
        if shared:
            watts = shared*float(common @ rms @ common)
            residual -= watts
            extra.update(host_W=watts,host_rms_V=float(np.sqrt(shared*watts)))
        require(abs(residual)<1e-7,'energy balance')
        if 'broadband' in field:
            broadband = field['broadband'](phases,events,fs,cu)
            extra['ac_increment_W'] = float(broadband.sum()-cu.sum())
            conduction += extra['ac_increment_W']
            cu = broadband
        heat['U1'] += switch
        loss = conduction+switch
        if circuit_only:
            return dict(vin=vin,stress=stress,mode=mode,events=events,loss_W=loss,
                        edge_W=switch,peak_A=peak,min_A=valley,headroom_A=m['limit']-peak,
                        ripple_V=high-low,port_A2=np.diag(rms).tolist())
        thermal = field['thermal']
        if boundary is None:
            grid,parts = thermal.solve_j((thermal.transfer@cu).reshape(thermal.shape),list(heat.values()))
        else:
            grid,parts,peak_host = boundary.solve(thermal.transfer @ cu,list(heat.values()),rms[:2,:2])
            extra['host_C'] = peak_host+A['ambient_C']
        temp = A['ambient_C']+max(grid.max(),parts.max())
        if field.get('record_ports'):
            extra['port_A2'] = np.diag(rms).tolist()
            if field.get('record_moment'):
                extra['port_moment'] = rms.tolist()
        if 'broadband' in field:
            extra['temperature_C'] = dict(zip(heat,(A['ambient_C']+parts).tolist()))
            extra['foil_C'] = A['ambient_C']+float(cu @ (thermal.transfer.T @ grid.ravel())/cu.sum())
        return dict(**extra,vin=vin,stress=stress,mode=mode,q=q,events=events,output_V=mean,
                    loss_W=loss,efficiency=load/(load+loss),ripple_V=high-low,max_C=temp,
                    peak_A=peak,min_A=valley,headroom_A=m['limit']-peak,copper_W=cu.sum(),
                    component_W=heat,edge_W=switch,residual_W=residual)
    choices = modes(kind,vin,m['vo'])
    if crossing_only:
        require('crossing' in choices,'unsupported transition mode')
        choices = ['crossing']
    for mode in choices:
        guard = fs*A['min_pulse_s']
        on = max(guard,fs*m['card'].get('on_min_max_ns',0)*1e-9)
        # Find the normal, high output-conduction root. Near zero
        # transfer a constant current load can also have a collapsed solution.
        left,right = max(guard,.5*vin/m['vo'],1-m['card'].get('max_duty',1)),1-on
        if mode=='buck':
            left,right = on,min(1-guard,m['card'].get('max_duty',1))
        if mode=='crossing':
            left,right = -.15+guard,.15-guard
        if left>=right:
            continue
        if run(mode,left)*run(mode,right)>0:
            continue
        q = brentq(lambda u:run(mode,u),left,right,xtol=1e-13)
        row = run(mode,q,True)
        if row['min_A']<=0 and m.get('diode_profile') and kind=='diode':
            from duty16aa import diode_intervals
            # With the diode off and switch open, charge evolves on both
            # capacitors while the inductor current remains exactly zero.
            idle = segment(m,R,L,vin,0,0,stress)
            idle[0][0,:] = 0.
            seg[0,0] = idle
            skip = m.get('allow_skip',False)
            intervals = diode_intervals(m,vin,fs,0 if skip else on,A['diode_V'],lambda u:run('dcm',u))
            skipped = intervals[0]<on
            if skipped:
                # Above the minimum period the pulse width stays fixed in
                # seconds. Solve for its repetition rate and diode duration.
                from scipy.optimize import root
                clock = fs
                def boundary_residual(arg):
                    nonlocal fs
                    rate,off = arg
                    fs = clock*rate
                    return run('dcm',(on*rate,off))
                ratio = intervals[0]/on
                sol = root(boundary_residual,[ratio**2,intervals[1]*ratio],tol=1e-11)
                rate,off = sol.x
                require(0<rate<1 and 0<off<1-on*rate and
                        max(map(abs,boundary_residual(sol.x)))<1e-9,'unresolved skipping')
                intervals = on*rate,off
            row = run('dcm',intervals,True)
            if skipped:
                row['pulse_skipping'] = True
            require(row['min_A']>=-1e-8,'negative diode current')
        else:
            require(forced or row['min_A']>0,'requires DCM or reverse current')
        require(row['headroom_A']>0,'current limit')
        row.update(frequency_Hz=fs,effective_L_H=m['L'])
        return row
    raise ValueError('dropout or pulse limit')


def evaluate(m,field,stresses,direct=False):
    from stage15 import operating_cases
    return [dict(operating(dict(m,io=i),field,v,s,direct),current_A=i)
            for s in stresses for v,i in operating_cases(m)]


def metrics(rows):
    return {k:float((min if k in ('headroom_A','efficiency') else max)(r[k] for r in rows))
            for k in ('loss_W','ripple_V','max_C','headroom_A','efficiency')}
