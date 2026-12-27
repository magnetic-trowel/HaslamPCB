# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Matched support edits, selected automatically from the verified ledger."""
from pathlib import Path
import sys
from render16e import panel,load
from joint16 import read,save
from interference16j import pickup,score
from recover16e import checked
from field16l import adaptive_pair


def run(root):
    report = {}
    for rail in ('boost','crossing'):
        name = 'l-'+rail
        d = root/name
        choices = read(root/'results.json')['campaigns'][name]['moves']['pairs']
        eligible = [x for x in choices if x['operator']=='tighten' and x['span_mm']<0
                    and all(k.startswith('R') for k in x['parts'])]
        if not eligible:
            continue
        # Prefer a single component, then the largest decrease in routing.
        best = min(eligible,key=lambda x:(len(x['parts']),x['delta']['signal_mm']))
        boards = []
        values = {}
        for side in ('parent','child'):
            k = best[side]
            rec = read(d/(k+'.json'))
            m = rec['model']
            path = d/(k+'.kicad_pcb')
            ctrl = read(d/(k+'.control'))
            f = ctrl['fine']
            route = read(d/(rec['layout']+'.route'))
            probe = pickup(path,checked(path,m,density=True))
            extra,_ = score(m,read(d/(k+'.cold'))['rows'],adaptive_pair(path,.24,shift=(.12,.12),single=True),
                          probe,256)
            values[side] = {key:{a:row[a] for a in ('noise_V','ground_V','electric_V','magnetic_V')}
                            for key,row in [('coarse',ctrl['common']),('fine',f),('translated',extra)]}
            boards.append((d,dict(id=k,layout=rec['layout'],sha=ctrl['sha'],min_efficiency=f['efficiency'],
                controller=m['card']['mpn'],stack=route['stack'],board=path.name,vias=len(load(path).vias),
                title=('Before' if side=='parent' else 'After')+'    /    '+', '.join(best['parts']),
                display='%.4f mV pickup    /    %.1f mm signal'%(1000*f['noise_V'],rec['metrics']['signal_mm']),**f)))
        report[rail] = dict(best,values=values)
        panel(boards,'Support placement',root/('support-'+rail+'.png'),revision='M16l')
        save(root/'resistors.json',report)


def alternate(root):
    from check16f2 import challenge
    report = read(root/'resistors.json')
    for rail,x in report.items():
        d = root/('l-'+rail)
        for side in ('parent','child'):
            k = x[side]
            filename = k+'.support'
            challenge(d,k,filename=filename)
            x[side+'_mesh'] = read(d/filename)
    save(root/'resistors.json',report)


if __name__=='__main__':
    root = Path(sys.argv[1])
    run(root)
    alternate(root)
