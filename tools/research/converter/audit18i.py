# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent frontier replay and budget checkpoints for M18i."""
from pathlib import Path
from sys import argv
import numpy as np
from audit18h import analyze,package,run,read,save,require,frontier


def volume(points):
    """Exact dominated volume inside the normalized three-objective box."""
    # Small projected fronts make a plane sweep sufficient.
    rows = points[sorted(frontier(range(len(points)),points))]
    rows = rows[np.argsort(rows[:,0])]
    total = 0.
    for i,width in enumerate(np.diff(np.r_[rows[:,0],1.])):
        if width:
            section = rows[:i+1,1:]
            section = section[np.argsort(section[:,0])]
            total += width*(np.diff(np.r_[section[:,0],1.])@(1-np.minimum.accumulate(section[:,1])))
    return float(total)


def checkpoints(root,report):
    base = root/'modern'
    ledger = read(base/'ledger.json')
    count = 4*len(read(base/'input.json')['screen'])
    final = set(report['comparison']['keys'])
    ids,rows,batches = [],[],[]
    for k,b in ledger.items():
        if k in report['extra_failures']:
            continue
        for tag,x in b.get('choices',{}).items():
            ids.append(k+'|'+tag)
            m = x['metrics']
            rows.append([-m['hours'],m['loop_H']*1e9,m['area_mm2']])
            batches.append(b['generation'])
    require(len(rows)==report['choices'],'unmatched choices')
    values = np.array(rows)
    spans = np.ptp(values,axis=0)
    norm = (values-values.min(axis=0))/np.where(spans>0,spans,1)
    maximum = volume(norm)
    result = []
    for i in range(max(batches)+1):
        keep = np.array(batches)<=i
        x = values[keep]
        keys = set(np.array(ids)[keep])
        h = volume(norm[keep])
        result.append(dict(batch=i+1,attempts=min((i+1)*count,len(ledger)),choices=len(keys),
                           best_hours=float(-min(x[:,0])),min_loop_nH=float(min(x[:,1])),
                           min_area_mm2=float(min(x[:,2])),final_members=len(keys&final),
                           projected_coverage=h/maximum if maximum else None))
    return result


def finish(root):
    summary = analyze(root,campaign=True)
    ledger = read(root/'modern/ledger.json')
    reused = [b['reuse'] for b in ledger.values() if 'board' in b]
    summary.update(timing=read(root/'timing.json'),checkpoints=checkpoints(root,summary),
        cache={k:sum(r[k] for r in reused) for k in reused[0]},
        cross_generation_boards=sum(r['prior']>0 for r in reused),
        cross_generation_pair_boards=sum(r['prior_volume']>0 for r in reused))
    save(root/'boards/comparison.json',summary)
    package(root,'M18i',summary)
    print(summary['checkpoints'],flush=True)


def alternatives(root,summary):
    from audit18g import export_board,resolve,check,file_hash
    from power18g import scenario
    from report18f import render
    base = root/'modern'
    out = root/'boards'/'alternatives'
    out.mkdir(exist_ok=True)
    ledger = read(base/'ledger.json')
    s = scenario(summary['raw'])
    front = read(base/'summary.json')['front']
    rows = []
    summary['extremes'] = {}
    for axis,title in [('loop_H','Loop'),('area_mm2','Area'),('ripple_V','Ripple')]:
        key = min(front,key=lambda k:resolve(ledger,k)[1]['metrics'][axis])
        b,x = resolve(ledger,key)
        p = out/(title+'.kicad_pcb')
        parts = export_board(base,p,b,x['design'])
        m = x['metrics']
        score = {'loop_H':f"{m['loop_H']*1e9:.3f} nH",'area_mm2':f"{m['area_mm2']:.1f} mm²",
                 'ripple_V':f"{m['ripple_V']*1000:.2f} mV"}[axis]
        z = dict(x,key=key,heading=title+'   ·   '+x['design']['part'],sha=file_hash(p),
                 efficiency=m['efficiency'],battery_efficiency=s['mean']/(s['mean']+m['battery_W']),
                 caption=f"{score}    ·    {m['efficiency']:.2%}    ·    {m['loss_W']*1e3:.3f} mW loss",
                 verify=check((base,key,b,x,s)))
        summary['extremes'][axis] = z
        rows.append((p,dict(b,layout=dict(b['layout'],sha=z['sha'])),parts,z))
    render(out,rows,'M18i')


def paired_report(root):
    # Reverse the exact sequence per layout, including the four-way pilot.
    # Averaging per board gives every geometry one vote regardless of order.
    out = root/'boards'/'comparison.json'
    summary = read(out)
    first,second = [read(root/f'pairs{s}.json') for s in ('','-reverse')]
    require(first.keys()==second.keys() and all(list(first[k])==list(second[k])[::-1] for k in first),
            'timing order mismatch')
    ledger = read(root/'control'/'ledger.json')
    def group(keys,stages):
        x = np.array([[(first[k][s]['seconds']+second[k][s]['seconds'])/2
                       for s in stages] for k in keys])
        return dict(count=len(x),faster=int(sum(x[:,0]>x[:,-1])),worker_s=x.sum(axis=0).tolist(),
                    median_s=np.median(x,axis=0).tolist(),p95_s=np.quantile(x,.95,axis=0).tolist(),
                    reduction=float(1-x[:,-1].sum()/x[:,0].sum()))
    def by_pour(pour):
        return group([k for k in first if ledger[k]['layout']['quality']['requested_pour']==pour],['0','3'])
    summary['timing_reverse'] = read(root/'timing-reverse.json')
    summary['paired'] = dict(all=group(first,['0','3']),pours=by_pour(True),traces=by_pour(False),
                             pilot=group([k for k,x in first.items() if len(x)==4],['0','1','2','3']))
    alternatives(root,summary)
    save(out,summary)
    package(root,'M18i',summary)
    print(summary['paired'])


if __name__=='__main__':
    root = Path(argv[1])
    if argv[2]=='paired':
        paired_report(root)
        raise SystemExit
    if argv[2]!='report':
        run(root,int(argv[2]),'M18i')
    finish(root)
