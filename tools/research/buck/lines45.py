# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Additional full-resolution LSODA controls for worst-of-three-line selection.

A nominal reference supplies an initial root Jacobian per line. All magnetic
fields are rebuilt at full order. No accelerated solutions enter the control.
"""
from time import perf_counter
import json
from bench4 import peak
import numpy as np
from scipy.optimize import root
from cases45 import CASES, objectives
from broadband import BAND, GRANT, shoot, observe, stage
from diffusion import bars


def endpoint(model,vin,cache):
    b = stage(model,vin)
    def residual(x):
        w = b.cycle(x[:-1],x[-1],b.load,4.,2e-8,diffusion=model)
        output = w[8]+b.rout*(w[7]-b.load)
        return np.r_[w[1:,-1]-x[:-1],np.trapezoid(output,w[0])/b.period-b.target]
    if vin not in cache:
        _,x,w = shoot(model,vin)
        # Difference the physical coordinates once at the nominal solution.
        guess = x.copy()
        guess[10:-1] = 0.
        base = residual(guess)
        J = -np.eye(len(x))
        for col in [*range(10),len(x)-1]:
            y = guess.copy()
            y[col] += 1e-5
            J[:,col] = (residual(y)-base)/1e-5
        cache[vin] = guess,J
    else:
        guess,J = cache[vin]
        x = root(residual,guess.copy(),jac=lambda _:J.copy(),options={'xtol':1e-8}).x
        w = b.cycle(x[:-1],x[-1],b.load,1.,2e-9,diffusion=model)
        if max(abs(residual(x)))>2e-6 or max(abs(w[1:,-1]-x[:-1]))>2e-6:
            _,x,w = shoot(model,vin)
    data = observe(b,x,w,model)
    if abs(data['mismatch'])>1e-4 or abs(data['mean']-b.target)>1e-5:
        raise ArithmeticError("control not converged")
    return dict(values=objectives(data),duty=x[-1],balance=data['mismatch'])


if __name__=='__main__':
    cache = {}
    for key,layout in CASES.items():
        if key=='offset':  # already supplied by audit45.py
            continue
        start = perf_counter()
        model = bars(*layout.prisms(),32,16,band=BAND,grant=GRANT,points=200).ports.compact(10)
        setup = perf_counter()-start
        for vin in (11.,15.):
            start = perf_counter()
            row = endpoint(model,vin,cache)
            print(json.dumps(dict(name=key,vin=vin,geometry=vars(layout),setup=setup,
                                  seconds=perf_counter()-start+setup,peak_MiB=peak()/2**20,
                                  **row),allow_nan=False),flush=True)
            setup = 0.
