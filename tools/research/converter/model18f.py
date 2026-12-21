# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Hierarchical profile screen with reference-curve loss and incremental winding terms."""
from functools import lru_cache
from math import log,log1p
from itertools import product
import numpy as np
from cell18b import pulse,require
from boards18f import LIB,PARTS
from pareto10 import prune

COILS = {1:(.075,2.4),1.5:(.10,2.2),2.2:(.11,2),3.3:(.13,1.4),4.7:(.20,1.1)}
AXES = ['loss_W','stress_W','battery_W','ripple_V','peak_A','droop_V','loop_H','area_mm2','neck_mm']


@lru_cache(128)
def surface(part):
    a = PARTS[part]
    rows = sorted((float(k),v) for k,v in a['efficiency_pct'].items())
    return np.array([v for v,_ in rows]),np.array([y for _,y in rows]),np.log(LIB['calibration_mA'])


@lru_cache(16384)
def efficiency(part,v,ma):
    x,y,t = surface(part)
    require(1<=ma<=100,'outside load evidence')
    return float(np.interp(v,x,[np.interp(log(ma),t,z) for z in y]))/100


def options(a):
    # These are substitutions on the same lands. Effective capacitance is
    # a scenario, not a claim about the bias curve of an unnamed MLCC.
    us = [2.2,3.3,4.7] if a['package']=='uDFN6' else [a['uH']]
    for u,c in product(us,sorted({a['cout'],22})):
        if u not in COILS:
            continue
        yield dict(part=a['mpn'],uH=u,cout=c,coil=f'LPS3015-{int(10*u)}2MRC')


@lru_cache(32768)
def waveform(part,u,v,ma,calibrated=True):
    a = PARTS[part]
    vo = 1.8
    hs,ls = (r*.001+COILS[u][0] for r in a['ron_mohm'])
    L = u*1e-6
    if a['clock_MHz']:
        f = a['clock_MHz']*1e6
    else:
        peak = a['peak']
        require(v-vo>hs*peak,'insufficient headroom for peak')
        ton = -L/hs*log1p(-peak*hs/(v-vo))
        f = vo/(v*ton)
    # The empirical PFM on-time adjustment is separate from the PWM clock.
    scale = a.get('pfm_factor',1.) if calibrated else 1.
    z = pulse(v,vo,ma/1000,hs,ls,L=L,f=f,on_factor=scale)
    if scale<1 and (z['valley']<0 or z['rate']>f):
        # Extend the short PFM pulse at high duty until its charge fits
        # one clock period, with a continuous-mode fallback.
        left,right = scale,1.
        z = pulse(v,vo,ma/1000,hs,ls,L=L,f=f)
        for _ in range(28):
            mid = (left+right)/2
            q = pulse(v,vo,ma/1000,hs,ls,L=L,f=f,on_factor=mid)
            if q['valley']<0 or q['rate']>f:
                left = mid
            else:
                z,right = q,mid
    require(z['peak']<COILS[u][1] and z['valley']>=-1e-8,'outside nonnegative pulse domain')
    i = ma*.001
    feed = z['ah']
    M = np.outer([feed,z['al'],feed,i],[feed,z['al'],feed,i])
    M[:2,:2] = np.diag([z['bh'],z['bl']])
    fixed = z['bh']*hs+z['bl']*ls
    return z,M,fixed


@lru_cache(32768)
def point(part,u,v,ma):
    z,M,fixed = waveform(part,u,v,ma)
    a = PARTS[part]
    ref,_,base = waveform(part,a['uH'],v,ma)
    empirical = .0018*ma*(1/efficiency(part,v,ma)-1)
    # Transport a delta, preserving the measured reference even when the
    # approximate pulse model predicts a higher loss than the actual part.
    static = empirical+fixed-base
    event = static+max(0.,empirical-base)*(z['rate']/ref['rate']-1)
    require(min(static,event)>0,'loss transfer')
    return M,static,max(static,event),z


def profile(raw):
    from run18c import normalize
    s = normalize({k:v for k,v in raw.items() if k!='battery'})
    require(not s['isolated'] and s['vout_V']==1.8 and 2<=s['vin_V'][0]<=s['vin_V'][1]<=4.3,
            '1.80 V common ground, 2–4.3 V only')
    lo,hi = s['vin_V']
    b = raw.get('battery',{})
    require(isinstance(b,dict) and set(b)<={'resistance_ohm','states','effective_fraction','step_s','discharge_mAh_V'},'unknown battery input')
    states = b.get('states',[[lo,1/6],[(lo+hi)/2,4/6],[hi,1/6]])
    require(all(lo<=v<=hi and w>0 for v,w in states) and abs(sum(w for _,w in states)-1)<1e-9,'battery histogram')
    r,eff,t = b.get('resistance_ohm',0.),b.get('effective_fraction',1.),b.get('step_s',0.)
    require(0<=r<100 and 0<eff<=1 and 0<=t<=1,'source or capacitor assumptions')
    curve = b.get('discharge_mAh_V')
    if curve is not None:
        require(len(curve)>=2 and curve[0][0]==0 and all(lo<=v<=hi for q,v in curve)
                and all(x[0]<y[0] and x[1]>=y[1] for x,y in zip(curve,curve[1:])),
                'supply increasing discharged mAh and nonincreasing open-circuit voltage')
    return dict(s,states=states,resistance=r,effective=eff,step=t,curve=curve,
                loads=[(round(x['power_W']/1.8*1000,9),x['fraction']) for x in s['profile']])


