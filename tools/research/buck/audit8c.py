# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent corner and selection replay. Numerical evidence only."""
import csv
import json
from collections import Counter
from pathlib import Path
import numpy as np
from audit84 import compare,frontier,oracle
from bench8c import LINES,population
from target8c import controls,read,queued
from gate8c import independently,review
from search8c import selected


def envelope(out,rows):
    # Save the selection before reading the independent audit.
    chosen = {r['id'] for r in rows if selected(out,r)}
    table = []
    for r in rows:
        a,b = [read(out,r,k) for k in ('screen','audit')]
        for t in (a,b):
            independently(t)
        target = r['id'] in chosen or queued(b,1.2)
        detail = review(out,r) if target else None
        table.append((r,a,b,detail))
    return chosen,table


def skyline(data,method=oracle):
    if not data:
        return set()
    ids = sorted(data)
    return {ids[i] for i in method([data[k] for k in ids])}


def match(x,y):
    predicted,actual = skyline(x,frontier),skyline(y)
    if skyline(y,frontier)!=actual:
        raise ArithmeticError('independent frontier disagreement')
    return dict(predicted=len(predicted),reference=len(actual),shared=len(predicted&actual),
                missing=sorted(actual-predicted),extra=sorted(predicted-actual))


def wilson(right,n):
    if not n:
        return None
    p,z = right/n,1.95996398454
    radius = z*np.sqrt(p*(1-p)/n+(z/(2*n))**2)
    return [(p+z*z/(2*n)+s*radius)/(1+z*z/n) for s in (-1,1)]


def stats(table,chosen):
    report = dict(total=len(table),selected=len(chosen))
    for name,i in [('screen',1),('audit',2)]:
        report[name] = Counter(row[i]['status'] for row in table)
    ids = {r['id'] for r,_,b,_ in table if b['status']=='feasible'}
    report['rescues'] = sorted(ids-chosen)
    report['status_changes'] = [r['id'] for r,a,b,_ in table if a['status']!=b['status']]
    report['failures'] = {r['id']:[t['reason'] for t in (a,b) if t['status']=='failed']
                          for r,a,b,_ in table if 'failed' in (a['status'],b['status'])}
    report['blockers'] = Counter(k for _,_,b,_ in table for k,v in b.get('ratios',{}).items() if v>1)
    screens = sum(a['seconds'] for _,a,_,_ in table)
    audits = sum(b['seconds'] for _,_,b,_ in table)
    costs = [b['seconds'] for r,_,b,_ in table if r['id'] in chosen]
    report['time'] = dict(screen=screens,audit=audits,selective=screens+sum(costs),
                          faster=sum(a['seconds']<b['seconds'] for _,a,b,_ in table))
    # Direction comparisons use complete pairs. A failed solve blocks a
    # population-wide preservation claim and remains in the ledger.
    pairs = []
    for i in range(0,len(table),2):
        pair = table[i:i+2]
        if len(pair)!=2 or pair[0][0]['seed']!=pair[1][0]['seed']:
            raise ValueError('mispaired population')
        if all('values' in p[j] for p in pair for j in (1,2)):
            pairs.extend(pair)
    x,y = [np.array([p[j]['values'] for p in pairs]) for j in (1,2)]
    report['raw'] = compare(x,y)
    report['raw']['interval95'] = [wilson(*pair) for pair in report['raw']['edits']['signal']]
    report['absolute'] = np.percentile(abs(x-y),[50,95,100],axis=0).tolist()
    report['by_kind'] = {}
    for k in sorted({r['kind'] for r,_,_,_ in pairs}):
        mask = [r['kind']==k for r,_,_,_ in pairs]
        report['by_kind'][k] = compare(x[mask],y[mask])['edits']
    for label,cols in [('buck',slice(4,7)),('seven',slice(0,7))]:
        sets = []
        for i in (1,2):
            values = {}
            for entry in table:
                r,item,detail = entry[0],entry[i],entry[3]
                if item['status']!='feasible':
                    continue
                key = r['id']
                if label=='buck':
                    values[key] = item['values']
                elif detail is None or detail['values'][item['tier']] is None:
                    raise ValueError('missing passive evidence for '+key)
                else:
                    values[key] = detail['values'][item['tier']][cols]
            sets.append(values)
        screen,reference = sets
        report[label] = dict(raw=match(screen,reference),
                             selected=match({k:v for k,v in reference.items() if k in chosen},reference),
                             ids=sorted(skyline(reference)))
    return report


