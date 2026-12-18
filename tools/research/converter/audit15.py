# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Blind saved-copper replay, direct field, all corners, independent rankings."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from pathlib import Path
from time import perf_counter
import csv
from math import isfinite
import sys
from kit13 import read,save,digest
from catalog13 import require
from stage15 import synthesize,circuit,ASSUMPTIONS,operating_cases
from board15 import extract,inspect,copper,file_hash
from switch15 import evaluate
from audit14b import brute,ordering,FIELDS,SIGNS


def revision():
    from run12 import version
    root = Path(__file__).parent
    return digest([version(),ASSUMPTIONS,[(p.name,file_hash(p)) for p in sorted(root.glob('*.py'))]])


def reusable(out,n,stamp):
    dest = out/(n+'.cold')
    if not dest.exists():
        return False
    item = read(dest)
    return item.get('revision')==stamp and item.get('input_sha')==file_hash(out/(n+'.json'))


def population_stamp(out):
    names = read(out/'result.json')['names']
    return digest([revision(),[(n,file_hash(out/(n+'.cold'))) for n in names]])


def replay(job):
    out,n,options = job
    p = out/(n+'.kicad_pcb')
    r = read(out/(n+'.json'))
    m = r['model']
    require(m in options and file_hash(p)==r['sha'] and copper(p)==r['copper'],'stale board or component')
    require(inspect(p,circuit(m),r['stack'])==r['warnings'],'DRC changed')
    start = perf_counter()
    f = extract(p,m,True)
    rows = evaluate(dict(m,lines=m['lines'][::-1]),f,[1.,1.25],True)
    seconds = perf_counter()-start
    require(file_hash(p)==r['sha'],'board changed')
    save(out/(n+'.cold'),dict(revision=revision(),input_sha=file_hash(out/(n+'.json')),rows=rows,seconds=seconds,R=f['R'].tolist(),L=f['L'].tolist(),sha=r['sha']))
    return seconds


def vector(rows):
    return tuple(max(s*r[k] for r in rows) for s,k in zip(SIGNS,FIELDS))


