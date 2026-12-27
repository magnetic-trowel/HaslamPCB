# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Evolve stage choices, placement, routing widths, pours and stack together."""
from concurrent.futures import ProcessPoolExecutor
from time import perf_counter
from pathlib import Path
from random import Random
from shutil import copyfile
import csv
import sys
from kit13 import save,read
from catalog13 import require
from stage15 import ASSUMPTIONS,WIDTHS,circuit,ports,synthesize
from board15 import route_board,extract,GEOSException,SubprocessError,file_hash
from switch15 import evaluate,metrics
from search14 import AXES,VIEWS,GUARD,diversify,prune,routing_options


def score(m):
    return tuple(m[k] if k!='headroom_A' else -m[k] for k in AXES)


def witness(partial,known):
    for k,m in known.items():
        if m['efficiency']>partial['efficiency'] and all(
            x+GUARD[a]<y for a,x,y in zip(AXES,score(m),score(partial))):
            return k


def attempt(task):
    out,model,index,gen,seed,parent,known,routing = task
    name = f'b{index:05}'
    path = out/(name+'.kicad_pcb')
    rng = Random(seed)
    width = rng.choice(routing['widths'] or WIDTHS)
    stack = parent['stack'] if parent and rng.random()<.8 else rng.choice(['thin','standard','heavy'])
    use_pour = routing['pours']=='on' or (routing['pours']=='auto' and rng.random()<.65)
    pour = dict(net=rng.choice(['GND','VIN','OUT']),radius=rng.choice([5,7,9,12])) if use_pour else None
    record = dict(name=name,seed=seed,generation=gen,parent=parent and parent['name'],
                  model=model,stack=stack,width=width,pour=pour)
    t = perf_counter()
    try:
        record.update(route_board(path,model,seed,parent,stack,width,pour))
        s = perf_counter()
        f = extract(path,model)
        rows = evaluate(model,f,[1.25])
        screen = metrics(rows)
        skip = witness(screen,known)
        if skip is None:
            rows.extend(evaluate(model,f,[1.]))
        finish = perf_counter()
        record.update(screen=screen,witness=skip,metrics=metrics(rows),rows=rows,
                      R=f['R'].tolist(),L=f['L'].tolist(),faces=f['faces'],
                      route_s=s-t,solve_s=finish-s,field_s=f['field_s'],thermal_s=f['thermal_s'])
        save(out/(name+'.json'),record)
        return {k:v for k,v in record.items() if k not in ('rows','R','L')}
    except (ValueError,ArithmeticError,GEOSException,SubprocessError,MemoryError) as exc:
        save(out/(name+'.failed'),dict(name=name,seed=seed,error=str(exc)[:180],seconds=perf_counter()-t))
        return None


def summarize(pool):
    full = {k:r['metrics'] for k,r in pool.items() if not r['witness']}
    return {v:sorted(prune({k:score(m)[:n] for k,m in full.items()})) for v,n in VIEWS.items()}


def search(spec,out,target=40,workers=3,seed=150015,*,eligible=None,extra_lines=(),packet=None,widths=None,pours='auto'):
    routing = routing_options(widths,pours)
    options = synthesize(spec,eligible,extra_lines)
    require(target>0 and workers>0 and seed>=0,'invalid budget')
    out.mkdir(parents=True,exist_ok=False)
    save(out/'input.json',dict(spec=spec,routing=routing,eligible=eligible,extra_lines=extra_lines,assumptions=ASSUMPTIONS,options=options,seed=seed,target=target))
    if packet:
        save(out/'packet.json',packet)
    start = perf_counter()
    pool,seen,log = {},set(),[]
    rng = Random(seed)
    rng.shuffle(options)
    count = gen = 0
    with ProcessPoolExecutor(workers) as executor:
        while len(pool)<target and count<target*5+12:
            scores = {k:score(v['screen']) for k,v in pool.items()}
            parents = diversify(scores,{k:k for k in scores},min(len(scores),max(4,target//10))) if scores else []
            known = {k:pool[k]['metrics'] for k in summarize(pool)['protection']} if pool else {}
            n = min(max(4,int(target*(.45 if not gen else .25))),max(4,target-len(pool)))
            tasks = []
            for j in range(n):
                i = count+j
                parent = pool[parents[j%len(parents)]] if parents and i%6 else None
                model = options[i%len(options)]
                if parent:
                    model = parent['model']
                    if rng.random()<.3:
                        model = rng.choice([m for m in options if m['kind']==model['kind']])
                tasks.append((out,model,i,gen,seed+i*101,parent,known,routing))
            for r in executor.map(attempt,tasks):
                if r and r['copper'] not in seen:
                    pool[r['name']] = r
                    seen.add(r['copper'])
            count += n
            log.append(dict(generation=gen,attempts=count,unique=len(pool)))
            print(out.name,log[-1],file=sys.stderr,flush=True)
            save(out/'progress.json',dict(names=list(pool),history=log))
            gen += 1
    require(pool,'no resolved layouts')
    fronts = summarize(pool)
    best = max((r for r in pool.values() if not r['witness']),key=lambda r:r['metrics']['efficiency'])
    k = best['name']
    require(file_hash(out/(k+'.kicad_pcb'))==best['sha'],'stale winner')
    copyfile(out/(k+'.kicad_pcb'),out/'efficiency.kicad_pcb')
    save(out/'efficiency.json',dict(**read(out/(k+'.json')),parts=circuit(best['model']),
                                     ports=ports(best['model']['kind']),release=False))
    with (out/'alternatives.csv').open('w',newline='') as stream:
        writer = csv.DictWriter(stream,fieldnames=['board','controller','stack','width',*AXES,'efficiency',*VIEWS])
        writer.writeheader()
        for k,r in pool.items():
            if not r['witness']:
                writer.writerow(dict(board=k,controller=r['model']['card']['mpn'],stack=r['stack'],
                    width=r['width'],**r['metrics'],**{v:k in fronts[v] for v in fronts}))
    report = dict(fronts=fronts,winner=best['name'],metrics=best['metrics'],spec=spec,
                  names=list(pool),attempts=count,history=log,seconds=perf_counter()-start,
                  target_met=len(pool)>=target,pruned=sum(bool(r['witness']) for r in pool.values()),
                  scope='CCM reference stage only. Abstract six-terminal module. Unqualified package, control, cooling and transients.',
                  release=False)
    save(out/'result.json',report)
    return report


if __name__=='__main__':
    from stage15 import SPECS
    for rail,spec in SPECS.items():
        search(spec,Path(sys.argv[1])/rail,int(sys.argv[2]),int(sys.argv[3]))
