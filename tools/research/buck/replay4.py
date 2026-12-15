# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay M3 input current into M4 and monolithic M2 at identical ports."""
import json
import numpy as np
from buck3 import Model
from control4 import GRANT, check, direct
from field2 import MU0
from coupons2 import loops
from layout3 import extract
from mesh2 import build
from passive4 import project


def replay():
    # M3 nominal geometry and full-load orbit, including the same mesh span.
    b = Model(extract(.0004,.00022))
    z,w = b.periodic()
    m = build(*loops(),span=.00022)
    # Last whole harmonic satisfying the M2 skin-depth test on every face.
    fundamental = 1e9/b.period
    limit = min(m.sheet/(np.pi*MU0*m.thickness))
    last = int(limit/fundamental)
    band = last*fundamental
    reduced = project(m,band=band,grant=GRANT)
    drive,probe = ('A0','B0'),('C0','D0')
    # Input far link closes the differential test. The victim's far link
    # and near load total 50 ohms. This is a one-way current experiment.
    loads = [('A1','B1',1000.),('C1','D1',1000.),('C0','D0',1/49.999)]
    phase = np.arange(2048)/2048
    t = w[0]/b.period
    current = w[3]
    wave = np.zeros((2,2,len(phase)))
    history = []
    worst = np.zeros(3)
    for k in range(last+1):
        f = k*1e9/b.period
        ref = direct(m,f,drive,loads)
        worst = np.maximum(worst,check(reduced,f,drive,loads,[probe],ref))
        coeff = np.trapezoid(current*np.exp(-2j*np.pi*k*t),t)
        phasor = (2 if k else 1)*coeff*np.exp(2j*np.pi*k*phase)
        for row,v in zip(wave,(ref[0],reduced.solve(f,drive,loads).voltage)):
            row[0] += ((v['A0']-v['B0']-.001)*phasor).real
            row[1] += ((v['C0']-v['D0'])*phasor).real
        if k in (10,15,20,last):
            history.append(wave[0].copy())
    scale = np.ptp(wave[0],axis=1)
    relative = abs(wave[0]-wave[1]).max(axis=1)/scale
    changes = abs(np.diff(history,axis=0)).max(axis=2)/scale
    if not np.all(relative<.01):
        raise ArithmeticError("band-limited buck replay error")
    return dict(status="band_limited_only",edge_field="unsupported",band_Hz=band,
                skin_limit_Hz=limit,stabilized=bool(np.all(changes[-2:]<.01)),
                duty=z[-1],stats=reduced.stats,direct_Vpp=scale.tolist(),
                relative_wave_error=relative.tolist(),band_changes=changes.tolist(),
                worst_port_phase_heat=worst.tolist())


if __name__=='__main__':
    print(json.dumps(replay(),indent=2,allow_nan=False))
