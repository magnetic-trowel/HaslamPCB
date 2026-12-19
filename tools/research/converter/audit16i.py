# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Cold export, reverse continuation, independent AC decks and exhaustive comparisons."""
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,as_completed
from itertools import combinations
from collections import Counter
import sys
import numpy as np
from audit16 import independent
from audit14b import brute
from joint16 import read,save,require,vector,DEFAULT,file_hash,metrics
from noise16i import score,field,AXES
from spice16i import verify


def control(job):
    d,k = job
    path = d/(k+'.kicad_pcb')
    target = d/(k+'.control')
    if target.exists():
        require(file_hash(path)==read(target)['sha'],'stale control')
        return
    independent(job)
    cold = read(d/(k+'.cold'))
    data = dict(sha=cold['sha'],seconds=cold['seconds'])
    if 'error' in cold:
        data.update(error=cold['error'])
    else:
        m = read(d/(k+'.json'))['model']
        rows = cold['rows']
        f = field(path)
        extra,samples = score(m,rows,f)
        index = max(range(len(rows)),key=lambda j:samples[j]['noise_V'])
        spice = verify(m,f,rows[index]['frequency_Hz'])
        fine,_ = score(m,rows,field(path,.09))
        data.update(fine=dict(metrics(rows),**fine),flags=cold['flags'],raw=metrics(rows),common=dict(metrics(rows),**extra),
                    spice=spice,cases=len(rows),worst=rows[index]['vin'])
    save(target,data)


def compare(a,b,axes):
    ids = sorted(a.keys()&b.keys())
    require(ids,'empty comparison')
    changes,decisions,errors = {},{},{}
    for j,key in enumerate(axes):
        errors[key] = max(abs(a[k][j]-b[k][j]) for k in ids)
        pairs = [(a[k][j]-a[l][j],b[k][j]-b[l][j]) for k,l in combinations(ids,2) if b[k][j]!=b[l][j]]
        changes[key] = sum(x*y<=0 for x,y in pairs)
        decisions[key] = len(pairs)
    return dict(matched=len(ids),abs_error=errors,changed=changes,strict=decisions)


def report(d):
    run = read(d/'joint.json')
    ledger = read(d/'ledger.json')
    records = run['records']
    timeline = read(d/'timeline.json')
    timing = read(d/'timing.json')
    axes = run['axes']
    baseline = tuple(axes)==DEFAULT
    controls = {k:read(d/(k+'.control')) for k in records}
    require(all(x['finish']<=timing['limit_s'] for x in timeline['completed']) and
            all(x['finish']>timing['limit_s'] for x in timeline['late']),'deadline')
    accepted = {(x['name'],x['model']) for x in timeline['completed']}
    from kit13 import digest
    require(all((r['layout'],digest(r['model'])) in accepted for r in records.values()),'late assignment')
    good = {k:x for k,x in controls.items() if 'raw' in x and not x['flags']}
    valid = {k:vector(x['raw' if baseline else 'common'],axes) for k,x in good.items()}
    compared = {k:vector(records[k]['metrics'],axes) for k in run['ranked']}
    front = set(brute(valid,len(axes)))
    adjusted = {k:vector(x['common'],AXES) for k,x in good.items()}
    new = set(brute(adjusted,len(AXES)))
    higher = {k:vector(x['fine'],AXES) for k,x in good.items()}
    refined = set(brute(higher,len(AXES)))
    ac = [x['spice'] for x in controls.values() if 'spice' in x]
    moves = [v for v in ledger.values() if (v.get('mutation') or {}).get('method')=='rewire']
    crosses = [x for x in timeline['completed'] if x['strategy']=='electrical']
    hits = sum(bool(x.get('cache_hit')) for x in records.values())
    swept = Counter()
    for x in records.values():
        orig = read(d/(x['layout']+'.route'))['model']
        for a in ['fs','L','C']:
            if orig[a]!=x['model'][a]:
                swept[a] += 1
    pairs = []
    for k,x in good.items():
        rec = records[k]
        entry = ledger[rec['layout']]
        if (entry.get('mutation') or {}).get('method')!='rewire':
            continue
        parent = entry['parent']
        p = next((j for j in good if records[j]['model']==rec['model'] and records[j]['layout']==parent
                  and ledger[parent]['stack']==entry['stack']),None)
        if p:
            pairs.append(dict(parent=p,child=k,delta={a:x['fine'][a]-good[p]['fine'][a] for a in AXES}))
    result = dict(rewire_pairs=pairs,**timing,launched=timeline['submitted'],late=len(timeline['late']),
                  layouts=len(ledger),distinct=len({ledger[x['layout']]['copper'] for x in records.values()}),
                  assignments=len(records),valid=len(good),cases=sum(v.get('cases',0) for v in controls.values()),
                  failures=sum('error' in v for v in controls.values()),spice_entries=sum(v['entries'] for v in ac),
                  max_transfer_error=max(x['transfer_error'] for x in ac),max_referred_error=max(x['referred_error'] for x in ac),
                  electrical=len(crosses),cache_hits=hits,swept=swept,
                  rewired=len(moves),requested=sum(v['strategy']=='rewire' for v in ledger.values()),
                  agreement=compare(compared,valid,axes),invalid_published=sorted(compared.keys()-valid.keys()),
                  missing_valid=sorted(k for k in valid.keys()-compared.keys() if not records[k].get('by')),
                  front=len(front),missed=sorted(front-set(run['front'])),extra=sorted(set(run['front'])-front),
                  finer_front=len(refined),finer_retained=len(new & refined),
                  refined_agreement=compare(adjusted,higher,AXES),
                  common_front=len(new),retained=len(new.intersection(run['front'])))
    save(d/'audit.json',result)
    return result,good


if __name__=='__main__':
    root,workers = Path(sys.argv[1]),int(sys.argv[2])
    dirs = [root/n for n in sys.argv[3:]]
    jobs = [(d,k) for d in dirs for k in read(d/'joint.json')['records']]
    print(len(jobs),'assignments',flush=True)
    with ProcessPoolExecutor(workers) as pool:
        for j,f in enumerate(as_completed([pool.submit(control,job) for job in jobs]),1):
            f.result()
            if j%10==0:
                print(j,flush=True)
    for d in dirs:
        print(d.name,report(d)[0],flush=True)
