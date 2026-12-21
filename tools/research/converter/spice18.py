# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent mutual-inductor flyback transient with autonomous clamp and rectifier."""
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import numpy as np
from catalog13 import require


def deck(m,design,row,vo,resolution=512,R=None,*,relaxed=False):
    w = design['winding']
    lm,lk,n = w['L_H'],w['leak_H'],w['ratio']
    period = 1/row['frequency_Hz']
    d = m['diode']
    vin,clamp = row['vin_V'],design['clamp_V']
    ron,rs,rc = m['controller']['ron_ohm'],w['rs'],1e-4
    if R is not None:
        # Same physical ports and period-average source and load currents.
        # Branches, off-time, commutation and diode waveforms are solved by ngspice.
        a,b,out = row['moment'][3],row['moment'][4],row['moment'][6]
        vin -= (R[3,3]+2*R[0,3])*a+R[1,3]*b
        vo += (R[4,4]+2*R[2,4])*out
        clamp += R[1,3]*a
        ron += R[0,0]
        rs += R[2,2]
        rc += R[1,1]
    coupling = (lm/(lm+lk))**.5
    magnetics = f"""Lp vin p {lm+lk} ic=0
Ls ret s {lm/n**2} ic={n*row.get('valley_A',0.)}
K1 Lp Ls {coupling}
Rp p drain {w['rp']}
Rs s a {rs}"""
    count = w.get('series',1)
    if count>1:
        require(not row.get('valley_A'),'series winding deck requires full reset')
        # Explicit series strings. Mutual coupling only within each package.
        blocks = []
        for i in range(count):
            suffix = str(i) if i else ''
            first = 'vin' if i==0 else f'pri{i}'
            second = 'ret' if i==0 else f'sec{i}'
            blocks.extend([f'Lp{suffix} {first} p{i} {(lm+lk)/count} ic=0',
                f'Ls{suffix} {second} s{i} {lm/count/n**2} ic=0',
                f'K{i+1} Lp{suffix} Ls{suffix} {coupling}',
                f"Rp{i} p{i} pri{i+1} {w['rp']/count}",
                f'Rs{i} s{i} sec{i+1} {rs/count}'])
        magnetics = '\n'.join(blocks).replace(f'pri{count} ', 'drain ').replace(f'sec{count} ', 'a ')
    # Offset both 20 ps gate ramps to preserve the requested on-time.
    return f"""M18 coupled flyback - stiff rails
Vbus vin 0 {vin}
{magnetics}
Vout out ret {vo}
Vreference ret 0 0
Brect a out I=max(0,(v(a,out)-{d['forward_V']})/{d['rd_ohm']})
Bclamp drain vin I=max(0,(v(drain,vin)-{clamp})/{rc})
Vclk clk 0 pulse(0 1 {1e-12 if row.get('valley_A') else 1e-9} 20p 20p {row['on_s']-20e-12} {period})
Bfet drain 0 I=v(drain)*(v(clk)/{ron}+1e-9)
.options reltol={1e-6 if relaxed else 1e-7} abstol={1e-9 if relaxed else 1e-11} method=gear
.control
save all @bclamp[i]
tran {period/resolution} {period} 0 {period/resolution} uic
set wr_singlescale
set numdgt=14
wrdata waves.txt i(Lp) i(Vout) v(drain) @bclamp[i]
quit
.endc
.end
"""


def verify(m,design,row,vo,resolution=512,R=None,*,relaxed=False):
    with TemporaryDirectory() as tmp:
        p = Path(tmp)
        (p/'fly.cir').write_text(deck(m,design,row,vo,resolution,R,relaxed=relaxed))
        subprocess.run([os.environ.get('NGSPICE','ngspice'),'-b','-o','log','fly.cir'],
                       capture_output=True,cwd=p,timeout=45,check=True)
        log = (p/'log').read_text(errors='replace')
        if not relaxed and 'timestep too small' in log.lower():
            return dict(verify(m,design,row,vo,resolution,R,relaxed=True),relaxed=True)
        require((p/'waves.txt').exists() and 'aborted' not in log.lower(),log[-400:])
        t,ip,isec,v,ic = np.loadtxt(p/'waves.txt').T
    fs = row['frequency_Hz']
    require(abs(t[-1]*fs-1)<1e-7,'incomplete transient')
    def avg(x):
        return float(np.dot(x[1:]+x[:-1],np.diff(t))*.5*fs)
    obs = dict(peak_A=float(max(ip)),secondary_peak_A=float(max(isec)),charge_C=avg(isec)/fs,
               primary_input_W=row['vin_V']*avg(ip-ic),clamp_W=design['clamp_V']*avg(ic),
               switch_V=float(max(v)))
    ref = dict(row,clamp_W=row['parts_W']['D2'])
    if R is not None:
        # Stiff connector command and clamp setting are not the internal drain waveform.
        obs.pop('switch_V')
    return dict(observed=obs,relative={k:abs(obs[k]-ref[k])/ref[k] for k in obs})
