# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""M8b independent numerical comparisons. Never consume M8a captures."""
import numpy as np
from electric import solve,Interface,Slab
from strips import Stack,Strip,Terminal
from volume8 import capacitance
from broadband import BAND,GRANT
from diffusion import bars,buck
from depth_reference import reference
from spice3 import raw_simulation


def panel(kind,n):
    flat = kind=='lateral'
    stack = Stack((0.,) if flat else (0.,.0004),18e-6)
    parts = []
    for i,name in enumerate('AB'):
        y = i*.001 if flat else 0.
        parts.append(Strip(name,name,0 if flat else i,Terminal(0,y),Terminal(.004,y),.0006))
    medium = Slab(0.,.0004,4.2) if kind=='slab' else Interface()
    return solve(stack,parts,(3*n,n),grant=GRANT,medium=medium).maxwell


def deck(model,load):
    """Unit AC current drive, series voltage drops and reciprocal mode drives."""
    if (model.R.shape!=(2,2) or not np.allclose(model.R,np.diag(model.R.diagonal()),atol=1e-12)
            or not np.isfinite(load) or load<=0):
        raise ValueError('requires separate DC paths and positive termination')
    lines = ['M8b diffusion multiport','Iin 0 p0 AC 1',f'Rt p1 0 {load}']
    for i,t in enumerate(model.tau):
        lines += [f'Rm{i} m{i} 0 1',f'Lm{i} m{i} 0 {t}']
    for j in range(2):
        lines += [f'Vs{j} p{j} a{j} 0',f'Rs{j} a{j} b{j} {model.R[j,j]}',
                  f'Ls{j} b{j} d{j}_0 {model.L[j,j]}']
        for i,g in enumerate(model.g[:,j]):
            end = '0' if i+1==len(model.tau) else f'd{j}_{i+1}'
            lines += [f'F{j}_{i} 0 m{i} Vs{j} {g}',f'E{j}_{i} d{j}_{i} {end} m{i} 0 {g}']
    k = model.L[0,1]/np.sqrt(model.L[0,0]*model.L[1,1])
    return '\n'.join(lines+[f'Kpair Ls0 Ls1 {k}', '.control','set numdgt=15',
        'set wr_singlescale','ac dec 20 1e4 1e9','wrdata result.dat v(p0) v(p1)',
        'quit','.endc','.end',''])


def loaded(z,load):
    current = -z[:,1,0]/(load+z[:,1,1])
    return np.stack((z[:,0,0]+z[:,0,1]*current,-load*current),axis=1)


def sweep(model,load):
    f,re,im,vr,vi = raw_simulation(deck(model,load))
    np.testing.assert_allclose(f,np.geomspace(1e4,1e9,101),rtol=1e-10)
    return np.stack((re+1j*im,vr+1j*vi),axis=1)


def error(actual,expected):
    if (actual.shape!=expected.shape or not np.isfinite(actual).all()
            or not np.isfinite(expected).all() or np.any(expected==0)):
        raise ValueError('invalid comparison')
    return float(np.max(np.abs(actual/expected-1)))


def electrostatic(kind):
    a,b = panel(kind,12),panel(kind,16)
    c,d,e = (capacitance(kind,n,r) for n,r in [(16,192.),(20,192.),(20,384.)])
    for m in (a,b,c,d,e):
        if np.linalg.eigvalsh(m).min()<=0 or m[0,1]>=0:
            raise ArithmeticError('invalid capacitance matrix')
    return dict(panel_F=b.tolist(),volume_F=e.tolist(),panel_change=error(a,b),
                volume_change=error(c,d),boundary_change=error(d,e),difference=error(b,e))


def magnetic(samples=None):
    f = np.geomspace(1e4,1e9,101)
    def independent(n):
        a = reference(n,n//2,f,grant=GRANT)
        return np.stack((a,a[:,::-1]),axis=1)
    coarse,ref = independent(28),independent(40)
    def extract(n):
        return bars(*buck(),n,n//2,band=BAND,grant=GRANT).ports
    first = extract(24).impedance(f)
    full = extract(32)
    z = full.impedance(f)
    model = full.compact(10)
    reduced = model.impedance(f)
    results = dict(volume_change=error(coarse,ref),field_change=error(first,z),
                   difference=error(z,ref),resistance=error(z[:,0,0].real,ref[:,0,0].real),
                   reduction=error(reduced,z))
    for load in (.1,5.,50.):
        v = sweep(model,load)
        w = loaded(ref,load)
        if samples is not None:
            for hz,spice,control in zip(f,v,w,strict=True):
                samples.append([hz,load,*spice.view(float),*control.view(float)])
        results[str(load)] = dict(spice=error(v,loaded(reduced,load)),total=error(v,w),
            pickup_deg=float(np.max(abs(np.angle(v[:,1]/w[:,1],deg=True)))),
            pickup_V=float(np.max(abs(v[:,1]-w[:,1]))))
    return results


def verify(report):
    for kind in ('broadside','lateral','slab'):
        r = report[kind]
        for key in ('panel_change','volume_change','boundary_change','difference'):
            if not 0<=r[key]<.01:
                raise ArithmeticError((kind,key,r[key]))
    m = report['magnetic']
    for key in ('volume_change','field_change','difference','resistance','reduction'):
        if not 0<=m[key]<(.001 if key=='reduction' else .01):
            raise ArithmeticError((key,m[key]))
    for load in (.1,5.,50.):
        r = m[str(load)]
        if not (0<=r['spice']<1e-7 and 0<=r['total']<.01 and 0<=r['pickup_deg']<.5):
            raise ArithmeticError((load,r))


if __name__=='__main__':
    from argparse import ArgumentParser
    import csv
    import json
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--csv',help='write signed complex AC samples after verification')
    args = parser.parse_args()
    samples = []
    report = {k:electrostatic(k) for k in ('broadside','lateral','slab')}
    report['magnetic'] = magnetic(samples)
    print(json.dumps(report,indent=2,allow_nan=False))
    verify(report)
    if args.csv:
        with open(args.csv,'w',newline='') as file:
            writer = csv.writer(file,lineterminator='\n')
            writer.writerow(['Hz','load_ohm',*[f'{method}_{node}_{part}_V'
                for method in ('spice','reference') for node in ('input','victim')
                for part in ('real','imag')]])
            writer.writerows(samples)
