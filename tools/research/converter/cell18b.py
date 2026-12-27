# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Low-current, common-return adjustable buck. Nominal TPS62260 envelope."""
from math import exp,log1p
from random import Random
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from collections import Counter
import sys
import numpy as np
from scipy.optimize import brentq
import shapely as sh
import maze10
from island18 import orient
from route15c import Policy
from board15 import emit,extract,require
from kit13 import save,read
from pareto10 import prune
from study16d import timed

DRIVES = [
    [('C1.1','U1.1'),('U1.5','L1.1'),('L1.2','C2.1'),('C2.2','C1.2')],
    [('C2.2','U1.2'),('U1.5','L1.1'),('L1.2','C2.1')],
    [('J1.1','C1.1'),('C1.2','J1.2')],
    [('C2.1','J2.1'),('J2.2','C2.2')]]
AXES = ['loss_W','peak_W','ripple_bound_V','error_V','loop_H','area_mm2']


def parts(top):
    def device(name,nets,xy,pad,body):
        return dict(package=name,value=name,body=body,lands=[[i,*pt,*pad] for i,pt in enumerate(xy,1)],
                    pins={str(i):n for i,n in enumerate(nets,1)})
    def pair(name,nets,pitch=1.6):
        return device(name,nets,[(-pitch/2,0),(pitch/2,0)],(.85,1.2),(pitch+1,1.4))
    return dict(U1=device('TPS62260DDC',['VIN','GND','VIN','FB','SW'],
             [(-1.25,-.95),(-1.25,0),(-1.25,.95),(1.25,.95),(1.25,-.95)],(1.1,.55),(3.7,3.1)),
        C1=pair('4u7',['VIN','GND']),C2=pair('10u',['OUT','GND']),
        R1=pair(str(top),['OUT','FB']),R2=pair('180k',['FB','GND']),
        L1=device('LPS3015-222',['SW','OUT'],[(-1.2,0),(1.2,0)],(1.1,2.4),(3.6,3.2)),
        J1=pair('Input',['VIN','GND'],2.54),J2=pair('Output',['OUT','GND'],2.54))


def layout(path,seed,top,parent,*,devices=None,pour=None,escape=None,validator=None,land_clearance=False,stack=None):
    rng = Random(seed)
    p = devices or parts(top)
    angles = {'U1':rng.randrange(4)*90}
    pos = {'U1':(40,35)}
    radius = 2.6 if escape else 2.
    boxes = [(40-radius,35-radius,40+radius,35+radius)]
    order = ['C1','L1','C2','R1','R2','J1','J2']
    order = [k for k in order if k in p]
    order.extend(k for k in p if k!='U1' and k not in order)
    if seed%2:
        order[:2] = reversed(order[:2])
    # Score rotations and offsets by the terminals already placed on each net.
    q = {'U1':orient(p['U1'],angles['U1'])}
    for k in order:
        choices = []
        for a in (0,90,180,270):
            item = orient(p[k],a)
            w,h = item['body']
            if land_clearance:
                w = max([w]+[2*abs(x)+u for _,x,y,u,v in item['lands']])
                h = max([h]+[2*abs(y)+v for _,x,y,u,v in item['lands']])
            for _ in range(30):
                x,y = 40+rng.randint(-20,20)*.5,35+rng.randint(-20,20)*.5
                if parent and k in parent and rng.random()<.5:
                    x,y = [u+rng.randint(-3,3)*.5 for u in parent[k]]
                # All rotations are orthogonal. Exact rectangle separation
                # avoids allocating GEOS objects for rejected samples.
                left,bottom,right,top_edge = box = (x-w/2,y-h/2,x+w/2,y+h/2)
                if any(max(0.,l-right,left-r)**2+max(0.,b-top_edge,bottom-t)**2<.35**2
                       for l,b,r,t in boxes):
                    continue
                score = rng.random()
                for i,u,v,*_ in item['lands']:
                    net = item['pins'][str(i)]
                    ds = [(abs(x+u-pos[t][0]-b)+abs(y+v-pos[t][1]-c))
                          for t,part in q.items() for n,b,c,*_ in part['lands'] if part['pins'][str(n)]==net]
                    if ds:
                        score += min(ds)*(2 if net in ('FB','SW') else 1)
                choices.append((score,(x,y),a,item,box))
        require(choices,'placement')
        _,pos[k],angles[k],q[k],box = min(choices,key=lambda a:a[0])
        boxes.append(box)
    width = rng.choice([.3,.5,.75,1.,1.5])
    taps = escape(q,pos,angles) if escape else None
    policy = Policy(q,pos,width,None,seed%3)
    first = rng.choice(['SW','VIN','GND'])
    try:
        lines = maze10.route(q,pos,seed,width,first,planned=False,taps=taps,policy=policy)
    except ValueError:
        if devices is None:
            raise
        for i,priority in enumerate(('FB','VIN','GND','SW')):
            try:
                fallback = Policy(q,pos,width,None,2)
                if 'C3' in p:
                    from guards18c import Fanout
                    fallback = Fanout(q,pos,width,None,i)
                lines = maze10.route(q,pos,seed+1+i,width,priority,planned=False,taps=taps,policy=fallback)
                break
            except ValueError:
                if i==3:
                    raise
    if taps:
        lines[0].extend(taps.stubs)
    b = emit(path,p,pos,stack or rng.choice(['heavy','standard']),lines,pour,angles=angles,stable=True,validator=validator)
    return dict(b,area_mm2=sh.union_all([sh.box(*r) for r in boxes]).envelope.area,angles=angles)


