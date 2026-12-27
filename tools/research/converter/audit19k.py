# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent vector sheet extraction and terminal work on refilled boards."""
from audit19j import R,ROOT,load,extract,evaluate,Fields,cpu
from trial19f import drc,copy_host,filled
from trial19k import BANKS
import json,sys,traceback
from multiprocessing import Pool
import numpy as np
from numba import njit


@njit(cache=True)
def integrate(a,b):
    # Return-image Neumann integral, unit terminal current, mm -> nH.
    total=0.
    for i in range(len(a)):
        for j in range(len(b)):
            r=(a[i,0]-b[j,0])**2+(a[i,1]-b[j,1])**2+.04
            inner=a[i,3]*b[j,3]+a[i,4]*b[j,4]
            total+=inner*(1/np.sqrt(r+(a[i,2]-b[j,2])**2)-1/np.sqrt(r+(a[i,2]+b[j,2])**2))
    return .1*total


def transfer(path,metal,pitch):
    b=load(path)
    f=Fields(b,metal,pitch)
    s=b.stackup
    t=s.cu_thickness
    layers=s.copper
    depth=np.cumsum([0]+[g+(a+c)/2 for g,a,c in zip(s.gaps,t,t[1:])])
    z=dict(zip(layers,depth))
    def excite(net,drive):
        sol=evaluate(net,b.tracks,b.vias,f.pads[net],metal.get(net,{}),drive,dict(zip(layers,t)),
                     s.thickness,dict.fromkeys(layers,.001),pitch=pitch,z=z,
                     electrical_only=True,adaptive=True,loss_map='vectors')
        blocks=[]
        for layer,xy,j in sol['vectors']:
            blocks.append(np.c_[xy,np.full(len(xy),depth[1]-z[layer]),j.real])
        return np.vstack(blocks),sol['power']
    victim,_=excite('FB',{'R6.2':1.,'U1.12':-1.})
    modes=[]
    for hi,lo,caps,rail,sw in BANKS:
        amps={hi+'.'+str(i):1/3 for i in range(1,4)}
        amps.update({lo+'.'+str(i):-.25 for i in range(5,9)})
        field,power=excite(sw,amps)
        modes.append(integrate(field,victim))
    return float(np.linalg.norm(modes)),modes


def validate(job):
    # Rolling audits and reverse-order workers can reach the same refill.
    # Lock across both mesh resolutions so only a complete result is reused.
    import fcntl
    i,arm,pitch=job
    folder=R/str(i)/arm
    if not folder.is_dir():
        return i,arm,'missing'
    with (folder/'audit.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        return _validate(job)


def _validate(job):
    i,arm,pitch=job
    p=R/str(i)/arm
    if not (p/'score.json').exists():
        return i,arm,'missing'
    out=p/('verified.json' if pitch==.6 else 'fine.json')
    if out.exists():
        return i,arm,'cached'
    try:
        t=cpu()
        dest=p/'check'
        pcb=copy_host(p,dest)
        if not (dest/'drc.json').exists() or not (dest/'status.json').exists():
            pcb.write_bytes((p/pcb.name).read_bytes())
            status=drc(pcb)
            (dest/'status.json').write_text(json.dumps(status))
        status=json.loads((dest/'status.json').read_text())
        metal=filled(pcb)
        data=extract(pcb,pitch,metal)
        data['mutual'],data['modes']=transfer(pcb,metal,pitch)
        data.update(status)
        data['cpu']=cpu()-t
        out.write_text(json.dumps(data))
        return i,arm,round(data['watts'],4),round(data['mutual'],6),str(status)[:85]
    except Exception as exc:
        traceback.print_exc()
        return i,arm,repr(exc)[:80]


if __name__=='__main__':
    with Pool(int(sys.argv[1])) as pool:
        for row in pool.imap_unordered(validate,[(int(i),m,float(sys.argv[3])) for i in sys.argv[4:] for m in sys.argv[2]]):
            print(row,flush=True)
