# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Publish the three-scenario substitution, including every rejection."""
import csv
import json
from pathlib import Path
from alternate8c import population,read,selection
from spice8c import coupled


def export(source,out):
    a = json.loads((out/'substitution.json').read_text())
    b = json.loads((out/'substitution-review.json').read_text())
    chosen = selection(a['records']['screen'])
    issues = b['summary']['issues']
    network = []
    with (out/'buck-562.csv').open('w',newline='') as f:
        w = csv.writer(f,lineterminator='\n')
        names = ['pass_limits','loss_W','ripple_V','cap_A','peak_A','phase_deg','wide_V']
        w.writerow(['id','sha256','kind','blocked','selected','audit_front','mixed_front',
                    'mesh_flags','harmonic_flags']+
                   [k+'_'+name for k in ('screen','audit','deep') for name in names])
        for r in population(source):
            k = r['id']
            entry = [a['records'][s][k] for s in ('screen','full')]+[b['records'].get(k,{})]
            candidate = k in b['summary']['front']
            if candidate:
                for point in read(out,r,'deep')['points']:
                    for harmonic in (1,10,40,50,200):
                        network.append(dict(id=k,vin=point['vin'],**coupled(point,harmonic,True)))
            w.writerow([k,r['sha256'],r['kind'],entry[1].get('blocked',''),int(k in chosen),
                        int(k in a['summary']['front']),int(candidate),
                        *['|'.join(issues.get(k,{}).get(s,[])) for s in ('mesh','harmonics')],
                        *[v.get(name,'') for v in entry for name in names]])
    if not network or max(max(x['V'],x['A']) for x in network)>1e-8:
        raise ArithmeticError('substitution SPICE check failed')
    (out/'spice-562.json').write_text(json.dumps(network,allow_nan=False))


if __name__=='__main__':
    import sys
    export(*map(Path,sys.argv[1:]))
