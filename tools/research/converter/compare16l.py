# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Test proposal signs against cold controls. Never use future solves for selection."""
from concurrent.futures import ProcessPoolExecutor
from collections import Counter,defaultdict
from functools import partial
from pathlib import Path
import sys
from compare16k import work
from compare16j import summarize,present,refine,read,save
from joint16 import digest,parts
from evolve16d import load,tracks_of
from guide16l import predictor


def compare_moves(d):
    ledger = read(d/'ledger.json')
    records = read(d/'joint.json')['records']
    groups = defaultdict(list)
    truth = {}
    screen = {}
    for k,r in records.items():
        ctrl = read(d/(k+'.control'))
        if r['status']=='verified' and 'fine' in ctrl and not ctrl['flags']:
            groups[digest(r['model']),ledger[r['layout']]['stack']].append(k)
            truth[k] = ctrl['fine']
            screen[k] = r['metrics']
    stats = Counter()
    for x in ledger.values():
        stats[x.get('lineage','other')] += 1
        work = (x.get('mutation') or {}).get('work',{})
        stats['direct'] += work.get('direct_fast',0)
        if x['strategy']=='tighten':
            stats['tried'] += 1
            stats['moved'] += int('prediction' in x)
    paired = []
    accuracy = Counter()
    layouts = {}
    def geometry(r):
        name = r['layout']
        if name not in layouts:
            layout = read(d/(name+'.route'))
            layouts[name] = layout['pos'],layout.get('angles',{}),tracks_of(load(d/(name+'.kicad_pcb')))
        return layouts[name]
    for group in groups.values():
        for i,k in enumerate(group):
            a = records[k]
            if 'sensitivity' not in a['intent']:
                continue
            # Counterfactual prediction uses the source solve and target
            # geometry only. Neighboring ranks here are lexical, not scores.
            f = predictor(parts(a['model']),*geometry(a),a['intent'])
            for j in group[i+1:]:
                b = records[j]
                pos,angles,ts = geometry(b)
                estimates = f(ts,pos,angles)
                for key,axis in [('noise_V','noise_V'),('weighted_squares','loss_W')]:
                    delta = truth[j][axis]-truth[k][axis]
                    if delta:
                        accuracy[axis+'_strict'] += 1
                        accuracy[axis+'_abstain'] += int(estimates[key]==0)
                        accuracy[axis+'_right'] += int(estimates[key]*delta>0)
                        change = screen[j][axis]-screen[k][axis]
                        accuracy[axis+'_field_right'] += int(change*delta>0)
                        if a.get('pitch_mm')==b.get('pitch_mm')==.48:
                            accuracy[axis+'_coarse'] += 1
                            accuracy[axis+'_coarse_right'] += int(change*delta>0)
            for j in group:
                child = records[j]
                entry = ledger[child['layout']]
                if entry.get('parent')!=a['layout'] or 'prediction' not in entry or entry['model']!=digest(a['model']):
                    continue
                change = entry['mutation']
                delta = {axis:truth[j][axis]-truth[k][axis] for axis in
                         ('noise_V','loss_W','max_C','ripple_V','phase_deg')}
                delta['signal_mm'] = child['metrics']['signal_mm']-a['metrics']['signal_mm']
                paired.append(dict(parent=k,child=j,operator=entry['strategy'],parts=change['moved'],
                              span_mm=change['work'].get('anchor_delta_mm'),estimate=entry['prediction'],delta=delta,
                              field={axis:screen[j][axis]-screen[k][axis] for axis in ('noise_V','loss_W')}))
    return dict(stats=stats,pairs=paired,geometry_forecast=accuracy)


def compare_campaigns(root,workers,arms,analyze=None,tolerances=False):
    campaigns = summarize(root,arms)
    for name,r in campaigns.items():
        r['work'] = work(root/name)
        r['moves'] = compare_moves(root/name)
        if analyze:
            r['study'] = analyze(root/name,r)
        print(name,r['moves']['stats'],r['moves']['geometry_forecast'],flush=True)
    results = read(root/'results.json')
    results.update(campaigns=campaigns)
    save(root/'results.json',results)
    jobs = sorted({(root/n,w['id']) for n,r in campaigns.items() for w in r['winners'].values()})
    with ProcessPoolExecutor(workers) as pool:
        list(pool.map(partial(refine,adaptive=True,tolerances=tolerances),jobs))
    for d,k in jobs:
        for w in campaigns[d.name]['winners'].values():
            if w['id']==k:
                w.update(refined=read(d/(k+'.refined')),power=read(d/(k+'.challenge')))
    save(root/'results.json',results)
    present(root,campaigns,arms)


if __name__=='__main__':
    compare_campaigns(Path(sys.argv[1]),int(sys.argv[2]),('k','l'))
