# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Display the electrical sweep separately from the equal-time ranking."""
import sys
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
from kit13 import read,save
from render16e import panel
from check16f2 import challenge


def present(root):
    chosen = []
    for rail in ('boost','crossing'):
        d = root/('variants-'+rail)
        data = read(d/'variants.json')
        # For display, compare at the lowest supported frequency and largest
        # output capacitance among verified assignments.
        valid = [k for k,x in data['records'].items() if x['status']=='verified']
        def order(k):
            r = data['records'][k]
            return r['model']['fs'],-r['model']['C'],r['metrics']['loss_W']
        k = min(valid,key=order)
        r = data['records'][k]
        c = read(d/(k+'.cold'))
        display = dict(data['source'],id=k,board=k+'.kicad_pcb',sha=c['sha'],
                       display='%.0f uH / %.0f uF' % (r['model']['L']*1e6,r['model']['C']*1e6),
                       min_efficiency=r['metrics']['efficiency'],**r['metrics'])
        chosen.append((d,display))
        if not (d/'challenge.json').exists() or read(d/'challenge.json')['id']!=k:
            challenge(d,k)
    panel(chosen,'Component sweep',root/'variants.png',revision='M16f.2')
    with ZipFile(root/'variants.zip','w',ZIP_DEFLATED) as z:
        for d,choice in chosen:
            for name in ['variants.json','challenge.json',choice['layout']+'.route']:
                z.write(d/name,d.name+'/'+name)
            for f in d.glob('*.cold'):
                for ext in ('.json','.kicad_pcb','.cold'):
                    z.write(f.with_suffix(ext),d.name+'/'+f.stem+ext)


if __name__=='__main__':
    present(Path(sys.argv[1]))
