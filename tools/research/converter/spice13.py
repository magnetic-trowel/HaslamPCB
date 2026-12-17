# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare the harmonic solver with an independently supplied PSpice controller."""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import numpy as np
from scipy.signal import butter,sosfilt
from kit13 import ROOT,library,save,digest
from catalog13 import reviewed,compile_card,require

sys.path.insert(0,str(ROOT.parent/'buck'))
from real8c import simulate,Corner,Compensation,REFS
from caps5 import OUTPUT


def deck(c,vin):
    model = c['spice']
    names = dict(BST='bst',EN='en',FB='fb',GND='0',RT='rt',SS='ss',SW='sw',VIN='vin')
    pins = ' '.join(names[x] for x in model['pins'])
    return f"""vendor transient
.include vendor.lib
V1 vin 0 {vin}
R7 vin en 100k
R8 en 0 18k
C14 ss 0 33n ic=0.8
C13 bst sw 100n ic=5
Rrt rt 0 1e12
Rtop out fb 63k
Rbot fb 0 20k
X1 {pins} {model['subckt']} STEADY_STATE=1 EN_FSS=0
L1 sw l 5.178313253u ic=1.506
Rd l out 31.5m
Le out esr 325p
Rc esr cap 1.085m
C1 cap 0 33.88u ic=3.32
Rload out 0 2.20448
.options temp=25 method=gear rshunt=1e10 reltol=.003 itl4=300
.control
tran 10n 440u 0 2.5n uic
set numdgt=12
set wr_singlescale
wrdata wave.dat v(out) i(l1) v(sw)
quit
.endc
.end"""


def measure(wave,end,hz=500e3):
    t,v,i,s = wave
    require(t[-1]>=end-1e-8 and np.all(np.isfinite([t,v,i,s])),'incomplete transient')
    keep = t<=end
    t,v,i,s = wave[:,keep]
    threshold = .5*(np.median(s[s>0.8*s.max()]))
    edges = t[1:][(s[1:]>threshold)&(s[:-1]<=threshold)]
    require(len(edges)>=22 and edges[-1]>t[-1]-1.5/hz and
            np.all((np.diff(edges[-21:])>.5/hz)&(np.diff(edges[-21:])<1.5/hz)),'missing or extra edges')
    # Resample before filtering and averaging to avoid bias at adaptive time steps.
    times = np.linspace(edges[-21],edges[-1],40000,endpoint=False)
    v,i = (np.interp(times,t,x) for x in (v,i))
    low = sosfilt(butter(4,20e6,fs=1/(times[1]-times[0]),output='sos'),v)
    last = slice(20000,None)
    # Separate per-cycle ripple from the peak-to-peak envelope, which also
    # includes residual regulation drift and pulse-to-pulse variation.
    cycles = [np.ptp(low[(times>=a)&(times<b)]) for a,b in zip(edges[-11:],edges[-10:])]
    return dict(cycle_median_V=float(np.median(cycles)),output_V=v[last].mean(),drift_V=v[last].mean()-v[:20000].mean(),
                ripple_V=np.ptp(low[last]),peak_A=i[last].max(),ripple_A=np.ptp(i[last]),
                clock_Hz=10/(edges[-1]-edges[-11]))


def windows(path):
    wave = np.loadtxt(path).T
    # At 11 V the macro-model failed to converge after 406 us. Keep the
    # original deck and report the achieved span. Require 400 us on every line.
    final = measure(wave,400e-6)
    final.update(transient_end_s=float(wave[0,-1]),completed_440us=bool(wave[0,-1]>=439.99e-6))
    return final,measure(wave,220e-6)


def compare(name,model,out,*,recorded=None):
    db,review = reviewed()
    lib = library()
    c = db['controllers'][name]
    application = compile_card(c,db['networks'][c['family']],lib,db['components'])
    parts = application['parts']
    require(c['family']=='integrated' and 'spice' in c,'no qualified deck')
    blob = model.read_bytes()
    require(sha256(blob).hexdigest()==c['spice']['sha256'],'wrong model revision')
    out.mkdir(exist_ok=False,parents=True)
    result = {}
    for vin in lib['line_V']:
        circuit = deck(c,vin)
        if recorded is not None:
            # Require the exact generated circuit before reanalyzing a saved transient.
            path = recorded[vin]
            require(path.with_suffix('.cir').read_text().replace(path.name,'wave.dat')==circuit,
                    'different archived deck')
            observed,early = windows(path)
        else:
            with tempfile.TemporaryDirectory() as temp:
                work = Path(temp)
                (work/'vendor.lib').write_bytes(blob)
                (work/'.spiceinit').write_text('set ngbehavior=ps\n',encoding='ascii')
                (work/'test.cir').write_text(circuit,encoding='ascii')
                subprocess.run([os.environ.get('NGSPICE','ngspice'),'-b','-o','test.log','test.cir'],
                               cwd=work,check=True,timeout=900,capture_output=True)
                observed,early = windows(work/'wave.dat')
        r = dict(vin=vin,controller=c,temperature_C=dict.fromkeys(['U1','L1',*REFS],25),
                 R_ohm=np.zeros((9,9)),L_H=np.zeros((9,9)))
        hz = c['clock_kHz'][1]*1000
        corner = Corner(nominal_uH=5.6,dcr=parts['L1']['dcr_ohm'])
        calc = simulate(r,corner,512,True,network=Compensation(divider_scale=2),integrated_hz=hz)
        require(np.isclose(calc['cout_F'],33.88e-6,atol=1e-12) and
                np.isclose(OUTPUT.resistance(hz),.001085),'deck passive mismatch')
        expected = {k:calc[k] for k in ('peak_A','ripple_A','ripple_V')}
        expected.update(clock_Hz=hz,output_V=lib['domain']['vout_nominal_V'])
        errors = {k:100*(x/observed[k]-1) for k,x in expected.items()}
        result[str(vin)] = dict(deck=digest(circuit),ngspice=observed,at_220us=early,solver=expected,
                                signed_percent=errors)
        print(vin,errors,flush=True)
    save(out/'comparison.json',dict(binding=review['bindings']['controllers/'+name],
         model=c['spice'],points=result,release=False))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('controller')
    parser.add_argument('model',type=Path)
    parser.add_argument('out',type=Path)
    args = parser.parse_args()
    compare(args.controller,args.model,args.out)
