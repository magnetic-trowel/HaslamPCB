# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""M8b lossy two-layer openEMS builds, Isola core tables in buck-engine.md."""
from dataclasses import dataclass,replace
from functools import cached_property
from pathlib import Path
import numpy as np
from scipy.optimize import nnls
import wave8 as wave

ANCHORS = np.array([.1,.5,1.,2.,5.,10.])*1e9
POLES = np.geomspace(.05,30,7)*1e9


@dataclass(frozen=True)
class Build:
    name: str
    core_mm: float
    copper_um: float
    dk: tuple
    df: tuple

    def __post_init__(self):
        if (len(self.dk)!=len(ANCHORS) or len(self.df)!=len(ANCHORS)
                or not np.isfinite([self.core_mm,self.copper_um,*self.dk,*self.df]).all()
                or not .25<=self.core_mm<=.6 or not 0<=self.copper_um<=70
                or min(self.dk)<=1 or min(self.df)<0
                or (not any(self.df) and len(set(self.dk))!=1)):
            raise ValueError('invalid material for this coupon')

    @cached_property
    def fit(self):
        if not any(self.df):
            return np.r_[self.dk[0],np.zeros(len(POLES))]
        target = np.array(self.dk)*(1-1j*np.array(self.df))
        a = np.column_stack([np.ones(len(target)),1/(1+1j*ANCHORS[:,None]/POLES)])
        # Prioritize loss tangent without allowing negative relaxations.
        result = nnls(np.vstack([a.real,3*a.imag]),np.r_[target.real,3*target.imag])[0]
        if result[0]<1:
            raise ValueError('invalid high-frequency permittivity')
        return result

    def epsilon(self,f):
        return self.fit[0]+(1/(1+1j*np.asarray(f)[...,None]/POLES)) @ self.fit[1:]

    def properties(self):
        if not any(self.df):
            return dict(Epsilon=str(self.dk[0]))
        props = dict(Epsilon=str(self.fit[0]))
        j = 0
        for d,p in zip(self.fit[1:],POLES):
            if d>0:
                j += 1
                props[f'EpsilonDelta_{j}'] = str(d)
                props[f'EpsilonRelaxTime_{j}'] = str(1/(2*np.pi*p))
        return props

    def metal(self):
        if not self.copper_um:
            return 'Metal',{}
        return ('ConductingSheet',dict(Conductivity=str(1/1.72e-8),Thickness=str(self.copper_um*1e-6)))


FR = Build('FR408HR',.406,18,(3.95,3.92,3.91,3.90,3.89,3.88),
           (.0066,.0072,.008,.0083,.0086,.0085))
HR = Build('370HR',.406,35,(4.34,4.30,4.28,4.25,4.14,4.14),
           (.014,.016,.018,.019,.022,.022))
THIN = Build('370HR',.305,35,(4.24,4.19,4.17,4.14,4.03,4.03),
             (.015,.017,.019,.020,.023,.023))
BUILDS = {'fr':FR,'hr':HR,'thin':THIN}
F = wave.F[wave.F<=ANCHORS[-1]]
CASES = {k+str(i):dict(build=b,step=h) for k,b in BUILDS.items()
         for i,h in enumerate((1/15,.05),1)}
CASES.update(ideal_core=dict(build=replace(HR,dk=(float(HR.epsilon(1e9).real),)*6,
                                         df=(0.,)*6),step=1/15),
             outer=dict(build=HR,step=1/15,margin=7.),
             longer=dict(build=HR,step=1/15,duration=420),
             pec=dict(build=replace(HR,copper_um=0),step=1/15))


def simulate(root,keys):
    for key in keys:
        print(key,flush=True)
        wave.run(root/key,**CASES[key])


def shunt(build,n):
    """Linearize the two-sheet electrostatic operator around real Dk."""
    from electric import Slab,solve
    from strips import Stack,Strip,Terminal
    gap = build.core_mm*.001
    stack = Stack((0.,gap),build.copper_um*1e-6)
    lands = [Strip(k,k,i,Terminal(0,0),Terminal(.004,0),.0006)
             for i,k in enumerate('AB')]
    def cap(er):
        m = solve(stack,lands,(3*n,n),medium=Slab(0.,gap,er),grant=900<<20).maxwell
        return (m[0,0]-m[0,1])/2
    eps = build.epsilon(F)
    x = eps.real.mean()
    lo,hi = cap(x-.15),cap(x+.15)
    c = (lo+hi)/2+(eps-x)*(hi-lo)/.3
    return 2j*np.pi*F*c


