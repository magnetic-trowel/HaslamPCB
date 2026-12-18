# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Small post-review cross-checks. A new directory is required for each study."""
from pathlib import Path
import sys
from kit13 import read,save
from stage15 import SPECS
from study16b import problem
import buck16b
import audit16b
import joint16
import audit16
from review_checks import replay


def study(root,workers):
    root.mkdir(parents=True,exist_ok=False)
    problem(root/'job','original')
    out = root/'buck'
    result = buck16b.search(root/'job',out,budget=8,workers=workers)
    evidence = dict(buck=audit16b.audit(out),release=False,packages={})
    print('buck',len(result['front']),evidence['buck']['cases'],flush=True)
    for rail,spec in SPECS.items():
        out = root/rail
        loads = [[v,.75*spec['current_out_A']] for v in spec['vin_V']]
        joint16.search(dict(spec,load_cases=loads),out,budget=3,workers=workers,variants=2)
        report = audit16.audit(out,workers)
        save(out/'audit.json',report)
        summary = {k:report[k] for k in ('cases','common','missed','extra','max_errors',
            'max_corner_errors','valid','cold_front','layouts','circuits','families','directions')}
        summary['unresolved'] = {p.stem:read(p)['error'] for p in out.glob('*.cold') if 'error' in read(p)}
        summary['comparisons'] = replay(out)
        expected = {'sync','diode'} if rail=='boost' else {'four'}
        if set(summary['comparisons'])!=expected:
            raise ValueError('missing packaged topology')
        evidence['packages'][rail] = summary
    save(root/'review.json',evidence)


if __name__=='__main__':
    study(Path(sys.argv[1]),int(sys.argv[2]))
