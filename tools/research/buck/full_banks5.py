# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full-order reference. No field projection, no modal time-history allocation."""
from time import perf_counter
from bench4 import peak
import numpy as np
from broadband import BAND,GRANT
from cases45 import CASES
from diffusion import bars
from cycle45 import _cycle,coefficients,operating_point
from switch5 import Switching
from banks5 import example


# line, copper geometry, multiplier on C2 mounting ESL
CASES5 = [(11.,'tight',.6),(13.,'nominal',1.),(15.,'offset',2.),
          (15.,'wide',.35),(11.,'long',3.)]


def replay(b,x,model,step):
    events = b.events(x[-1])
    count = int(np.ceil((b.period+3*np.minimum(np.diff(events[:,0]),48.).sum())/step))
    n = sum(len(bank.parts) for bank in b.networks)
    record = np.zeros((count+2*len(events),n+1,3))
    _,data = _cycle(x[:-1],events,*coefficients(model,b),step,None,b.saturation,b.banks,record)
    record = record[:np.count_nonzero(record[:,-1,0])]
    weights = record[:,-1,0]/b.period
    rms = np.sqrt(weights @ record[:,:n,0]**2)
    losses = weights @ record[:,:n,1:].reshape(len(weights),-1)
    return np.r_[data[[0,1,3,4,7,8]],rms,losses,data[2]],record


def full(cases=CASES5,provider=None):
    for vin,name,skew in cases:
        start = perf_counter()
        model = bars(*CASES[name].prisms(),32,16,band=BAND,grant=GRANT,points=240).ports
        setup = perf_counter()-start
        b = Switching(provider or (lambda *args:example(skew))).device(model,vin)
        x,data,cycles = operating_point(model,vin,.025,circuit=b)
        values,_ = replay(b,x,model,.025)
        yield dict(name=name,vin=vin,skew=skew,values=values.tolist(),cycles=cycles,
                   balance=data[6],duty=x[-1],modes=len(model.tau),setup=setup,
                   seconds=perf_counter()-start,peak_MiB=peak()/2**20)


if __name__=='__main__':
    import json
    # Exclude first-use JIT overhead from timed field construction and solves.
    e = Switching(lambda *args:example())
    _,x,c,b = e.evaluate(CASES['nominal'],'screen',13.)
    replay(b,x,c.model,.4)
    for row in full():
        print(json.dumps(row,allow_nan=False),flush=True)
