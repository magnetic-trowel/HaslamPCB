# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Re-read the KiCad files and solve polygonal copper independently."""
import json,os,sys
from pathlib import Path
from multiprocessing import Pool
import numpy as np
from field19d import Fields
from field19i import DRIVE
from trial19f import load,cpu,drc
from haslam.physics.copper_sheet import evaluate

ROOT=Path(os.environ.get('I','.'))/'ranked'


def independent(p,pitch):
    b=load(p)
    f=Fields(b,{},pitch)
    layers=b.stackup.copper
    t=b.stackup.cu_thickness
    z=np.cumsum([0]+[g+(a+c)/2 for g,a,c in zip(b.stackup.gaps,t,t[1:])])
    loss={}
    for net,row in DRIVE.items():
        watts=[]
        for i in range(4):
            inj={k:v[i] for k,v in row.items()}
            if not any(inj.values()):
                watts.append(0.)
                continue
            result=evaluate(net,b.tracks,b.vias,f.pads[net],{},inj,dict(zip(layers,t)),b.stackup.thickness,
                            dict.fromkeys(layers,.001),z=dict(zip(layers,z)),pitch=pitch,
                            electrical_only=True,adaptive=True)
            watts.append(result['power']*sum(max(0,x) for x in inj.values())**2)
        loss[net]=watts
    return dict(loss=loss,watts=float(np.mean(np.sum(list(loss.values()),axis=0))))


def check(job):
    folder,kind=job
    path=folder/'sun.kicad_pcb'
    dest=folder/(kind+'.json')
    if dest.exists():
        return
    start=cpu()
    try:
        report=drc(path) if kind=='check' else independent(path,float(kind))
        report['cpu']=cpu()-start
        dest.write_text(json.dumps(report))
        return folder.parent.name,folder.name,report.get('watts'),str(report.get('errors'))[:65],round(report['cpu'],2)
    except Exception as e:
        return folder.parent.name,folder.name,repr(e)[:160]


if __name__=='__main__':
    with Pool(int(sys.argv[1])) as pool:
        for result in pool.imap_unordered(check,[(ROOT/d/m,sys.argv[2]) for d in sys.argv[3:] for m in 'ghi']):
            if result:
                print(result,flush=True)


def group(seed):
    import hashlib
    root=ROOT/str(seed)
    seen={}
    for m in 'ghi':
        folder=root/m
        src=folder/'sun.kicad_pcb'
        if not src.exists():
            continue
        k=hashlib.sha256(src.read_bytes()).digest()
        out=folder/'0.6.json'
        if k in seen and not out.exists():
            out.write_bytes(seen[k].read_bytes())
        elif not out.exists():
            result=check((folder,'0.6'))
            if not out.exists():
                return result
        seen[k]=out
    return seed,len(seen)
