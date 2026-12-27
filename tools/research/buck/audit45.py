# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exhaustive control. Run in a separate process from the accelerated path."""
import json
from time import perf_counter
from bench4 import peak
from broadband import BAND, GRANT, shoot, observe
from diffusion import bars
from cases45 import CASES, objectives


def reference(layout,vin=13.):
    start = perf_counter()
    model = bars(*layout.prisms(),32,16,band=BAND,grant=GRANT,points=200).ports.compact(10)
    setup = perf_counter()-start
    b,x,w = shoot(model,vin)
    data = observe(b,x,w,model)
    if abs(data['mismatch'])>1e-4 or abs(data['mean']-b.target)>1e-5:
        raise ArithmeticError("control not converged")
    return dict(values=objectives(data),setup=setup,seconds=perf_counter()-start,
                peak_MiB=peak()/2**20,duty=x[-1],balance=data['mismatch'])


if __name__=='__main__':
    for key,layout in CASES.items():
        for vin in ([13.,11.,15.] if key=='offset' else [13.]):
            try:
                row = reference(layout,vin)
            except (ArithmeticError,ValueError,MemoryError) as exc:
                row = dict(error=str(exc))
            print(json.dumps(dict(name=key,vin=vin,geometry=vars(layout),**row),allow_nan=False),flush=True)
