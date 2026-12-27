# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Selectable low-power controllers with explicit pin maps and loss uncertainty."""
from concurrent.futures import ProcessPoolExecutor
from math import log1p
from collections import Counter
import numpy as np
from supply18c import ADI,TI,card,device,select
from cell18b import DRIVES,layout,field,pulse,parts,require,prune,save,AXES
from study16d import timed

AXES_C = AXES+['stress_loss_W','neck_mm']


def devices(part,top,calibrated=False):
    p = parts(top)
    if part==ADI and calibrated:
        p['L1'].update(package='LPS3015-472MRC',value='LPS3015-472MRC')
        p['C3'] = dict(p['R1'],package='0603',value='22pF')
    if part==ADI:
        p['U1'] = device(part,['VIN','GND','SW','GND','VIN','FB','GND'],[3.65,2.1])
    else:
        p['U1'] = device(part,['VIN','GND','VIN','FB','SW'],[3.9,3.1])
    return p


def drives(part):
    if part==TI:
        return DRIVES
    return [[(a.replace('U1.5','U1.3'),b.replace('U1.2','U1.7')) for a,b in group] for group in DRIVES]


def curve_loss(v,amps):
    # Figure 7 gives total loss including the 110 milliohm inductor.
    # Clip extrapolation and subtract the modelled conduction only once.
    curves = card(TI)['curves']
    lines = []
    for k in (23,45):
        x,y = np.array(curves[f'efficiency_{k}_pct']['points']).T
        lines.append(np.interp(amps*1000,x,y)/100)
    return 1.8*amps*(1/np.interp(v,[2.3,4.5],lines)-1)


def efficiency_curve(v,amp,part=ADI):
    curves = card(part)['curves']
    values = []
    for line in (25,36,42):
        x,y = np.array(curves[f'efficiency_{line}_pct']['points']).T
        values.append(np.interp(np.log(amp*1000),np.log(x),y))
    return np.interp(v,[2.5,3.6,4.2],values)/100


def state(part,v,amp,top,R,*,charge_nC=.35,calibrated=False,option=None):
    data = card(part)['params']
    clock = data['clock_kHz']['typ']*1000
    ref = data['reference_V']['typ']
    nominal = ref*(1+top/180000)
    i = amp+ref/180000
    matched = calibrated and part==ADI
    inductance,dcr = (4.7e-6,.20) if matched else (2.2e-6,.11)
    if option:
        inductance,dcr = option['uH']*1e-6,option['dcr']
    high = dcr+data['high_side_mohm']['typ']*.001
    low = dcr+data['low_side_mohm']['typ']*.001
    rh,rl = high+R[0,0],low+R[1,1]
    vo = nominal
    if part==TI and pulse(v,vo,i,rh,rl)['mode']=='PFM':
        vo *= 1+data['positioning_pct']['typ']*.01
    feed = i*vo/v
    for _ in range(15):
        vin = v-(R[2,2]+2*R[0,2])*feed-2*R[0,3]*amp
        o = vo+2*R[1,2]*feed+2*R[1,3]*amp
        factor = 1.
        if part==ADI or option:
            peak = data['burst_peak_A']['typ']
            require(vin-vo>rh*i,'dropout')
            # Equivalent charge packet when the peak is reached. Near dropout
            # the controller can hold the high side on across clock edges.
            if vin-vo>rh*peak:
                ton = -inductance*log1p(-rh*peak/(vin-vo))/rh
                factor = ton*clock*(vin+o-vo)/o
        a = pulse(vin+o-vo,o,i,rh,rl,L=inductance,f=clock,on_factor=factor)
        if (part==ADI or option) and (a['rate']>clock or a['valley']<0):
            # Increase the packet peak until the charge fits an oscillator slot.
            left,right = factor,min(4*factor,clock*(vin+o-vo)/o*inductance/rh)
            for _ in range(32):
                mid = (left+right)/2
                q = pulse(vin+o-vo,o,i,rh,rl,L=inductance,f=clock,on_factor=mid)
                if q['rate']>clock or q['valley']<0:
                    left = mid
                else:
                    right,a = mid,q
        if abs(feed-a['ah'])<1e-12:
            break
        feed = a['ah']
    else:
        raise ValueError('input iteration')
    require((part!=ADI and not option) or a['valley']>=-1e-10,'reverse current in burst mode')
    require(a['peak']<data['current_limit_A'].get('min',data['current_limit_A']['typ'])
            and a['rate']<=clock*1.000001,'pulse outside model')
    M = np.outer([feed,a['al'],feed,amp],[feed,a['al'],feed,amp])
    M[:2,:2] = np.diag([a['bh'],a['bl']])
    copper = float((R*M).sum())
    out = vo-R[3,3]*amp-2*R[2,3]*feed
    conduction = high*a['bh']+low*a['bl']
    divider = vo*(i-amp)
    require(abs(v*feed-out*amp-copper-conduction-divider)<1e-8,'power balance')
    idle = data['quiescent_uA']['typ']
    occupancy = min(1.,(a['on']+a['off'])*a['rate'])
    bias = v*(idle+occupancy*(data.get('active_uA',{'typ':idle})['typ']-idle))*1e-6
    caps = max(0,a['bh']-feed**2)*.01+max(0,a['bh']+a['bl']-i*i)*.006
    fixed = bias+conduction+divider+caps
    if option:
        # Separate the shared reference loss from changes in conduction.
        # Energy per pulse and invariant overhead are competing hypotheses.
        eta = efficiency_curve(v,amp,part)
        unit = option.get('reference')
        base = fixed if unit is None else unit['fixed_W']
        residual = max(0.,1.8*amp*(1/eta-1)-base)
        from packet18e import trip,split
        packet = split(residual,a['rate'],base,a['rate'] if unit is None else unit['rate'],eta,amp)
        a.update(packet=packet,**trip(vin+o-vo,o,i,rh,inductance,peak))
        extra = packet['mixed_W']
        penalty = packet['upper_W']-extra
    elif matched:
        # Reconstruct aggregate device loss after subtracting a common
        # zero-layout reference. Preserve actual incremental copper loss.
        external = 1.8*amp*(1/efficiency_curve(v,amp)-1)
        extra = max(0.,external-fixed)
        penalty = 1.8*amp*(1/(efficiency_curve(v,amp)-.02)-1/efficiency_curve(v,amp))
    elif part==TI:
        extra = max(0.,curve_loss(v,amp)-fixed)
        penalty = 1.8*amp*.025
    else:
        extra = a['rate']*v*charge_nC*1e-9
        penalty = a['rate']*v*.45e-9
    loss = fixed+copper+extra
    return dict(a,inductance_H=inductance,input_V=v,output_V=out,amps=amp,copper_W=copper,loss_W=loss,bias_W=bias,
                extra_W=extra,fixed_W=fixed,stress_loss_W=loss+penalty,ripple_V=i/a['rate']/10e-6+.006*a['peak'],
                supply_margin_V=min(vin,v)-data['vin_V']['min'])


