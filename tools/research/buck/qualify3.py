# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Numerical gates for the first coupled converter. Run with ngspice on PATH."""
from dataclasses import replace, asdict
import json
import numpy as np
from buck3 import Model, ideal, transient
from reference import Buck
from layout3 import extract
import spice3


def require(test,label):
    if not test:
        raise ArithmeticError(label)


def check_ideal():
    worst = 0.
    for vin in (9,12,16):
        for load in (1,3):
            b = Buck(vin,5,load,4.7e-6,44e-6,500e3)
            ref = np.array([b.state(t) for t in [0,b.duty/2,b.duty,(1+b.duty)/2]])
            def error(n):
                x,p = ideal(b,n)
                values = np.r_[x.min(axis=0),x.max(axis=0),np.ptp(x[:,1]),p]
                expected = np.r_[ref.min(axis=0),ref.max(axis=0),np.ptp(ref[:,1]),5*load,5*load]
                return np.max(abs(values/expected-1))
            coarse,fine = error(16),error(32)
            require(fine < min(coarse,.001),"M0 recovery")
            worst = max(worst,fine)
    print("M0 maximum fractional error",worst)


def compare(observed,reference):
    errors = {}
    for name,val in reference.items():
        if name == "mismatch":
            continue
        delta = abs(observed[name]-val)
        limit = .005 if name in ('receiver','victim','board','bank','reverse','victim_copper') else .001
        require(delta < max(1e-13,limit*abs(val)),(name,observed[name],val))
        errors[name] = delta
    return errors


def perturb(b,z):
    # Isolate a change in one loss at fixed initial conditions and PWM.
    # Near-zero series resistances avoid singular ideal SPICE branches.
    base = replace(b,rs=1e-6,rin=1e-6,winding=1e-6,rout=1e-6)
    for name in ('rs','rin','winding','rout','high','low','rg','diode','rb','rv','term'):
        if name in ('rb','rv'):
            p = replace(b.loops,**{name:1.5*getattr(b.loops,name)})
            model = replace(b,loops=p)
        elif name in ('rs','rin','winding','rout'):
            model = replace(base,**{name:getattr(b,name)})
        else:
            model = replace(b,**{name:1.5*getattr(b,name)})
        w = model.cycle(z[:-1],z[-1],b.load)
        a = model.observe(w,z[-1],b.load)
        s = spice3.run(model,z[:-1],[(z[-1],b.load)],.075)
        ref = spice3.measure(model,s,b.load)
        # RMS reconstruction at nearly zero ESR is ill-conditioned. Test the
        # active element, keeping energy closure for periodic runs only.
        key = dict(rs='wiring',rin='bank',rout='output',rb='board',rv='victim_copper',
                   term='receiver',rg='gates',diode='reverse').get(name,name)
        compare(a,{key:ref[key]})
        print("isolated",name,a[key],ref[key],flush=True)


def verify_transient(b,z,start):
    schedule,w = transient(b,z,start)
    duties,v = spice3.closed_loop(b,z,start)
    # Compare each side of discontinuous ESR steps at its own load.
    errors = np.zeros(2)
    control = abs(np.array(duties)-np.array(schedule)[:,0])
    boundaries = np.r_[0,np.flatnonzero(np.diff(w[0])==0)+1,len(w[0])]
    require(len(boundaries)==len(schedule)+1,"event boundaries")
    for i,(a,c) in enumerate(zip(boundaries,boundaries[1:])):
        lo,hi = np.searchsorted(v[0],[i*b.period,(i+1)*b.period],side='right')
        for k in (1,2):
            diff = w[k,a:c]-np.interp(w[0,a:c],v[0,lo:hi],v[k,lo:hi])
            errors[k-1] = max(errors[k-1],max(abs(diff)))
    print("enable" if start else "load step",w[1:].min(axis=1),w[1:].max(axis=1),
          w[1:,-1],errors,max(control),flush=True)
    require(errors[0]<.001 and errors[1]<.005 and max(control)<.0005,"transient")
    require(abs(w[1,-1]-b.target)<.01,"settling")


def experiment(width,vin):
    meshes = [extract(width,h) for h in (.0004,.0003,.00022)]
    for x,y in zip(meshes,meshes[1:]):
        require(all(abs(v/getattr(y,k)-1)<.01 for k,v in vars(x).items()),"field refinement")
    b = Model(meshes[-1],vin=vin)
    z,w = b.periodic()
    a = b.observe(w,z[-1],b.load)
    def replay(model,step,tol):
        wave = model.cycle(z[:-1],z[-1],b.load,step,tol)
        return model.observe(wave,z[-1],b.load)
    refined = b.cycle(z[:-1],z[-1],b.load,2.,2e-9)
    require(max(abs(refined[1:,-1]-z[:-1])) < 1e-5,"refined cycle closure")
    fine = b.observe(refined,z[-1],b.load)
    time = compare(a,fine)
    mesh = replay(replace(b,loops=meshes[-2]),2.,2e-9)
    refs = [spice3.measure(b,spice3.run(b,z[:-1],[(z[-1],b.load)],h),b.load)
            for h in (.15,.075)]
    spice = compare(fine,refs[1])
    compare(refs[0],refs[1])
    require(fine['valley']>0 and abs(fine['mean']-b.target)<1e-5,"CCM regulation")
    for result in [a,fine,*refs]:
        require(abs(result['mismatch'])<.001*result['delivered'],"energy")
    spread = {k:float(time[k]+abs(mesh[k]-fine[k])+spice[k]+abs(refs[0][k]-refs[1][k]))
              for k in ('loss','sw_max','sw_min','ripple','victim')}
    closure = max(abs(r['mismatch']) for r in [a,fine,*refs])
    print(json.dumps(dict(width=width,vin=vin,duty=z[-1],loops=asdict(b.loops),
                          result=fine,spice=refs[1],spread=spread,closure=closure),
                     allow_nan=False),flush=True)
    return b,z,fine,spread,closure


def rank(rows):
    for i,(a,u,e) in enumerate(rows):
        for j,(b,v,f) in enumerate(rows[:i]):
            gap = abs(a['loss']-b['loss'])
            resolved = gap > u['loss']+v['loss']+e+f
            print("loss",i,j,"unresolved" if not resolved else ("lower" if a['loss']<b['loss'] else "higher"))


if __name__ == '__main__':
    check_ideal()
    rows = []
    for width in (.0004,.00025,.0006):
        b,z,*row = experiment(width,13.)
        rows.append(row)
        if width==.0004:
            nominal = b,z
    rank(rows)
    for vin in (11.,15.):
        experiment(.0004,vin)
    perturb(*nominal)
    for start in (True,False):
        verify_transient(*nominal,start)
    print("M3 numerical qualification passed")
