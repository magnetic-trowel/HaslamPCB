# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent time-domain control. Full diffusion states and adaptive LSODA."""
from time import perf_counter
from bench4 import peak
import numpy as np
from broadband import shoot,sample,BAND,GRANT
from cases45 import CASES
from diffusion import bars
from thermal46 import HeatEngine


def direct(layout,vin):
    f = bars(*layout.prisms(),6,3,band=BAND,grant=GRANT,points=120)
    b,x,w = shoot(f.ports,vin)
    t = w[0]
    # Recover full branch current at each adaptive output time before squaring.
    i = f.dc @ w[3:5]-f.modes @ (f.ports.g @ w[3:5]-w[11:])
    copper = f.resistance*np.trapezoid(i*i,t,axis=1)/b.period
    d = b.observe(w[:11],x[-1],b.load)
    parts = np.array([d[k] for k in ('wiring','bank','receiver','winding',
                                     'output','high','low','reverse','gates')])
    # Cubic resampling of independently integrated physical currents.
    samples = sample(np.vstack((t,i)),b.period,16384)
    coeff = np.fft.rfft(samples)[:,:2001]/16384
    bins = (f.resistance @ (abs(coeff)**2))*2
    bins[0] /= 2
    return copper,parts,bins


if __name__=='__main__':
    for name,vin in [('offset',15.),('tight',11.),('near',13.)]:
        layout = CASES[name]
        start = perf_counter()
        copper,parts,bins = direct(layout,vin)
        elapsed = perf_counter()-start
        row,h = HeatEngine().solve(layout,'screen',vin)
        p = list(h.parts.values())
        observed = np.r_[p[:7],sum(p[7:9]),sum(p[9:])]
        cell = abs(h.copper-copper).sum()/copper.sum()
        part = max(abs(observed/parts-1))
        estimated = np.array([h.harmonic(k).sum() for k in range(len(h.harmonic_Hz))])
        spectral = abs(estimated-bins).sum()/bins.sum()
        print(name,vin,elapsed,row['seconds'],cell,part,spectral,peak()/2**20,flush=True)
        if not (cell<.01 and part<.01 and spectral<.01):
            raise ArithmeticError((copper,h.copper,parts,observed))