def line(d,v,s):
    part,u = d['part'],d['uH']
    losses = np.zeros(2)
    mat = np.zeros((4,4))
    peak,ripple = 0.,0.
    for ma,w in s['loads']:
        a = PARTS[part]
        vin = v
        for _ in range(20):
            require(vin>=a['vin_V'][0] and vin>1.8,'loaded battery below supply')
            M,nom,upper,z = point(part,u,vin,ma)
            amp = (.0018*ma+nom)/vin
            new = v-s['resistance']*amp
            if abs(new-vin)<1e-9:
                break
            vin = new
        else:
            raise ValueError('source convergence')
        losses += w*(np.array([nom,upper])+amp*amp*s['resistance'])
        mat += w*M
        peak = max(peak,z['peak'])
        ripple = max(ripple,ma*.001/z['rate']/(d['cout']*s['effective']*1e-6)+.006*z['peak'])
    return losses,mat,peak,ripple


def runtime(s,d,R):
    """Integrate hours per mAh from a supplied discharge curve. Reuse cached
    state solutions, splitting the integral at curve and efficiency knots."""
    from scipy.integrate import quad
    mean = sum(.0018*ma*w for ma,w in s['loads'])
    total,error = 0.,0.
    curve = s['curve']
    for (q0,v0),(q1,v1) in zip(curve,curve[1:]):
        def hours(q):
            v = v0+(v1-v0)*(q-q0)/(q1-q0)
            losses,M,_,_ = line(d,v,s)
            return .001*v/(mean+losses[0]+float((R*M).sum()))
        knots = [q0+(q1-q0)*(v0-v)/(v0-v1) for v in surface(d['part'])[0] if v1<v<v0]
        h,e = quad(hours,q0,q1,points=knots,epsrel=1e-5)
        total += h
        error += e
    return dict(hours=total,integration_error_h=error)


def prepare(s,d):
    lo,hi = s['vin_V']
    a = PARTS[d['part']]
    if a['package']=='DRL':
        require(4<=s['effective']*d['cout']<=25,'TPS62843 effective capacitance outside 4–25 uF')
    if a['package']=='DLC':
        require(s['effective']>=.5,'TPS62840 below characterized capacitor derating')
    lines = sorted({lo,hi,(lo+hi)/2,*[x[0] for x in s['states']],
                    *(v for v in surface(d['part'])[0] if lo<v<hi)})
    values = [line(d,v,s) for v in lines]
    w = np.array([sum(t for v,t in s['states'] if v==x) for x in lines])
    delta = (max(s['loads'])[0]-min(s['loads'])[0])*.001
    return dict(d=d,lines=lines,weights=w,profile=s,losses=np.array([x[0] for x in values]),
                mats=np.array([x[1] for x in values]),peak=max(x[2] for x in values),
                ripple=max(x[3] for x in values),droop=delta*(.006+s['step']/(d['cout']*s['effective']*1e-6)))


def score(plan,R,L,area,neck):
    copper = np.einsum('ijk,jk->i',plan['mats'],R)
    require(copper.min()>=-1e-12,'negative copper loss')
    losses = plan['losses']+copper[:,None]
    h = np.array([1,-1,0,0])
    battery = {}
    if plan['profile']['curve'] is not None:
        battery = runtime(plan['profile'],plan['d'],R)
        battery['inverse_hours'] = 1/battery['hours']
    return dict(**battery,loss_W=float(losses[:,0].max()),stress_W=float(losses[:,1].max()),
        battery_W=float(plan['weights']@losses[:,0]),ripple_V=plan['ripple'],peak_A=plan['peak'],
        droop_V=plan['droop'],loop_H=float(h@L@h),area_mm2=area,neck_mm=neck,
        line_V=float(plan['lines'][losses[:,0].argmax()]),copper_W=float(max(copper)))


def electrical(s):
    """Compare the vendor surfaces even where the local process cannot route the device."""
    rows = {}
    for name,a in PARTS.items():
        if not a['efficiency_pct']:
            rows[name] = dict(hold=a['hold'])
            continue
        lo,hi = s['vin_V']
        volts = sorted({lo,hi,(lo+hi)/2,*(v for v in surface(name)[0] if lo<v<hi)})
        losses = [sum(w*.0018*i*(1/efficiency(name,v,i)-1) for i,w in s['loads']) for v in volts]
        mean = sum(.0018*i*w for i,w in s['loads'])
        rows[name] = dict(typical_efficiency=mean/(mean+max(losses)),worst_V=float(volts[np.argmax(losses)]),
                         clipped_V=[v for v in volts if not surface(name)[0][0]<=v<=surface(name)[0][-1]])
    return rows


def screen(s):
    plans,held = {},{}
    for part,a in PARTS.items():
        if a.get('hold'):
            held[part] = a['hold']
            continue
        # 0.20 mm clearance cannot separate the 0.15 mm gaps on these arrays.
        if a['package'] in ('FC8','WLCSP6'):
            held[part] = '0.15 mm ball gap below 0.20 mm routing rule'
            continue
        vectors,rows = {},{}
        for d in options(a):
            tag = str(d['uH'])+'-'+str(d['cout'])
            try:
                p = prepare(s,d)
                m = score(p,np.zeros((4,4)),np.zeros((4,4)),0,0)
                rows[tag] = p
                vectors[tag] = [m[k] for k in AXES[:6]]+[d['cout'],m.get('inverse_hours',0.)]
            except ValueError as e:
                held[part+tag] = str(e)
        if rows:
            plans[part] = {k:rows[k] for k in sorted(prune(vectors))}
    require(plans,'no candidate')
    return plans,held