def pulse(v,o,i,rh,rl,L=2.2e-6,f=2.25e6,on_factor=1.):
    # PFM on-time is a hypothesis. Fall back to full synchronous PWM
    # when the requested pulse density would leave no zero-current interval.
    require(v-o>rh*i,'dropout')
    def ramp(start,drive,r,t):
        end = drive/r+(start-drive/r)*exp(-r*t/L)
        q = (drive*t-L*(end-start))/r
        return end,q,(drive*q-L*(end*end-start*start)/2)/r
    t = on_factor*o/v/f
    peak,a,b = ramp(0.,v-o,rh,t)
    off = L*log1p(peak*rl/o)/rl
    _,c,d = ramp(peak,-o,rl,off)
    rate = i/(a+c)
    valley = 0.
    mode = 'PFM'
    if rate*(t+off)>1:
        mode = 'PWM'
        def pwm(t):
            decay = exp(-((1/f-t)*rl+t*rh)/L)
            start = ramp(ramp(0.,v-o,rh,t)[0],-o,rl,1/f-t)[0]/(1-decay)
            peak,a,b = ramp(start,v-o,rh,t)
            _,c,d = ramp(peak,-o,rl,1/f-t)
            return start,peak,a,b,c,d
        t = brentq(lambda t:sum(pwm(t)[2::2])*f-i,0.,1/f,xtol=1e-19)
        valley,peak,a,b,c,d = pwm(t)
        rate,off = f,1/f-t
    require(peak<=.8 and abs((a+c)*rate-i)<1e-8,'current limit or charge mismatch')
    return dict(mode=mode,on=t,off=off,rate=rate,peak=peak,valley=valley,
                ah=a*rate,al=c*rate,bh=b*rate,bl=d*rate,rh=rh,rl=rl,v=v,o=o)


def evaluate(r,b,f,top,event_J=1e-9,on_factor=1.):
    R,L = f['R'],f['L']
    nominal = .6*(1+top/180000)
    result = []
    for v,load in product(sorted({*r['vin_V'],sum(r['vin_V'])/2}),r['profile']):
        amps = load['power_W']/r['vout_V']
        i = amps+.6/180000
        rh,rl = .24+.11+R[0,0],.185+.11+R[1,1]
        # Determine mode on the nominal PWM boundary before applying positioning.
        pm = pulse(v,nominal,i,rh,rl,on_factor=on_factor)
        vo = nominal*(1.01 if pm['mode']=='PFM' else 1)
        feed = pm['ah']
        for _ in range(10):
            inp = v-(R[2,2]+2*R[0,2])*feed-2*R[0,3]*amps
            out = vo+2*R[1,2]*feed+2*R[1,3]*amps
            # Preserve fixed PWM when the nominal threshold requires it.
            a = pulse(inp+(out-vo),out,i,rh,rl,on_factor=on_factor)
            if abs(a['ah']-feed)<1e-11:
                break
            feed = a['ah']
        require(a['mode']==pm['mode'],'ambiguous transition')
        M = np.outer([feed,a['al'],feed,amps],[feed,a['al'],feed,amps])
        M[:2,:2] = np.diag([a['bh'],a['bl']])
        copper = float((M*R).sum())
        external = vo-R[3,3]*amps-2*R[2,3]*feed
        cond = (.24+.11)*a['bh']+(.185+.11)*a['bl']+copper+vo*(i-amps)
        require(abs(v*feed-external*amps-cond)<1e-8,'power mismatch')
        loss = cond+v*15e-6+event_J*a['rate']+max(0,a['bh']-feed**2)*.01+(a['bh']+a['bl']-i*i)*.006
        a.update(input_V=v,output_V=external,amps=amps,fraction=load['fraction'],loss_W=loss,
                 copper_W=copper,ripple_V=i/a['rate']/10e-6+.006*a['peak'])
        result.append(a)
    worst = max(sum(a['fraction']*a['loss_W'] for a in result if a['input_V']==v)
                for v in {x['input_V'] for x in result})
    link = np.array([1,-1,0,0])
    efficiency = min(
        sum(a['fraction']*a['output_V']*a['amps'] for a in result if a['input_V']==v)/
        sum(a['fraction']*(a['output_V']*a['amps']+a['loss_W']) for a in result if a['input_V']==v)
        for v in {x['input_V'] for x in result})
    return dict(loss_W=worst,peak_W=max(a['loss_W'] for a in result),
                error_V=max(abs(a['output_V']-r['vout_V']) for a in result),
                ripple_bound_V=max(a['ripple_V'] for a in result),loop_H=float(link@L@link),
                area_mm2=b['area_mm2'],efficiency=efficiency),result


