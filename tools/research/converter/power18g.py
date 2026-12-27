# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Charge-domain quadrature, capacitor-aware loss transfer and package groups."""
from itertools import product
import numpy as np
from caps18g import capacitor,data
from model18f import COILS,PARTS,profile,prepare,score,point,surface,require

def register():
    base = PARTS['TPS628437DRLR']
    name = 'TPS628438DRLR'
    PARTS[name] = dict(base,mpn=name,pins=['GND','VIN','SET','VIN','SW','OUT'],
                       set_k=10,holdout_pct={},proxy=base['mpn'])
    COILS[.47] = (.08,1.5)  # DCR and peak scenario, unqualified winding


def scenario(raw,order=3):
    register()
    s = profile(raw)
    require(s['effective']==1 and s['curve'] and 'states' not in raw['battery'],
            'provide a discharge curve without fixed capacitance derating or time bins')
    # Interpolate OCV in discharged mAh. Split at all efficiency slope changes.
    x,w = np.polynomial.legendre.leggauss(order)
    states = []
    corners = {v for k,a in PARTS.items() if a['efficiency_pct'] for v in surface(k)[0]}
    for (q,v),(q1,v1) in zip(s['curve'],s['curve'][1:]):
        knots = [0.,*sorted((v-t)/(v-v1) for t in corners if v1<t<v),1.]
        for a,b in zip(knots,knots[1:]):
            states.extend((float(v+(v1-v)*(a+(1+xj)*(b-a)/2)),float((q1-q)*wj*(b-a)/2))
                          for xj,wj in zip(x,w))
    return dict(s,curve=None,states=states,mean=sum(.0018*i*t for i,t in s['loads']))


def plan(s,d):
    a = PARTS[d['part']]
    out = capacitor(d['C2'],1.8)
    cin = [capacitor(d['C1'],v) for v in s['vin_V']]
    if a['package']=='DRL':
        require(4<=out['low'] and out['high']<=25 and cin[1]['low']>=.5 and cin[0]['high']<=4.7,'effective C limits')
    if a['package']=='DLC':
        require(out['low']>=5,'output below 5 uF')
    if a['package']=='WLCSP6':
        require(out['low']>=5 and out['high']<=25 and cin[1]['low']>=2.2,'effective C limits')
    # Reuse the pulse and battery solution. Ripple and ESR are evaluated below.
    p = prepare(s,dict(d,cout=out['typ']))
    p['d'] = d
    p['ripple'] = 0.
    p['droop'] = 0.
    loaded = []
    table = surface(d['part'])[0]
    for j,v in enumerate(p['lines']):
        for ma,w in s['loads']:
            vin = v
            for _ in range(20):
                _,nom,_,z = point(d['part'],d['uH'],vin,ma)
                new = v-s['resistance']*(.0018*ma+nom)/vin
                if abs(vin-new)<1e-9:
                    break
                vin = new
            loaded.append((float(vin),ma,float(v)))
            esr = capacitor(d['C2'],1.8,25,z['rate'])['esr']
            rin = capacitor(d['C1'],vin,25,z['rate'])['esr']
            i = ma*.001
            delta = (rin-.010)*max(0,z['bh']-z['ah']**2)+(esr-.006)*max(0,z['bh']+z['bl']-i*i)
            p['losses'][j] += w*delta
            p['ripple'] = max(p['ripple'],i/z['rate']/(out['low']*1e-6)+esr*z['peak'])
            p['droop'] = max(p['droop'],(max(s['loads'])[0]-min(s['loads'])[0])*.001*
                             (esr+s['step']/(out['low']*1e-6)))
    require(p['losses'].min()>0,'invalid ESR transfer')
    clipped = [dict(loaded_V=x,load_mA=ma,ocv_V=v) for x,ma,v in loaded if not table[0]<=x<=table[-1]]
    p['support'] = dict(source=a.get('source'),curve=a.get('plot'),proxy=a.get('proxy'),
                        ambient_C=25,loaded_V=[min(loaded)[0],max(loaded)[0]],
                        efficiency_table_V=[float(table[0]),float(table[-1])],
                        sampled_points=len(loaded),clamped_points=clipped,
                        step_s=s['step'],droop_model='ESR plus charge deficit' if s['step'] else 'ESR only',
                        startup_verified=False,closed_loop_verified=False,current_limit_verified=False)
    p['profile'] = dict(curve=None,mean=s['mean'])
    return p


def metrics(p,R,L,area,neck):
    m = score(p,R,L,area,neck)
    losses = p['losses'][:,0]+np.einsum('ijk,jk->i',p['mats'],R)
    mean = p['profile']['mean']
    hours = .001*p['weights']*p['lines']/(mean+losses)
    return dict(m,battery_W=float(hours@losses/hours.sum()),hours=float(hours.sum()),
                inverse_hours=1/float(hours.sum()),efficiency=mean/(mean+m['loss_W']))


def groups(s,fab):
    plans,held = {},{}
    for name,a in PARTS.items():
        pkg = a['package']
        gap = {'FC8':.075,'WLCSP6':.1}.get(pkg,.2)
        if a.get('hold') or fab>gap:
            held[name] = a.get('hold','fabrication capability')
            continue
        inputs = ['CL10A475KO8NNNC'] if pkg in ('DRL','DLC') else ['CL10A106MA8NRNC']
        outputs = ['CL10A106MA8NRNC','CL10A226MQ8NRNC','CL21A106KAYNNNE','CL21A226MAQNNNE']
        for u,c1,c2 in product(([2.2,3.3,4.7] if pkg=='uDFN6' else [a['uH']]),inputs,outputs):
            nominal = data(c2)['params']['capacitance_uF']['typ']
            if nominal<a['cout']:
                continue
            key = name+'-'+str(u)+'-'+c2
            d = dict(part=name,coil='0.47uH-proxy' if u==.47 else f'LPS3015-{int(10*u)}2MRC',
                     C1=c1,C2=c2,cout=nominal,uH=u)
            try:
                p = plan(s,d)
                footprint = str(data(c2)['package']['lands_mm'])
                plans.setdefault(name+footprint,{})[key] = p
            except ValueError as e:
                held[key] = str(e)
    require(plans,'no supported combinations')
    return plans,held
