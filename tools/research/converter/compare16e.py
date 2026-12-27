# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a hash-checked cross-run frontier and compare matched M16d and M16e budgets."""
from collections import Counter
from pathlib import Path
from statistics import median
import csv
import sys

from compare16d import score,ARMS,DEFAULT,brute,file_hash,require,read,save


def source(old,arm,rail):
    d = old/(arm+'-'+rail)
    ref = old/'registered'/d.name
    return ref if (ref/'audit.json').exists() else d


def archive(paths,rail):
    """Comparable evidence only. Preserve ties with distinct geometry."""
    rows,merged,sets = [],{},{}
    reports = {}
    header = None
    for label,path in paths.items():
        job = read(path/'input.json')
        result = read(path/'joint.json')
        identity = [job['spec'],job['options'],result['axes']]
        if header is None:
            header = identity
        require(header==identity and tuple(result['axes'])==DEFAULT,'incompatible search archive')
        report,truth,_,records,designs,placements = score(path,label,rail,float('inf'))
        for k in ('time_cut_s','early','early_best','source'):
            report.pop(k)
        report.update(unique_designs=len(designs),placements=len(placements))
        reports[label] = report
        sets[label] = set(truth)
        for k,v in truth.items():
            require(k not in merged or merged[k]==v,'ambiguous physical identity')
            merged[k] = v
        ledger = read(path/'ledger.json')
        for r in records:
            x = ledger[r['layout']]
            r.update(strategy=x.get('strategy',label),retry=(x.get('retry') or {}).get('reason',''))
            rows.append(r)
    front = set(brute(merged,4))
    for r in rows:
        r['archive'] = r['key'] in front
    return reports,sets,front,rows,merged


def compare(old,root):
    reports,choices,all_rows = {},[],[]
    for rail in ('boost','crossing'):
        new = root/('portfolio-'+rail)
        dirs = {a:source(old,a,rail) for a in ARMS}
        dirs['portfolio'] = new
        arms,sets,front,rows,values = archive(dirs,rail)
        before = set.union(*(sets[a] for a in ARMS))
        prior = set(brute({k:values[k] for k in before},4))
        after = sets['portfolio']
        fresh = set(brute({k:values[k] for k in after},4))
        prev = dict(wall_s=sum(arms[a]['wall_s'] for a in ARMS),
                    peak_RSS_MiB=max(arms[a]['peak_RSS_MiB'] for a in ARMS),
                    best=min(values[k] for k in prior),front=len(prior),retained=len(front&prior))
        for field in ('attempts','routed','assignments','valid','controls'):
            prev[field] = sum(arms[a][field] for a in ARMS)
        prev['steps'] = median(x['steps'] for x in rows if x['arm'] in ARMS)
        now = arms['portfolio']
        require(now['attempts']==prev['attempts'],'unequal attempt budget')
        require(front==set(brute({k:values[k] for k in prior|fresh},4)),'archive mismatch')
        require(fresh=={r['key'] for r in rows if r['arm']=='portfolio' and r['front']},'missing fresh choice')
        ledger = read(new/'ledger.json')
        events = [read(new/(k+'.route')) for k,x in ledger.items() if 'copper' in x]
        regenerated = [e for e in events if e['strategy'] in ('controller','exchange') and e['style']=='regenerated']
        stats = dict(requested=Counter(x['strategy'] for x in ledger.values()),
                     accepted_routes=Counter(x['requested'] for x in regenerated),
                     controller_angles=Counter(x['mutation']['controller_angle'] for x in regenerated if x['requested']=='controller'),
                     moved_neighbors=sum(bool(set(x['mutation']['moved'])-set(x['mutation']['anchors'])) for x in regenerated),
                     retries=Counter(x['retry']['reason'] for x in ledger.values() if x.get('retry')))
        cutoff = min(prev['wall_s'],now['wall_s'])
        # M16d arms ran serially in this order. Only use saved verified metric vectors.
        def early(labels):
            elapsed = 0.
            found = []
            for a in labels:
                found += [r['loss_W'] for r in rows if r['arm']==a and r['status']=='verified'
                          and elapsed+r['seconds']<=cutoff]
                elapsed += arms[a]['wall_s']
            return min(found,default=None)
        reports[rail] = dict(m16d=prev,m16e=now,strategies=stats,pooled=len(front),
                             new_front=len(fresh),new_contribution=len(front&after),
                             equal_wall_s=cutoff,early_loss_W=[early(ARMS),early(['portfolio'])])
        archived = set()
        for r in reversed(rows):
            if r['archive'] and r['key'] not in archived:
                require(r['front'],'nonfront archive entry')
                file = dirs[r['arm']]/r['board']
                require(file_hash(file)==r['sha'],'changed export')
                archived.add(r['key'])
                choices.append(r)
        all_rows.extend(rows)
    save(root/'frontier.json',dict(axes=DEFAULT,release=False,choices=choices))
    save(root/'comparison.json',reports)
    with (root/'comparison.csv').open('w',newline='') as out:
        w = csv.DictWriter(out,fieldnames=list(dict.fromkeys(k for r in all_rows for k in r)))
        w.writeheader()
        w.writerows(all_rows)
    return reports


if __name__=='__main__':
    compare(*map(Path,sys.argv[1:]))
