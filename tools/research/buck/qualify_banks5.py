# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent ngspice, full-order and speed controls for M5 banks."""
import json
from pathlib import Path
from time import perf_counter
from bench4 import peak
import numpy as np
from banks5 import example
from cases45 import CASES
from design45 import LEVELS
from full_banks5 import CASES5,replay
from spice_banks5 import control,resonance
from switch5 import Switching


def vector(row):
    losses = [v for k,v in row['parts_W'].items() if k.startswith(('Cin.','Cout.'))]
    loss,victim,copper,sw,ripple = row['values']
    return np.r_[loss,victim,sw,ripple,row['valley_A'],row['peak_A'],
                 list(row['branch_rms_A'].values()),losses,copper]


def error(trial,ref):
    if (trial.shape!=ref.shape or not np.all(np.isfinite([trial,ref]))
            or np.min([trial,ref])<=0):
        raise ArithmeticError("missing or invalid control")
    d = abs(trial/ref-1)
    return np.r_[d[:6],max(d[6:11]),max(d[11:-1]),d[-1]]


def shared(values):
    # Replay reserves one mount slot per device. The thermal ledger
    # instead has one shared mount entry after each bank's internal watts.
    return values[[*range(11),11,13,15,12,17,19,18,21]]


def spice(engine,layout,vin,*,return_reference=False):
    row,x,c,b = engine.evaluate(layout,'final',vin)
    values,record = replay(b,x,c.model,LEVELS['final'].step_ns)
    resonance(b,x,c.model)
    coarse,_,_ = control(b,x,c.model,.1)
    start = perf_counter()
    fine,t,w = control(b,x,c.model,.05)
    seconds = perf_counter()-start
    if all(bank.field is not None for bank in b.networks):
        values,coarse,fine = map(shared,(values,coarse,fine))
    dt,tmid,out = record[:,-1].T
    traces = np.vstack((record[:,:-1,0].T,out))
    ref = np.stack([np.interp(tmid,t,y) for y in w])
    rms = np.sqrt((traces-ref)**2 @ dt/b.period)
    wave = np.r_[rms[:-1]/fine[6:11],rms[-1]/fine[3]]
    print("spice",vin,seconds,"metrics",error(values,fine),"step",max(error(coarse,fine)),
          "wave",wave,flush=True)
    if not (max(error(values,fine))<.003 and max(error(coarse,fine))<.003 and
            max(wave)<.005):
        raise ArithmeticError("ngspice discrepancy")
    return fine if return_reference else values


def qualify(path=None):
    controls = {}
    if path:
        for line in Path(path).read_text(encoding='utf-8-sig').splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            key = r['vin'],r['name'],r['skew']
            if (key in controls or not abs(r['balance'])<1e-4 or r['modes']!=2044
                    or not 0<r['seconds']<np.inf):
                raise ValueError("invalid full-order record")
            controls[key] = r
        if set(controls)!=set(CASES5):
            raise ValueError("incomplete full-order sweep")
    def fresh(skew):
        return Switching(lambda *args:example(skew))
    fresh(1.).score(CASES['nominal'],'screen')
    results = {k:[] for k in LEVELS}
    for key in CASES5:
        vin,name,skew = key
        layout = CASES[name]
        matched = spice(fresh(skew),layout,vin)
        ref = np.asarray(controls[key]['values']) if path else matched
        for level in LEVELS:
            cold = []
            warm = []
            for _ in range(3):
                engine = fresh(skew)
                row = engine.score(layout,level,vin)
                cold.append(row['seconds'])
                again = engine.score(layout,level,vin)
                warm.append(again['seconds'])
            d = np.maximum(error(vector(row),ref),error(vector(again),ref))
            results[level].append((np.median(cold),np.median(warm),d))
            print(name,level,cold,warm,d,flush=True)
    for level,group in results.items():
        times = np.median([r[:2] for r in group],axis=0)
        worst = np.max([r[2] for r in group],axis=0)
        print(level,times,worst,'peak MiB',peak()/2**20)
        if path:
            print('ratio of median full to cold',np.median([r['seconds'] for r in controls.values()])/times[0])
        if not max(worst)<.01:
            raise ArithmeticError((level,"1% gate",worst))


if __name__=='__main__':
    import sys
    if len(sys.argv)!=2:
        raise SystemExit("provide full_banks5.py JSONL controls")
    qualify(sys.argv[1])
