# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Matched-field check isolating switching integration on non-bar geometry.

The coarse prism mesh here is a circuit regression, not a 1 GHz field
qualification for slots. No slot entry participates in the bar frontier.
"""
import json
from time import perf_counter
from bench4 import peak
import numpy as np

from broadband import BAND, GRANT, shoot, observe
from cases45 import objectives
from coupons2 import trace, over_plane
from cycle45 import operating_point
from mesh2 import build
from prism import extrude


def trial(angle):
    cu,pins = over_plane(angle)
    for name,z in (('V',.0004),('Q',0.)):
        c,p = trace(name,z,.0004,.0026)
        cu.append(c)
        pins.extend(p)
    mesh = build(cu,pins,span=.0012)
    pairs = [[('T0','T1'),('P1','P0')],[('V0','V1'),('Q1','Q0')]]
    start = perf_counter()
    model = extrude(mesh,pairs,4,band=BAND,grant=GRANT).ports.compact(10)
    setup = perf_counter()-start
    operating_point(model,13.,.4)  # load the compiled kernel before timing
    start = perf_counter()
    _,data,count = operating_point(model,13.,.05)
    fast = perf_counter()-start
    start = perf_counter()
    b,x,w = shoot(model)
    base = objectives(observe(b,x,w,model))
    direct = perf_counter()-start
    errors = abs(data[:5]/base-1)
    if not np.all(errors<.01):
        raise ArithmeticError(errors)
    return dict(angle=angle,faces=len(mesh.xyz),setup=setup,fast=fast,cycles=count,
                direct=direct,control=base,values=data[:5].tolist(),peak_MiB=peak()/2**20,
                errors=errors.tolist())


if __name__=='__main__':
    for angle in (None,31):
        print(json.dumps(trial(angle),allow_nan=False),flush=True)