def summarize(out):
    report = read(out/'result.json')
    records = {n:read(out/(n+'.json')) for n in report['names']}
    full,screen,checked,stressed,eff = {},{},{},{},{}
    delta,edits,devices,pours,stacks,modes = (Counter() for _ in range(6))
    elapsed = Counter()
    pairs,ledger = [],[]
    npoints = matched = 0
    widths,layouts,positions = set(),set(),set()
    for n,r in records.items():
        direct = read(out/(n+'.cold'))
        require(direct['sha']==r['sha']==file_hash(out/(n+'.kicad_pcb')),'stale replay')
        truth = {(s['vin'],s['stress'],s.get('current_A',r['model']['io'])):s for s in direct['rows']}
        expected = {(v,t,i) for v,i in operating_cases(r['model']) for t in [1.,1.25]}
        require(set(truth)==expected and len(truth)==len(direct['rows']),'direct coverage')
        npoints += len(truth)
        if r['witness']:
            expected = {k for k in expected if k[1]>1}
        require({(s['vin'],s['stress'],s.get('current_A',r['model']['io'])) for s in r['rows']}==expected and len(r['rows'])==len(expected),
                'search coverage')
        for x in r['rows']:
            y = truth[x['vin'],x['stress'],x.get('current_A',r['model']['io'])]
            require(x['mode']==y['mode'],'mode disagreement')
            for k in (*FIELDS,'efficiency','peak_A','min_A','output_V','copper_W','edge_W'):
                error = abs(x[k]-y[k])
                require(isfinite(error),'nonfinite objective')
                delta[k] = max(delta[k],error)
            matched += 1
        for k in ['R','L']:
            delta[k] = max(delta[k],max(abs(a-b) for row,col in zip(r[k],direct[k]) for a,b in zip(row,col)))
        for x in truth.values():
            modes[x['mode']] += 1
            delta['regulation_V'] = max(delta['regulation_V'],abs(x['output_V']-r['model']['vo']))
            delta['energy_W'] = max(delta['energy_W'],abs(x['residual_W']))
        full[n] = vector(truth.values())
        eff[n] = min(x['efficiency'] for x in truth.values())
        stressed[n] = vector([x for x in truth.values() if x['stress']>1])
        screen[n] = tuple(s*r['screen'][k] for s,k in zip(SIGNS,FIELDS))
        if not r['witness']:
            checked[n] = vector(r['rows'])
        if r['parent']:
            pairs.append((r['parent'],n))
        elapsed.update({k:r[k] for k in ('route_s','field_s','thermal_s','solve_s')})
        elapsed['direct_s'] += direct['seconds']
        edits[r['generation']] += 1
        devices[r['model']['card']['mpn']] += 1
        stacks[r['stack']] += 1
        pour = (r['pour'] or {}).get('net','none')
        pours[pour] += 1
        widths.update(r['widths'])
        layouts.add(r['copper'])
        positions.add(digest(r['pos']))
        line = dict(name=n,parent=r['parent'],generation=r['generation'],seed=r['seed'],
                    device=r['model']['card']['mpn'],fs=r['model']['fs'],H=r['model']['L'],F=r['model']['C'],
                    stack=r['stack'],width_mm=r['width'],pour=pour,area_mm2=r['fills_mm2'],
                    copper=r['copper'],witness=r['witness'],min_efficiency=eff[n],
                    route_s=r['route_s'],search_s=r['solve_s'],direct_s=direct['seconds'])
        for k,s,a,b in zip(FIELDS,SIGNS,screen[n],full[n]):
            line['screen_'+k],line['direct_'+k] = s*a,s*b
        ledger.append(line)
    for n,r in records.items():
        w = r['witness']
        if w:
            require(w in checked and eff[w]>eff[n] and all(x<y for x,y in zip(full[w],full[n])),
                    'invalid pruning certificate')
    fronts = {}
    for size,v in enumerate(['power','thermal','protection'],2):
        exact = set(brute(full,size))
        predicted = set(report['fronts'][v])
        raw = set(brute(screen,size))
        require(exact==predicted,'front mismatch '+v)
        fronts[v] = dict(ids=sorted(exact),count=len(exact),missing=sorted(exact-predicted),
                         extra=sorted(predicted-exact),screen_missed=len(exact-raw),screen_extra=len(raw-exact))
        for line in ledger:
            line[v] = line['name'] in exact
    winner = report['winner']
    require(eff[winner]>=max(eff.values())-1e-11,'wrong recommendation')
    require(len(layouts)>=read(out/'input.json')['target'],'insufficient distinct copper')
    fails = [read(p) for p in out.glob('*.failed')]
    elapsed['failed_s'] = sum(f['seconds'] for f in fails)
    summary = dict(fronts=fronts,designs=len(full),attempts=report['attempts'],unique=len(layouts),
                   placements=len(positions),widths=sorted(widths),pours=pours,stacks=stacks,devices=devices,
                   generations=edits,mutations=len(pairs),modes=modes,winner=winner,metrics=report['metrics'],
                   initial_best=max((eff[n] for n in eff if not records[n]['generation']),default=None),
                   errors=delta,points=npoints,matched=matched,pruned=len(full)-len(checked),
                   times=elapsed,search_wall_s=report['seconds'],
                   rejected=Counter((x['error'] if 'error' in x else x['errors'][-1]) for x in fails),
                   screen_order=ordering(screen,full,combinations(full,2)),
                   matched_order=ordering(screen,stressed,combinations(full,2)),
                   completed_order=ordering(checked,full,combinations(checked,2)),
                   parent_order=ordering(screen,full,pairs))
    with (out/'ledger.csv').open('w',newline='') as stream:
        writer = csv.DictWriter(stream,fieldnames=list(ledger[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(ledger)
    save(out/'audit.json',summary)
    return summary


def audit(out,workers,resume=False):
    data = read(out/'input.json')
    options = synthesize(data['spec'],data.get('eligible'),data.get('extra_lines',[]))
    require(data['assumptions']==ASSUMPTIONS,'assumptions changed')
    names = read(out/'result.json')['names']
    stamp = revision()
    tasks = [(out,n,options) for n in names if not resume or not reusable(out,n,stamp)]
    with ProcessPoolExecutor(workers) as executor:
        for i,t in enumerate(executor.map(replay,tasks)):
            if i%25==0:
                print(out.name,i+1,flush=True)
    return summarize(out)


if __name__=='__main__':
    for root in sys.argv[2:]:
        print(audit(Path(root),int(sys.argv[1]))['errors'],flush=True)