def series(build,n,local=.001,depth=None):
    """Finite magnetic ends plus distributed AC copper correction.

    Extract excess impedance above the lossless magnetic limit on a short
    section. Only this local magnetic operator is sampled at microwave
    frequencies. The dielectric enters through the distributed shunt.
    """
    from diffusion import Bar,bars
    h,t = build.core_mm*.001,build.copper_um*1e-6
    def field(length,spacing,thickness,depth,band):
        pair = [Bar(0,z,.0006,thickness) for z in (0.,spacing)]
        return bars(pair,length,np.array([[1.],[-1.]]),n,depth,
                    grant=900<<20,band=band).ports
    # Zero geometric thickness at the core faces, like openEMS sheets.
    # Use 1 um for numerical integration of the external magnetic limit.
    plate = field(.004,h,1e-6,2,1e9).L[0,0]
    legs = field(h,.004,1e-6,2,1e9).L[0,0]
    copper = field(local,h+t,t,depth or n//2,F[-1])
    s = 2j*np.pi*F
    excess = copper.impedance(F)[:,0,0]-s*copper.L[0,0]
    return s*plate+excess*(.004/local),s*legs


def predict(z,y,ends,distributed):
    if np.any(z.real<0) or np.any(y.real<0):
        raise ValueError('nonpassive material')
    if distributed:
        gamma = np.sqrt(z*y)
        half = np.tanh(gamma/2)
        zc = z/gamma
        return wave.scattering(1/(zc/half+ends/2),1/(zc*half+ends/2))
    return wave.scattering(y/2,y/2+2/(z+ends))


def solve(build):
    z,ends = series(build,36,depth=32)
    coarse,_ = series(build,32,depth=28)
    shorter,_ = series(build,28,.0007,depth=24)
    longer,_ = series(build,28,depth=24)
    y = shunt(build,12)
    y0 = shunt(build,8)
    stats = dict(copper_refinement=float(max(abs(coarse.real/z.real-1))),
                 copper_length=float(max(abs(shorter.real/longer.real-1))),
                 capacitance_refinement=float(max(abs(y0/y-1))))
    return z,y,ends,stats


def predictions(root):
    import json
    for k,b in BUILDS.items():
        z,y,ends,stats = solve(b)
        print(k,stats,flush=True)
        np.savetxt(root/(k+'.model'),np.column_stack([F,z.real,z.imag,y.real,y.imag,ends.imag]),
                   header=json.dumps(stats,allow_nan=False))


def read_model(root,k):
    import json
    p = root/(k+'.model')
    with p.open() as file:
        stats = json.loads(file.readline()[2:])
    f,r,x,g,b,end = np.loadtxt(p).T
    np.testing.assert_array_equal(f,F)
    if not np.isfinite([r,x,g,b,end]).all() or np.min([r,x,g,b,end])<=0:
        raise ValueError('invalid extracted elements')
    return r+1j*x,g+1j*b,1j*end,stats


def insertion(s):
    return -20*np.log10(abs(s[:,1]))


def compare(root):
    import csv
    import json
    from io import BytesIO
    full,checks = {},{}
    for k,kw in CASES.items():
        config = BytesIO()
        wave.write(config,**kw)
        if (root/k/'pair.xml').read_text()!=config.getvalue().decode():
            raise ValueError('changed openEMS build '+k)
        full[k],checks[k] = wave.extract(root/k,F)
    summary = dict(probes=checks,builds={})
    # Controls run at the 370HR 0.406 mm build. A shared sensitivity
    # allowance does not establish the same bound for other stackups.
    baseline = full['hr1']
    changes = np.zeros((2,len(F)))
    for name in ('outer','longer'):
        d = np.array(wave.delta(baseline,full[name]))
        summary[name] = dict(max_abs=max(d[0]),max_deg=max(d[1]))
        if max(d[0])>=.005 or max(d[1])>=1.:
            raise ArithmeticError('boundary or duration mismatch')
        changes += d
    index = list(F).index(1e9)
    for name in ('ideal_core','pec'):
        diff = insertion(baseline)-insertion(full[name])
        summary[name+'_delta_dB_1GHz'] = diff[index]
        if diff[index]<=0:
            raise ArithmeticError('loss control sign changed')
    rows = []
    for k,build in BUILDS.items():
        coarse,ref = full[k+'1'],full[k+'2']
        z,y,ends,stats = read_model(root,k)
        eps = build.epsilon(ANCHORS)
        mesh = np.array(wave.delta(coarse,ref))
        stats.update(dk_fit=max(abs(eps.real/build.dk-1)),
                     df_fit=max(abs(-eps.imag/eps.real/build.df-1)),
                     mesh_abs=max(mesh[0]),mesh_deg=max(mesh[1]),
                     resistance_ohm_10GHz=z[-1].real)
        if (stats['dk_fit']>.01 or stats['df_fit']>.1 or stats['capacitance_refinement']>.01
                or max(stats['copper_refinement'],stats['copper_length'])>.1):
            raise ArithmeticError('material fit or capacitance refinement')
        summary['builds'][k] = stats
        for method in ('pi','distributed'):
            s = predict(z,y,ends,method=='distributed')
            if not np.isfinite(s).all() or max(np.sum(abs(s)**2,axis=1))>1+1e-10:
                raise ArithmeticError('network energy')
            diff = np.array(wave.delta(s,ref))
            total = mesh+changes+diff
            passed = ((mesh[0]<.02)&(mesh[1]<1)&(total[0]<.05)&(total[1]<3))
            limit = max(F*np.logical_and.accumulate(passed))/1e9
            stats[method] = dict(through_GHz=limit,max_abs=max(diff[0]),max_deg=max(diff[1]),
                                 max_insertion_dB=max(abs(insertion(s)-insertion(ref))))
            for j,f in enumerate(F):
                rows.append([k,method,f,build.core_mm,build.copper_um,z[j].real,
                             y[j].real,y[j].imag/(2*np.pi*f),
                             *ref[j].view(float),*s[j].view(float),*mesh[:,j],*diff[:,j],
                             *total[:,j],int(passed[j])])
    with (root/'materials.csv').open('w',newline='') as f:
        out = csv.writer(f,lineterminator='\n')
        out.writerow(['build','model','Hz','core_mm','Cu_um','R_ohm','G_S','C_F',
                      *[f'{m}_{port}_{part}' for m in ('openEMS','predict')
                        for port in ('S11','S21') for part in ('re','im')],
                      'mesh_abs','mesh_deg','difference_abs','difference_deg',
                      'with_allowance_abs','with_allowance_deg','pass'])
        out.writerows(rows)
    (root/'materials.json').write_text(json.dumps(summary,indent=2,allow_nan=False))
    return summary


if __name__=='__main__':
    import argparse
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('--replay',action='store_true')
    args = cli.parse_args()
    if not args.replay:
        simulate(args.root,CASES)
    predictions(args.root)
    print(compare(args.root))
