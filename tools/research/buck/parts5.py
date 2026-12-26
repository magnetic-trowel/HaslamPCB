# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""M5 component sensitivity cases. No production ratings or loss guarantees."""
from dataclasses import dataclass
import numpy as np
from buck3 import Model
from electro5 import LocalEngine
from caps5 import INPUT,OUTPUT

TI = 'https://www.ti.com/lit/ds/symlink/tps62933.pdf'
COIL = ('https://www.coilcraft.com/en-us/products/power/shielded-inductors/'
        'molded-inductor/xgl/xgl4030/xgl4030-472/')

# TI SLUSEA4D page 9, figures 8-3 and 8-4, 12 V. Approximate digitization.
# Low-side typical plot differs from table 8.5 at 25 C. Use ratios only.
TJ = (-40.,25.,85.,125.,150.)
HIGH = (60.,76.,95.,108.,118.)
LOW = (24.,30.,36.5,42.,45.3)


def channels(t):
    if not TJ[0]<=t<=TJ[-1]:
        raise ValueError("outside resistance curves")
    return (.076*np.interp(t,TJ,HIGH)/HIGH[1],.032*np.interp(t,TJ,LOW)/LOW[1])


class Biased(Model):
    # Coilcraft XGL4030-472MEC, 25 C DC bias points, accessed 2026-12-15.
    # Assume incremental L with no temperature shift of the bias curve.
    saturation = np.array([[0.,1.],[2.1,.9],[3.2,.8],[4.4,.7]])
    saturation.flags.writeable = False

    def __init__(self,*args,curve=None,**kwargs):
        super().__init__(*args,**kwargs)
        if curve is not None:
            table = np.array(curve,dtype=float,copy=True)
            if (table.ndim!=2 or table.shape[1]!=2 or len(table)<2 or
                    not np.isfinite(table).all() or tuple(table[0])!=(0.,1.) or
                    np.any(np.diff(table[:,0])<=0) or np.any(table[:,1]<=0)):
                raise ValueError("invalid normalized incremental inductance")
            table.flags.writeable = False
            object.__setattr__(self,'saturation',table)

    def differential_nH(self,current):
        i,l = self.saturation.T
        if not abs(current)<=i[-1]:
            raise ArithmeticError("outside bias data")
        return self.choke*np.interp(abs(current),i,l)


@dataclass(frozen=True)
class Scenario:
    inductance: float = 1.
    max_dcr: bool = False
    frequency_kHz: int = 500
    cout_uF: float | None = None

    def __post_init__(self):
        if (self.inductance not in (.8,1.,1.2) or self.frequency_kHz not in (450,500,550)
                or self.cout_uF not in (None,15.,40.,44.) or type(self.max_dcr)!=bool):
            raise ValueError("outside study corners")

    def __call__(self,**kwargs):
        return Candidate(self,**kwargs)


class Candidate(LocalEngine):
    def __init__(self,case=Scenario(),**kwargs):
        super().__init__(**kwargs)
        self.case = case
        self.esr = np.array([pair.resistance(case.frequency_kHz*1000) for pair in (INPUT,OUTPUT)])

    def solve(self,layout,level,vin=13.):
        # Fixed point in two power-equivalent resistances. Each trial
        # re-solves the periodic orbit. Do not add harmonic watts twice.
        for iteration in range(10):
            row,heat = super().solve(layout,level,vin)
            target,loss = np.array([part.equivalent(heat.harmonic_Hz,current)
                                    for part,current in ((INPUT,heat.bank_A),
                                                         (OUTPUT,heat.output_A))]).T
            if max(abs(target/self.esr-1))<.0002:
                watts = [heat.parts[k] for k in ('Cin.esr','Cout.esr')]
                if max(abs(watts/loss-1))>.01:
                    raise ArithmeticError("capacitor spectral mismatch")
                row.update(pair_ohm=self.esr.tolist(),individual_W=(loss/2).tolist(),
                           esr_iterations=iteration+1)
                return row,heat
            self.esr = target
        raise ArithmeticError("capacitor fixed point unresolved")

    def device(self,model,vin):
        b = super().device(model,vin)
        ic,winding,_,_ = self.local_C
        high,low = channels(ic)
        dcr = .0315 if self.case.max_dcr else .0285
        return Biased(**(vars(b) | dict(high=high,low=low,
                     period=1e6/self.case.frequency_kHz,
                     cin=1000*INPUT.effective_uF(vin)+100.,
                     cout=1000*(self.case.cout_uF or OUTPUT.effective_uF(b.target)),
                     rin=self.esr[0],rout=self.esr[1],
                     choke=4700*self.case.inductance,winding=dcr*(1+.00393*(winding-25)))))
