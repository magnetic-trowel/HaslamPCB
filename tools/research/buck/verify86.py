# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent and serial controls on the first complete pair per edit class."""
import json
from pathlib import Path
import numpy as np
from bench86 import Job,solve,load,load_mesh,digest,refine_current,condition
from buck85 import simulate


def controls(source,out,serial=False):
    picked = set()
    results = []
    for s in json.loads((source/'manifest.json').read_text())['seeds']:
        pair = json.loads((source/f'{s}.json').read_text())
        kind = pair[0]['kind']
        if kind in picked:
            continue
        picked.add(kind)
        for i,r in enumerate(pair):
            p = source/(r['id']+'.kicad_pcb')
            if digest(p)!=r['sha256']:
                raise ValueError('source changed')
            m = condition(load_mesh(p,.95))
            outline = load(p).outline[0]
            entry = dict(id=r['id'],kind=kind)
            if serial:
                times = []
                for j in range(3):
                    row = {}
                    for k in np.roll(['fast','ref','raster'],i+j):
                        if k=='raster':
                            result = simulate(p,m,True)
                        else:
                            result = solve(m,outline,k=='fast')
                        row[str(k)] = result['seconds']
                    times.append(row)
                entry['samples'] = times
            else:
                entry['full'] = solve(m,outline,False,full=True)
                entry['denser'] = solve(m,outline,False,pitch=.125)
                # Refine current bottlenecks using recovered local Joule loss.
                job = Job(m,outline,True)
                job.point(13.,'screen')
                dissipation,_ = job.last
                # Planar faces only. Keep plated-wall discretization intact.
                refined = refine_current(m,dissipation)
                entry['crowding'] = solve(refined,outline,False)
                entry['faces'] = [len(m.xyz),len(refined.xyz)]
            results.append(entry)
            print(entry['id'],flush=True)
        if len(picked)==3:
            break
    (out/('serial.json' if serial else 'control.json')).write_text(json.dumps(results,allow_nan=False))


def contact(source,out):
    """Independent remeshing of the flat-contact regression case."""
    path = source/'v0125-0.kicad_pcb'
    outline = load(path).outline[0]
    rows = []
    for span in (.95,.8,.65):
        mesh = load_mesh(path,span)
        fitted = condition(mesh)
        result = solve(fitted,outline,False)
        rows.append(dict(result,span=span,faces=[len(mesh.xyz),len(fitted.xyz)]))
    (out/'contact.json').write_text(json.dumps(rows,allow_nan=False))
    return rows


if __name__=='__main__':
    import sys
    if '--contact' in sys.argv:
        contact(Path(sys.argv[1]),Path(sys.argv[2]))
    else:
        controls(Path(sys.argv[1]),Path(sys.argv[2]),'--serial' in sys.argv)