def evaluate(spec,part,top,b,f):
    rows = []
    lo,hi = spec['vin_V']
    worst = stress = 0.
    efficiency = 1.
    for v in sorted({lo,(lo+hi)/2,hi}):
        group = [dict(state(part,v,x['power_W']/spec['vout_V'],top,f['R'],calibrated=spec.get('curve',False),option=spec.get('options',{}).get((v,x['power_W']))),fraction=x['fraction'])
                 for x in spec['profile']]
        loss = sum(x['loss_W']*x['fraction'] for x in group)
        delivered = sum(x['output_V']*x['amps']*x['fraction'] for x in group)
        worst = max(worst,loss)
        stress = max(stress,sum(x['stress_loss_W']*x['fraction'] for x in group))
        efficiency = min(efficiency,delivered/(delivered+loss))
        rows.extend(group)
    h = np.array([1,-1,0,0])
    return dict(loss_W=worst,stress_loss_W=stress,efficiency=efficiency,
            peak_W=max(x['loss_W'] for x in rows),ripple_bound_V=max(x['ripple_V'] for x in rows),
            error_V=max(abs(x['output_V']-spec['vout_V']) for x in rows),
            loop_H=float(h@f['L']@h),area_mm2=b['area_mm2'],neck_mm=b['quality']['neck_mm'],
            margin_V=min(x['supply_margin_V'] for x in rows)),rows


def work(task):
    from guards18c import measure
    path,seed,r,part,parent = task
    ref = card(part)['params']['reference_V']['typ']
    pos = (1.,1.005,1.01)[seed%3] if part==TI else 1.
    top = round(180000*(r['vout_V']/(ref*pos)-1),-2)
    try:
        pour = dict(net='GND',radius=8) if seed%2 else None
        b = layout(path,seed,top,parent,devices=devices(part,top,r.get('curve',False)),pour=pour)
        b['quality'] = measure(path,{'VIN','SW','OUT','GND'},bool(pour))
        f = field(path,False,drives(part))
        m,rows = evaluate(r,part,top,b,f)
        return dict(board=path.name,part=part,layout=b,metrics=m,states=rows,top_ohm=top)
    except (ArithmeticError,ValueError) as exc:
        return dict(reason=str(exc)[:160])


def search(root,spec,count,workers,seed,*,compare=False):
    spec = dict(spec,curve=True)
    decision = select(spec)
    choices = [p for p in decision['candidates'] if p in (ADI,TI)]
    if compare and TI not in choices and decision['excluded'].get(TI)==['no allowance for input path drop']:
        choices.append(TI)
    require(choices and count>0 and workers>0,'no compatible buck')
    root.mkdir(parents=True,exist_ok=False)
    save(root/'input.json',dict(spec=spec,count=count,seed=seed,decision=decision))
    ledger,results = {},{p:{} for p in choices}
    with ProcessPoolExecutor(workers) as pool:
        for offset in range(0,count,8):
            tasks = []
            for part in choices:
                front = sorted(prune(results[part]))
                for i in range(offset,min(count,offset+8)):
                    parent = ledger[front[i%len(front)]]['layout']['pos'] if front and i%3 else None
                    tasks.append((root/f'{part[:3]}{i:04d}.kicad_pcb',seed+i,spec,part,parent))
            for task,b in zip(tasks,pool.map(work,tasks)):
                k = task[0].stem
                ledger[k] = b
                if 'metrics' in b:
                    results[task[3]][k] = [b['metrics'][axis] for axis in AXES_C]
            save(root/'ledger.json',ledger)
    report = dict(selection=decision,models={},release=False)
    for part,scores in results.items():
        valid = {k:x for k,x in scores.items() if ledger[k]['part'] in decision['candidates'] and ledger[k]['metrics']['margin_V']>=0}
        front = sorted(prune(valid),key=lambda k:valid[k])
        report['models'][part] = dict(routed=len(scores),eligible=len(valid),front=front,
                diagnostic=min(scores,key=scores.get) if scores else None)
    merged = {k:v for scores in results.values() for k,v in scores.items() if ledger[k]['part'] in decision['candidates'] and ledger[k]['metrics']['margin_V']>=0}
    report['front'] = sorted(prune(merged),key=lambda k:merged[k])
    report['failures'] = Counter(x['reason'] for x in ledger.values() if 'reason' in x)
    save(root/'summary.json',report)
    return report
