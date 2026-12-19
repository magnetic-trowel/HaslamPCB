# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent component endpoint combinations at each leader's pickup peak."""
from itertools import product
from broad15b import coupled
from interference16j import score


def corners(m,f,peak,matrix,probe):
    stress = peak['stress']
    t = m['magnet']['tolerance']
    rows = []
    # Keep actual compensation fixed. Override the two ganged stress
    # scalings so initial L, effective output C and clock vary independently.
    for l,c,hz,r in product((1-t,1+t),(.8,1.),(m['clock_Hz'][0],m['clock_Hz'][-1]),
                             m['magnet']['dcr_mohm']):
        point = dict(L_ratio=l,C_ratio=c,clock_Hz=hz,dcr_mohm=r)
        plant = dict(m,io=peak['current_A'],L=m['L']*l,C=m['C']*c/(.8 if stress>1 else 1.),
                     dcr=r*.001,clock_Hz=[hz]*3,magnet=dict(m['magnet'],tolerance=0.))
        try:
            x = coupled(plant,dict(f),peak['vin'],stress,True,retry_transition=True)
            if x.get('transition_unresolved'):
                raise ValueError('uncertain mode')
            x['current_A'] = plant['io']
            # Transfer and compensation use the original component
            # selection. Reconstruct harmonic currents with the trial plant.
            q,_ = score(m,[x],matrix,probe,256,plant=plant)
            point.update(noise_V=q['noise_V'],loss_W=x['loss_W']+q['aux_W'],max_C=x['max_C'],
                         ripple_V=x['ripple_V'],headroom_A=x['headroom_A'])
        except (ValueError,ArithmeticError) as exc:
            point['unresolved'] = str(exc)
        rows.append(point)
    return dict(vin=peak['vin'],current_A=peak['current_A'],stress=stress,runs=rows)
