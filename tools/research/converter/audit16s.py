# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Rebuild host-local frontiers and measure residual current-weighted necks."""
import sys
from collections import Counter,defaultdict
from itertools import combinations
from math import dist
from pathlib import Path
from joint16 import read,save,parts,require
from board15 import load,Return
from evolve16d import tracks_of,obstacles
from capabilities16r import survey
from stage15 import WIDTHS
from shift16j import open_side
from unified16s import key_of


def burden(ts,currents,loads):
    ends = defaultdict(list)
    for t in ts:
        for p in t[:2]:
            ends[t.net,t.layer,p].append(t.width)
    stats = Counter()
    for t,a in zip(ts,currents,strict=True):
        if t.net not in loads:
            continue
        stats['sections'] += 1
        if a is None:
            stats['unknown'] += 1
            continue
        length = dist(t.a,t.b)
        stats['A2_squares'] += a*a*length/t.width
        side = [ends[t.net,t.layer,p] for p in t[:2]]
        if all(len(w)==2 and max(w)>t.width for w in side):
            stats['neck_A2_squares'] += a*a*length/t.width
            stats['neck_mm'] += length
    return stats


def check(rows):
    def front(mode):
        points = {x['key']:x[mode]['v'] for x in rows if not x[mode]['flags']}
        return {k for k,v in points.items() if not any(q!=v and all(a<=b for a,b in
                zip(q,v,strict=True)) for q in points.values())}
    flips = pairs = 0
    common = [x for x in rows if not x['fast']['flags'] and not x['control']['flags']]
    for x,y in combinations(common,2):
        pairs += 1
        for a,b,c,d in zip(x['fast']['v'],y['fast']['v'],x['control']['v'],y['control']['v'],strict=True):
            flips += int((a>b)!=(c>d) or (a<b)!=(c<d))
    fast,full = front('fast'),front('control')
    return dict(pairs=pairs,flips=flips,hits=len(full&fast),misses=len(full-fast),
                extras=len(fast-full),served=int(bool(full)))


def compare(data,summary,arms_to_compare=('regrow','unified')):
    """Expose regressions without weighting unrelated goals or banning transitions."""
    arms = {}
    for arm in arms_to_compare:
        group = [row for k,row in data.items() if k.endswith('-'+arm)]
        stats = sum((Counter(r['geometry']) for r in group),Counter())
        matched = sum((Counter(r['matched']) for r in group),Counter())
        n = stats['layouts']
        metrics = summary['arms'][arm]
        def per_layout(k):
            return stats[k]/n if n else None
        arms[arm] = dict(hosts=metrics['fits'],volume=metrics['volume'],layouts=n,
            offset_share=per_layout('used_offset'),rotation_share=per_layout('rotated'),
            joint_paths=per_layout('joint_paths'),neck_mm=per_layout('neck_mm'),
            neck_A2_squares=per_layout('neck_A2_squares'),remaining_squares=per_layout('geometric_squares'),
            unknown_fraction=stats['unknown']/stats['sections'] if stats['sections'] else None,
            frontier_errors=matched['misses']+matched['extras'],flips=matched['flips'])
    old,new = arms.values()
    minimize = {'neck_mm','neck_A2_squares','remaining_squares','unknown_fraction','frontier_errors','flips'}
    regressions = [k for k in old if new[k] is None or old[k] is not None and
                   (new[k]>old[k] if k in minimize else new[k]<old[k])]
    return dict(arms=arms,regressions=regressions)


def audit(root):
    runs = read(root/'loaded.json')['runs']
    out = {}
    for name,r in runs.items():
        d = root/name
        j = read(d/'joint.json')
        layouts = survey(d)
        stats = layouts['stats']
        ops = defaultdict(Counter)
        rows = r['events']
        accepted = set()
        matched = Counter()
        for i,h in enumerate(r['hosts']):
            events = [x for x in rows if x['host']==i]
            a = check(events)
            require(a['hits']==h['hits'] and a['pairs']>=max(h['reduced']['pairs']),'independent mismatch')
            accepted.update(h['front'])
            matched.update(check([x for x in events if x['elapsed']<=h['cutoff']]))
        timeline = read(d/'timeline.json')
        ledger = read(d/'ledger.json')
        for row in timeline['completed']:
            for a in row['decision'].get('available',[]):
                ops[a]['offered'] += 1
            op = ops[row['strategy']]
            item = ledger.get(row['name'],{})
            k = key_of(row)
            op['attempts'] += 1
            op['worker_s'] += row['duration']
            op['verified'] += int(k in j['ranked'])
            op['retained'] += int(k in accepted)
            if row['decision']['action']=='edit':
                mutation = item.get('mutation') or {}
                op['realized'] += int(mutation.get('method')==row['strategy'])
                for key in ('iterations','network_solves','local_solves','angles_tested','offset_examined'):
                    op[key] += mutation.get('work',{}).get(key,0)
        for row in timeline['late']:
            ops[row['strategy']]['late'] += 1
        protected = read(d/'policy.json').get('protected',[])
        limit = max(read(d/'input.json')['routing']['widths'] or WIDTHS)
        for layout,info in layouts['layouts'].items():
            rec = j['records'][info['key']]
            route = read(d/(layout+'.route'))
            b = load(d/(layout+'.kicad_pcb'))
            ts = tracks_of(b)
            a = rec['intent']
            stats.update(burden(ts,a['section_A'],a['loads']))
            vs = [(v.x,v.y,v.net) for v in b.vias]
            bus = Return(**route['distribution_bus']) if route.get('distribution_bus') else None
            obs = obstacles(parts(rec['model']),route['pos'],route.get('angles',{}),vs,bus)
            w = Counter()
            open_side(ts,obs,limit,a['loads'],protected,w,dict(zip(ts,a['section_A'],strict=True)),continuous=True)
            stats['free_side_candidates'] += w['offsets']
            stats['free_side_squares'] += w['saved_squares']
        out[name] = dict(operators=ops,geometry=stats,matched=matched,
                         widened=sum(x.get('status')=='candidate' for x in r['changes'].values()),
                         widening_s=r['widen_s'],child_front=sum(k.startswith('shoulder-') for k in accepted))
    save(root/'capabilities.json',out)
    summary = read(root/'summary.json')
    if len(summary['arms'])==1:
        return
    result = (compare(out,summary) if len(summary['arms'])==2 else
              {a:compare(out,summary,(a,'adaptive')) for a in ('regrow','unified')})
    save(root/'regressions.json',result)


if __name__=='__main__':
    audit(Path(sys.argv[1]))
