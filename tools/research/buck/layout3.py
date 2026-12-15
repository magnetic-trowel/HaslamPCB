# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic input and quiet differential pairs. Fixed terminal planes, SI."""
from dataclasses import dataclass
import numpy as np

from coupons2 import trace
from field2 import Dense
from mesh2 import build


@dataclass(frozen=True)
class Loops:
    rb: float
    lb: float
    rv: float
    lv: float
    mutual: float

    def __post_init__(self):
        if not (np.isfinite(list(vars(self).values())).all() and
                min(self.rb,self.lb,self.rv,self.lv) > 0 and self.lb*self.lv > self.mutual**2):
            raise ValueError("nonpassive loop")


def paired_mesh(width,span):
    """Use identical conductors and port planes in extraction and replay."""
    cu, pins = [], []
    for net, z, y, w in [('A',.0004,0,width), ('B',0,0,width),
                         ('C',.0004,.001,.0004), ('D',0,.001,.0004)]:
        strip, contacts = trace(net,z,w,y,length=.004)
        cu.append(strip)
        pins.extend(contacts)
    return build(cu,pins,span=span)


def extract(width, span, grant=512 << 20):
    """DC differential currents and their magnetic energy at zero frequency.

    The 1 milliohm fixtures close the far ends during extraction only.
    A finite-frequency port solve separately checks the low-frequency limit.
    """
    mesh = paired_mesh(width,span)
    links = [('A1','B1',.001),('C1','D1',.001)]
    pairs = [('A0','B0'),('C0','D0')]
    dc = Dense(mesh,0,grant=grant,loads=links)
    ac = Dense(mesh,500e3,grant=grant,loads=links)
    flows = [dc.solve(*p) for p in pairs]
    R = np.diag([r.heat_W.sum() for r in flows])
    I = np.column_stack([r.current for r in flows])
    L = I.T @ ac.L @ I
    for k, pair in enumerate(pairs):
        v = ac.solve(*pair).voltage
        z = np.array([v[a]-v[b] for a,b in pairs])
        z[k] -= .001
        if np.any(abs(z-R[:,k]-1j*ac.w*L[:,k]) > .01*abs(z)):
            raise ArithmeticError("static approximation fails at switching frequency")
    return Loops(R[0,0], L[0,0], R[1,1], L[1,1], L[0,1])
