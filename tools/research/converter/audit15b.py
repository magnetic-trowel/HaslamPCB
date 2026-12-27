# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full circulation-mode control on every archived package board."""
from concurrent.futures import ProcessPoolExecutor
from time import perf_counter
from pathlib import Path
import sys
from math import isfinite
from audit15 import summarize,revision,reusable,population_stamp
from kit13 import read,save,digest
from stage15 import synthesize,ASSUMPTIONS
from package15b import parts,network,filter_limits
from board15 import inspect,copper,file_hash
from broad15b import field_options,extract,simulate
from catalog13 import require


def replay(task):
    out,n = task
    p = out/(n+'.kicad_pcb')
    r = read(out/(n+'.json'))
    m = r['model']
    data = read(out/'input.json')
    require(data['assumptions']==ASSUMPTIONS and m in data['options'] and
            digest(parts(m))==data['parts_sha'][data['options'].index(m)] and
            r['compensation']==network(m),'stale model')
    require(file_hash(p)==r['sha'] and copper(p)==r['copper'],'stale geometry')
    require(inspect(p,parts(m),r['stack'])==r['warnings'],'DRC changed')
    start = perf_counter()
    f = extract(p,m,True,repair_seams=r.get("repair_seams",False),**field_options(r))
    require(f['modes']==f['cycles'],'incomplete field basis')
    rows = simulate(dict(m,lines=m['lines'][::-1]),f,[1.,1.25],True,retry_transition=True)
    seconds = perf_counter()-start
    require(file_hash(p)==r['sha'],'board changed')
    save(out/(n+'.cold'),dict(revision=revision(),input_sha=file_hash(out/(n+'.json')),rows=rows,seconds=seconds,R=f['R'].tolist(),L=f['L'].tolist(),sha=r['sha']))
    return seconds


def audit(out,workers,resume=False):
    data = read(out/'input.json')
    options = synthesize(data['spec'],data['eligible'],data['extra_lines'])
    if not data.get('negative_controls',True):
        options = [m for m in options if not filter_limits(m)]
    require(all(dict(m,package_model=True) in data['options'] for m in options)
            and len(options)==len(data['options']),'changed candidates')
    names = read(out/'result.json')['names']
    stamp = revision()
    tasks = [(out,n) for n in names if not resume or not reusable(out,n,stamp)]
    with ProcessPoolExecutor(workers) as pool:
        for i,t in enumerate(pool.map(replay,tasks)):
            if i%10==0:
                print(out.name,i+1,flush=True)
    return summarize(out)


def controls(out):
    """Check startup timestep convergence and cold-vs-reduced control predictions."""
    from pipeline15b import diagnostics
    from collections import Counter
    flags,errors,step = Counter(),Counter(),Counter()
    boards = {}
    extra,iterations,residual = [],[],[]
    t = perf_counter()
    for n in read(out/'result.json')['names']:
        b = read(out/(n+'.json'))
        m = b['model']
        direct = read(out/(n+'.cold'))['rows']
        fine = diagnostics(m,direct,refinement=2)
        coarse = diagnostics(m,direct)
        fast = diagnostics(m,b['rows'])
        flags.update(fine['flags'])
        boards[n] = {k:v for k,v in fine.items() if k!='cases'}
        for r in direct:
            extra.append(r['ac_increment_W'])
            iterations.append(r['iterations'])
            residual.append(r['thermal_residual_C'])
        truth = {(x['vin'],x['stress'],x['current_A']):x for x in fine['cases']}
        for d,delta in [(fast,errors),(coarse,step)]:
            for x in d['cases']:
                z = truth[x['vin'],x['stress'],x['current_A']]
                for k in ('peak_A','peak_V','final_V','rise90_s'):
                    a,y = x['startup'][k],z['startup'][k]
                    if None in (a,y):
                        delta['rise_disagreement'] += int(a!=y)
                    else:
                        require(isfinite(a-y),'nonfinite control comparison')
                        delta[k] = max(delta[k],abs(a-y))
                for k in ('crossovers_Hz','phase_deg'):
                    for a,y in zip(x['loop'][k],z['loop'][k],strict=True):
                        require(isfinite(a-y),'nonfinite control comparison')
                        delta[k] = max(delta[k],abs(a-y))
    summary = dict(replay_stamp=population_stamp(out),boards=boards,flags=flags,fast_errors=errors,step_errors=step,seconds=perf_counter()-t,
                   max_residual_C=max(residual),iterations=[min(iterations),max(iterations)],
                   ac_extra_W=[min(extra),max(extra)])
    save(out/'controls.json',summary)
    return summary



def operating_fronts(out):
    from audit14b import brute
    from audit15 import vector
    report = read(out/'result.json')
    controls = read(out/'controls.json')['boards']
    valid = {n:vector(read(out/(n+'.cold'))['rows']) for n,d in controls.items() if not d['flags']}
    direct = {}
    for count,key in enumerate(('power','thermal','protection'),2):
        exact = sorted(brute(valid,count)) if valid else []
        require(report['operating_fronts'][key]==exact,'operating frontier changed '+key)
        direct[key] = exact
    for n,w in report['operating_witness'].items():
        require(w in valid and (n not in valid or all(a<b for a,b in zip(valid[w],valid[n]))),
                'invalid operating witness')
    winner = report['recommendation']
    if valid:
        require(winner and winner['board'] in valid and
                valid[winner['board']][0]<=min(x[0] for x in valid.values())+1e-10,
                'wrong operating recommendation')
    else:
        require(not winner,'no in-domain layout')
    result = dict(fronts=direct,count=len(valid),recovered=report['recovered'],
                  certified_skips=len(report['operating_witness']),recommendation=winner)
    save(out/'operating.json',result)
    return result



if __name__=='__main__':
    for root in sys.argv[2:]:
        folder = Path(root)
        print(audit(folder,int(sys.argv[1]))['errors'])
        print(controls(folder)['fast_errors'])
        print(operating_fronts(folder))
