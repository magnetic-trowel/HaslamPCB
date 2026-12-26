# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent enumeration checks and fast/reference comparison."""
from pathlib import Path
import json
import numpy as np
from catalog9b import choices
from search9b import AXES,write


def audit(quick,full):
    runs = [json.loads((p/'search.json').read_text()) for p in (quick,full)]
    keys = {d.key for d in choices()}
    if [(x['reference'],x['harmonics']) for x in runs]!=[(False,128),(True,512)]:
        raise ValueError('unexpected solve settings')
    for result in runs:
        rows = result['scores']
        if set(rows)!=keys:
            raise ValueError('incomplete enumeration')
        for group,ids in result['fronts'].items():
            points = {}
            for k,r in rows.items():
                if r['reasons'] or group not in ('common',r['choice']['stage']):
                    continue
                p = [r[a] for a in AXES]
                if group=='discrete':
                    p.extend([-r['phase_deg'],-r['min_cross_Hz']])
                points[k] = np.array(p)
            oracle = sorted(k for k,v in points.items() if not any(
                np.all(w<=v) and np.any(w<v) for w in points.values()))
            if ids!=oracle:
                raise ArithmeticError('frontier mismatch')
    a,b = [r['scores'] for r in runs]
    speed = runs[1]['seconds']/runs[0]['seconds']
    changes = sorted(k for k in keys if bool(a[k]['reasons'])!=bool(b[k]['reasons']))
    metrics = {}
    for m in ('loss_W','filtered_V','peak_A','wide_V'):
        x,y = [np.array([table[k][m] for k in sorted(keys)]) for table in (a,b)]
        # Collapse identical value pairs so repeated compensation choices
        # do not inflate the count of distinct power-stage comparisons.
        u,v = np.unique(np.column_stack([x,y]),axis=0).T
        i,j = np.triu_indices(len(u),1)
        keep = abs(v[i]-v[j])>.01*np.maximum(v[i],v[j])
        same = (u[i]-u[j])*(v[i]-v[j])>0
        metrics[m] = dict(relative_p95_max=np.percentile(abs(x/y-1),[95,100]).tolist(),
                          correct=int(sum(same & keep)),material=int(sum(keep)))
    comparison = dict(speedup=speed,decisions_changed=changes,metrics=metrics,
                      fronts_equal=runs[0]['fronts']==runs[1]['fronts'])
    write(full/'comparison.json',comparison)
    return comparison


if __name__=='__main__':
    import sys
    print(audit(*map(Path,sys.argv[1:])))
