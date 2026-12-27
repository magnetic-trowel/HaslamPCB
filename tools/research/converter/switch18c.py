# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Autonomous switched SPICE challenge. The feedback law is public, not vendor IP."""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import os
import numpy as np
from catalog13 import require
from kit13 import read,save


def deck(s,d,v,step):
    small = 'winding' not in d
    law = d.get('law',{})
    vo = s['vout_V']
    amps = sorted(x['power_W']/vo for x in s['profile'])
    high = amps[-1]
    segment = .0004 if small else .003
    if small:
        vo = law.get('reference',.611)*(1+d['top_ohm']/180000)
        cap,esr = 10e-6,.006
        # Valley starts at zero. Variable peak during load and startup.
        inductance = d['states'][0]['inductance_H']
        dcr = law.get('dcr',.2 if inductance==4.7e-6 else .11)
        power = f"""
L1 sw a {inductance} ic=0
Rw a out {dcr}
Bhigh vin sw I=v(vin,sw)*(max(0,(v(gate)-.5)/.5)/{law.get('ron',.56)}+1e-9)
Blow 0 sw I=max(0,-v(sw)/{law.get('rl',.4)})-v(sw)*1e-7
Bmag mag 0 V=i(L1)
"""
        floor,ceiling = law.get('floor',.1),law.get('limit',.3)
        ready = .0001
    else:
        w = d['winding']
        cap = d['cap']['output_uF']*1e-6
        esr = d['cap']['output_esr_ohm']
        lm,lk = w['L_H'],w['leak_H']
        power = f"""
Lp vin p {lm+lk} ic=0
Ls 0 s {lm/w.get('ratio',1.)**2} ic=0
K1 Lp Ls {(lm/(lm+lk))**.5}
Rp p drain {w['rp']}
Rs s a {w['rs']}
Brect a out I=max(0,(v(a,out)-.4)/.025)
Bclamp drain vin I=max(0,(v(drain,vin)-{d['clamp_V']})/.001)
Bfet drain 0 I=v(drain)*(max(0,(v(gate)-.5)/.5)/{law.get('ron',.08)}+1e-9)
Bmag mag 0 V=i(Lp)+i(Ls)/{w.get('ratio',1.)}
"""
        floor,ceiling = law.get('floor',.87),law.get('limit',4.5)
        ready = .001
    # A leading-edge one-shot stores the earliest allowed next turn-on.
    # The error amplifier sees a filtered voltage. The independent peak
    # comparator can truncate a pulse even while the amplifier is saturated.
    frequency = law.get('clock',2.25e6 if small else 380e3)
    load = [amps[0],*amps,amps[0]]
    points = ' '.join(f'{i*segment} {a} {(i+1)*segment-1e-9} {a}' for i,a in enumerate(load))
    stop = len(load)*segment
    # Test whether a current-only reset can latch near dropout.
    # An independent output comparator is an alternate control hypothesis.
    reset = "20*(v(mag)-v(peak))"
    if small and 'ovp_V' in law:
        reset = f"max({reset},1000*(v(sense)-{vo+law['ovp_V']}))"
    elif small and law.get('output_reset'):
        reset = f"max({reset},1000*v(sense,ref))"
    # Positive hysteresis stores the switch state. Reset when magnetizing
    # current reaches the peak command. Set only after current decay.
    return f"""M18c self-timed peak-current challenge
Vsrc vin 0 {v}
Vref ref 0 pwl(0 0 {segment} {vo})
Iload 0 ld pwl({points})
Rld ld 0 1
Bload out 0 I=v(ld)*min(1,max(0,v(out)/{vo*.5}))
Rsense out sense 1k
Csense sense 0 {20e-12 if small else 150e-12} ic=0
Redge latch previous 1k
Cedge previous 0 16p ic=0
Cblank blank 0 1n ic=0
Bblank 0 blank I=max(0,v(latch,previous)-.3)*max(0,1-v(blank))*2-0.90e-9*{frequency}*min(1,max(0,100*v(blank)))
Bmem memory 0 V=.5+.5*tanh(14*(v(ctrl)+v(latch)-.5))
Rmem memory latch 100
Cmem latch 0 10p ic=0
Rgate latch gate 1k
Cgate gate 0 2p ic=0
Bpeak peak 0 V=min({ceiling},{floor}+{(ceiling-floor)/(.025*vo)}*max(0,v(ref,sense)))
Rctrl raw ctrl 1000
Cctrl ctrl 0 1p ic=0
Bctrl raw 0 V=min(max(.5+min(75*(.01-v(blank)),min(1000*v(ref,sense),500*({ready}-v(mag)))),0),1)-min(max(.5+{reset},0),1)
Rcap out co {esr}
Cout co 0 {cap} ic=0
{power}
.options method=gear reltol=1e-4 abstol=1e-8 vntol=1e-6
.control
save v(out) v(gate) v(mag)
set wr_singlescale
set numdgt=12
tran {step} {stop} 0 {step} uic
wrdata trace.txt v(out) v(gate) v(mag)
quit
.endc
.end
""",segment,load,vo


def verify(s,d,v,step):
    text,period,load,vo = deck(s,d,v,step)
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder/'switch.cir').write_text(text)
        subprocess.run([os.environ.get('NGSPICE','ngspice'),'-b','-o','log','switch.cir'],
                       cwd=tmp,capture_output=True,check=True,timeout=300)
        log = (folder/'log').read_text(errors='replace')
        require((folder/'trace.txt').exists() and 'aborted' not in log.lower(),log[-320:])
        t,y,g,i = np.loadtxt(folder/'trace.txt').T
    require(t[-1]>=period*len(load)-1e-9,'short transient')
    rise = t[:-1][(g[:-1]<.5)&(g[1:]>=.5)]
    require(len(rise)>1 and max(y)>.5*vo,'no startup')
    z = y[t>=period]
    final = t>=period*(len(load)-1)
    return dict(vin_V=v,step_s=step,peak_limit_A=d.get('law',{}).get('limit',.3 if 'winding' not in d else 4.5),rise_s=float(t[np.argmax(y>=.9*vo)]) if max(y)>=.9*vo else None,
        final_range_V=[float(min(y[final])),float(max(y[final]))],
        sag_V=max(0.,float(vo-min(z))),overshoot_V=float(max(y)-vo),peak_A=float(max(i)),pulses=len(rise),
        max_rate_Hz=float(1/min(np.diff(rise))),
        end_V=[float(np.interp(k*period,t,y)) for k in range(1,len(load)+1)])


def winner(base):
    config,ledger,result = (read(base/(s+'.json')) for s in ('input','ledger','summary'))
    tag,*ix = result['front'][0].split(':')
    b = ledger[tag]
    if not ix:
        return config['spec'],b
    return config['job']['request'],config['options'][b['key']][int(ix[0])]


if __name__=='__main__':
    import sys
    for name in sys.argv[2:]:
        base = Path(sys.argv[1])/name
        s,d = winner(base)
        steps = (20e-9,10e-9) if name=='cell' else (50e-9,25e-9)
        results = []
        for v in s['vin_V']:
            for step in steps:
                r = verify(s,d,v,step)
                r['valid_rate'] = r['max_rate_Hz']<=(2.25e6 if name=='cell' else 380e3)
                results.append(r)
                print(name,r,flush=True)
                save(base/'challenge.json',results)