def field(path,direct,drives=DRIVES,span=1.2,*,electrical_only=False):
    return extract(path,dict(kind='cell'),direct,span,port_drives=drives,electrical_only=electrical_only,
                   thermal_contacts=dict(U1=30.,L1=25.,C1=28.,C2=28.))


def work(task):
    path,seed,r,parent = task
    # Balance the vendor's +1% PFM positioning against nominal PWM.
    top = round(180000*(r['vout_V']/(.6*(1.,1.005,1.01)[seed%3])-1),-2)
    try:
        b = layout(path,seed,top,parent)
        f = field(path,False)
        metrics,rows = evaluate(r,b,f,top)
        return dict(board=path.name,layout=b,metrics=metrics,states=rows,top_ohm=top)
    except (ValueError,ArithmeticError) as exc:
        return dict(reason=str(exc)[:120])


def from_current(spec):
    from math import isfinite
    def number(x):
        return type(x) in (float,int) and isfinite(x)
    require(isinstance(spec,dict) and set(spec)=={'vin_V','vout_V','loads','ambient_C','isolated'}
            and spec['isolated'] is False and number(spec['ambient_C']) and spec['ambient_C']==25
            and number(spec['vout_V']) and isinstance(spec['vin_V'],list) and len(spec['vin_V'])==2
            and all(number(x) for x in spec['vin_V']) and spec['vin_V']==sorted(spec['vin_V'])
            and isinstance(spec['loads'],list) and spec['loads'],'expected nonisolated 25 C current profile')
    rows = []
    for x in spec['loads']:
        require(isinstance(x,dict) and set(x)=={'mA','fraction'} and number(x['mA']) and
                number(x['fraction']) and x['mA']>0 and x['fraction']>0,'invalid current or weight')
        rows.append(dict(power_W=x['mA']*spec['vout_V']/1000,fraction=x['fraction']))
    require(abs(sum(x['fraction'] for x in rows)-1)<1e-9,'fractions must sum to one')
    return dict(vin_V=spec['vin_V'],vout_V=spec['vout_V'],rated_W=max(x['power_W'] for x in rows),
                profile=rows,ambient_C=spec['ambient_C'])


def search(out,r,count,workers,seed):
    require(set(r)=={'vin_V','vout_V','profile','rated_W','ambient_C'} and len(r['vin_V'])==2
            and r['profile'] and all(x['fraction']>0 for x in r['profile']) and
            max(p['power_W'] for p in r['profile'])==r['rated_W'] and count>0 and workers>0,
            'provide the full rated load and valid positive time fractions')
    require(2<=min(r['vin_V'])<=max(r['vin_V'])<=6 and .6<r['vout_V']<min(r['vin_V'])
            and all(0<p['power_W']/r['vout_V']<=.6 for p in r['profile']) and
            abs(sum(p['fraction'] for p in r['profile'])-1)<1e-9,'outside research envelope')
    out.mkdir(parents=True,exist_ok=False)
    ledger,scores = {},{}
    with ProcessPoolExecutor(workers) as pool:
        for base in range(0,count,8):
            parents = sorted(prune(scores))
            tasks = []
            for i in range(base,min(count,base+8)):
                parent = ledger[parents[i%len(parents)]]['layout']['pos'] if parents and i%3 else None
                tasks.append((out/f'b{i:04d}.kicad_pcb',seed+i,r,parent))
            for task,record in zip(tasks,pool.map(work,tasks)):
                key = task[0].stem
                ledger[key] = record
                if 'metrics' in record:
                    scores[key] = [record['metrics'][k] for k in AXES]
            save(out/'ledger.json',ledger)
    result = dict(request=r,axes=AXES,front=sorted(prune(scores),key=lambda k:scores[k]),
                  attempts=count,eligible=len(scores),failures=Counter(x['reason'] for x in ledger.values() if 'reason' in x),
                  lowest_error=min(scores,key=lambda k:(scores[k][3],scores[k][0])) if scores else None,
                  assumptions='TPS62260DDC, 15 uA bias, 1 nJ/event, approximate PFM on-time, 25 C resistances. '
                    'No core loss, capacitor derating, switching-delay calibration or production footprints.',
                  release=False,seed=seed)
    save(out/'summary.json',result)
    return result


if __name__=='__main__':
    root = Path(sys.argv[1])
    r = read(root/'cell'/'flyback.json')['request']
    spec = {k:r[k] for k in ('vin_V','vout_V','profile','rated_W','ambient_C')}
    x,t = timed(lambda:search(root/sys.argv[2],spec,*map(int,sys.argv[3:])))
    save(root/sys.argv[2]/'clock.json',t)
    print(x['eligible'],x['failures'],t)
