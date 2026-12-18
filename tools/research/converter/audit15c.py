# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Matched route, local update, same-ceiling copper and full-population audit."""
import csv
import sys
from collections import Counter
from pathlib import Path
from statistics import median
from kit13 import read,save
from catalog13 import require
from compare15c import tasks,dc
from board15 import GEOSException
from route15c import path_mohm
from audit15b import audit,controls,operating_fronts


def repair(folder,count):
    # Separate retry. Do not silently alter historical failure classifications.
    for root,rail,i,m in tasks(folder,count):
        name = rail+str(i)
        row = read(root/(name+'.json'))
        for key in ('old','new'):
            if 'convex corner' not in row[key].get('failure',''):
                continue
            target = root/(name+key+'.retry')
            if not target.exists():
                try:
                    save(target,dict(mohm=dc(root/(name+key+'.kicad_pcb'),m,repair_seams=True)))
                except (GEOSException,ArithmeticError,ValueError,MemoryError) as exc:
                    save(target,dict(failure=str(exc)[:90]))


def paired(folder,rail,count):
    rows = []
    for i in range(count):
        name = rail+str(i)
        r = read(folder/(name+'.json'))
        require(r['id']==name and r['seed']==915300+101*i,'pair alignment')
        for mode in ('old','new'):
            v = r[mode]
            drc = folder/(name+mode+'.drc.json')
            legal = False
            if drc.exists():
                report = read(drc)
                legal = not report['unconnected_items'] and all(
                    x['type']=='lib_footprint_issues' for x in report['violations'])
            v['connected'] = legal
            require(legal or 'mohm' not in v,'invalid paired result')
            retry = folder/(name+mode+'.retry')
            if retry.exists():
                v['repair'] = read(retry)
        rows.append(r)
    common = [r for r in rows if all('mohm' in r[k] for k in ('old','new'))]
    def resistance(v):
        return v.get('mohm',v.get('repair',{}).get('mohm'))
    ratios = [resistance(r['new'])/resistance(r['old']) for r in rows
              if all(resistance(r[k]) is not None for k in ('old','new'))]
    edits = [r for r in rows if 'edit' in r]
    both = [r for r in edits if all('passes' in r[k] for k in ('fresh','edit'))]
    stats = dict(count=len(rows),same_placement_both_dc=len(common),
        after_repair_pairs=len(ratios),after_repair_lower=sum(x<1 for x in ratios),
        after_repair_median_ratio=median(ratios),
        reroute_lower=sum(r['new']['mohm']<r['old']['mohm'] for r in common),
        reroute_median_ratio=median(r['new']['mohm']/r['old']['mohm'] for r in common),
        union_connections=sum(r['old']['connected'] or r['new']['connected'] for r in rows),
        portfolio_s=sum(r['old']['route_s']+(0 if r['old']['connected'] else r['new']['route_s']) for r in rows),
        edits=len(edits),both_edits=len(both),median_kept=median(r['edit']['reused'] for r in both))
    for k in ('old','new'):
        stats[k] = dict(connected=sum(r[k]['connected'] for r in rows),
                        extracted=sum('mohm' in r[k] for r in rows),
                        repaired=sum('mohm' in r[k].get('repair',{}) for r in rows),
                        failures=Counter(r[k]['failure'] for r in rows if 'failure' in r[k]),
                        total_s=sum(r[k]['route_s'] for r in rows),
                        median_s=median(r[k]['route_s'] for r in rows))
    for k in ('fresh','edit'):
        stats[k] = dict(finished=sum('passes' in r[k] for r in edits),
                        total_s=sum(r[k]['seconds'] for r in edits),
                        matched_s=sum(r[k]['seconds'] for r in both),
                        median_s=median(r[k]['seconds'] for r in both))
    return stats,rows


def recover_metal(folder,base,rail,n):
    row = read(folder/(rail+n+'.json'))
    if 'convex corner' not in row.get('failure',''):
        return row
    target = folder/(rail+n+'.retry')
    if not target.exists():
        saved = read(base/rail/(n+'.json'))
        ref = read(base/rail/(n+'.cold'))
        require(ref['sha']==saved['sha'],'wrong parent reference')
        try:
            candidate = dc(folder/(rail+n+'.kicad_pcb'),saved['model'],repair_seams=True)
            save(target,dict(old=path_mohm(saved['model'],ref['R']),new=candidate))
        except (GEOSException,ArithmeticError,ValueError,MemoryError) as exc:
            save(target,dict(error=str(exc)[:90]))
    row['retry'] = read(target)
    return row


