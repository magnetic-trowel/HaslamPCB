# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Post hoc sensitivity of the discordant TPS55340 pairs to SPICE node capacitance."""
from pathlib import Path
from itertools import combinations
from concurrent.futures import ProcessPoolExecutor
import sys
from audit17 import read,save,checked,check,simulate,energy


def identity(t):
    return t['name']+'/'+t['key']


def repeat(job):
    root,t = job
    d = root/t['name']
    m = read(d/(t['key']+'.json'))['model']
    f = checked(d/(t['layout']+'.kicad_pcb'),m)
    v = min(m['lines'])
    rows = simulate(dict(m,lines=[v],load_cases=[[v,.1/m['vo']]],diode_profile=True),f,[1.],True)
    result = {}
    for c in (2.,.5):
        high,low = [check(m,f,row,512,node_pF=c) for row in rows]
        def watts(x):
            return x['measured']['conduction_W']
        result[str(c)] = dict(loss=energy(.1,m['vo']*m['io'],watts(low),watts(high),.95)['loss_W'],
                              low=low,high=high)
    return identity(t),result


def main(root):
    data = [read(p) for p in sorted((root/'checks').glob('boost-*.json'))]
    def power(x,k):
        return x['points'][0][k]['conduction']['loss_W']
    pairs = [(a,b) for a,b in combinations(data,2)
             if (power(a,'full')-power(b,'full'))*(power(a,'spice')-power(b,'spice'))<0]
    tasks = {identity(x['task']):x['task'] for pair in pairs for x in pair}
    with ProcessPoolExecutor(3) as pool:
        values = dict(pool.map(repeat,[(root,t) for t in tasks.values()]))
    report = []
    for a,b in pairs:
        i,j = identity(a['task']),identity(b['task'])
        report.append(dict(first=i,second=j,full=power(a,'full')-power(b,'full'),
                           **{c:values[i][c]['loss']-values[j][c]['loss'] for c in ('2.0','0.5')}))
    save(root/'sensitivity.json',dict(values=values,pairs=report))
    for c in ('2.0','0.5'):
        print(c,len(report),sum(x['full']*x[c]<0 for x in report),
              max(r[c]['low']['corrected_W'] for r in values.values()),flush=True)


if __name__=='__main__':
    main(Path(sys.argv[1]))
