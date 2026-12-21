# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Compare matched portfolios per host, including non-fits. Rebuild fronts by enumeration."""
from collections import Counter,defaultdict
from itertools import combinations
from pathlib import Path
import sys
import numpy as np
from attach16r import read,save,require,prune,FIELDS
from flow16x import objectives,EXTRA

AXES = FIELDS+EXTRA
REPORT = AXES+('input_harmonics_A','victim_harmonics_V','efficiency','copper_W')


def brute(v):
    return {k for k,a in v.items() if not any(all(y<=x for x,y in zip(a,b)) and
            any(y<x for x,y in zip(a,b)) for b in v.values())}


def vectors(row,mode):
    return objectives(row[mode],row['cost'])


def metrics(row,mode):
    x = row[mode]
    return dict(x['metrics'],**row['cost'],copper_W=x['loss_split']['copper_W'])


def compare(root):
    count = defaultdict(Counter)
    delta = defaultdict(list)
    errs = defaultdict(list)
    picks = {}
    ledger = []
    seen = set()
    same_limits = defaultdict(list)
    timings = defaultdict(list)
    for p in sorted(root.glob('*-10/frozen.json')):
        d = p.parent
        h = read(d/'holdout.json')
        hosts = h['hosts']
        banks = [dict() for _ in hosts]
        arms = {}
        j = read(p)
        rail = j['rail']
        for v in ('10','11'):
            folder = d.with_name(d.name[:-2]+v)
            info = read(folder/'frozen.json')
            require(info['key']==j['key'] and info['host']==j['host'] and read(folder/'holdout.json')==h,'unmatched')
            arms[v] = info['keys']
            c = count[v]
            c['runs'] += 1
            c['attempts'] += len(info['trials'])
            c['late'] += sum(x['status']=='late' for x in info['trials'])
            c['children'] += len(info['keys'])-1
            c['budget_s'] += info['limit']
            c['wall_s'] += info['clock']['wall_s']
            c['peak_MiB'] = max(c['peak_MiB'],info['clock']['peak_RSS_MiB'])
            for k in arms[v]:
                if k==j['key'] and v=='11':
                    continue
                a = read(folder/(k+'.audit'))
                if 'error' in a:
                    c['failures'] += 1
                    continue
                for x in a['rows']:
                    x.update(cost=a['resources'],folder=folder.name)
                    i = x['host']
                    if x['fast']['flags'] or x['control']['flags'] or x.get('full',{}).get('flags'):
                        count['audit']['flagged'] += 1
                        continue
                    banks[i][k] = x
                    for mode in ('control','full'):
                        if mode not in x:
                            continue
                        m,n = metrics(x,'fast'),metrics(x,mode)
                        errs[mode].append([abs(m[label]-n[label]) for label in REPORT])
                        timings[mode].append([x['fast_s'],x[mode+'_s']])
        for i,bank in enumerate(banks):
            host = hosts[i]
            unique = str(host)
            require(unique not in seen,'repeated held-out host')
            seen.add(unique)
            pool = {k:vectors(x,'control') for k,x in bank.items()}
            fast = {k:vectors(x,'fast') for k,x in bank.items()}
            for n in (2,7,len(AXES)):
                cut = lambda values:{k:([v[0],v[4]] if n==2 else v[:n]) for k,v in values.items()}
                front = brute(cut(pool))
                screen = prune(cut(fast))
                require(front==prune(cut(pool)),'front disagreement')
                count['front'+str(n)].update(dict(reference=len(front),fast=len(screen),hits=len(front&screen)))
            for a,b in combinations(bank,2):
                ref = np.sign(np.subtract(pool[a],pool[b]))
                guess = np.sign(np.subtract(fast[a],fast[b]))
                count['audit']['pairs'] += 1
                count['direction'].update({name:int(u==v) for name,u,v in zip(AXES,ref,guess)})
            record = dict(name=d.name,host=i)
            # Distinguish agreement of reduced and direct rankings from
            # how much of the joint design frontier each policy discovered.
            if all(set(arms[v]) & pool.keys() for v in arms):
                for v in arms:
                    for n in (2,7,12):
                        short = {k:([a[0],a[4]] if n==2 else a[:n]) for k,a in pool.items()}
                        best = brute(short)
                        count[v]['union'+str(n)] += len(best)
                        count[v]['won'+str(n)] += len(best.intersection(arms[v]))
            if j['key'] in bank:
                base = metrics(bank[j['key']],'control')
                for constraints in [('noise_V',),('noise_V','victim_V','harmonics_V')]:
                    eligible = {}
                    for k,x in bank.items():
                        stats = metrics(x,'control')
                        if all(stats[label]<=base[label] for label in constraints):
                            eligible[k] = stats['loss_W']
                    same_limits['constrained_loss_'+'+'.join(constraints)].append([
                        min(eligible[k] for k in arms[v] if k in eligible) for v in ('10','11')])
            for v in arms:
                choices = {k:metrics(bank[k],'control') for k in arms[v] if k in bank}
                c = count[v]
                c['hosts'] += 1
                c['fits'] += int(bool(choices))
                c['edited_fit'] += int(bool(choices.keys()-{j['key']}))
                c['host_designs'] += len(choices)
                c['eligible'] += len(arms[v])
                if not choices:
                    continue
                record[v] = {}
                for label in REPORT:
                    sign = -1 if label in ('efficiency','phase_deg','headroom_A') else 1
                    k = min(choices,key=lambda k:sign*choices[k][label])
                    m = choices[k]
                    record[v][label] = m[label]
                    if label in ('loss_W','noise_V','efficiency','harmonics_V'):
                        tag = rail+'-'+v+'-'+label
                        if tag not in picks or sign*m[label]<sign*picks[tag]['metrics'][label]:
                            picks[tag] = dict(folder=bank[k]['folder'],key=k,host=i,metrics=m,pose=bank[k]['pose'])
                leader = min(choices,key=lambda k:choices[k]['loss_W'])
                record[v+'loss'] = choices[leader]
            if '10' in record and '11' in record:
                for suffix in ('','loss'):
                    for label in REPORT:
                        a,b = (record[v+suffix][label] for v in ('10','11'))
                        delta[('minimum_loss.' if suffix else '')+label].append([a,b])
            ledger.append(record)
    result = dict(count=dict(count),picks=picks,axes=AXES)
    for mode,items in errs.items():
        result[mode] = dict(samples=len(items),max_abs=dict(zip(REPORT,np.max(items,axis=0))),
                            median_s=np.median(timings[mode],axis=0).tolist())
    result['matched'] = {}
    delta.update(same_limits)
    for label,items in delta.items():
        a,b = np.array(items).T
        result['matched'][label] = dict(means=[float(a.mean()),float(b.mean())],
                                     change=float(b.mean()/a.mean()-1) if a.mean() else None,
                                     lower=int((b<a).sum()),higher=int((b>a).sum()),n=len(a))
    save(root/'ledger.json',ledger)
    save(root/'comparison.json',result)
    print(dict(count))


if __name__=='__main__':
    compare(Path(sys.argv[1]))
