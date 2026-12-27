# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent DC sheet basis for switching loops, including the return plane."""
from audit19k import R,BANKS,load,filled,evaluate,Fields,integrate,Pool
from haslam.physics.copper_sheet import factor
from field19i import DRIVE
import json,numpy as np,sys,traceback


def bundle(samples,z,pitch):
    # Aggregate only for the magnetic quadrature. Retain terminal work from
    # the full FEM solve. Compact by binned current moments, never by magnitude.
    parts=[]
    for layer,xy,amps in samples:
        keys=np.floor(xy/pitch).astype(int)
        bins,inv=np.unique(keys,return_inverse=True,axis=0)
        v=np.zeros((len(bins),2))
        np.add.at(v,inv,amps.real)
        parts.append(np.c_[(bins+.5)*pitch,np.full(len(bins),z[layer]),v])
    return np.vstack(parts)


def sweep(path,pitch=.6,cell=.5):
    b=load(path)
    metal=filled(path)
    f=Fields(b,metal,pitch)
    s=b.stackup
    layers=s.copper
    t=s.cu_thickness
    depth=np.cumsum([0]+[g+(a+c)/2 for g,a,c in zip(s.gaps,t,t[1:])])
    z=dict(zip(layers,depth))
    heights=dict(zip(layers,depth[1]-depth))

    def solve(n,drive,magnetic=True):
        sol=evaluate(n,b.tracks,b.vias,f.pads[n],metal.get(n,{}),drive,dict(zip(layers,t)),
                     s.thickness,dict.fromkeys(layers,.001),pitch=pitch,z=z,
                     electrical_only=True,adaptive=True,loss_map='vectors' if magnetic else True)
        return sol['pad_V'],bundle(sol['vectors'],heights,cell) if magnetic else None

    def port(v,row):
        return sum(v[k].real*x for k,x in row.items() if x)
    # Solve ground for the union of all loads, then restore actual scale.
    ground={'J1.2':-DRIVE['PV']['J1.1'],'J2.2':-DRIVE['BAT']['J2.1'],'J3.2':-DRIVE['LOAD']['J3.1']}
    for hi,lo,caps,rail,sw in BANKS:
        current=sum(v for k,v in DRIVE[sw].items() if k.startswith(lo+'.'))
        for pin in range(1,4):
            ground[lo+'.'+str(pin)]=-current/3
    returns=[]
    for i in range(4):
        inj={k:float(v[i]) for k,v in ground.items()}
        volt,_=solve('GND',inj,False)
        returns.append(port(volt,inj)*sum(max(0,x) for x in inj.values()))
    victim=solve('FB',{'R6.2':1.,'U1.12':-1.})[1]
    modes=[]
    for hi,lo,caps,rail,sw in BANKS:
        comm={hi+'.'+str(i):1/3 for i in range(1,4)}
        comm.update({lo+'.'+str(i):-.25 for i in range(5,9)})
        vs,bridge=solve(sw,comm)
        rt=port(vs,comm)
        sends=[{**{hi+'.'+str(i):-.25 for i in range(5,9)},c+'.1':1.} for c in caps]
        ret=[{**{lo+'.'+str(i):1/3 for i in range(1,4)},c+'.2':-1.} for c in caps]
        mat=np.zeros((3,3))
        loops=[]
        for i,(a,c) in enumerate(zip(sends,ret)):
            va,trace=solve(rail,a)
            vc,_=solve('GND',c,False)
            loops.append(np.vstack([bridge,trace]))
            for j in range(3):
                mat[j,i]=rt+port(va,sends[j])+port(vc,ret[j])
        if not np.allclose(mat,mat.T,atol=2e-7):
            raise ArithmeticError('nonreciprocal resistance')
        L=np.array([[integrate(a,c) for c in loops] for a in loops])
        if np.linalg.eigvalsh(L).min() < -1e-8:
            raise ArithmeticError('nonpassive projected inductance')
        M=np.array([integrate(a,victim) for a in loops])
        duty=14.2/23 if rail=='BUS' else 13/14.2
        amp=23*2.86*.94/14.2 if rail=='BUS' else 2.86
        C=10e-6 if rail=='BUS' else 22e-6
        spectrum=[]
        for h in range(1,18):
            hz=h*250000
            jw=2j*np.pi*hz
            Z=mat*factor(hz,.035)+jw*L*1e-9+np.eye(3)*(.004+jw*.8e-9+1/(jw*C))
            g=np.linalg.solve(Z,np.ones(3))
            share=g/g.sum()
            rms=np.sqrt(2)*amp*np.sin(np.pi*h*duty)/(np.pi*h)
            watts=float(np.vdot(share,Z.real@share).real*rms**2)
            if not np.isclose(watts,(1/g.sum()).real*rms**2,atol=1e-10):
                raise ArithmeticError('port work')
            spectrum.append(dict(h=h,ratio=np.abs(share).tolist(),watts=watts,
                                 pickup_uv=float(abs(jw*rms*(M@share))*1e-3)))
        modes.append(dict(rail=rail,series=spectrum,ac_w=sum(x['watts'] for x in spectrum),
                          pickup_uv=sum(x['pickup_uv']**2 for x in spectrum)**.5))
    return dict(ground=returns,modes=modes)


def run(job):
    seed,arm=job
    folder=R/str(seed)/arm
    out=folder/'spectrum.json'
    if not (folder/'verified.json').exists() or out.exists():
        return
    try:
        r=sweep(folder/'check/sun.kicad_pcb')
        out.write_text(json.dumps(r))
        return seed,arm,[(round(d['ac_w'],5),round(d['pickup_uv'],4)) for d in r['modes']]
    except Exception:
        traceback.print_exc()
        return seed,arm,'failure'


if __name__=='__main__':
    with Pool(int(sys.argv[1])) as pool:
        for r in pool.imap_unordered(run,[(i,m) for i in map(int,sys.argv[2:]) for m in 'jk']):
            if r: print(r,flush=True)
