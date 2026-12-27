# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Sample independent magnetic tolerance and registration/depth uncertainty."""
from field16l import adaptive_pair
from interference16j import score
from broad15b import coupled


def envelope(m,rows,aux,field,samples,metrics,radius,alternate):
    # Decouple initial inductance from clock and switch stress at the
    # largest near-clock disturbance. Keep the fitted compensation fixed.
    tolerance = m['magnet']['tolerance']
    index = max(range(len(samples)),key=lambda j:samples[j]['noise_V'])
    worst = rows[index]
    evidence = dict(corner=[worst[k] for k in ('vin','current_A','stress')],runs=[])
    estimate,_ = score(m,rows,alternate,aux[2],64)
    keys = ('noise_V','phase_deg','edge_shift_s','duty_span','electric_V')
    evidence['grid'] = {k:estimate[k] for k in keys}
    for key in keys:
        radius[key] = max(radius.get(key,0.),abs(metrics[key]-estimate[key]))
    for scale in (1-tolerance,1+tolerance):
        test = dict(m,L=m['L']*scale,magnet=dict(m['magnet'],tolerance=0.),io=worst['current_A'])
        # Keep the full thermal and switching feedback at the trial corner.
        f = dict(field)
        f.pop('element_peak',None)
        try:
            r = coupled(test,f,worst['vin'],worst['stress'],True,retry_transition=True)
            r['current_A'] = worst['current_A']
            if r.get('transition_unresolved'):
                raise ValueError('mode transition')
            perturbed,_ = score(m,[r],aux[1],aux[2])
            evidence['runs'].append(dict(ratio=scale,noise_V=perturbed['noise_V'],
                ripple_V=r['ripple_V'],headroom_A=r['headroom_A'],loss_W=r['loss_W'],max_C=r['max_C']))
            for key in ('noise_V','edge_shift_s','duty_span','electric_V'):
                radius[key] = max(radius.get(key,0.),abs(perturbed[key]-samples[index][key]))
        except (ArithmeticError,ValueError) as exc:
            evidence['runs'].append(dict(ratio=scale,unresolved=str(exc)))
    return evidence


def widen(path,data,m,rows,aux,field,*,control=False):
    if 'other_grid' not in field:
        field['other_grid'] = adaptive_pair(path,.72,shift=(.36,.36),depth=6,single=True,
                                          backend='reverse' if control else 'COLAMD')
    data['uncertainty'] = envelope(m,rows,aux,field,data['external'],data['metrics'],
                                   data['radius'],field['other_grid'])
