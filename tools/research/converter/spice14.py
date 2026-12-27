# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent switched-stage transient and optional, hash-pinned TI controller comparison."""
import argparse
import os
from hashlib import sha256
from pathlib import Path
import subprocess
import tempfile
from time import perf_counter
import numpy as np
from kit13 import read,save
from catalog13 import reviewed,require,curve
from problem14 import Point,curve_drop
from spice13 import measure
from real8c import Corner,Compensation,simulate,REFS


def parameters(board,db,card):
    parts = board['parts']
    g = board['graph']
    mag = db['components'][parts['L1']['mpn']]
    bank = [k for k,p in parts.items() if p.get('mpn') and 'F' in p and 'OUT' in p['pins'].values()]
    cap = db['components'][parts[bank[0]]['mpn']]
    hz = g['clock_kHz'][1]*1e3
    for row in g['conditions']:
        x = Point(**row)
        v = x.output_V
        # Independently read the catalog in physical units, without solver probes.
        yield x,dict(hz=hz,L=parts['L1']['H']*(1-curve_drop(mag,x.current_A)),
                     DCR=parts['L1']['dcr_ohm'],bank=bank,
                     C=len(bank)*cap['nominal_uF']*1e-6*curve(cap['bias_V_fraction'],v),
                     ESL=.65e-9/len(bank),
                     ESR=curve(cap['zero_bias_Hz_ESR_mohm'],hz,log=True)*.001/len(bank),
                     channels=[z*.001 for z in card['channels_mohm']] if 'channels_mohm' in card else [.0053]*2)


def stage(x,p,*,finite=False):
    high,low = p['channels']
    vin,v,i = x.vin_V,x.output_V,x.current_A
    period = 1/p['hz']
    duty = (v+i*(p['DCR']+low))/(vin-i*(high-low))
    initial = i-v*(1-duty)*period/(2*p['L'])
    bridge = f"""V1 vin 0 {vin}
Vgate pwm 0 pulse(0 1 0 0.1n 0.1n {period*duty-1e-10} {period})
S1 vin sw pwm 0 hi
S2 sw 0 0 pwm lo
.model hi sw(ron={high} roff=1e10 vt=0.5)
.model lo sw(ron={low} roff=1e10 vt=-0.5)"""
    if finite:
        # Linear transition from low to high drive with gate-dependent resistance.
        # A zero rise-time ideal switch exciting inter-winding capacitance produces
        # impulses far beyond the characterized frequency range.
        bridge = f"""Vgate pwm 0 pulse(0 1 0 5n 5n {period*duty-5e-9} {period})
Bdrive drive 0 V={vin}*v(pwm)
Ron drive sw R='{low}+v(pwm)*({high}-{low})'
Cw sw out {1/((2*np.pi*p['magnet']['srf_MHz']*1e6)**2*p['magnet']['nominal_uH']*1e-6)}"""
    return f"""Switched CCM benchmark
{bridge}
L1 sw l {p['L']} ic={initial}
Rd l out {p['DCR']}
Le out esr {p['ESL']} ic={initial-i}
Rc esr cap {p['ESR']}
C1 cap 0 {p['C']} ic={v}
Rload out 0 {v/i}
.options method=gear reltol=1e-6
.control
tran {period/600} 900u 820u {period/600} uic
set numdgt=12
set wr_singlescale
wrdata wave.dat v(out) i(l1) v(sw)
quit
.endc
.end"""


def vendor(x,p,card,parts):
    model = card['spice']
    require(p['hz']==500000 and not parts['U1']['pins'][card['pinout']['RT']],'vendor mode')
    pins = ' '.join(k.lower() if k!='GND' else '0' for k in model['pins'])
    return f"""vendor transient
.include vendor.lib
V1 vin 0 {x.vin_V}
R7 vin en {parts['R7']['ohm']}
R8 en 0 {parts['R8']['ohm']}
C14 ss 0 {parts['C14']['F']} ic=0.8
C13 bst sw {parts['C13']['F']} ic=5
Rrt rt 0 1e12
Rtop out fb {x.upper_ohm}
Rbot fb 0 {x.lower_ohm}
X1 {pins} {model['subckt']} STEADY_STATE=1 EN_FSS=0
L1 sw l {p['L']} ic={x.current_A}
Rd l out {p['DCR']}
Le out esr {p['ESL']}
Rc esr cap {p['ESR']}
C1 cap 0 {p['C']} ic={x.output_V}
Rload out 0 {x.output_V/x.current_A}
.options temp=25 method=gear rshunt=1e10 reltol=.003 itl4=300
.control
tran 10n 320u 0 2.5n uic
set numdgt=12
set wr_singlescale
wrdata wave.dat v(out) i(l1) v(sw)
quit
.endc
.end"""


