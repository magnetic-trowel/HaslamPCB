# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Summarize the paired 240-host evaluation without crediting unverified results."""
from collections import Counter
from pathlib import Path
import sys
import numpy as np
from joint16 import read,save
from remap16q import FIELDS


def report(root,arms=('modules','regrow')):
    data = read(root/'loaded.json')
    runs = data['runs']
    outputs = {}
    for arm in arms:
        group = [r for r in runs.values() if r['arm']==arm]
        others = [a for a in arms if a!=arm]
        hosts = [h for r in group for h in r['hosts']]
        events = [x for r in group for x in r['events']]
        solved = [x for x in events if not x['fast']['flags'] and not x['control']['flags']]
        delta = np.array([np.abs(np.subtract(x['fast']['v'],x['control']['v'])) for x in solved])
        paired = []
        for r in group:
            other_hosts = [runs[r['name'].rsplit('-',1)[0]+'-'+arm_id]['hosts'] for arm_id in others]
            paired.extend(group[0] for group in zip(r['hosts'],*other_hosts,strict=True)
                          if all(h['matched_n'] for h in group))
        def brief(rows):
            return dict(fits=sum(bool(h['matched_n']) for h in rows),
                        fitted_all=sum(bool(h['eligible']) for h in rows),
                        geometric=sum(bool(h['placements']) for h in rows),
                        volume=float(np.mean([h['matched'] or 0 for h in rows])),
                        unrestricted=float(np.mean([h['coverage'] or 0 for h in rows])))
        result = dict(brief(hosts),paired=len(paired),paired_metrics=brief(paired) if paired else None,
            by_run={r['name']:brief(r['hosts']) for r in group},
            peak=max(r['peak_RSS_MiB'] for r in group),matched_worker_s=sum(r['hosts'][0]['cutoff'] for r in group),
            copper=len({x['copper'] for r in group for x in r['rows']}),
            fit_tests=sum(len({x['layout'] for x in r['rows'] if x['online']})*len(r['hosts']) for r in group),
            isolated_misses=sum(len(r['missed']) for r in group),
            placements=len(events),cases_loaded=sum(x['control']['cases'] for x in events),
            coupled_valid=sum(not x['control']['flags'] for x in events),
            switches=sum(h['flags_changed'] for h in hosts),front=sum(len(h['front']) for h in hosts),
            hits=sum(h['hits'] for h in hosts),predicted=sum(len(h['estimated']) for h in hosts),
            correct=np.sum([h['reduced']['correct'] for h in hosts],axis=0).tolist(),
            pairs=np.sum([h['reduced']['pairs'] for h in hosts],axis=0).tolist(),
            max_error=delta.max(0).tolist(),median_error=np.median(delta,axis=0).tolist(),
            actions=dict(sum((Counter(r['actions']) for r in group),Counter())))
        for k in ('completed','eligible','cases','late','failures','fine_front','flag_changes',
                  'wall_s','geometry_s','extraction_s','elapsed','control_s','screen_s'):
            result[k] = sum(r[k] for r in group)
        outputs[arm] = result
    save(root/'summary.json',dict(axes=FIELDS,arms=outputs))


if __name__=='__main__':
    report(Path(sys.argv[1]))
