# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Report all fixed-window outcomes and the independently drawn host subset."""
from pathlib import Path
from collections import Counter
import sys
import numpy as np
from joint16 import read,save
from remap16q import FIELDS


def stats(root):
    data = read(root/'matched.json')
    runs = data['runs']
    output = {}
    for arm in ['hybrid','modules']:
        group = [r for r in runs.values() if r['arm']==arm]
        action = Counter()
        for r in group:
            action.update(r['actions'])
        summary = dict(actions=action,peak=max(r['peak_RSS_MiB'] for r in group),
                       verify_peak=max(r['verification']['peak_RSS_MiB'] for r in group),
                       errors=np.max([r['error'] for r in group],axis=0).tolist(),
                       missed=sum(len(r['missed']) for r in group),
                       layouts=len({x['copper'] for r in group for x in r['rows']}),
                       assignments=len({(x['copper'],x['model']) for r in group for x in r['rows']}))
        for k in ('wall_s','completed','eligible','late','flag_changes','invalid_publications',
                  'cases','failures','fine_front','setup_s','reduced_s','direct_s','geometry_checks'):
            summary[k] = sum(r[k] for r in group)
        output[arm] = summary
        for label,lo,hi in [('original',0,40),('new',40,80),('all',0,80)]:
            hosts = [h for r in group for h in r['hosts'][lo:hi]]
            both = [h for r in group for h in r['hosts'][lo:hi] if h['n'] and
                    runs[r['name'].rsplit('-',1)[0]+'-'+('hybrid' if arm=='modules' else 'modules')]['hosts'][h['host']]['n']]
            metrics = dict(fits=sum(h['n']>0 for h in hosts),placements=sum(h['n'] for h in hosts),
                           paired=len(both),paired_volume=sum(h['coverage'] for h in both)/max(len(both),1),
                           available=sum(h['coverage'] is not None for h in hosts),
                           coverage=sum(h['coverage'] or 0 for h in hosts)/len(hosts),
                           matched=sum(h['matched'] or 0 for h in hosts)/len(hosts),
                           matched_fits=sum(h['matched_count']>0 for h in hosts),
                           front=sum(len(h['front']) for h in hosts),
                           isolated=sum(h['isolated_hits'] for h in hosts))
            for mode in ('online','reduced'):
                m = {k:sum(h[mode][k] for h in hosts) for k in ('hits','size')}
                for k in ('correct','pairs'):
                    m[k] = np.sum([h[mode][k] for h in hosts],axis=0).tolist()
                metrics[mode] = m
            metrics['by_run'] = {r['name']:dict(fits=sum(h['n']>0 for h in r['hosts'][lo:hi]),
                mean=sum(h['coverage'] or 0 for h in r['hosts'][lo:hi])/(hi-lo)) for r in group}
            summary[label] = metrics
    save(root/'summary.json',dict(fields=FIELDS,arms=output))


if __name__=='__main__':
    stats(Path(sys.argv[1]))
