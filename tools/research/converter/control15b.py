# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Type-II current-mode screening with a resistive load and averaged switching."""
import numpy as np
from numba import njit
from package15b import network
from catalog13 import require


def parameters(m,row):
    c = network(m)
    v = m['vo']
    vin = row['vin']
    i = row.get('current_A',m['io'])
    four = m['kind']=='four'
    diode = m['kind']=='diode'
    # Match the operating power dissipated in winding, silicon and layout.
    # Use an equivalent series drop in the averaged startup experiment.
    current = max(i,(i*v+row['loss_W']-row['edge_W'])/vin)
    ohm = (row['loss_W']-row['edge_W'])/current**2
    return np.array([vin,v,i/v,m['C']*(.8 if row['stress']>1 else 1),row.get('effective_L_H',m['L']),ohm,
                     c['gm'],c['gain'],c['beta'],c['rc'],c['cc'],c['cp'],c['soft_s'],
                     m['limit'],2*np.pi*row.get('frequency_Hz',m['fs'])/5,float(four),float(diode)])


def loop(m,row):
    vin,v,y,C,L,r,gm,g,beta,rc,cc,cp,_,_,w,_,_ = parameters(m,row)
    f = np.geomspace(1,m['fs']/2,512)
    s = 2j*np.pi*f
    ze = (1+s*rc*cc)/(s*(cc+cp)+s*s*rc*cc*cp)
    if row['mode']=='buck':
        plant = 1/(s*C+y)
    else:
        i = (row.get('current_A',m['io'])*v+row['loss_W']-row['edge_W'])/vin
        plant = (vin-2*i*r-s*L*i)/(v*(s*C+2*y))
    h = gm*beta*ze*g*plant/(1+s/w)
    mag = 20*np.log10(abs(h))
    phase = np.unwrap(np.angle(h))*180/np.pi
    if phase[0]>0:
        phase -= 360
    def roots(a,b):
        j = np.where(a[1:]*a[:-1]<=0)[0]
        return [float(b[i]+(b[i+1]-b[i])*a[i]/(a[i]-a[i+1])) for i in j if a[i]!=a[i+1]]
    cross = roots(mag,np.log(f))
    margins = roots(mag,phase+180)
    gains = roots(phase+180,-mag)
    return dict(crossovers_Hz=np.exp(cross).tolist(),phase_deg=margins,gain_dB=gains,
                positive_margin=len(cross)==1 and min(margins)>0 and all(a>0 for a in gains))


@njit(cache=True)
def slope(t,x,p):
    vin,v,y,C,L,r,gm,g,beta,rc,cc,cp,soft,limit,w,four,diode = p
    i,o,vc,vz = x
    ramp = min(1.,t/soft)
    clamp = limit*(ramp if diode else 1.)
    ref = v*beta*(1. if diode else ramp)
    command = min(clamp,max(0.,vc*g))
    vc = min(clamp/g,max(0.,vc))
    dvz = (vc-vz)/(rc*cc)
    dvc = (gm*(ref-beta*o)-dvz*cc)/cp
    if vc<=0 and dvc<0:
        dvc = 0.
    if vc>=clamp/g and dvc>0:
        dvc = min(dvc,limit/(soft*g) if diode and ramp<1 else 0.)
    # di/dt limited by the available switch states. A boost cannot
    # disconnect its input when the output is below the supply.
    hi = vin-i*r
    lo = (-i*r if four else hi)-o
    wind = min(hi,max(lo,L*w*(command-i)))
    if i<=0 and wind<0:
        wind = 0.
    transfer = min(1.,max(0.,(hi-wind)/max(1e-9,o)))
    return wind/L,(transfer*i-y*o)/C,dvc,dvz


@njit(cache=True)
def advance(x,a,h):
    return x[0]+h*a[0],x[1]+h*a[1],x[2]+h*a[2],x[3]+h*a[3]


@njit(cache=True)
def ramp_run(p,steps,end):
    h = end/steps
    vin,v,y,C,L,r,gm,g,beta,rc,cc,cp,soft,limit,w,four,diode = p
    pre = 0. if four else vin/(1+r*y)
    x = (y*pre,pre,0.,0.)
    peak_v,peak_i = pre,y*pre
    t90 = 0. if pre>=.9*v else -1.
    waveform = np.empty((101,3))
    waveform[0,0],waveform[0,1],waveform[0,2] = x[:3]
    for j in range(steps):
        t = j*h
        a = slope(t,x,p)
        b = slope(t+h/2,advance(x,a,(h/2)),p)
        c = slope(t+h/2,advance(x,b,(h/2)),p)
        d = slope(t+h,advance(x,c,h),p)
        u = advance(advance(advance(advance(x,a,h/6),b,h/3),c,h/3),d,h/6)
        x = (max(0.,u[0]),u[1],max(0.,min(u[2],limit/g*(min(1.,(t+h)/soft) if diode else 1.))),u[3])
        if (j+1)%(steps//100)==0:
            k = (j+1)//(steps//100)
            waveform[k,0],waveform[k,1],waveform[k,2] = x[:3]
        peak_v = max(peak_v,x[1])
        peak_i = max(peak_i,x[0])
        if t90<0 and x[1]>=.9*v:
            t90 = t+h
    return peak_v,peak_i,t90,waveform


def startup(m,row,refinement=1,trace=False):
    p = parameters(m,row)
    end = 2*p[12]
    # Explicit RK4 resolves both compensated poles and the inner current loop.
    step = min(.25/m['fs'],p[9]*p[11]/3)/refinement
    if m['kind']=='diode':
        step /= 2  # Resolve moving COMP clamp release.
    steps = 100*int(np.ceil(end/step/100))
    v,i,t90,log = ramp_run(p,steps,end)
    require(np.isfinite(log).all(),'unresolved startup')
    result = dict(peak_V=v,peak_A=i,final_V=float(log[-1,1]),rise90_s=t90 if t90>=0 else None,
                  duration_s=end,dt_s=end/steps,prebias_V=float(log[0,1]),margin_A=m['limit']-i)
    if trace:
        result['trace_A_V_COMP'] = log.tolist()
    return result
