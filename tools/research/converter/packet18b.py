# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Quantized pulse challenge to the averaged receiver. No IC control law implied."""
from math import pi
from numba import njit
from flyback18 import pulse
from kit13 import read,save


@njit(cache=True)
def run(v,vo,lo,hi,cap,limit,gain,zero,pole,floor,ceiling,clock,z,r,s,ron,L,lk,vf,dt):
    # The inner modulator receives charge commands. While the transformer
    # is busy the pending demand continues to accumulate. Overlap and free
    # discharge charge are delivered uniformly during the secondary interval.
    length = round(.003/dt)
    err = integral = pending = y = 0.
    start = end = available = rate = 0.
    count = 0
    sag = up = tail = startup = 0.
    for i in range(length*4):
        t = dt*i
        target = vo*min(1.,t/.003)
        load = hi if length*2<=i<length*3 else lo
        cmd = integral+gain*err
        requested = max(0.,min(limit,cmd))
        pending += requested*dt
        if t>=available and pending>0 and y+vf<z:
            event = pulse(floor,v,y+vf,z,r,s,ron,L,lk,8)
            if pending>=event[7]:
                # Match the next cycle's sustainable average current.
                if ceiling>floor and requested*max(1/clock,sum(event[:3]))>event[7]:
                    a,b = floor,ceiling
                    for _ in range(12):
                        peak = (a+b)/2
                        event = pulse(peak,v,y+vf,z,r,s,ron,L,lk,8)
                        if requested*max(1/clock,sum(event[:3]))>event[7]:
                            a = peak
                        else:
                            b = peak
                pending -= event[7]
                start = t+event[0]
                end = start+event[1]+event[2]
                rate = event[7]/(end-start)
                available = max(end,t+1/clock)
                count += 1
        integral += dt*2*pi*zero*(gain*err+requested-cmd)
        err += dt*2*pi*pole*(target-y-err)
        y += (rate*max(0.,min(t+dt,end)-max(t,start))-dt*load*max(0.,min(1.,2*y/vo)))/cap
        if i<2*length:
            startup = max(startup,y-vo)
        else:
            sag = max(sag,vo-y)
            up = max(up,y-vo)
        if (i+1)%length==0 and i>=length:
            tail = max(tail,abs(y-vo))
    return sag,up,startup,tail,count


def challenge(j,d,dt):
    r,m = j['request'],j['model']
    fb,w,c = m['feedback'],d['winding'],m['controller']
    control = d['control']
    result = []
    vo = r['vout_V']
    for i,v in enumerate(r['vin_V']):
        for ctr in (fb['ctr_low'],fb['ctr_high']):
            floor,ceiling = c['min_peak_A'],min(c['max_peak_A'],w['isat_A'])
            if m['family']=='LT1615':
                floor = ceiling = floor+v*1e-7/(w['L_H']+w['leak_H'])
            for state in r['profile']:
                if state['power_W']>=r['rated_W']:
                    continue
                bias = fb['sense_mA']*.001
                values = run(v,vo,state['power_W']/vo+bias,r['rated_W']/vo+bias,
                    d['cap']['output_uF']*1e-6,control['limits_A'][i],control['gain_A_V']*ctr,
                    control['zero_Hz'],fb['pole_Hz'],floor,ceiling,d['clock_Hz'],d['clamp_V'],
                    w['rp'],w['rs']+m['diode']['rd_ohm'],c['ron_ohm'],w['L_H'],w['leak_H'],
                    m['diode']['forward_V'],dt)
                result.append(dict(vin_V=v,ctr=ctr,load_W=state['power_W'],sag_V=values[0],
                    over_V=values[1],startup_V=values[2],tail_V=values[3],pulses=values[4]))
    return result


def retune(job,d):
    from bank18b import tuning
    def trial(setting,dt):
        rows = challenge(job,dict(d,control=setting),dt)
        excursion = max(max(x['sag_V'],x['over_V'],x['startup_V'],x['tail_V']) for x in rows)
        return dict(control=setting,excursion_V=excursion,rows=rows)
    options = [trial(s,5e-8) for s in tuning(job,d,all_settings=True)]
    best = min(options,key=lambda x:(x['excursion_V'],x['control']['excursion_V']))
    return dict(timestep_s=5e-8,trials=options,selected=best['control'],
                excursion_V=best['excursion_V'],fine_25ns=trial(best['control'],2.5e-8))


if __name__=='__main__':
    import sys
    from pathlib import Path
    from study18b import CASES
    for name,*_ in CASES:
        folder = Path(sys.argv[1])/name/'out'
        job = read(folder/'flyback.json')
        d = read(folder/'winner.json')['choices'][0]['design']
        tuned = retune(job,d)
        save(folder/'retuned.json',tuned)
        print(name,tuned['excursion_V'],tuned['fine_25ns']['excursion_V'],flush=True)
        save(folder/'packet.json',{str(dt):challenge(job,d,dt) for dt in (1e-7,5e-8)})