def metal(folder,base,rail):
    rows = [recover_metal(folder,base,rail,n) for n in read(base/rail/'result.json')['names']]
    ok = [r for r in rows if 'old' in r]
    combined = ok+[r['retry'] for r in rows if 'new' in r.get('retry',{})]
    return dict(count=len(rows),extracted=len(ok),with_repair=len(combined),
                combined_lower=sum(r['new']<r['old'] for r in combined),
                combined_ratio=median(r['new']/r['old'] for r in combined),
                combined_total_ratio=sum(r['new'] for r in combined)/sum(r['old'] for r in combined),
                largest_ratio=max(r['new']/r['old'] for r in combined),
                failures=Counter(r['failure'] for r in rows if 'failure' in r),
                lower=sum(r['new']<r['old'] for r in ok),
                median_ratio=median(r['new']/r['old'] for r in ok),
                old_mohm=median(r['old'] for r in ok),new_mohm=median(r['new'] for r in ok),
                median_grow_s=median(r['grow_s'] for r in ok)),rows


def previous_leader(base,wide,rail):
    from board15 import file_hash
    from broad15b import extract,simulate
    from pipeline15b import diagnostics
    from switch15 import metrics
    folder = base/rail
    name = read(folder/'result.json')['recommendation']['board']
    path = wide/(rail+name+'.kicad_pcb')
    original = read(folder/(name+'.json'))
    m = original['model']
    row = recover_metal(wide,base,rail,name)
    if 'new' not in row and 'new' not in row.get('retry',{}):
        return dict(name=name,rejected=row['failure'])
    cold = read(folder/(name+'.cold'))
    require(file_hash(folder/(name+'.kicad_pcb'))==original['sha']==cold['sha'],'lost parent')
    field = extract(path,m,True,repair_seams=True)
    rows = simulate(m,field,[1.,1.25],True)
    info = diagnostics(m,rows)
    info.pop('cases')
    return dict(name=name,source=original['sha'],sha=file_hash(path),details=info,
                old=metrics(cold['rows']),new=metrics(rows),old_mohm=path_mohm(m,cold['R']),
                new_mohm=path_mohm(m,field['R']))


def population(folder):
    out = read(folder/'result.json')
    a = audit(folder,1,resume=True)
    from audit15 import population_stamp
    stamp = population_stamp(folder)
    if not (folder/'controls.json').exists() or read(folder/'controls.json').get('replay_stamp')!=stamp:
        controls(folder)
    a['operating'] = operating_fronts(folder)
    if (folder/'sweep.json').exists():
        sweep = read(folder/'sweep.json')
        require(sweep.get('replay_stamp')==stamp,'stale SPICE sweep, rerun sweep15')
        require([x['board'] for x in sweep.pop('rows')]==out['names'],'wrong ngspice population')
        a['spice'] = sweep
    a['reinforcement'] = out['reinforcement']
    a['spec'] = out['spec']
    a['control_and_export_s'] = out['control_and_export_s']
    data = read(folder/'controls.json')
    evidence = data.pop('boards')
    require(set(evidence)==set(out['names']),'stale controls')
    a['controls'] = data
    with (folder/'ledger.csv').open(newline='') as stream:
        rows = list(csv.DictReader(stream))
    reuse = []
    for row in rows:
        n = row['name']
        b = read(folder/(n+'.json'))
        direct = read(folder/(n+'.cold'))
        row.update(reused=len(b.get('reused',[])),reinforced=b.get('reinforced',False),
                   path_mohm=path_mohm(b['model'],b['R']),
                   direct_mohm=path_mohm(b['model'],direct['R']),
                   flags=' | '.join(evidence[n]['flags']))
        if b['parent'] and not row['reinforced']:
            reuse.append(row['reused'])
        row.update({'operating_'+k:n in v for k,v in a['operating']['fronts'].items()})
    a['retained'] = dict(edits=len(reuse),nonzero=sum(bool(x) for x in reuse),median=median(reuse))
    a['path_delta_mohm'] = max(abs(r['path_mohm']-r['direct_mohm']) for r in rows)
    return a,rows


def report(base,run,pairs,wide,out,count):
    result = dict(against='9977f3f9',seed=151507,pair_seed=915300,rails={},release=False)
    ledger = []
    for k in ('boost','crossing'):
        stats,designs = population(run/k)
        comparison,paired_rows = paired(pairs,k,count)
        growth,metal_rows = metal(wide,base,k)
        result['rails'][k] = dict(evolution=stats,fixed=comparison,reinforcement=growth,
                                  previous_leader=previous_leader(base,wide,k))
        ledger.extend(dict(rail=k,**r) for r in designs)
        with (out/('converter-m15c-'+k+'-trials.jsonl')).open('w',encoding='utf-8') as stream:
            import json
            for group,items in [('placement',paired_rows),('reinforcement',metal_rows)]:
                for trial in items:
                    print(json.dumps(dict(group=group,**trial),allow_nan=False),file=stream)
    save(out/'converter-m15c-audit.json',result)
    with (out/'converter-m15c-ledger.csv').open('w',newline='') as stream:
        writer = csv.DictWriter(stream,fieldnames=list(ledger[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(ledger)


if __name__=='__main__':
    base,run,pairs,wide,out = map(Path,sys.argv[1:6])
    count = int(sys.argv[6])
    out.mkdir(parents=True,exist_ok=True)
    repair(pairs,count)
    report(base,run,pairs,wide,out,count)
