# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Electrical reference families. These are not production BOMs."""
from itertools import product
from math import pi
from numba import njit
from catalog13 import require

# name, open inductance uH, leakage nH, max winding ohm, saturation A
FAMILIES = {
    'LT1615': [('LPD5030-103MRC',10,130,.21,1.2),('LPD5030-153MRC',15,150,.30,1.)],
    'LT8302': [('MSD1260-103MLD',10,260,.060,7.4),('MSD1260-153MLD',15,320,.085,6.1)]}


def reference(m,part):
    small = part=='LT1615'
    return dict(m,basis=f'{part} switch envelope, Coilcraft winding data. See converter-m18b.md. '
        'Equivalent control, core loss, capacitance, drive energy, feedback, clamps and lands are hypotheses.',
        family=part,clock_kHz=[1000.] if small else [380.],
        clamps_V=[4.,7.] if small else [16.,22.,28.],
        controller=dict(m['controller'],ron_ohm=.25/.3 if small else .08,
            min_peak_A=.35 if small else .87,max_peak_A=.7 if small else 4.5,
            min_on_ns=60 if small else 160,max_duty=.9,blocking_V=36 if small else 65,
            iq_mA=.020 if small else .38,gate_nJ=2 if small else 40,node_pF=25 if small else 80),
        diode=dict(m['diode'],forward_V=.24 if small else .4),
        core=dict(m['core'],loss_W_at_100kHz_100mT=.00065 if small else .009),
        feedback=dict(m['feedback'],sense_mA=.025 if small else 1.))


def windings(m):
    for name,uH,nH,r,isat in FAMILIES[m['family']]:
        yield dict(construction=name,ratio=1.,L_H=uH*1e-6-nH*1e-9,leak_H=nH*1e-9,
            C_F=(8 if name.startswith('LPD') else 22)*1e-12,rp=r,rs=r,
            flux_T_A=m['core']['B_limit_T']/isat,isat_A=isat)


def capacity(m,w,v,vo,clamp):
    from flyback18 import pulse
    c,d = m['controller'],m['diode']
    L,lk = w['L_H'],w['leak_H']
    peak = min(w['isat_A'],c['max_peak_A'])
    if m['family']=='LT1615':
        peak = .35+v*1e-7/(L+lk)
    n = w.get('ratio',1.)
    p = pulse(peak,v,n*(vo+d['forward_V']),clamp,w['rp'],n*n*(w['rs']+d['rd_ohm']),c['ron_ohm'],L,lk,10)
    return n*p[7]/max(sum(p[:3]),1e-3/m['clock_kHz'][0])


@njit(cache=True)
def loop(vo,lo,hi,cap,limit,gain,zero,pole,dt,record):
    # Averaged current receiver, antiwindup by tracking the saturated command.
    # Startup ramps the target over one segment. The load draws current
    # proportional to voltage below half target during initial startup.
    de = dx = dy = 0.
    steps = round(.003/dt)
    out = record
    error = integral = voltage = 0.
    worst = over = tail = startup = 0.
    for i in range(4*steps):
        t = i*dt
        load = hi if 2*steps<=i<3*steps else lo
        for j in range(2):
            e = error if j==0 else error+de*dt*.5
            x = integral if j==0 else integral+dx*dt*.5
            y = voltage if j==0 else voltage+dy*dt*.5
            cmd = x+gain*e
            current = min(limit,max(0.,cmd))
            de = 2*pi*pole*(vo*min(1.,(t+j*dt*.5)/.003)-y-e)
            dx = 2*pi*zero*(gain*e+current-cmd)
            dy = (current-load*min(1.,max(0.,2*y/vo)))/cap
        error += de*dt
        integral += dx*dt
        voltage += dy*dt
        if len(out):
            out[i] = voltage
        if i<2*steps:
            startup = max(startup,voltage-vo)
        else:
            worst = max(worst,vo-voltage)
            over = max(over,voltage-vo)
        if (i+1)%steps==0 and i>=steps:
            tail = max(tail,abs(voltage-vo))
    return worst,over,tail,startup


def tuning(job,d,dt=1e-6,*,all_settings=False):
    import numpy as np
    m,r = job['model'],job['request']
    fb = m['feedback']
    vo = r['vout_V']
    c = d['cap']['output_uF']*1e-6
    loads = sorted({p['power_W'] for p in r['profile']}|{r['rated_W']})
    amps = [p/vo+fb['sense_mA']*.001 for p in loads]
    limits = [capacity(m,d['winding'],v,vo,d['clamp_V']) for v in r['vin_V']]
    require(min(limits)>amps[-1],'insufficient transient current capacity')
    choices = []
    for rate,zero in product((15000,35000,70000),(250,900,2300)):
        scores = []
        poles = []
        for limit,ctr in product(limits,(fb['ctr_low'],fb['ctr_high'])):
            gain = rate*c*ctr
            b = 2*pi*fb['pole_Hz']
            poles.extend(np.roots([1,b,b*gain/c,b*gain*2*pi*zero/c]).real)
            for lo in amps[:-1] or amps:
                scores.append(loop(vo,lo,amps[-1],c,limit,gain,zero,fb['pole_Hz'],dt,np.empty(0)))
        if max(poles)<0:
            a = np.max(scores,axis=0)
            choices.append(dict(gain_A_V=rate*c,zero_Hz=zero,pole_real_max=float(max(poles)),
                excursion_V=float(max(a)),sag_V=float(a[0]),overshoot_V=float(a[1]),
                tail_V=float(a[2]),startup_overshoot_V=float(a[3]),limits_A=limits))
    require(choices,'no stable averaged compensation')
    if all_settings:
        return choices
    return min(choices,key=lambda x:(x['excursion_V'],x['tail_V']))


def synthesize(job):
    from collections import Counter
    from flyback18 import point
    m,r = job['model'],job['request']
    lo,hi = r['vin_V']
    choices,rejected = [],Counter()
    powers = sorted({x['power_W'] for x in r['profile']}|{r['rated_W']})
    for w,z in product(windings(m),m['clamps_V']):
        d = dict(winding=w,clock_Hz=m['clock_kHz'][0]*1000,clamp_V=z)
        try:
            pts = [point(m,d,v,r['vout_V'],p) for v,p in product(sorted({lo,hi,(lo+hi)/2}),powers)]
            for count in (1,2,4):
                cap = dict(m['capacitors'],output_uF=count*(22 if m['family']=='LT1615' else 100),
                           output_esr_ohm=.008/count)
                variant = dict(d,cap=cap,units=count)
                tune = tuning(job,variant)
                choices.append(dict(design=dict(variant,control=tune),points=pts))
        except ValueError as exc:
            rejected[str(exc)] += 1
    return choices,dict(rejected)
