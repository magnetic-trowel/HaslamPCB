# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Render verified generated geometry in host coordinates."""
from pathlib import Path
import sys
from render16e import read,panel,file_hash,load


def pilot(root):
    pairs = []
    for name in read(root/'manifest.json'):
        d = root/name
        if not (d/'joint.json').exists():
            continue
        j = read(d/'joint.json')
        ledger = read(d/'ledger.json')
        k = min(j['front'],key=lambda key:j['records'][key]['metrics']['loss_W'])
        r = j['records'][k]
        l = ledger[r['layout']]
        p = d/(k+'.kicad_pcb')
        print(name,k,round(r['metrics']['loss_W'],3),len(l['served']),
              'served',len({(read(d/(ref+'.route'))['site_id'],i)
                    for ref,x in ledger.items() for i in x.get('served',[])}))
        pairs.append((d,dict(r['metrics'],board=p.name,id=k,layout=r['layout'],sha=file_hash(p),
                 controller=r['model']['card']['mpn'],stack=l['stack'],vias=len(load(p).vias),
                 min_efficiency=r['metrics']['efficiency'])))
    panel(pairs,'Pilot loss leaders',root/'pilot.png',revision='M16o.5')


if __name__=='__main__':
    pilot(Path(sys.argv[1]))
