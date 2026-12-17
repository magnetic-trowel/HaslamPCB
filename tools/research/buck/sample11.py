# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent stratification of fabrication and device parameters."""
from dataclasses import dataclass,replace,asdict
import numpy as np
from real8c import Corner,Compensation,REFS
from fab11 import Process

LANDS = REFS+('C16','C17')
FAB = dict(foil=(.9,1.1),etch=(-.012,.012),dx=(-.03,.03),dy=(-.02,.02),
           plating=(.016,.024),core=(.92,1.08),er=(3.95,4.45),conductivity=(.9,1.1))
PART = dict(clock=(0.,1.),l_scale=(.8,1.2),dcr=(.0315,.0347),tempco=(-.0015,.001),
            qrr=(0.,8.2e-9),ac_excess=(0.,.0855),core=(0.,.024),iq=(.0045,.006),
            rds=(.0053,.0064),qg=(13e-9,17e-9),switch=(.85,1.15),esr=(.8,1.2),
            R4=(.99,1.01),C10=(.95,1.05),
            **{k:(.9,1.1) if k in REFS[:4] else (.8,1.2) for k in LANDS})


def latin(bounds,count,seed):
    """One independently permuted and jittered stratum per column per row."""
    if not isinstance(count,int) or count<1 or not bounds:
        raise ValueError('positive sample count and bounds required')
    rng = np.random.default_rng(seed)
    rows = [{} for _ in range(count)]
    for key,(lo,hi) in sorted(bounds.items()):
        if not np.isfinite([lo,hi]).all() or hi<lo:
            raise ValueError('invalid range '+key)
        x = (rng.permutation(count)+rng.random(count))/count
        for r,v in zip(rows,x):
            r[key] = float(lo+v*(hi-lo))
    return rows


@dataclass(frozen=True)
class Draw:
    label: str
    corner: Corner
    clock: float
    switch: float
    esr: float
    series: float
    shunt: float
    caps: tuple

    def __post_init__(self):
        values = (self.switch,self.esr,self.series,self.shunt,*self.caps)
        if (not 0<=self.clock<=1 or not np.isfinite(values).all() or min(values)<=0 or
                len(self.caps)!=len(LANDS) or self.corner.nominal_uH!=5.6):
            raise ValueError('invalid part sample')

    def parts(self,d):
        if d.clock!=500 or d.choke!='562':
            raise ValueError('outside clock or choke model')
        scales = dict(zip(LANDS,self.caps))
        return (replace(self.corner,fs=400e3+200e3*self.clock),{k:scales[k] for k in d.bank},
                450e3+100e3*self.clock if d.integrated else None)

    def network(self,d):
        if d.integrated:
            return Compensation(divider_scale=d.scale)
        return Compensation(divider_scale=d.scale,series_R=d.series*self.series,
                            shunt_C=d.shunt*1e-12*self.shunt)


def samples(seed=1107,builds=3,parts=4,*,fab=FAB,components=PART):
    if set(fab)!=set(FAB) or set(components)!=set(PART):
        raise ValueError('parameter set mismatch')
    f,c = np.random.SeedSequence(seed).spawn(2)
    processes = [Process(**r) for r in latin(fab,builds,f)]
    cards = []
    for i,r in enumerate(latin(components,parts,c)):
        caps = tuple(r.pop(k) for k in LANDS)
        values = [r.pop(k) for k in ('clock','switch','esr','R4','C10')]
        cards.append(Draw(f'draw{i}',Corner(nominal_uH=5.6,**r),*values,caps))
    return processes,cards


def manifest(processes,cards):
    return dict(processes=[asdict(p) for p in processes],cards=[asdict(c) for c in cards])
