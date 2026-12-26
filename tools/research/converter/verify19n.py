# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent audit from saved boards and measured results, without the selector."""
from pathlib import Path
from multiprocessing import Pool
import os
import json
import numpy as np
from trial19f import load, filled, copy_host, drc
from audit19j import extract
from reference19m import project
from trial19f import solve
from trial19g import ground
from results19l import clear

EXPECTED = {'paired_landings','loaded_pairs','return_stitches','terminal_pair','terminal_bank',
            'one_sided','oblique_bypass','parallel_pour','switch_pour'}


def physical(p):
    b = load(p)
    from collections import Counter
    return Counter((v.net,round(v.x,5),round(v.y,5),v.drill) for v in b.vias),len(b.zones)


def audit(folder):
    r = json.loads((folder/'run.json').read_text())
    trace = r['trace']
    ops = trace['operators']
    assert trace['complete'] and EXPECTED <= ops.keys()
    points = {'parent':r['base']}
    pcb = next((folder/'parent').glob('*.kicad_pcb'))
    before,n = physical(pcb)
    for k,op in ops.items():
        if op['status']=='unavailable':
            assert k in ('terminal_pair','terminal_bank') and r['family']=='dual'
            continue
        assert op['status']=='ran'
        e = op['evidence']
        if not e['proposed']:
            assert e['reason']
            continue
        result = e['result']
        if 'rejected' in result:
            continue
        child = folder/k/pcb.name
        after,m = physical(child)
        assert not (before-after) and sum((after-before).values())==e['vias']
        assert m-n==e['zones']
        report = json.loads((child.parent/'drc.json').read_text())
        assert not report['unconnected_items'] and not report['schematic_parity']
        assert not any(v['severity']=='error' for v in report['violations'])
        points[k] = result['objectives']
    axes = sorted(points['parent'])
    assert all(sorted(v)==axes for v in points.values())
    a = np.array([[v[k] for k in axes] for v in points.values()])
    assert np.isfinite(a).all()
    dominance = (a[:,None]<=a).all(2) & (a[:,None]<a).any(2)
    verified = [k for k,keep in zip(points,~dominance.any(0)) if keep]
    assert sorted(verified)==sorted(r['front'])
    best = min(points,key=lambda k:points[k]['watts'])
    assert best==r['best']
    checked = {}
    for k in dict.fromkeys(('parent',best)):
        src = folder/k
        p = copy_host(src,folder/'audit'/k)
        p.write_bytes((src/p.name).read_bytes())
        assert not any(drc(p).values())
        metal = filled(p)
        if r['family']=='solar':
            assert clear(p)
            val = extract(p,.35,metal)
            loss = val['watts']
            pickup = project(p,.45,.65)['pickup']
        else:
            b = load(p)
            loss = sum(solve(b,metal,pitch=.4)[0].values())
            pickup = ground(b,metal,pitch=.4)[0]*1e6
        checked[k] = dict(watts=loss,pickup=pickup,coarse=points[k])
    return dict(case=folder.name,points=len(points),front=verified,best=best,checked=checked)


if __name__=='__main__':
    root = Path(os.environ['N'])
    dirs = [f.parent for f in sorted(root.glob('second/*/run.json'))]
    if not dirs:
        raise RuntimeError('No second-generation observations')
    with Pool(3) as pool:
        rows = list(pool.map(audit,dirs))
    # A green run requires positive, physically evaluated opportunities on
    # these known fixtures. A no-op replacement is also a regression.
    evidence = {name:[] for name in EXPECTED}
    for folder in dirs:
        ops = json.loads((folder/'run.json').read_text())['trace']['operators']
        for name in EXPECTED:
            e = ops[name].get('evidence',{})
            if e.get('evaluated') and e.get('proposed') and 'objectives' in e['result']:
                evidence[name].append(folder.name)
    missing = [k for k,v in evidence.items() if not v]
    if missing:
        raise RuntimeError('Unevaluated operators on reference suite: '+str(missing))
    (root/'coverage.json').write_text(json.dumps(evidence,indent=2))
    (root/'verified.json').write_text(json.dumps(rows,indent=2))
    for row in rows:
        print(row['case'],row['points'],row['best'],[round(m['watts'],6) for m in row['checked'].values()])
