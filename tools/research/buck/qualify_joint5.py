# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""M5 qualification. Run on one BLAS thread with NGSPICE configured."""
from time import perf_counter
import numpy as np
from joint5 import Joint,CONTACTS
from spice_joint5 import reference
from qualify46 import reference as saddle
from bench4 import peak


def check(label,a,b,tol=.01):
    if not np.isfinite([a,b]).all() or np.min([a,b])<=0:
        raise ArithmeticError("invalid metric")
    d = abs(a/b-1)
    print(label,'worst',max(d),'index',np.argmax(d),flush=True)
    if max(d)>=tol:
        raise ArithmeticError((label,d))


def full(engine,vin):
    a = engine.run(vin,'full')
    print('full',vin,a['seconds'],a['iterations'],a['modes'],a['devices_C'],
          a['metrics'],peak()/2**20,flush=True)
    return a


def spice(row):
    b,x,m = row['b'],row['x'],row['m']
    coarse,_,_ = reference(b,x,m,.1)
    begin = perf_counter()
    fine,t,w = reference(b,x,m,.05)
    print('ngspice',b.vin,perf_counter()-begin,flush=True)
    check('SPICE step',coarse,fine)
    check('final vs SPICE',row['metrics'],fine,.003)
    trace = row['traces']
    diff = trace[:,1:].T-np.stack([np.interp(trace[:,0],t,u) for u in w])
    wave = np.sqrt(np.trapezoid(diff**2,trace[:,0])/b.period)/np.r_[fine[7:12],fine[4]]
    print('wave',wave,flush=True)
    if not max(wave)<.01:
        raise ArithmeticError("waveform disagreement")
    return fine


def compare(engine,vin,control):
    rows = {}
    for level in ('screen','refine','final'):
        a = engine.run(vin,level,capture=True)
        rows[level] = a
        dt = abs(a['surface']-control['surface']).max()
        delta = abs(a['state']-control['state']).max()
        print(level,vin,a['seconds'],a['iterations'],dt,delta,flush=True)
        check(level,a['metrics'],control['metrics'])
        if max(dt,delta)>.25:
            raise ArithmeticError("joint thermal discrepancy")
    fine = spice(rows['final'])
    check('full vs SPICE',control['metrics'],fine)
    check('screen vs SPICE',rows['screen']['metrics'],fine)
    hot = engine.run(vin,start=120.)
    if max(abs(hot['state']-rows['screen']['state']))>.005:
        raise ArithmeticError("initial temperature dependence")


def direct(engine,row):
    """At the solved hot state, bypass modal reduction and solve D i=P I."""
    from joint5 import reheat,copper_factor
    from prism import resistance
    args,geo = engine.assembly
    mesh,d,B,avg,slope,arms,var,scale,_ = geo
    t = np.tile(row['state'][len(CONTACTS):],(d,1))
    hot = reheat(engine.base,t.ravel())
    R = resistance(B,arms,var,scale*copper_factor(t,t.shape),avg,slope)
    errors = []
    for f in (0.,5e5,1e7,1e8,1e9):
        z,_ = saddle((R,*args[1:]),f)
        dz = hot.model.impedance(f)-z
        errors.append([np.linalg.norm(dz)/np.linalg.norm(z),
                       np.linalg.norm(dz.real)/np.linalg.norm(z.real)])
    print('direct hot field Z and real',np.max(errors,axis=0),flush=True)
    if not np.max(errors)<.01:
        raise ArithmeticError("hot-field reduction discrepancy")
    return np.max(errors,axis=0)


def thermal_checks(baseline):
    from spice_joint5 import thermal_reference
    coarse = Joint(pitch=.2)
    row = coarse.run(capture=True)
    start = perf_counter()
    delta = max(abs(thermal_reference(coarse,row)+25-list(row['devices_C'].values())))
    print('thermal SPICE K',delta,perf_counter()-start,flush=True)
    if delta>1e-6:
        raise ArithmeticError("thermal stamping discrepancy")
    fine = Joint(pitch=.05).run()
    finer = Joint(pitch=.025).run()
    shift = abs(fine['state'][:7]-finer['state'][:7])
    print('contact refinement K',max(abs(baseline['state'][:7]-fine['state'][:7])),
          max(shift),flush=True)
    if max(shift)>.5:
        raise ArithmeticError("check thermal mesh")
    check('thermal refinement',fine['metrics'],finer['metrics'])


def holdout():
    """Change the shared B.Cu return width and refine the heat grid."""
    from tempfile import TemporaryDirectory
    from pathlib import Path
    from joint5 import PCB
    with TemporaryDirectory() as tmp:
        p = Path(tmp)/PCB.name
        src = PCB.read_bytes()
        tag = b'(width 0.4) (layer "B.Cu")'
        if src.count(tag)!=1:
            raise ValueError("unexpected coupon")
        p.write_bytes(src.replace(tag,b'(width 0.6) (layer "B.Cu")'))
        engine = Joint(p,pitch=.05)
        engine.run()
        compare(engine,13.,full(engine,13.))


if __name__=='__main__':
    start = perf_counter()
    engine = Joint()
    print('setup',perf_counter()-start,flush=True)
    baseline = engine.run()
    direct(engine,baseline)
    for vin in (11.,13.,15.):
        compare(engine,vin,full(engine,vin))
        print("repeat screen",vin,[engine.run(vin)['seconds'] for _ in range(3)],flush=True)
    holdout()
    thermal_checks(baseline)
