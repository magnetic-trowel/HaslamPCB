# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Run local TI model archives unmodified. Do not redistribute vendor libraries."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import os
import subprocess
from tempfile import TemporaryDirectory
from sys import argv
from zipfile import ZipFile
import numpy as np
from kit13 import save

MODELS = {'TPS628437':('slvmdz5',1,.08),'TPS62840':('slum691',2.2,.116)}


def simulate(task):
    root,part,v,ma,start,*settings = task
    fast = bool(settings)
    alternate = settings==['alternate']
    sweep = settings and isinstance(settings[0],dict)
    cfg = settings[0] if sweep else {}
    name,u,r = MODELS[part]
    path = root/(name+'.zip')
    modern = part=='TPS628437'
    with ZipFile(path) as z:
        src = z.read(next(f for f in z.namelist() if f.upper().endswith('/'+part+'_TRANS.LIB')))
    result = dict(part=part,v=v,mA=ma,startup=start,lib_sha256=sha256(src).hexdigest())
    duration = .00155 if start else (60e-6 if alternate else 45e-6 if fast else .0001)
    duration = cfg.get('duration',duration)
    cmd = """driver
.control
set ngbehavior=ps
source dut.cir
run
set wr_singlescale
wrdata result v(out) i(L1) v(sw)
quit
.endc
.end
"""
    deck = f"""Vendor transient, 1.8 V power-save
.include vendor.lib
Vin in 0 {v}
Ve en 0 {f'pwl(0 0 1u 0 2u {v})' if start else v}
C1 in 0 4.7u
Xd en 0 {'' if modern else '0 0'} sw in out 0 {part}_TRANS params: {'SS_1' if modern else 'STEADY_STATE'}={int(not start)}
L1 sw a {u}u
Rd a out {r}
Rc out c .006
{'' if start else '.ic v(c)=1.8 v(out)=1.8'}
C2 c 0 10u
Rload out 0 {1800/ma}
.save v(out) i(L1) v(sw)
.options method={'trap' if alternate else 'gear'} reltol=.005 itl4=200 vntol=10u abstol=10n rshunt=1e12 temp=25
{'.options chgtol=1e-13 cshunt=1e-15 gmin=1e-10' if fast and not alternate else ''}
.tran 50n {duration}
.end
"""
    if sweep:
        deck = deck.split('.options')[0].replace('1u 0 2u','5u 0 6u')
        if 'cout' in cfg:
            deck = deck.replace('C2 c 0 10u',f"C2 c 0 {cfg['cout']}u").replace('Rc out c .006',f"Rc out c {cfg['esr']}")
        deck += f""".options method=gear reltol={cfg.get('tol',.01)} abstol=1n rshunt=1e12 vntol=5u trtol=7 chgtol=1e-13 itl4=50
.tran {cfg['step']} {duration}
.end
"""
        if cfg.get('regularized'):
            deck = deck.replace('trtol=7 chgtol=1e-13','trtol=4 cshunt=1e-13')
        result.update(cfg)
    with TemporaryDirectory() as tmp:
        d = Path(tmp)
        (d/'vendor.lib').write_bytes(src)
        (d/'driver.cir').write_text(cmd)
        (d/'dut.cir').write_text(deck)
        try:
            subprocess.run([os.environ.get('NGSPICE','ngspice'),'-b','-o','log','driver.cir'],
                           cwd=d,capture_output=True,timeout=cfg.get('timeout',65 if fast else 160),check=True)
            t,y,i,sw = np.loadtxt(d/'result').T
        except (OSError,ValueError,subprocess.SubprocessError) as exc:
            return dict(result,error=type(exc).__name__)
        if t[-1]<duration*.99999 or not np.isfinite(y+i+sw).all():
            return dict(result,error='incomplete',end_s=float(t[-1]))
    if start and sweep:
        result.update(initial_V=float(y[0]),peak_V=float(y.max()),rise90_s=next((float(u) for u,w in zip(t,y) if w>=1.62),None))
    keep = t>max(duration-70e-6,5e-6)
    t,y,i,sw = [a[keep] for a in (t,y,i,sw)]
    # A floating SW node rings through VIN near dropout. Count full
    # inductor excursions with hysteresis instead of switch-edge crossings.
    low = i.min()+.25*np.ptp(i)
    high = i.min()+.75*np.ptp(i)
    edges = []
    armed = False
    for time,current in zip(t,i):
        if current<=low:
            armed = True
        elif armed and current>=high:
            edges.append(time)
            armed = False
    def mean(a):
        return float((np.diff(t)@(.5*(a[1:]+a[:-1])))/(t[-1]-t[0]))
    return dict(result,mean_V=mean(y),ripple_V=float(np.ptp(y)),peak_A=float(i.max()),
                rms_A=mean(i*i)**.5,rate_Hz=float((len(edges)-1)/(edges[-1]-edges[0])) if len(edges)>1 else None)


if __name__=='__main__':
    root = Path(argv[1])
    start = 'startup' in argv
    retry = 'retry' in argv
    tasks = [(root,p,v,i,start) for v in ([2.,4.3] if start else [3.6,2.,3.15,4.3])
             for i in ([5] if start else [5,25,50]) for p in MODELS]
    if 'alternate' in argv:
        from kit13 import read
        rows = [*read(root/'vendor.json'),*read(root/'retry.json')]
        passed = {(x['part'],x['v'],x['mA']) for x in rows if 'error' not in x}
        tasks = [(*task,'alternate') for task in tasks if task[2]==2 or task[1:4] not in passed]
        tasks.extend((root,p,v,5,True,'alternate') for v in (2.,4.3) for p in MODELS)
    elif retry:
        from kit13 import read
        tasks = [(root,x['part'],x['v'],x['mA'],False,True) for x in read(root/'vendor.json') if 'error' in x]
    with ThreadPoolExecutor(2 if retry else 4) as pool:
        rows = []
        for x in pool.map(simulate,tasks):
            rows.append(x)
            print(x['part'],x['v'],x['mA'],x.get('mean_V',x.get('error')),flush=True)
            save(root/('alternate.json' if 'alternate' in argv else 'retry.json' if retry else 'startup.json' if start else 'vendor.json'),rows)
