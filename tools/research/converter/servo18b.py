# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent ngspice integration of the averaged PI receiver and loop return ratio."""
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import subprocess
import sys
import numpy as np
from bank18b import loop
from catalog13 import require
from kit13 import read,save


def verify(vo,lo,hi,cap,limit,gain,zero,pole,dt=1e-6):
    # Unit capacitors hold error and integrator state. A second, independent
    # small-signal loop opens the feedback path at its summing junction.
    circuit = f"""M18b averaged closed-loop response
Vref ref 0 PWL(0 0 3m {vo})
Iload 0 demand PWL(0 {lo} 6m {lo} 6.0000001m {hi} 9m {hi} 9.0000001m {lo})
Rd demand 0 1
Cout out 0 {cap} ic=0
Bload out 0 I=v(demand)*min(1,max(0,2*v(out)/{vo}))
Bdrv 0 out I=min({limit},max(0,v(integ)+{gain}*v(err)))
Cerr err 0 1 ic=0
Rerr err 0 {1/(2*np.pi*pole)}
Gerr 0 err ref out {2*np.pi*pole}
Cint integ 0 1 ic=0
Bint 0 integ I={2*np.pi*zero}*(min({limit},max(0,v(integ)+{gain}*v(err)))-v(integ))
Vtest test 0 dc 0 ac 1
Rf test sens {1/(2*np.pi*pole)}
Cf sens 0 1
Gpi 0 i sens 0 {gain*2*np.pi*zero}
Ci i 0 1
Ri i 0 1e10
Gprop 0 ret sens 0 {gain}
Gint 0 ret i 0 1
Cplant ret 0 {cap}
Rdc ret 0 1e10
.options reltol=1e-7 abstol=1e-11 method=gear
.control
set wr_singlescale
set numdgt=13
tran {dt/4} 12m 0 {dt/4} uic
wrdata start.txt v(out)
ac dec 100 1 1meg
wrdata gain.txt v(ret)
quit
.endc
.end
"""
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder/'loop.cir').write_text(circuit)
        subprocess.run([os.environ.get('NGSPICE','ngspice'),'-b','-o','log','loop.cir'],
                       capture_output=True,cwd=folder,timeout=60,check=True)
        log = (folder/'log').read_text(errors='replace')
        require('aborted' not in log.lower(),log[-400:])
        t,y = np.loadtxt(folder/'start.txt').T
        f,re,im = np.loadtxt(folder/'gain.txt').T
    require(t[-1]>=.012-1e-10,'incomplete startup')
    response = re+1j*im
    s = 2j*np.pi*f
    exact = gain*(1+2*np.pi*zero/s)/((1+s/(2*np.pi*pole))*cap*s)
    phase = np.unwrap(np.angle(response))*180/np.pi
    index = np.where(abs(response)<=1)[0][0]
    require(index>0,'no unity crossing')
    cross = np.interp(0,np.log(abs(response))[::-1],np.log(f)[::-1])
    margin = 180+np.interp(cross,np.log(f),phase)
    fast = np.empty(round(.012/dt))
    loop(vo,lo,hi,cap,limit,gain,zero,pole,dt,fast)
    delta = abs(fast-np.interp(dt*np.arange(1,len(fast)+1),t,y))
    return dict(startup_error_V=float(max(delta[:len(delta)//2])),
                step_error_V=float(max(delta[len(delta)//2:])),
                ac_relative=float(max(abs(response/exact-1))),margin_deg=float(margin),
                crossing_Hz=float(np.exp(cross)),final_V=float(y[-1]))


def controls(job,d):
    m,r = job['model'],job['request']
    fb = m['feedback']
    ctl = d['control']
    vo = r['vout_V']
    hi = r['rated_W']/vo+fb['sense_mA']*.001
    rows = []
    for i,v in enumerate(r['vin_V']):
        for ctr in (fb['ctr_low'],fb['ctr_high']):
            for power in sorted({x['power_W'] for x in r['profile']}):
                if power>=r['rated_W']:
                    continue
                lo = power/vo+fb['sense_mA']*.001
                x = verify(vo,lo,hi,d['cap']['output_uF']*1e-6,ctl['limits_A'][i],
                           ctl['gain_A_V']*ctr,ctl['zero_Hz'],fb['pole_Hz'])
                rows.append(dict(x,vin_V=v,ctr=ctr,low_W=power))
    return rows


if __name__=='__main__':
    from study18b import CASES
    root = Path(sys.argv[1])
    for name,*_ in CASES:
        path = root/name/'out'
        d = read(path/'winner.json')['choices'][0]['design']
        rows = controls(read(path/'flyback.json'),d)
        save(path/'servo.json',rows)
        if (path/'retuned.json').exists():
            tuned = read(path/'retuned.json')['selected']
            refined = rows if tuned==d['control'] else controls(read(path/'flyback.json'),dict(d,control=tuned))
            save(path/'servo-tuned.json',refined)
        print(name,rows[0])
