# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Recompute time curves, retirement decisions, signs and solver controls."""
from collections import Counter
from pathlib import Path
import sys
import numpy as np
from compare16l import compare_campaigns
from compare16m import study
from joint16 import read,save,digest,vector
from audit14b import brute
from test_network16n import verify


def analyze(d,campaign):
    data = study(d,campaign)
    run = read(d/'joint.json')
    records = run['records']
    ledger = read(d/'ledger.json')
    axes = run['axes']
    steps = read(d/'timeline.json')['completed']
    timing = read(d/'timing.json')
    when = {(x['name'],x['model']):x['finish'] for x in steps}
    valid = {k:r for k,r in records.items() if r['status']=='verified'}
    times = {k:when[r['layout'],digest(r['model'])] for k,r in valid.items()}
    fine = {k:read(d/(k+'.control'))['fine'] for k in valid}
    exact = set(brute({k:vector(v,axes) for k,v in fine.items()},len(axes)))
    history = []
    for frac in (.25,.50,.75,1.):
        seconds = frac*timing['limit_s']
        keys = [k for k in valid if times[k]<=seconds]
        history.append(dict(seconds=seconds,count=len(keys),final_points=len(exact.intersection(keys)),
            leaders={a:min((fine[k][a] for k in keys),default=None) for a in ('loss_W','noise_V','max_C')}))
    biggest = {a:max(abs(fine[k][a]-valid[k]['metrics'][a]) for k in valid) for a in axes}
    stats = Counter()
    for name,row in ledger.items():
        stats['island_'+str(row.get('island','baseline'))] += 1
        stats['proposed_'+row['strategy']] += 1
        change = row.get('mutation') or {}
        if change.get('method')==row['strategy']:
            stats['emitted_'+row['strategy']] += 1
        if change.get('method')=='descent':
            work = change['work']
            for a in ('probes','iterations','network_solves','cycles','graph_0','graph_1','graph_2',
                      'accepted','moved_vias','uphill','retained','original','replaced'):
                stats[a] += work.get(a,0)
            stats['multiple'] += int(len(change['moved'])>1)
            stats['redistribution'] += int(bool(work.get('cycles') and work.get('network_solves')))
            stats['changed_count'] += int(bool(change['segments_removed'] or change['via_change']))
    for pair in campaign['moves']['pairs']:
        if pair['operator']!='descent':
            continue
        stats['descent_pairs'] += 1
        for a in ('loss_W','noise_V'):
            delta = pair['delta'][a]
            stats[a+'_gain'] += int(delta<0)
            stats[a+'_right'] += int(delta*pair['estimate']['weighted_squares' if a=='loss_W' else a]>0)
            stats[a+'_screen'] += int(delta*pair['field'][a]>0)
    skip = run.get('paired_reserve',{})
    # Independent fine-grid dominance of each proposed witness.
    reversed_pairs = []
    for k,w in skip.items():
        left,right = vector(fine[w],axes),vector(fine[k],axes)
        if left==right or any(x>y for x,y in zip(left,right)):
            reversed_pairs.append([k,w])
    return dict(data,operators=stats,history=history,max_error=biggest,paired=len(skip),
                rescued=sorted(exact.intersection(skip)),reversals=reversed_pairs,
                last_gain_s={a:times[min(fine,key=lambda k:fine[k][a])] for a in ('loss_W','noise_V','max_C')})


if __name__=='__main__':
    root = Path(sys.argv[1])
    errors = verify()
    save(root/'network.json',dict(graphs=len(errors),cycles=int(errors[:,4].sum()),
        max_errors=dict(zip(('current','kcl','energy','derivative'),np.max(errors[:,:4],axis=0).tolist()))))
    compare_campaigns(root,int(sys.argv[2]),('m','n'),analyze,tolerances=True)

    from compare16j import refine
    from render16e import panel
    campaigns = read(root/'results.json')['campaigns']
    for rail,title in [('boost','Boost'),('crossing','Buck-boost')]:
        rows = []
        for arm in 'mn':
            d = root/(arm+'-'+rail)
            w = campaigns[d.name]['winners']['efficiency']
            rows.append((d,dict(w,title='M16'+arm+'    /    '+title,
                          display=w['layout']+'   %.4g mV'%(1000*w['noise_V']))))
        panel(rows,'Efficiency leaders',root/('compare-'+rail+'.png'),revision=title)
    # Check the largest registration discrepancy even if it was dominated.
    deviations = []
    for name in campaigns:
        d = root/name
        for k in read(d/'joint.json')['ranked']:
            c = read(d/(k+'.control'))
            deviations.append((abs(c['fine']['noise_V']-c['raw']['noise_V']),name,k))
    _,name,k = max(deviations)
    d = root/name
    if not (d/(k+'.refined')).exists():
        refine((d,k),adaptive=True,tolerances=True)
    save(root/'outlier.json',dict(campaign=name,key=k,refined=read(d/(k+'.refined')),
         power=read(d/(k+'.challenge'))))
