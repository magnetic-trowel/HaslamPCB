# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Holdout comparisons for independent device draws and spatial resolution."""
from itertools import combinations
from pathlib import Path
import json
import sys
import numpy as np
from auditfab11 import signs
from replay11 import read,write
from sample11 import samples,manifest


def check(out):
    metrics = ('max_C','loss_W','ripple_V','headroom_A')
    report = {}
    expected = manifest(*samples(91107,4,64))
    if read(out/'holdout.json')!=json.loads(json.dumps(expected)):
        raise ValueError('holdout seed mismatch')
    for name in ('p00-0','i00-001-1'):
        controls = [read(out/f'{name}.{i}.hold') for i in range(4)]
        data = {}
        for mode in ('adaptive','reference'):
            rows = []
            for i,c in enumerate(controls):
                if c['sha']!=read(out/f'{name}.0.scan')['sha'] or i!=c['index']:
                    raise ValueError('different board or process')
                sample = c[mode]['points']
                if [(r['card'],r['vin']) for r in sample]!=[(f'draw{k}',15) for k in range(64)]:
                    raise ValueError('missing holdout')
                rows.extend(sample)
            data[mode] = rows
        result = {}
        for k in metrics:
            x,y = [np.array([r[k] for r in data[m]]) for m in ('adaptive','reference')]
            if not np.isfinite([x,y]).all():
                raise ValueError('nonfinite holdout')
            direction = signs([(x[i]-x[j],y[i]-y[j]) for i,j in combinations(range(len(y)),2)])
            op = np.min if k=='headroom_A' else np.max
            result[k] = dict(direction=direction,max_error=float(max(abs(x-y))),
                             mean_error=float(np.mean(abs(x-y))),
                             prefix=[float(op(y.reshape(4,64)[:,:n])) for n in (8,16,32,64)])
        report[name] = result
    write(out/'holdout-audit.json',report)
    return report


if __name__=='__main__':
    print(check(Path(sys.argv[1])))
