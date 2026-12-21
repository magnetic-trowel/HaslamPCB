# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Keep diverse parent layouts per package. Share one extraction across matching BOMs."""
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from sys import argv
from subprocess import TimeoutExpired
from kit13 import read,save
from study16d import timed
from boards18f import route,drives,field,PARTS
from model18f import profile,screen,score,AXES,prune,require


def work(task):
    path,plans,seed,parent = task
    d = next(iter(plans.values()))['d']
    a = PARTS[d['part']]
    failures = []
    for i in range(3):
        try:
            b = route(path,a,d,seed+i*1000003,parent if not i else None)
            f = field(path,False,drives(a),electrical_only=True)
            records = {k:dict(design=p['d'],metrics=score(p,f['R'],f['L'],b['area_mm2'],b['quality']['neck_mm']))
                       for k,p in plans.items()}
            return dict(board=path.name,layout=b,template=d,choices=records,attempts=failures,
                        seed=seed,faces=f['faces'],R=f['R'].tolist(),L=f['L'].tolist())
        except (ValueError,ArithmeticError,TimeoutExpired) as e:
            failures.append('DRC timeout' if isinstance(e,TimeoutExpired) else str(e))
    return dict(seed=seed,attempts=failures)


def rank(ledger):
    scores = {k+'|'+tag:[x['metrics'][a] for a in AXES]+[x['metrics'].get('inverse_hours',0.)] for k,b in ledger.items()
              for tag,x in b.get('choices',{}).items()}
    return sorted(prune(scores),key=lambda k:(scores[k],k))


def run(raw,out,count,workers,seed):
    s = profile(raw)
    plans,held = screen(s)
    require(count>=len(plans) and workers>0 and seed>=0,'invalid budget')
    out.mkdir(parents=True,exist_ok=False)
    save(out/'input.json',dict(raw=raw,seed=seed,count=count,held=held,screen={p:list(v) for p,v in plans.items()}))
    ledger = {}
    with ProcessPoolExecutor(workers) as pool:
        for start in range(0,count,len(plans)*6):
            parents = {}
            for j,p in enumerate(plans):
                sub = {k:b for k,b in ledger.items() if k.startswith(chr(65+j))}
                parents[p] = list(dict.fromkeys(k.split('|')[0] for k in rank(sub)))
            jobs = []
            for i in range(start,min(start+len(plans)*6,count)):
                n,j = divmod(i,len(plans))
                p = list(plans)[j]
                keys = parents[p]
                parent = ledger[keys[(n//2)%len(keys)]]['layout']['pos'] if keys and n%2 else None
                path = out/f'{chr(65+j)}{n:04d}.kicad_pcb'
                jobs.append((path,plans[p],seed+n,parent))
            for t,b in zip(jobs,pool.map(work,jobs)):
                ledger[t[0].stem] = b
            print(len(ledger),sum('board' in b for b in ledger.values()),flush=True)
    save(out/'ledger.json',ledger)
    front = rank(ledger)
    require(front,'routing exhausted')
    save(out/'summary.json',dict(front=front,release=False))
    return front


if __name__=='__main__':
    out = Path(argv[1])
    _,clock = timed(lambda:run(read(Path('cell18f.json')),out,*map(int,argv[2:])))
    save(out/'clock.json',clock)
