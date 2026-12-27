# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent ngspice netlists of the averaged startup and open-loop plant."""
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
import subprocess
import os
import sys
import numpy as np
from control15b import parameters,loop,startup
from kit13 import read,save
from catalog13 import require


def run(cards):
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder/'test.cir').write_text(cards)
        p = subprocess.run([os.environ.get('NGSPICE','ngspice'),'-b','test.cir'],cwd=folder,
                           capture_output=True,timeout=90)
        require(not p.returncode and (folder/'log.dat').exists(),str(p.stdout[-400:]+p.stderr[-500:]))
        return np.loadtxt(folder/'log.dat').T


def measure(m,row):
    vi,v,y,c,L,r,gm,g,beta,rc,cc,cp,soft,lim,w,four,diode = parameters(m,row)
    pre = 0 if four else vi/(1+r*y)
    ref = '1' if diode else 'v(ramp)'
    ceiling = 'v(ramp)' if diode else '1'
    low = '0' if four else str(vi)
    # Physical R-C compensation, capacitive command clamps via high-gain shunts.
    comp = f"""Rzero comp z {rc}
Czero z 0 {cc} ic=0
Cp comp 0 {cp} ic=0"""
    h = .25/m['fs']
    t,o,i = run(f"""Averaged current command
{comp}
Bramp ramp 0 V=min(1,time/{soft})
Btop top 0 V={lim/g}*{ceiling}
Bamp 0 comp I={gm*beta}*({v}*{ref}-v(out))
Bclamp comp 0 I=0.1*(min(v(comp),0)+max(v(comp)-v(top),0))
Bcmd cmd 0 V={g}*max(0,min(v(comp),v(top)))
Bdrive node 0 V=min({vi},max({low}-v(out),{r}*i(L1)+{w*L}*(v(cmd)-i(L1))))
Rcoil node coil {r}
L1 coil 0 {L} ic={pre*y}
Brect 0 out I=i(L1)*min(1,max(0,({vi}-v(node))/max(1e-9,v(out))))
Cout out 0 {c} ic={pre}
Rload out 0 {1/y}
.options method=gear reltol=1e-7 abstol=1e-12
.tran {h} {2*soft} 0 {h} uic
.control
run
set wr_singlescale
set numdgt=14
wrdata log.dat v(out) i(L1)
quit
.endc
.end""")
    require(t[-1]>=2*soft*(1-1e-8),'incomplete startup')
    rises = t[o>=.9*v]
    result = dict(peak_V=max(o),peak_A=max(i),final_V=o[-1],rise90_s=rises[0] if len(rises) else None)
    buck = row['mode']=='buck'
    dc = (m['io']*v+row['loss_W']-row['edge_W'])/vi
    # Lsense generates s*L*i. The measured return ratio includes the divider.
    f,real,imag = run(f"""Open return ratio
{comp}
Vtest test 0 dc 0 ac 1
Gerr 0 comp test 0 {gm}
Ebuf buf 0 comp 0 {g}
Rinner buf current 1
Cinner current 0 {1/w}
Gsense 0 sense current 0 1
Lsense sense 0 {L}
Gout 0 out current 0 {1 if buck else (vi-2*r*dc)/v}
Gzero out 0 sense 0 {0 if buck else dc/v}
Rload out 0 {1/y if buck else .5/y}
Cout out 0 {c}
Efb fb 0 out 0 {beta}
.control
ac dec 500 1 {m['fs']/2}
set wr_singlescale
set numdgt=14
wrdata log.dat v(fb)
quit
.endc
.end""")
    z = real+1j*imag
    crossings = np.flatnonzero(np.diff(np.sign(abs(z)-1)))
    require(len(crossings)==1,'ambiguous AC crossing')
    j = crossings[0]
    a = (1-abs(z[j]))/(abs(z[j+1])-abs(z[j]))
    result.update(crossover_Hz=f[j]+a*(f[j+1]-f[j]),phase_deg=180+np.angle(z[j]+a*(z[j+1]-z[j]),deg=True))
    return result


def check(folder,names):
    data = []
    t = perf_counter()
    for n in names:
        m = read(folder/(n+'.json'))['model']
        rows = read(folder/(n+'.cold'))['rows']
        for row in rows:
            if row['stress']==1 or row['vin'] not in (min(m['lines']),max(m['lines']),m['vo']):
                continue
            ac = loop(m,row)
            ref = dict(**startup(m,row),crossover_Hz=ac['crossovers_Hz'][0],phase_deg=ac['phase_deg'][0])
            actual = measure(m,row)
            errors = {k:abs(v-ref[k]) for k,v in actual.items()}
            data.append(dict(board=n,vin=row['vin'],stress=row['stress'],measured=actual,errors=errors))
    summary = dict(cases=data,seconds=perf_counter()-t,max_abs={k:max(d['errors'][k] for d in data) for k in errors})
    save(folder/'control-spice.json',summary)
    print(summary['max_abs'])


if __name__=='__main__':
    check(Path(sys.argv[1]),sys.argv[2:])
