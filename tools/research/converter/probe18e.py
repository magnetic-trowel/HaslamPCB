# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent ngspice first-pulse and startup challenges."""
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from concurrent.futures import ProcessPoolExecutor
from sys import argv
import numpy as np
from packet18e import trip
from transient18d import bind,verify,read,save
from audit18d import cohort,candidates


def first(x,v,amp,cap=10.,state=None):
    d = bind(x)
    law = d['law']
    i = amp+law['reference']/180000
    o = law['reference']*(1+d['top_ohm']/180000)
    L = d['uH']*1e-6
    r = law['dcr']+law['ron']
    threshold = law['floor']
    if state:
        v,o,r = state['v'],state['o'],state['rh']
    a = trip(v,o,i,r,L,threshold,C=cap*1e-6)
    deck = f"""Independent RLC turn-on
Vin in 0 {v}
Rswitch in sw {r}
Lpower sw out {L} ic=0
Iload out 0 {i}
Resr out c .006
Cout c 0 {cap}u ic={o}
.tran 2n 32u uic
.control
run
set wr_singlescale
wrdata trace i(Lpower)
.endc
.end
"""
    with TemporaryDirectory() as tmp:
        p = Path(tmp)
        (p/'test.cir').write_text(deck)
        subprocess.run([os.environ.get('NGSPICE','ngspice'),'-b','-o','log','test.cir'],
                       cwd=p,check=True,capture_output=True,timeout=30)
        t,y = np.loadtxt(p/'trace').T
    k = y.argmax()
    if (a['trip_s'] is None)!=(y[k]<threshold):
        raise ValueError('SPICE reachability mismatch')
    return dict(part=x['part'],uH=d['uH'],v=v,amps=amp,cap_uF=cap,margin_A=float(y[k]-threshold),
        crest_error_A=float(abs(y[k]-threshold-a['headroom_A'])),
        trip_error_s=None if a['trip_s'] is None else float(abs(np.interp(threshold,y[:k+1],t[:k+1])-a['trip_s'])))


def boundaries(base):
    from compete18d import sensitivity
    a = read(base/'audit.json')
    results = []
    for x in a['leaders'].values():
        limit = sensitivity(x)['min_first_pulse_uF']
        if limit is None:
            continue
        law = bind(x)['law']
        def margin(r):
            return trip(r['v'],r['o'],r['amps']+law['reference']/180000,r['rh'],r['inductance_H'],
                        law['floor'],C=limit*1e-6)['headroom_A']
        r = min(x['design']['states'],key=margin)
        pair = [first(x,r['v'],r['amps'],limit*scale,r) for scale in (.99,1.01)]
        if not pair[0]['margin_A']<0<pair[1]['margin_A']:
            raise ValueError('capacitor boundary not reproduced')
        results.append(dict(group=x['group'],minimum_uF=limit,probes=pair))
    save(base/'cap-boundaries.json',results)


def startup(task):
    x,s,v,step,mode = task
    d = bind(x)
    law = d['law']
    if mode=='ovp':
        law['ovp_V'] = .061*(1+d['top_ohm']/180000)
    if mode=='target':
        law['output_reset'] = True
    z = verify(s,d,v,step)
    return dict(z,group=x['group'],mode=mode,within_clock=z['max_rate_Hz']<=law['clock'])


def run(base,workers):
    a = read(base/'audit.json')
    s = a['spec']
    items,_,_ = candidates(base,*cohort(base))
    win = items[a['selection']['front'][0]]
    tasks = [(win,s,v,25e-9 if s['isolated'] else 10e-9,'peak') for v in s['vin_V']]
    if not s['isolated']:
        boundaries(base)
        lo,hi = s['vin_V']
        save(base/'pulses.json',[first(x,v,r['power_W']/s['vout_V']) for x in a['leaders'].values()
            for v in (lo,(lo+hi)/2,hi) for r in s['profile']])
        for x in a['leaders'].values():
            if x['part'].startswith('LTC3409E'):
                for mode in ('peak','ovp','target'):
                    for step in (10e-9,5e-9):
                        if mode=='peak' and step==10e-9 and x['group']==win['group']:
                            continue
                        tasks.append((x,s,lo,step,mode))
    with ProcessPoolExecutor(workers) as pool:
        rows = []
        for z in pool.map(startup,tasks):
            rows.append(z)
            print(base.name,z['group'],z['mode'],z['final_range_V'],z['within_clock'],flush=True)
            save(base/'challenge.json',rows)


if __name__=='__main__':
    for name in argv[3:]:
        run(Path(argv[1])/name,int(argv[2]))
