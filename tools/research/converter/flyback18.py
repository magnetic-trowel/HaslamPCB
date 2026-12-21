# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Isolated single-ended flyback, current-programmed DCM with a blocking clamp.

Currents are referred to the primary except at the rectifier. Stiff rails.
The primary starts at VIN, the dotted secondary at its isolated return.
"""
from itertools import product
from math import expm1,log1p,pi,sqrt
from numba import njit
from catalog13 import require


def windings(model):
    c = model['core']
    for p,s,g,w in product(model['turns_primary'],model['turns_secondary'],
                           model['gap_mm'],model['winding_options']):
        fill = (p*c['primary_area_mm2']+s*c['secondary_area_mm2'])/c['window_mm2']
        if fill>c['fill_fraction']:
            continue
        L = 4*pi*1e-7*p*p*c['area_mm2']*1e-3/(g+c['path_mm']/c['mu_r'])
        ohms = 1.724e-5*c['mean_turn_mm']
        yield dict(primary=p,secondary=s,gap_mm=g,construction=w['name'],ratio=p/s,
                   L_H=L,leak_H=L*w['leakage_fraction'],C_F=w['interwinding_pF']*1e-12,
                   rp=ohms*p/c['primary_area_mm2'],rs=ohms*s/c['secondary_area_mm2'],
                   fill=fill,flux_T_A=L/(p*c['area_mm2']*1e-6))


@njit(cache=True)
def derivatives(ip,im,reflected,clamp,rp,rs,L,leak):
    # Use falling leakage current as the independent variable. This makes
    # turn-off an exact event even for very small leakage inductance.
    reset = reflected+rs*(im-ip)
    volts = clamp+rp*ip-reset
    if volts<=0:
        raise ValueError('clamp cannot commutate')
    dt = leak/volts
    return dt,-reset*dt/L


@njit(cache=True)
def pulse(peak,vin,reflected,clamp,rp,rs,ron,L,leak,steps):
    # Closed-form series RL charge and discharge, RK4 only during overlap.
    r = rp+ron
    if peak*r>=vin or clamp<=reflected:
        raise ValueError('unreachable peak or insufficient clamp')
    ton = -(L+leak)*log1p(-peak*r/vin)/r
    qin = (vin*ton-(L+leak)*peak)/r
    on2 = (vin*qin-.5*(L+leak)*peak**2)/r
    im = peak
    tc = qc = clamp2 = qs = sec2 = cross = 0.
    h = peak/steps
    for j in range(steps):
        i = peak-j*h
        a,k = derivatives(i,im,reflected,clamp,rp,rs,L,leak)
        b,l = derivatives(i-h/2,im+h*k/2,reflected,clamp,rp,rs,L,leak)
        c,m = derivatives(i-h/2,im+h*l/2,reflected,clamp,rp,rs,L,leak)
        d,n = derivatives(i-h,im+h*m,reflected,clamp,rp,rs,L,leak)
        for ip,isec,dt in ((i,im-i,a),(i-h/2,im-i+h*(1+k)/2,2*b),
                           (i-h/2,im-i+h*(1+l)/2,2*c),(i-h,im-i+h*(1+m),d)):
            t = dt*h/6
            tc += t
            qc += ip*t
            clamp2 += ip*ip*t
            qs += isec*t
            sec2 += isec*isec*t
            cross += ip*isec*t
        im += h*(k+2*l+2*m+n)/6
    if im<=0 or im>=peak:
        raise ValueError('reset during overlap')
    toff = L*log1p(rs*im/reflected)/rs
    free = (L*im-reflected*toff)/rs
    sec2 += (.5*L*im*im-reflected*free)/rs
    return ton,tc,toff,qin,on2,qc,clamp2,qs+free,sec2,im,cross


@njit(cache=True)
def regulate(vin,vr,clamp,rp,rs,ron,L,leak,steps,low,high,fs,current):
    # Zero-current turn-off. A minimum pulse can reduce the repetition rate.
    if low>high:
        raise ValueError('minimum pulse exceeds current or flux limit')
    p = pulse(low,vin,vr,clamp,rp,rs,ron,L,leak,steps)
    if p[7]*fs>=current:
        return low,current/p[7],p
    p = pulse(high,vin,vr,clamp,rp,rs,ron,L,leak,steps)
    if p[7]*fs<current:
        raise ValueError('insufficient output before current or flux limit')
    for _ in range(42):
        mid = (low+high)/2
        p = pulse(mid,vin,vr,clamp,rp,rs,ron,L,leak,steps)
        if p[7]*fs<current:
            low = mid
        else:
            high = mid
    return mid,fs,p


@njit(cache=True)
def boundary(v,vr,z,r,s,on,L,lk,steps,floor,top,clock,demand):
    # Max repetition rate is determined by both demagnetization and clock.
    if top<floor:
        raise ValueError('minimum peak unavailable')
    for i in range(44):
        x = floor if i==0 else top if i==1 else (floor+top)*.5
        p = pulse(x,v,vr,z,r,s,on,L,lk,steps)
        fs = min(clock,1/(p[0]+p[1]+p[2]))
        if p[7]*fs>=demand:
            if i==0:
                return x,demand/p[7],p
            top = x
        else:
            if i==1:
                raise ValueError('insufficient boundary current')
            floor = x
    return x,fs,p


def point(model,design,vin,vo,power,*,steps=10,R=None):
    w = design['winding']
    c,d = model['controller'],model['diode']
    cap = design.get('cap',model['capacitors'])
    fb = model['feedback']
    n,L,leak = w['ratio'],w['L_H'],w['leak_H']
    clock,clamp = design['clock_Hz'],design['clamp_V']
    io = power/vo
    demand = io+fb['sense_mA']*.001
    rp,rs,ron = w['rp'],(w['rs']+d['rd_ohm'])*n*n,c['ron_ohm']
    on_r,off_r = rp+ron,rp
    vr = n*(vo+d['forward_V'])
    require(vin+clamp<=c['blocking_V'],'switch blocking voltage')
    require(vo+vin/n<=d['blocking_V'],'rectifier blocking voltage')
    if R is not None:
        on_r += R[0,0]
        off_r += R[1,1]
        rs += n*n*R[2,2]
        vr += n*((R[4,4]+2*R[2,4])*demand)
    max_peak = min(c['max_peak_A'],model['core']['B_limit_T']/w['flux_T_A'])
    # Fix the external voltage planes at the two connectors. Solve for
    # source replenishment and both DC/AC shared-copper drops together.
    drive,limit = vin,clamp
    for _ in range(12):
        floor = max(c['min_peak_A'],-drive*expm1(-c['min_on_ns']*1e-9*on_r/(L+leak))/on_r)
        ceiling = max_peak
        family = model.get('family')
        if family=='LT1615':
            floor += drive*1e-7/(L+leak)
            ceiling = floor if floor<=ceiling else ceiling
        fixed = design.get('fixed_pwm',False)
        require(not (fixed and family),'fixed PWM incompatible with reference controller')
        solve = boundary if family or fixed else regulate
        args = drive,vr,limit,off_r,rs,on_r-off_r,L,leak,steps,floor,ceiling,clock,demand/n
        valley = turn_cross = 0.
        try:
            peak,fs,p = solve(*args)
            continuous = fixed and fs<clock and sum(p[:3])*fs>=1-1e-10
        except ValueError as exc:
            if not fixed or str(exc)!='insufficient boundary current':
                raise
            continuous = True
        if continuous:
            from continuous18b import regulate_ccm
            peak,fs,p,valley,turn_cross = regulate_ccm(*args)
        ton,tc,toff,qin,on2,qc,clamp2,qs,sec2,imax,cross = p
        if R is None:
            break
        trial = vin-((R[3,3]+2*R[0,3])*qin+R[1,3]*qc)*fs
        bound = clamp+R[1,3]*qin*fs
        if max(abs(drive-trial),abs(limit-bound))<1e-11:
            break
        drive,limit = trial,bound
    else:
        raise ValueError('source iteration failed')
    period_fraction = (ton+tc+toff)*fs
    require(ton*fs<=c['max_duty'] and (period_fraction<=1+1e-10 if family or fixed else period_fraction<1),
            'incomplete reset or duty limit')
    if family=='LT8302' or 'min_rate_Hz' in c:
        require(fs>=c.get('min_rate_Hz',12000) and tc+toff>=c.get('sample_ns',350)*1e-9,'minimum sample frequency or reset duration')
    if family=='LT1615':
        require(1/fs-ton>=400e-9,'off time too short')
    require(n*imax<=d['peak_A'],'rectifier peak limit')
    require(clamp*qc*fs<=model['clamp_W'],'clamp dissipation')
    residual = fs*(drive*qin-on_r*on2-limit*qc-off_r*clamp2-vr*qs-rs*sec2)
    require(abs(residual)<max(1e-9,1e-6*power) and abs(n*qs*fs-demand)<1e-8,'energy or charge closure')
    flux = w['flux_T_A']*peak
    core = model['core']
    swing_flux = flux-w['flux_T_A']*valley
    core_W = core['loss_W_at_100kHz_100mT']*(fs/1e5)**core['frequency_exponent']*(swing_flux/.1)**core['flux_exponent']
    swing = vin+clamp
    edge = c['edge_ns']*1e-9
    losses = dict(T1=(rp*(on2+clamp2)+w['rs']*n*n*sec2)*fs+core_W,
        C1=cap['input_esr_ohm']*max(0.,on2*fs-(qin*fs)**2),
        C2=cap['output_esr_ohm']*max(0.,sec2*n*n*fs-demand**2),
        D1=d['forward_V']*demand+d['rd_ohm']*sec2*n*n*fs,D2=clamp*qc*fs,
        U1=vin*c['iq_mA']*.001+fs*(ron*on2+.5*peak*swing*edge+
              c['gate_nJ']*1e-9+.5*c['node_pF']*1e-12*swing**2),
        U2=vo*fb['sense_mA']*.001)
    saved_bias = 0.
    if 'sleep_uA' in model:
        # The active duty includes transformer reset and at least one slot.
        active = min(1.,fs*max(ton+tc+toff,1/clock))
        saved_bias = vin*(1-active)*(c['iq_mA']*.001-model['sleep_uA']*1e-6)
        losses['U1'] -= saved_bias
    # Linearized two-state averaged output capacitor and isolated error
    # amplifier. Above the pulse floor the plant input is peak current.
    # At the floor the control variable is fractional pulse density.
    capacitance = cap['output_uF']*1e-6
    if fs<clock or valley:
        slope = demand
    else:
        arg = drive,vr,limit,off_r,rs,on_r-off_r,L,leak,steps
        slope = n*fs*(qs-pulse(peak*.9999,*arg)[7])/(peak*.0001)
    poles = []
    for ctr in (fb['ctr_low'],fb['ctr_high']):
        a = demand/(vo*capacitance)
        b = 2*pi*fb['pole_Hz']
        gain = fb['gain_A_V']*ctr*slope/capacitance
        poles.append((a+b)/(2*sqrt(b*(a+gain))))
    return dict(core_W=core_W,saved_bias_W=saved_bias,vin_V=vin,power_W=power,frequency_Hz=fs,valley_A=valley,turn_cross=turn_cross*n*fs,
        mode='CCM' if valley else 'BCM' if (family or fixed) and period_fraction>=1-1e-10 else 'skip' if fs<clock else 'DCM',
        on_s=ton,commutation_s=tc,demagnetize_s=toff,reset_s=1/fs-ton-tc-toff,
        peak_A=peak,secondary_peak_A=imax*n,flux_T=flux,switch_V=swing,reverse_V=vo+vin/n,
        charge_C=n*qs,energy_error_W=residual,primary_input_W=vin*qin*fs,parts_W=losses,
        cm_peak_A=w['C_F']*swing/edge,cm_charge_C=w['C_F']*swing,
        cm_rms_A=w['C_F']*swing*sqrt(2*fs/edge),damping_proxy=min(poles),
        ripple_bound_V=demand/(fs*capacitance)+cap['output_esr_ohm']*imax*n,
        moment=[on2*fs,clamp2*fs,sec2*n*n*fs,qin*fs,qc*fs,n*qs*fs,demand,cross*n*fs])


def synthesize(job,*,steps=10):
    from collections import Counter
    m = job['model']
    req = job['request']
    vo = req['vout_V']
    rejected = Counter()
    candidates = []
    lines = sorted({*req['vin_V'],sum(req['vin_V'])/2})
    powers = sorted({req['rated_W'],*(x['power_W'] for x in req['profile'])})
    for w,f,z in product(windings(m),m['clock_kHz'],m['clamps_V']):
        design = dict(winding=w,clock_Hz=f*1000,clamp_V=z)
        if m.get('fixed_pwm'):
            design['fixed_pwm'] = True
        try:
            points = [point(m,design,v,vo,p,steps=steps) for v,p in product(lines,powers)]
        except ValueError as exc:
            rejected[str(exc)] += 1
            continue
        candidates.append(dict(design=design,points=points))
    return candidates,dict(rejected)