def details(table,chosen):
    results = {}
    extra = 0.
    for r,a,b,d in table:
        if not d:
            continue
        k = r['id']
        last = d['last']
        flags = d['flags']
        # A switching-only verdict never removes a passive warning.
        stable_buck = d['status']=='stable' or (d['status']=='unresolved' and
                        set(flags)<=set(['R','L','pickup','passive solve']))
        cost = sum(v['seconds'] for t,v in d['tiers'].items() if t not in ('screen','audit'))
        cost += sum(d['fields'][t]['seconds'] for t in d['tiers'])
        if k in chosen:
            extra += cost
        values = d['values'][last]
        results[k] = dict(status=d['status'],flags=flags,stable_buck=stable_buck,last=last,
                          final=d['tiers'][last].get('values'),cost=cost,
                          values=values.tolist() if values is not None else None,
                          sequence={t:v['status'] for t,v in d['tiers'].items()},
                          field_errors={t:d['fields'][t]['reason'] for t in d['tiers']
                                        if 'reason' in d['fields'][t]})
    summary = dict(status=Counter(r['status'] for r in results.values()),
                   flags=Counter(f for r in results.values() for f in r['flags']),
                   last=Counter(r['last'] for r in results.values()),extra_seconds=extra)
    for k in ['buck','seven']:
        data = {key:(r['final'] if k=='buck' else r['values']) for key,r in results.items()
                if (r['stable_buck'] if k=='buck' else r['status']=='stable')}
        summary[k] = dict(stable=len(data),ids=sorted(skyline(data)),
                          selected=match({key:v for key,v in data.items() if key in chosen},data))
    return results,summary


def report(source,out,m7):
    chosen,table = envelope(out,population(source))
    summary = stats(table,chosen)
    detail,summary['review'] = details(table,chosen)
    prior = controls(m7)
    control_table = [(r,read(out,r,'screen'),read(out,r,'audit'),review(out,r)) for r in prior]
    ctrl,summary['controls'] = details(control_table,{r['id'] for r in prior})
    summary['controls']['line_pass'] = sum(b['status']=='feasible' for _,_,b,_ in control_table)
    combined = {**detail,**ctrl}
    summary['joint'] = sorted(skyline({k:d['values'] for k,d in combined.items() if d['status']=='stable'}))
    summary['switching'] = sorted(skyline({k:d['final'] for k,d in combined.items() if d['stable_buck']}))
    summary['checks'] = combined
    with (out/'buck-m8c.csv').open('w',newline='') as file:
        w = csv.writer(file,lineterminator='\n')
        w.writerow(['id','sha256','kind','queued','gate','flags','stable_buck','last','joint_front',
                    'switching_front']+[t+'_'+k for t in ('screen','audit','check','deep')
                    for k in ('status','loss_W','ripple_Vpp','peak_C','seconds','R_ohm','L_H','pickup_V')])
        for r,a,b,d in table+control_table:
            key = r['id']
            info = combined.get(key,{})
            line = [key,r['sha256'],r['kind'],int(key in chosen or key in ctrl),
                    info.get('status','screened out'),'|'.join(info.get('flags',[])),
                    int(info.get('stable_buck',False)),info.get('last',''),int(key in summary['joint']),
                    int(key in summary['switching'])]
            for tier in ('screen','audit','check','deep'):
                item = (d['tiers'] if d else {'screen':a,'audit':b}).get(tier,{})
                field = d['fields'].get(tier,{}) if d else {}
                line.extend([item.get('status',''),*item.get('values',['']*3),
                             item.get('seconds',''),*field.get('values',['']*3)])
            w.writerow(line)
    (out/'report.json').write_text(json.dumps(summary,indent=2,allow_nan=False))
    return summary


if __name__=='__main__':
    import sys
    result = report(*map(Path,sys.argv[1:]))
    print(json.dumps({k:v for k,v in result.items() if k!='checks'}))
