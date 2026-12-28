# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Which forward curve of a diode belongs to which temperature: at low current the hotter one lies at the lower voltage."""
import itertools
import re

import numpy as np

VOLTS = .005          # how far apart two stored forward voltages must be to tell their curves apart: the reading uncertainty the records state


def parted(a,b,near):
    """Forward curves [(current, voltage)] at low current: 1 if a lies at the higher voltage, -1 if b does, at the lowest current where they
    are more than twice the reading accuracy `near` apart; 0 if they never are. (At the very foot of a figure all curves run into the axis.)"""
    i = np.array(sorted({q[0] for q in (*a,*b) if max(a[0][0],b[0][0])<=q[0]<=min(a[-1][0],b[-1][0])}))
    d = np.interp(i,*zip(*a))-np.interp(i,*zip(*b)) if len(i) else i
    apart = np.nonzero(abs(d)>2*near)[0]
    return int(np.sign(d[apart[0]])) if len(apart) else 0


def misplaced(curves):
    """Pairs of a record's forward curves in the wrong order: at low current the forward voltage falls as the temperature rises, in every
    junction; at high current the resistance may turn the order round."""
    of = {}
    for k,c in curves.items():
        m = re.fullmatch(r'vf_vs_if(?:_(m?)(\d+)C)?',k)           # not the makers' models: they are computed, and some do bend the wrong way
        if m:
            of[int(m[2] or 25)*(-1 if m[1] else 1)] = c['points']
    return [f'vf_vs_if: {t} C lies above {u} C at low current' for t,u in itertools.combinations(sorted(of,reverse=True),2) if parted(of[t],of[u],VOLTS)>0]
