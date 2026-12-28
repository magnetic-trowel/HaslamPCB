# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent checks of manufactured copper rather than nominal path widths."""
import json,os,sys,traceback,hashlib,subprocess
from pathlib import Path
from multiprocessing import Pool
import numpy as np
from field19i import DRIVE
from field19d import Fields
from trial19f import load,cpu
from trial19i import ROOT,valid
from haslam.physics.copper_sheet import evaluate
from refine19i import sheet
from kicad_command import kicad_cli

R=ROOT/'ranked'
METHODS='ghij'


def extract(path,pitch=.6,fills=None,*,diagnostics=None):
    from scipy.ndimage import uniform_filter
    from field19i import HEAT
    b=load(path)
    f=Fields(b,{},pitch)
    layers=b.stackup.copper
    t=b.stackup.cu_thickness
    z=np.cumsum([0]+[g+(a+c)/2 for g,a,c in zip(b.stackup.gaps,t,t[1:])])
    loss={}
    taps={}
    # Integrate actual FE losses in a sliding 2 x 2 mm window. At a 0.25
    # mm sample pitch this is insensitive to individual triangle peaks.
    heat=np.zeros((448,328))
    worst=0.
    for net,row in DRIVE.items():
        watts=[]
        for i in range(4):
            inj={k:float(v[i]) for k,v in row.items()}
            scale=sum(max(0,x) for x in inj.values())
            if not scale:
                watts.append(0.)
                continue
            result=evaluate(net,b.tracks,b.vias,f.pads[net],(fills or {}).get(net,{}),inj,dict(zip(layers,t)),b.stackup.thickness,
                            dict.fromkeys(layers,.001),z=dict(zip(layers,z)),pitch=pitch,loss_map=True,
                            electrical_only=True,adaptive=True)
            w=result['power']*scale**2
            voltage=result['pad_V']
            # Voltage contamination on the sense leads, relative to the
            # intended terminals. Barrel drops and pad shorts are included.
            from trial19j import SENSE
            for pin,target in SENSE.items():
                if target in row:
                    taps.setdefault(pin,[0.]*4)[i]=float((voltage[pin]-voltage[target]).real*scale)
            terminal=sum(amp*voltage[k].real*scale for k,amp in inj.items() if amp)
            worst=max(worst,abs(w-terminal))
            for layer,xy,q in result['loss_map']:
                np.add.at(heat,tuple(np.floor(xy*4).astype(int).T),q*(scale**2/4))
            watts.append(float(w))
        loss[net]=watts
    mean=float(np.mean(np.sum(list(loss.values()),axis=0)))
    if not np.isclose(mean,heat.sum(),rtol=1e-5) or worst>1e-6:
        raise ArithmeticError('energy mismatch')
    window=uniform_filter(heat,8,mode='constant')*64
    if diagnostics is not None:
        diagnostics.update(heat=heat,window=window)
    peak=np.unravel_index(window.argmax(),window.shape)
    sources=np.column_stack(np.nonzero(heat))
    xy=[(f.x,f.y) for f in b.footprints if f.ref in HEAT]
    watts=[HEAT[f.ref] for f in b.footprints if f.ref in HEAT]
    rise=sheet(np.vstack((xy,(sources+.5)/4)),np.r_[watts,heat[heat!=0]],.5)
    offsets=[np.subtract(taps[a],taps[c]) for a,c in [('U1.30','U1.29'),('U1.14','U1.13'),('U2.10','U2.9')]]
    return dict(kelvin_mv=(1000*np.max(np.abs(offsets),axis=1)).tolist(),watts=mean,loss=loss,peak=float(window.max()),location=(np.array(peak)/4).tolist(),
                rise=rise,balance=worst)


def check(p):
    dest=p.parent/'drc.json'
    subprocess.run([*kicad_cli(),'pcb','drc','--refill-zones','--schematic-parity','--format','json',
                    '-o',dest,p],check=True,capture_output=True)
    data=json.loads(dest.read_text())
    return dict(errors=[v['type'] for v in data['violations'] if v['severity']=='error'],
                opens=len(data['unconnected_items']),parity=len(data['schematic_parity']))


def audit(seed):
    cache={}
    for m in METHODS:
        folder=R/str(seed)/m
        p=folder/'sun.kicad_pcb'
        target=folder/'audit.json'
        if not (folder/'score.json').exists():
            continue
        digest=hashlib.sha256(p.read_bytes()).hexdigest()
        if target.exists():
            cache[digest]=json.loads(target.read_text())
            continue
        if digest not in cache:
            try:
                t=cpu()
                row=extract(p)
                field=cpu()-t
                row.update(check(p))
                row.update(cpu=cpu()-t,field=field,digest=digest)
                cache[digest]=row
            except Exception:
                traceback.print_exc()
                continue
        target.write_text(json.dumps(cache[digest]))
    return seed,len(cache)


if __name__=='__main__':
    with Pool(int(sys.argv[1])) as pool:
        for result in pool.imap_unordered(audit,range(int(sys.argv[2]),int(sys.argv[3]))):
            print(result,flush=True)
