# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Serial paired timing stratified by input/output count, switching order."""
from pathlib import Path
import json
from joint10 import Choice,solve
from evolve10 import digest,write


def compare(out):
    rows = []
    for i in range(6):
        a = json.loads((out/f'p{i:02d}.json').read_text())
        r = a['pair'][i%2]
        path = out/(r['id']+'.kicad_pcb')
        if digest(path)!=r['sha']:
            raise ValueError('board changed')
        d = Choice(**a['choice'])
        if not i:
            for mode in (True,False):
                solve(path,d,mode)
        row = dict(id=r['id'])
        for mode in (i%2==0,i%2!=0):
            result = solve(path,d,mode)
            method = 'fast' if mode else 'full'
            for v,w in zip(result['rows'],r[method]['rows'],strict=True):
                if any(abs(v[k]-w[k])>1e-7 for k in ('filtered_V','loss_W','phase_deg','peak_A')):
                    raise ArithmeticError('result drift')
            row[method] = result['seconds']
        rows.append(row)
    write(out/'serial.json',rows)


if __name__=='__main__':
    import sys
    compare(Path(sys.argv[1]))
