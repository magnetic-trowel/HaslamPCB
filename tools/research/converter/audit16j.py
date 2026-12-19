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
from interference16j import score as coupled,pickup
from audit14b import brute
from joint16 import read,save,require,vector,file_hash,metrics
from noise16i import score,field,AXES
from spice16i import verify


def quadrature(m,row,probe):
    """Time-domain Gauss integration independent of the phasor resolvent."""
    from interference16j import currents
    from switch15 import segment
    from scipy.linalg import expm
    from stage15 import ASSUMPTIONS
    R,L = probe[-2:]
    clock = row['frequency_Hz']
    rho = row['stress']*row['factors']['copper']
    case = dict(m,io=row['current_A'],L=row['effective_L_H'],dcr=m['dcr']*row['factors']['winding'],
                switch_factor=row['factors']['switch'])
    h = np.arange(1,10)
    nodes,weights = np.polynomial.legendre.leggauss(40)
    result = np.zeros((9,5),complex)
    t = 0.
    for e in row['events']:
        F,P,*_ = segment(case,R*rho,L,row['vin'],e['a'],e['b'],row['stress'])
        phase = (nodes+1)*e['fraction']/2
        x = np.r_[e['start'],1.]
        y = np.array([P @ (expm(F*u/clock) @ x) for u in phase])
        result += (np.exp(-2j*np.pi*np.outer(h,t+phase))*weights) @ y*(e['fraction']/2)
        t += e['fraction']
    result *= (np.sqrt(2)*np.sinc(h*clock*ASSUMPTIONS['edge_s']))[:,None]
    return float(np.max(abs(currents(m,row,R,L)-result)))


def control(job):
    # Each distinct physical layout gets an independent electrostatic solve.
    # Recompute magnetics, thermal and time domain on every materialized model.
    d,keys = job
    matrices = {}
    identity = None
    for k in keys:
        path = d/(k+'.kicad_pcb')
        target = d/(k+'.control')
        if target.exists():
            require(file_hash(path)==read(target)['sha'],'stale control')
            continue
        captured = []
        independent((d,k),capture=captured)
        cold = read(d/(k+'.cold'))
        rec = read(d/(k+'.json'))
        data = dict(sha=cold['sha'],seconds=cold['seconds'])
        if 'error' in cold:
            data.update(error=cold['error'])
        else:
            identity = identity or rec['layout']
            require(identity==rec['layout'],'mixed layout')
            m = rec['model']
            rows = cold['rows']
            def electro(pitch):
                if pitch not in matrices:
                    matrices[pitch] = field(path,pitch,adaptive=pitch!=.125)
                return matrices[pitch]
            probe = pickup(path,captured.pop())
            extra,samples = coupled(m,rows,electro(.135),probe)
            index = max(range(len(rows)),key=lambda j:samples[j]['noise_V'])
            spice = verify(m,electro(.135),rows[index]['frequency_Hz'])
            data['port_error_A'] = quadrature(m,rows[index],probe)
            if 'radius' in rec:
                raw = extra
                coarse,_ = coupled(m,rows,electro(.18),probe,64)
                data['radius'] = {a:abs(extra[a]-coarse[a]) for a in extra}
            else:
                raw,_ = score(m,rows,electro(.125))
            fine,_ = coupled(m,rows,electro(.10),probe,256)
            data.update(fine=dict(metrics(rows),**fine),flags=cold['flags'],raw=dict(metrics(rows),**raw),
                        common=dict(metrics(rows),**extra),spice=spice,cases=len(rows),worst=rows[index]['vin'])
        save(target,data)
    return len(keys)


