# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Self-timed checks for controller and passive substitutions."""
from pathlib import Path
from sys import argv
from kit13 import read,save
from switch18c import verify
from cell18d import COILS
from supply18c import card


def bind(x):
    a = card(x['part'])['params']
    law = dict(reference=a['reference_V']['typ'],floor=a['burst_peak_A']['typ'],
               ron=a['high_side_mohm']['typ']*.001,clock=a['clock_kHz']['typ']*1000,
               limit=a['current_limit_A'].get('min',a['current_limit_A']['typ']))
    d = x['design']
    if 'uH' in d:
        law.update(dcr=COILS[d['uH']][0],rl=a['low_side_mohm']['typ']*.001)
    return dict(d,law=law)


def run(base):
    a = read(base/'audit.json')
    s = a['spec']
    result = {}
    for i,x in enumerate(a['leaders'].values()):
        if i and (s['isolated'] or x['group'] not in ('LTC3409EDD#PBF/2.2','LTC3549EDCB#TRPBF/4.7')):
            continue
        d = bind(x)
        rows = []
        for v in s['vin_V']:
            z = verify(s,d,v,10e-9 if 'uH' in d else 25e-9)
            z['within_clock'] = z['max_rate_Hz']<=d['law']['clock']
            rows.append(z)
            print(base.name,x['group'],v,z['peak_A'],z['sag_V'],z['within_clock'],flush=True)
        result[x['group']] = rows
        save(base/'transients.json',result)


if __name__=='__main__':
    for name in argv[2:]:
        run(Path(argv[1])/name)
