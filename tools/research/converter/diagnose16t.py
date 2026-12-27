# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent checks on the matched host frontier and physical loss attribution."""
from collections import Counter,defaultdict
from itertools import combinations
from pathlib import Path
from statistics import median
import sys
from joint16 import read,save,require
from audit16s import check
from benchmark16t import ARMS


def losses(row):
    s = row['loss_split']
    parts = s['parts_W']
    total = sum(parts.values())+s['copper_W']+s['host_W']+s['aux_W']
    require(abs(total-row['metrics']['loss_W'])<1e-8,'inconsistent peak loss')
    return dict(copper_W=s['copper_W'],host_W=s['host_W'],controller_W=parts['U1'],
                inductor_W=parts['L1'],diode_W=parts.get('D1',0.),aux_W=s['aux_W'],
                other_W=sum(v for k,v in parts.items() if k not in ('L1','U1','D1')),
                edge_in_controller_W=s['edge_in_U1_W'])


def diagnose(root,arms=ARMS):
    runs = read(root/'loaded.json')['runs']
    result = {}
    cases = defaultdict(dict)
    profiles = read(root/'profile.json')
    for arm in arms:
        matched = Counter()
        breakdown = defaultdict(list)
        leaders = defaultdict(list)
        full = Counter()
        temps = Counter()
        checked = 0
        for name,r in runs.items():
            if r['arm']!=arm:
                continue
            rail = r['rail']
            for i,h in enumerate(r['hosts']):
                events = [x for x in r['events'] if x['host']==i]
                full.update(check(events))
                prefix = [x for x in events if x['elapsed']<=h['cutoff']]
                matched.update(check(prefix))
                keep = [x['control'] for x in prefix if not x['control']['flags'] and not x['fast']['flags']]
                require(len(keep)==h['matched_n'],'timing disagreement')
                if not keep:
                    continue
                for row in keep:
                    losses(row)
                    checked += 1
                best = max(keep,key=lambda y:y['metrics']['efficiency'])
                stats = dict(best['metrics'],**losses(best))
                breakdown[rail].append(stats)
                temps[best['loss_split']['hottest']] += 1
                leaders[rail].extend(x['metrics'] for x in keep)
                cases[rail,r['seed'],i][arm] = dict(coverage=h['matched'],**stats)
        profile = [v for k,v in profiles.items() if k.endswith('-'+arm)]
        result[arm] = dict(full=full,matched=matched,placements=checked,hottest=temps,
            timings={m:{k:sum(x[m][k] for x in profile) for k in ('elapsed','extract','screen','control')}
                     for m in ('old','new')},
            extremes={rail:dict(efficiency=max(x['efficiency'] for x in rows),
                noise_V=min(x['noise_V'] for x in rows),max_C=min(x['max_C'] for x in rows))
                for rail,rows in leaders.items()},
            efficient_medians={rail:{k:median(y[k] for y in rows) for k in rows[0]}
                               for rail,rows in breakdown.items()})
    shared = [v for v in cases.values() if len(v)==len(arms)]
    result['common'] = dict(count=len(shared),medians={arm:{k:median(v[arm][k] for v in shared)
        for k in shared[0][arm]} for arm in arms} if shared else {})
    for a,b in combinations(arms,2):
        both = [v for v in cases.values() if a in v and b in v]
        result[a+'_'+b] = dict(both=len(both),wins={arm:sum(v[arm]['coverage']>v[other]['coverage']
                for v in both) for arm,other in ((a,b),(b,a))})
    result['same_host'] = same_host(root,runs)
    save(root/'diagnosis.json',result)


def same_host(root,runs):
    """Compare efficiency and pickup without changing site or external conditions."""
    from math import log
    from attach16r import recommend,group
    from pareto10 import prune
    jobs = read(root/'manifest.json')
    out = {}
    for role,leader in read(root/'leaders.json').items():
        if not role.endswith('-efficiency'):
            continue
        name,i = leader['name'],leader['host']
        r,j = runs[name],jobs[name]
        candidates = {x['key']:x['control']['metrics'] for x in r['events']
                      if x['elapsed']<=r['hosts'][i]['cutoff'] and x['host']==i
                      and not x['control']['flags'] and not x['fast']['flags']}
        values = {k:[-m['efficiency'],log(m['noise_V'])] for k,m in candidates.items()}
        front = sorted(prune(values),key=values.get)
        k = recommend({k:values[k] for k in front})
        row, = group(root/name,[k],j['sites'],[j['hosts'][i]],all_modes=True)['rows']
        require(not row['full']['flags'],'same-host check failed')
        out[role] = dict(name=name,host=i,compromise=k,full=row['full'],
                         curve={key:candidates[key] for key in front})
    return out


if __name__=='__main__':
    diagnose(Path(sys.argv[1]))