def boxes(values,radii):
    keep = []
    for k,x in values.items():
        lo = np.array(x)-radii[k]
        for j,y in values.items():
            hi = np.array(y)+radii[j]
            if (hi<=lo).all() and (hi<lo).any():
                break
        else:
            keep.append(k)
    return set(keep)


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
    baseline = d.name.startswith('i-')
    controls = {k:read(d/(k+'.control')) for k in records}
    require(all(x['finish']<=timing['limit_s'] for x in timeline['completed']) and
            all(x['finish']>timing['limit_s'] for x in timeline['late']),'deadline')
    accepted = {(x['name'],x['model']) for x in timeline['completed']}
    from kit13 import digest
    require(all((r['layout'],digest(r['model'])) in accepted for r in records.values()),'late assignment')
    good = {k:x for k,x in controls.items() if 'raw' in x and not x['flags']}
    valid = {k:vector(x['raw' if baseline else 'common'],axes) for k,x in good.items()}
    compared = {k:vector(records[k]['metrics'],axes) for k in run['ranked']}
    radius = {k:np.array([x.get('radius',{}).get(a,0.) for a in axes]) for k,x in good.items()}
    front = boxes(valid,radius)
    point = set(brute(valid,len(axes)))
    adjusted = {k:vector(x['common'],AXES) for k,x in good.items()}
    new = set(brute(adjusted,len(AXES)))
    higher = {k:vector(x['fine'],AXES) for k,x in good.items()}
    refined = set(brute(higher,len(AXES)))
    ac = [x['spice'] for x in controls.values() if 'spice' in x]
    work = [(v.get('mutation') or {}).get('work',{}) for v in ledger.values()]
    moves = [w for w in work if w.get('offsets')]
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
        change = entry.get('mutation') or {}
        if not change.get('work',{}).get('offsets') and not change.get('work',{}).get('replaced'):
            continue
        parent = entry['parent']
        p = next((j for j in good if records[j]['model']==rec['model'] and records[j]['layout']==parent
                  and ledger[parent]['stack']==entry['stack']),None)
        if p:
            pairs.append(dict(parent=p,child=k,method=change['method'],delta={a:x['fine'][a]-good[p]['fine'][a] for a in AXES}))
    result = dict(port_error_A=max(x.get('port_error_A',0.) for x in controls.values()),width_pairs=pairs,**timing,launched=timeline['submitted'],late=len(timeline['late']),
                  layouts=len(ledger),distinct=len({ledger[x['layout']]['copper'] for x in records.values()}),
                  assignments=len(records),valid=len(good),cases=sum(v.get('cases',0) for v in controls.values()),
                  failures=sum('error' in v for v in controls.values()),spice_entries=sum(v['entries'] for v in ac),
                  max_transfer_error=max(x['transfer_error'] for x in ac),max_referred_error=max(x['referred_error'] for x in ac),
                  electrical=len(crosses),cache_hits=hits,swept=swept,
                  offset_layouts=len(moves),offsets=sum(w['offsets'] for w in moves),
                  widened_mm=sum(w['widened_mm'] for w in moves),
                  rerouted=sum(bool(w.get('replaced')) for w in work),
                  point_front=len(point),point_kept=len(point&refined),published_kept=len(set(run['front'])&refined),
                  response=compare({k:vector(x['common'],['edge_shift_s','duty_span']) for k,x in good.items()},
                                   {k:vector(x['fine'],['edge_shift_s','duty_span']) for k,x in good.items()},
                                   ['edge_shift_s','duty_span']),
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
    jobs = []
    for d in dirs:
        groups = {}
        for k,x in read(d/'joint.json')['records'].items():
            groups.setdefault(x['layout'],[]).append(k)
        jobs.extend((d,keys) for keys in groups.values())
    print(len(jobs),'layouts',flush=True)
    count = 0
    with ProcessPoolExecutor(workers) as pool:
        for j,f in enumerate(as_completed([pool.submit(control,job) for job in jobs]),1):
            count += f.result()
            if j%5==0:
                print(j,count,flush=True)
    for d in dirs:
        r,_ = report(d)
        print(d.name,r['valid'],r['missed'],r['extra'],r['agreement'],flush=True)
