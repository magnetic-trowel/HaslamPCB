# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic paired copper geometries for the M4.5 design-loop experiment."""
from dataclasses import dataclass
import numpy as np
from diffusion import Bar


@dataclass(frozen=True)
class Layout:
    """Geometry in mm. Feed and return are independently positioned."""
    feed: float
    return_width: float
    spacing: float = .4
    offset: float = 0.
    length: float = 4.
    receiver_y: float = 1.

    def prisms(self):
        w,r,h,y,l,d = np.array(list(vars(self).values()))*.001
        if not np.isfinite([w,r,h,y,l,d]).all() or min(h-18e-6,w,r,l)<=0:
            raise ValueError("invalid stack or conductor")
        if abs(d)<=(w+.0004)/2 or abs(d-y)<=(r+.0004)/2:
            raise ValueError("receiver short")
        bars = [Bar(a,b,c,18e-6) for a,b,c in (
            (0,h,w),(y,0,r),(d,h,.0004),(d,0,.0004))]
        return bars,l,np.array([[1.,0.],[-1.,0.],[0.,1.],[0.,-1.]])


CASES = {
    "nominal": Layout(.4,.4),
    "narrow": Layout(.25,.25),
    "wide": Layout(.6,.6),
    "offset": Layout(.37,.53,.4,.18),
    "reverse": Layout(.48,.31,.4,-.15),
    "tight": Layout(.45,.55,.22,.05),
    "tall": Layout(.32,.38,.57,-.08),
    "long": Layout(.3,.47,.4,.1,4.9),
    "short": Layout(.42,.44,.4,0.,3.3),
    "near": Layout(.401,.4),
}


def objectives(data):
    return [float(data[k]) for k in ('loss','victim','board','sw_max','ripple')]
