# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Diagnostics for the frozen six-arm study. Never imported by the optimizer."""
from collections import Counter
from statistics import mean,median
from itertools import combinations
import sys
from pathlib import Path
from joint16 import read,save,require,vector
from study16p import ARMS,LIMIT,SEEDS


def comparison(root):
    data = read(root/'scores.json')
    runs = {(r['rail'],r['seed'],r['arm']):r for r in data['runs']}
    def area(r):
        return r['scores']['log1.1']['area']
    results = {}
    axes = data['axes']
    accuracy = {}
    for arm in ARMS:
        comparisons = []
        errors = []
        for r in runs.values():
            if arm!=r['arm']:
                continue
            rec = read(root/r['name']/'joint.json')['records']
            pairs = [(vector(rec[x['key']]['metrics'],axes),x['v']) for x in r['rows']
                     if x['eligible'] and x['online']]
            errors.extend([[abs(a-b) for a,b in zip(x,y)] for x,y in pairs])
            comparisons.extend([[int((a-b)*(c-d)>0) if c!=d else None
                                 for a,b,c,d in zip(x,z,y,w)]
                                for (x,y),(z,w) in combinations(pairs,2)])
        accuracy[arm] = {}
        for k,err,flags in zip(axes,zip(*errors),zip(*comparisons)):
            votes = [v for v in flags if v is not None]
            accuracy[arm][k] = dict(n=len(err),median_abs=median(err),max_abs=max(err),
                                    same=sum(votes),pairs=len(votes))
    paired = {}
    for rail in LIMIT:
        paired[rail] = []
        for seed in SEEDS:
            # Cross-seed selection is descriptive. All seeds share the pooled scales.
            train = {a:mean(area(runs[rail,s,a]) for s in SEEDS if s!=seed) for a in ARMS}
            held = {a:area(runs[rail,seed,a]) for a in ARMS}
            paired[rail].append(dict(seed=seed,selected=max(train,key=train.get),
                                     best=max(held,key=held.get),areas=held))
    for arm in ARMS:
        group = [r for r in runs.values() if r['arm']==arm]
        rows = [x for r in group for x in r['rows']]
        heavy = [x for x in rows if x['controller']=='TPS61088' and x['stack']=='heavy' and x['pour']]
        detail = Counter()
        for r in group:
            timeline = read(root/r['name']/'timeline.json')
            detail.update(x['decision']['reason'] for x in timeline['completed'] if x.get('decision'))
        results[arm] = dict(completed=len(rows),eligible=sum(x['eligible'] for x in rows),
            distinct_copper=len({x['copper'] for x in rows}),
            distinct_assignments=len({(x['copper'],x['model']) for x in rows}),
            decisions=detail,heavy_61088=len(heavy),eligible_heavy_61088=sum(x['eligible'] for x in heavy),
            runs_feasible=sum(r['first_s'] is not None for r in group),
            median_first_s=median(r['first_s'] for r in group if r['first_s'] is not None),
            late=sum(r['late'] for r in group),wall_s=sum(r['wall_s'] for r in group),
            peak_MiB=max(r['peak_RSS_MiB'] for r in group),
            pooled_points=sum(r['pooled_points'] for r in group),
            areas={k:mean(r['scores'][k]['area'] for r in group) for k in group[0]['scores']},
            final=mean(r['scores']['log1.1']['coverage'][-1] for r in group),
            published=mean(r['published_coverage'] for r in group))
    pairs = [p for row in paired.values() for p in row]
    require(len(pairs)==len(SEEDS)*len(LIMIT),'partial study')
    save(root/'comparison.json',dict(arms=results,paired=paired,accuracy=accuracy,
        cross_seed_area=mean(p['areas'][p['selected']] for p in pairs),
        oracle_area=mean(max(p['areas'].values()) for p in pairs)))


if __name__=='__main__':
    comparison(Path(sys.argv[1]))
