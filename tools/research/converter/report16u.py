# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Separate solver fidelity, policy attainment and measured resource costs."""
from collections import Counter
from pathlib import Path
from statistics import mean
import sys
from joint16 import read,save,require
from unified16s import key_of


def report(root,*,ordered=False):
    result = {}
    pooled = read((root/'ordered' if ordered else root)/'comparison.json')
    rows = [h for r in pooled.values() for h in r['hosts']]
    resources = {}
    for arm in ('regrow','unified','adaptive','fusion'):
        values = [r['resources'][arm] for r in pooled.values()]
        resources[arm] = {k:(max if k=='peak_RSS_MiB' else sum)(r[k] for r in values) for k in values[0]}
    result['resources'] = resources
    for suffix in ('','-equal'):
        policy = {}
        for arm in ('regrow','unified','adaptive','fusion','triple'):
            name = arm+suffix
            candidate = 'fusion'+suffix
            value = lambda row,k:row['hv'][k] or 0.
            shared = [h for h in rows if h['n'][name] and h['n'][candidate]]
            policy[arm] = dict(fits=sum(bool(h['n'][name]) for h in rows),
                coverage=mean(value(h,name) for h in rows),shared=len(shared),
                wins_over_fusion=sum(value(h,name)>value(h,candidate) for h in shared),
                losses_to_fusion=sum(value(h,name)<value(h,candidate) for h in shared),
                unique_vs_fusion=sum(bool(h['n'][name]) and not h['n'][candidate] for h in rows))
        result['equal' if suffix else 'complete'] = policy
    # Full pools exhaust the denominator of the common Monte Carlo reference.
    # Inclusion-exclusion distinguishes equal volume from overlapping volume.
    union = mean(bool(h['n']['fusion'] or h['n']['triple']) for h in rows)
    a,b = (result['complete'][arm]['coverage'] for arm in ('fusion','triple'))
    result['volume'] = dict(union=union,intersection=a+b-union,
                            ratio=a/b if b else None,retained=(a+b-union)/b if b else None)
    stats = Counter()
    for name in pooled:
        d = root/name
        archive = read(d/'joint.json')['records']
        for x in read(d/'timeline.json')['completed']:
            rec = archive.get(key_of(x),{})
            a = x['decision']['action']
            stats[a] += 1
            stats[a+'_s'] += x['duration']
            if a=='assign':
                stats['hits'] += bool(rec.get('cache_hit'))
            elif rec.get('status')=='verified':
                route = read(d/(x['name']+'.route'))
                stats['tempered'] += (route.get('mutation') or {}).get('work',{}).get('tempered',0)
                stats['recovered'] += rec['intent']['section_coverage'].get('recovered',0)
                if x['strategy']=='parts':
                    stats[route['intent']['driver']] += 1
                if a=='edit':
                    stats['verified_edits'] += 1
                    prior = archive[x['decision']['parent_key']]
                    for k in ('loss_W','noise_V','copper_W','max_C'):
                        stats[k] += int(rec['metrics'][k]<prior['metrics'][k])
    result['native'] = stats
    blind = read(root/'blind.json')
    checks = Counter()
    for b in blind.values():
        require(len(b['checks'])==len(b['hosts']),'missing blind checks')
        checks['hosts'] += len(b['hosts'])
        checks['keys'] += len(b['keys'])
        checks.update(sum(map(Counter,b['checks']),Counter()))
        for x in b['rows']:
            checks['placements'] += 1
            checks['switches'] += bool(x['control']['flags'])!=bool(x['fast']['flags'])
    result['blind'] = checks
    save((root/'ordered' if ordered else root)/'attainment.json',result)
    return result


if __name__=='__main__':
    report(Path(sys.argv[1]))
