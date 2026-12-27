# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""TDK characterization sheets. Approximate read-offs, not guaranteed limits."""
from dataclasses import dataclass
import numpy as np

# MHz, log-linear interpolation of the zero-bias ESR plot in milliohms.
F = np.array([.1,.45,.5,.55,1,2,5,10,20,50,100,150,200,300,500,800,980])*1e6


@dataclass(frozen=True)
class Pair:
    part: str
    revision: str
    uF: float
    tolerance: float
    max_C: float
    bias_V: tuple
    fraction: tuple
    esr_mohm: tuple

    @property
    def source(self):
        return 'https://product.tdk.com/info/en/documents/chara_sheet/'+self.part+'.pdf'

    def effective_uF(self,bias):
        if not self.bias_V[0]<=bias<=self.bias_V[-1]:
            raise ValueError("outside digitized DC bias range")
        return 2*self.uF*np.interp(bias,self.bias_V,self.fraction)

    def resistance(self,hz):
        f = np.asarray(hz)
        if not np.all((f>=F[0]) & (f<=F[-1])):
            raise ValueError("outside digitized ESR range")
        return .0005*np.exp(np.interp(np.log(f),np.log(F),np.log(self.esr_mohm)))

    def equivalent(self,hz,current):
        # Equal sharing, no land or extra package terms. Normalize within
        # the sampled spectrum. Check time-domain RMS independently.
        weights = abs(current)**2
        valid = (hz>=F[0]) & (hz<=F[-1])
        if not np.isfinite(weights).all() or not weights.sum()>0:
            raise ValueError("invalid spectrum")
        covered = weights[valid].sum()
        if covered<.999*weights.sum():
            raise ArithmeticError("missing capacitor spectrum")
        loss = weights[valid] @ self.resistance(hz[valid])
        return loss/covered,loss


INPUT = Pair('CGA5L1X7R1H106K160AC','2018-03-29',10.,.10,125.,
             (0,2,4,6,8,10,11,12,13,14,15,16,20,25,35,50),
             (1,1.01,.97,.90,.84,.77,.73,.68,.67,.63,.59,.56,.46,.35,.23,.15),
             (2.81,1.52,1.51,1.56,1.86,2.93,8.58,10,13.14,20.64,30.3,33.5,37.4,46.9,54.7,75.1,84.9))
OUTPUT = Pair('C3216X5R1V226M160AC','2016-01-03',22.,.20,85.,
              (0,1,2,3,3.32,4,5,6,8,10),(1,.99,.91,.79,.77,.69,.59,.50,.38,.30),
              (3.04,2.22,2.17,2.17,2.43,5.89,8.34,10.2,12.77,17.88,27.7,32.3,37.9,48.3,63.3,81.7,94.8))
