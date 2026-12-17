# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Blind replay of M10 shortlist against the entire remeshed control."""
import csv
import json
from pathlib import Path
import numpy as np
from audit10 import population,shortlist,guarded
from audit8c import match,skyline
from evolve10 import AXES,STAGES,Choice,write

FIELDS = ('loss_W','filtered_V','peak_A','wide_V','seconds')


def direction(pairs,rows,k):
    same = big = right = 0
    for a,b in pairs:
        x,y = (rows[i]['reference'][k] for i in (a,b))
        good = (y-x)*(rows[b]['screen'][k]-rows[a]['screen'][k])>0
        same += good
        if abs(y-x)>.01*max(x,y):
            big += 1
            right += good
    return [same,len(pairs),right,big]


def summary(items,out):
    rows = {}
    changes = []
    widths = []
    ledger = []
    for item in items:
        widths.append(tuple(r['id'] for r in item['rows']))
        for r in item['rows']:
            i = r['id']
            a = json.loads((out/(i+'.audit')).read_text())
            if a['sha256']!=r['sha256'] or 'error' in a:
                raise ValueError('bad reference '+i)
            rows[i] = dict(r,reference=a)
            if item['parent']:
                changes.append((item['parent']+i[-2:],i))
            record = {k:v for k,v in r.items() if k!='screen'}
            record.update(parent=item['parent'],generation=item['generation'],seed=item['seed'],
                          circuit=Choice(**item['choice']).key,stack=item['stack'],selected=shortlist(r))
            for key in ('screen','reference'):
                data = rows[i][key]
                record.update({key+'_'+k:data[k] for k in FIELDS})
                record[key+'_failures'] = '|'.join(data['reasons'])
            ledger.append(record)
    def objectives(method,valid):
        return {i:[(r|r[method])[k] for k in AXES] for i,r in rows.items()
                if not valid or not r[method]['reasons']}
    fast,full = objectives('screen',True),objectives('reference',True)
    kept = {i:v for i,v in full.items() if shortlist(rows[i])}
    ids = guarded(list(rows.values()))
    all_ref = objectives('reference',False)
    front = skyline(full)
    for r in ledger:
        r['front'] = r['id'] in front
        r['guarded'] = r['id'] in ids
    stats = dict(n=len(rows),passed=[len(fast),len(full)],selected=sum(map(shortlist,rows.values())),
                 guarded=len(ids),guarded_s=sum(rows[i]['reference']['seconds'] for i in ids),
                 guarded_front=match({i:all_ref[i] for i in ids},all_ref),
                 front=match(fast,full),rescored=match(kept,full),
                 unconditional=match(objectives('screen',False),all_ref),
                 eligible_by_generation=[sum(i[:3]==g for i in full) for g in sorted({i[:3] for i in rows})],
                 falsely_accepted=sorted(fast.keys()-full.keys()),missed=sorted(full.keys()-fast.keys()),
                 family_s=sum(i['seconds'] for i in items),
                 attempts_failed=sum(len(i['errors']) for i in items))
    for k in FIELDS:
        v = np.array([[r[m][k] for r in rows.values()] for m in ('screen','reference')])
        if not np.isfinite(v).all():
            raise ValueError('non-finite '+k)
        if k=='seconds':
            stats[k] = [*v.sum(axis=1),sum(r['reference'][k] for r in rows.values() if shortlist(r))]
            continue
        diff = abs(v[0]-v[1])
        stats[k] = dict(abs=np.percentile(diff,[50,95,100]).tolist(),
                        percent=np.percentile(100*diff/v[1],[50,95,100]).tolist(),
                        widths=direction(widths,rows,k),children=direction(changes,rows,k))
    return ledger,stats


def report(out):
    items = population(out)
    totals = {}
    records = []
    for stage in STAGES:
        entries,totals[stage] = summary([i for i in items if i['choice']['stage']==stage],out)
        records.extend(entries)
    with (out/'buck-m10.csv').open('w',newline='') as stream:
        writer = csv.DictWriter(stream,fieldnames=list(records[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(records)
    write(out/'report.json',totals)


if __name__=='__main__':
    import sys
    report(Path(sys.argv[1]))
