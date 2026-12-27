# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent replay, matched controls, extrema and per-board density evidence."""
from itertools import combinations
from collections import Counter
from pathlib import Path
import csv
import sys
from kit13 import read,save,digest
from audit15b import audit,controls
from audit15c import population
from paired15d import compare
from catalog13 import require
from board15 import Return,load,saved_fills
from winners15d import export
from sweep15 import sweep
from bench15 import bench


def direction(predicted,direct,pairs):
    result = Counter()
    for a,b in pairs:
        delta = direct[a]-direct[b]
        result['tie' if not delta else 'same' if (predicted[a]-predicted[b])*delta>0 else 'changed'] += 1
    return result


def details(folder,ledger):
    lookup = {x['name']:x for x in ledger}
    pairs = []
    summary = {}
    transitions = []
    models = set()
    for n,line in lookup.items():
        r = read(folder/(n+'.json'))
        models.add(digest(r['model']))
        if r['parent']:
            pairs.append((r['parent'],n))
        heat = r['density']
        nets = heat['nets']
        direct = read(folder/(n+'.cold'))['rows']
        for x in direct:
            if x.get('transition_unresolved'):
                # Every measurable stress axis already loses strictly to the
                # same eligible witness. Unknown nominal response cannot undo
                # dominance on maxima or minima over a superset of cases.
                report = read(folder/'result.json')
                require(x['stress']==1 and r['witness'] and n in report['operating_witness']
                        and line['flags'],'unsupported nominal transition')
                from audit15 import vector
                from switch15 import metrics
                valid = [case for case in direct if not case.get('transition_unresolved')]
                for key in (r['witness'],report['operating_witness'][n]):
                    better = read(folder/(key+'.cold'))['rows']
                    require(not any(t.get('transition_unresolved') for t in better)
                            and all(a<b for a,b in zip(vector(better),vector(valid)))
                            and metrics(better)['efficiency']>metrics(valid)['efficiency'],
                            'dominance depends on unresolved transition')
                transitions.append(dict(board=n,vin=x['vin'],stress=x['stress'],
                                        witness=report['operating_witness'][n]))
        hot = max(direct,key=lambda x:x['max_C'])
        require((heat['vin'],heat['stress'])==(hot['vin'],hot['stress']),'hot case changed')
        total = sum(v['watts'] for v in nets.values())
        require(abs(total-max(r['rows'],key=lambda x:x['max_C'])['copper_W'])<1.e-9,'power mismatch')
        line.update(hot_vin=heat['vin'],hot_stress=heat['stress'],hot_copper_W=total,
                    full_copper_W=hot['copper_W'],full_U1_C=hot['temperature_C']['U1'],
                    full_L1_C=hot['temperature_C']['L1'],screen_min_efficiency=r['screen']['efficiency'])
        for net,stats in nets.items():
            line[net+'_j50_A_mm2'] = stats['j50']
            line[net+'_W'] = stats['watts']
        if r['pour']:
            path = folder/(n+'.kicad_pcb')
            Return(**r['distribution_bus']).verify(list(saved_fills(path)),load(path).vias)
    for k,a,b in [('efficiency','screen_min_efficiency','min_efficiency'),
                  ('copper','hot_copper_W','full_copper_W')]:
        x,y = [{n:float(line[key]) for n,line in lookup.items()} for key in [a,b]]
        summary[k] = dict(all_pairs=direction(x,y,combinations(lookup,2)),
                          edits=direction(x,y,pairs),max_abs=max(abs(x[n]-y[n]) for n in x))
    return dict(ordering=summary,circuits=len(models),transition_retries=transitions)


def seed_control(base,folder):
    old,new = [read(d/'input.json') for d in (base,folder)]
    for key in ('seed','options','spec','parts_sha','assumptions'):
        require(old[key]==new[key],'unmatched seed control')
    count = min(read(d/'initial.json')['attempts'] for d in (base,folder))
    totals = {}
    for version,d in [('m15c',base),('m15d',folder)]:
        records = []
        seconds = 0.
        for i in range(count):
            name = f'b{i:05}'
            path = d/(name+'.route')
            if path.exists():
                r = read(path)
                require(r['model']==old['options'][i%len(old['options'])] and not r['parent'],
                        'seed control has evolved')
                records.append(r)
                seconds += r['route_s']
            else:
                seconds += read(d/(name+'.failed'))['seconds']
        totals[version] = dict(routed=len(records),worker_route_s=seconds,
            solved=sum((d/(x['name']+'.json')).exists() for x in records))
    return dict(attempts=count,**totals)


def evolution(rows):
    data = {x['name']:x for x in rows}
    pairs = [(data[r['parent']],r) for r in rows if r['parent'] and not r['reinforced']]
    edits = dict(count=len(pairs))
    for field in ['direct_max_C','direct_loss_W','full_U1_C','full_copper_W']:
        edits[field] = dict(lower=sum(float(a[field])>float(b[field]) for a,b in pairs),
                            higher=sum(float(a[field])<float(b[field]) for a,b in pairs))
    return edits


def serial(folder):
    rounds = []
    for i in range(2):
        file = folder/f'paired-{i}.json'
        if not file.exists():
            bench(folder,i)
        row = read(file)
        require(all(x['name'] in read(folder/'result.json')['names'] for x in row['pairs']),'stale timing')
        rounds.append(row)
    elapsed = {k:sum(r['totals'][k] for r in rounds) for k in ['search','direct']}
    return dict(rounds=rounds,seconds=elapsed,speedup=elapsed['direct']/elapsed['search'])


def report(base,root,out,workers):
    folder = root/'crossing'
    require('reinforcement' in read(folder/'result.json'),'incomplete search')
    audit(folder,workers,resume=True)
    from audit15 import population_stamp
    stamp = population_stamp(folder)
    if not (folder/'controls.json').exists() or read(folder/'controls.json').get('replay_stamp')!=stamp:
        controls(folder)
    if not (folder/'sweep.json').exists() or read(folder/'sweep.json').get('replay_stamp')!=stamp:
        sweep(folder,workers,768)
    stats,rows = population(folder)
    extra = details(folder,rows)
    winners = export(folder)
    from render15d import render
    render(folder)
    result = dict(against='05316a2a',seed=read(folder/'input.json')['seed'],evolution=stats,
                  density=extra,paired=compare(base,root/'paired'),winners=winners,
                  seed_control=seed_control(base,folder),edits=evolution(rows),
                  serial=serial(folder),release=False)
    out.mkdir(parents=True,exist_ok=True)
    save(out/'converter-m15d-audit.json',result)
    with (out/'converter-m15d-ledger.csv').open('w',newline='') as stream:
        writer = csv.DictWriter(stream,fieldnames=list(dict.fromkeys(k for row in rows for k in row)),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    save(out/'converter-m15d-pairs.json',[read(root/'paired'/(n+'.json')) for n in read(base/'result.json')['names']])


if __name__=='__main__':
    report(*map(Path,sys.argv[1:4]),int(sys.argv[4]))
