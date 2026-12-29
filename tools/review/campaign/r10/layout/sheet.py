# SPDX-License-Identifier: GPL-3.0-or-later
"""Ideal rectangular return sheet for pre-route experiments. No package or via drops.

The insulated perimeter is a Neumann boundary. This calculation is exact for
separated point contacts on that sheet, up to the truncated geometric tail.
A real plane with holes, slots, irregular boundaries and finite pads or vias
needs extraction after routing and filling. All transfer values are signed
numbers of squares, not measured ohms or a prediction of magnetic pickup.
"""
from __future__ import annotations

import math
import sys


def _green(source, observer, bounds):
    """Cosine-series Green function, up to a position-independent constant.

    Separate the longer direction analytically. The constant transverse
    mode is quadratic. For the other modes, expand the longitudinal
    denominator as a geometric series and sum each image family with
    sum(r^n cos(n t)/n) = -log(1 - 2 r cos(t) + r^2)/2.
    """
    x,y,u,v = bounds
    a,b,area = source
    p,q,_ = observer
    a,b,p,q = a-x,b-y,p-x,q-y
    width,height = u-x,v-y
    if width<height:
        width,height,a,b,p,q = height,width,b,a,q,p
    if not (height>0 and 0<=a<=width and 0<=p<=width and 0<=b<=height and 0<=q<=height):
        raise ValueError("sheet contacts must lie inside finite rectangular bounds")
    k = math.pi/height
    sine = [4*math.sin(k*t/2)**2 for t in (q-b,q+b)]
    g = ((a*a+p*p)/(2*width)-max(a,p))/height
    dx = abs(a-p)
    # Each additional image period attenuates by exp(-2*pi*width/height).
    periods = max(1,math.ceil(-math.log(sys.float_info.epsilon)/(2*k*width)))
    for period in range(periods):
        for distance in (dx,a+p,2*width-a-p,2*width-dx):
            r = math.exp(-k*(distance+2*period*width))
            for t in sine:
                scale = (1-r)**2+r*t
                if not scale:
                    # A shared contact needs a finite self term. Approximate
                    # it as a disk of equal area and uniform injection.
                    if not area>0:
                        raise ValueError("coincident contacts require a positive area")
                    scale = (k*math.sqrt(area/math.pi)*math.exp(-.25))**2
                g -= math.log(scale)/(4*math.pi)
    return g


def transfer(a,b,c,d,bounds):
    """Response at c-d to unit current a->b. Contacts are (x, y, area)."""
    return (_green(a,c,bounds)-_green(a,d,bounds)
            -_green(b,c,bounds)+_green(b,d,bounds))