def transient(deck,model=None,*,hz=500e3):
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        if model:
            (work/'vendor.lib').write_bytes(model)
            (work/'.spiceinit').write_text('set ngbehavior=ps\n',encoding='ascii')
        (work/'test.cir').write_text(deck,encoding='ascii')
        subprocess.run([os.environ.get('NGSPICE','ngspice'),'-b','-o','test.log','test.cir'],
                       cwd=work,check=True,timeout=900,capture_output=True)
        return measure(np.loadtxt(work/'wave.dat').T,320e-6 if model else 900e-6,hz)


def predict(x,p,card,n=128):
    population = (*REFS[:4],*p['bank'])
    size = len(population)+3
    r = dict(vin=x.vin_V,controller=card,operating=x,temperature_C=dict.fromkeys(['U1','L1',*population],25),
             R_ohm=np.zeros((size,size)),L_H=np.zeros((size,size)))
    uh = p['magnet']['nominal_uH']
    integrated = card['family']=='integrated'
    return simulate(r,Corner(nominal_uH=uh,dcr=p['DCR']),n,True,
                    network=Compensation(),population=population,integrated_hz=p['hz'] if integrated else None)


def comparison(calc,obs):
    values = {k:calc[k] for k in ('ripple_V','ripple_A','peak_A')}
    return dict(predicted=values,observed=obs,
                signed_percent={k:100*(v/obs[k]-1) for k,v in values.items()})


def verify(folder,model=None,finite=False):
    db,_ = reviewed()
    report = {}
    for name,item in read(folder/'audit.json').items():
        for key in item.get('results',{}):
            board = read(folder/name/'run'/(key+'.json'))
            card = db['controllers'][key]
            for j,(x,p) in enumerate(parameters(board,db,card)):
                if model and (j or 'spice' not in card):
                    continue
                p['magnet'] = db['components'][board['parts']['L1']['mpn']]
                calc = predict(x,p,card)
                start = perf_counter()
                for _ in range(20):
                    predict(x,p,card)
                calc_s = (perf_counter()-start)/20
                start = perf_counter()
                if model:
                    blob = model.read_bytes()
                    require(sha256(blob).hexdigest()==card['spice']['sha256'],'wrong model')
                    observed = transient(vendor(x,p,card,board['parts']),blob)
                else:
                    observed = transient(stage(x,p,finite=finite),hz=p['hz'])
                seconds = perf_counter()-start
                row = comparison(calc,observed)
                row.update(solver_s=calc_s,spice_s=seconds,vin_V=x.vin_V,output_V=x.output_V)
                full = predict(x,p,card,n=512)
                board_n = next(r['harmonics'] for i,r in board['rows'] if i==0 and r['card']=='nominal'
                               and r['vin']==x.vin_V and r['current_A']==x.current_A)
                limited = predict(x,p,card,n=board_n)
                row.update(harmonics=board_n,band_vs_512_percent={k:100*(limited[k]/full[k]-1)
                           for k in row['predicted']})
                report[f'{name}/{key}/{j}'] = row
                print(name,key,x.vin_V,[round(v,3) for v in row['signed_percent'].values()],flush=True)
    save(folder/('vendor.json' if model else 'finite.json' if finite else 'stage.json'),report)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--model',type=Path)
    parser.add_argument('--finite',action='store_true',help='linear edges with winding capacitance')
    a = parser.parse_args()
    verify(a.folder,a.model,a.finite)
