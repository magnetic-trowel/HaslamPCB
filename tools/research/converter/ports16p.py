# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Compare selected layouts with the full published bank for a fixed host pin pair."""
import sys
from pathlib import Path
from host16p import envelope,screen,read,save,file_hash,require
from hoststudy16p import HOSTS


def run(root):
    report = read(root/'hosts.json')
    selected = {x['name']:x['key'] for x in report['modules']}
    host = dict(HOSTS['pins'],fit_angles_deg=[22.5*i for i in range(16)])
    rows = []
    for run in read(root/'scores.json')['runs']:
        d = root/run['name']
        seen = {}
        for x in run['rows']:
            if not x['published'] or not x['eligible']:
                continue
            key = x['key']
            layout = x['layout']
            if layout not in seen:
                rec = read(d/(key+'.json'))
                path = d/(key+'.kicad_pcb')
                require(file_hash(path)==read(d/(key+'.reference'))['sha'],'changed geometry')
                env = envelope(path,read(d/(layout+'.route')),rec['model'])
                best = screen(env,host)
                seen[layout] = dict(run=d.name,layout=layout,selected=False,
                    fixed=not screen(env,HOSTS['pins'])['blocked'],
                    translated=not screen(env,dict(host,fit_angles_deg=[0]))['blocked'],
                    fitted=not best['blocked'],pose=best['pose'])
            if selected.get(d.name)==key:
                seen[layout]['selected'] = True
        rows.extend(seen.values())
    save(root/'ports.json',dict(host=host,rows=rows))


if __name__=='__main__':
    run(Path(sys.argv[1]))
