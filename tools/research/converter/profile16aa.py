# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Counterfactual geometry checks from successful removals plus timed study log."""
from pathlib import Path
import sys
from collections import Counter
from time import perf_counter
from statistics import median
from shared16aa import Ledger
from flow16x import resources,read
from kit13 import save


def profile(root,previous):
    summary = {}
    for version in (12,13,14):
        runs = [read(p) for p in root.glob('*-'+str(version)+'/race.json')]
        ts = [t for r in runs for t in r['trials']]
        summary[version] = dict(status=Counter(t['status'] for t in ts),
            setup_s=sum(r['setup'] for r in runs),completed=sum(len(r['bank']) for r in runs),
            moves=Counter(k for t in ts if t['status']=='screened' for k in t['moved']),
            time_s={key:sum(t.get(key,0) for t in ts) for key in ('seconds','field_s','build_s')})
    rechecked = 0
    for path in sorted(root.glob('*-14/race.json')):
        ledger = Ledger()
        for k,x in read(path)['bank'].items():
            value = resources(path.parent,k,ledger=ledger)
            if value!=x['resources']:
                raise ValueError('changed ledger or resource result')
            ledger.accept()
            rechecked += 1
    summary['rechecked'] = rechecked
    samples = []
    for path in sorted(previous.glob('*-13/race.json')):
        j = read(path)
        for t in j['trials']:
            if t['status']!='screened' or t['mode']!='prune':
                continue
            ledger = Ledger()
            resources(path.parent,t['parent'],ledger=ledger)
            ledger.accept()
            start = perf_counter()
            cost = resources(path.parent,t['key'],ledger=ledger)
            samples.append((cost is None,perf_counter()-start,t['field_s']))
    if samples:
        summary['prior_track_removals'] = dict(count=len(samples),hits=sum(x for x,_,_ in samples),
            median_check_s=median(t for _,t,_ in samples),historical_extraction_s=sum(t for hit,_,t in samples if hit))
    save(root/'profile.json',summary)
    print(summary)


if __name__=='__main__':
    profile(Path(sys.argv[1]),Path(sys.argv[2]))
