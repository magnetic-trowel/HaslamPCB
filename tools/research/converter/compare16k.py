# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Compare M16j and M16k on independently rebuilt common fields."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
import sys
from compare16j import summarize,present,refine,read,save
from audit16j import compare,brute
from joint16 import vector
from noise16i import AXES


def work(d):
    ledger = read(d/'ledger.json')
    records = read(d/'joint.json')['records']
    timeline = read(d/'timeline.json')
    stats = Counter()
    for name,r in ledger.items():
        if r.get('copper'):
            route = read(d/(name+'.route'))
            if not route['parent'] or r['strategy'] in ('graded','fresh','evolve'):
                stats['early_offsets'] += route.get('opening',{}).get('offsets',0)
            mutation = route.get('mutation') or {}
            if mutation.get('method')=='paths':
                stats.update({k:v for k,v in mutation['work'].items()
                              if k in ('joint_paths','single_paths','graded_paths')})
    for r in records.values():
        stats.update(r.get('updates',{}))
    stats['promoted'] = sum(len(x.get('promoted',[])) for x in timeline['finalists'])
    stats['fine'] = sum(x.get('pitch_mm')==.3 for x in records.values())
    stats['route_s'] = sum(x['route_s'] for x in ledger.values())
    stats['field_s'] = sum(x.get('field_s',0.) for x in ledger.values())
    stats['worker_s'] = sum(x.get('seconds',0.) for x in ledger.values())+sum(x['seconds'] for x in timeline['finalists'])
    stats['trial_s'] = sum(x['trial_s'] for x in records.values())
    ids = read(d/'joint.json')['ranked']
    points = {k:vector(records[k]['metrics'],AXES) for k in ids}
    high = {k:vector(read(d/(k+'.control'))['fine'],AXES) for k in ids}
    all_high = {}
    pairs = []
    errors = Counter()
    for k,r in records.items():
        x = read(d/(k+'.control'))
        if 'fine' not in x:
            continue
        if not x['flags']:
            all_high[k] = vector(x['fine'],AXES)
        if k not in points:
            continue
        cold = read(d/(k+'.cold'))['rows']
        warm = read(d/(k+'.json'))['rows']
        def key(row):
            return row['vin'],row['stress'],row['current_A']
        ref = {key(row):row for row in cold}
        assert len(ref)==len(warm)==len(cold) and set(ref)==set(map(key,warm))
        for row in warm:
            for axis in AXES[:4]:
                errors[axis] = max(errors[axis],abs(row[axis]-ref[key(row)][axis]))
        stats['noise_inside'] += int(abs(x['fine']['noise_V']-r['metrics']['noise_V'])<=r['radius']['noise_V'])
        entry = ledger[r['layout']]
        parent = entry['parent']
        ref_id = next((j for j,a in records.items() if a['layout']==parent and a['model']==r['model']
                       and j in high and ledger[parent]['stack']==entry['stack']),None)
        if ref_id and entry['strategy']=='paths':
            pairs.append(dict(parent=ref_id,child=k,
                       delta={a:x['fine'][a]-read(d/(ref_id+'.control'))['fine'][a] for a in AXES}))
    published = set(read(d/'joint.json')['front'])
    exact = set(brute(all_high,6))
    return dict(stats,online_to_fine=compare(points,high,AXES),case_error=dict(errors),paths=pairs,
                published=len(published),lost=sorted(exact-published),additional=len(published-exact),
                point_kept=len(set(brute(points,6))&exact))


if __name__=='__main__':
    root = Path(sys.argv[1])
    arms = ('j','k')
    campaigns = summarize(root,arms)
    jobs = sorted({(root/n,w['id']) for n,r in campaigns.items() for w in r['winners'].values()})
    with ProcessPoolExecutor(int(sys.argv[2])) as pool:
        list(pool.map(partial(refine,cut=True),jobs))
    for d,k in jobs:
        for w in campaigns[d.name]['winners'].values():
            if w['id']==k:
                w.update(refined=read(d/(k+'.refined')),power=read(d/(k+'.challenge')))
    for n,r in campaigns.items():
        r['work'] = work(root/n)
    results = read(root/'results.json')
    results.update(campaigns=campaigns)
    save(root/'results.json',results)
    present(root,campaigns,arms)
