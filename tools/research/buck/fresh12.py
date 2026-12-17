# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate and solve new research boards. No saved layout or score inputs."""
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict,replace
import json
import sys
from pathlib import Path
from time import perf_counter

from catalog9b import choices,build,records,auxiliary
from evolve10 import digest,inspect,place,recover,render,write
from pour10 import generate,fill
from fab11 import Process
from coupled11 import CARDS
from stress11 import decode,Stage
from adaptfab11 import geometry,Coupled,run_points
from optimize11 import options,envelope,points
from design12 import DOCS,FILES


def scenarios():
    path = DOCS/'buck-m11-challenges.json'
    from hashlib import sha256
    if sha256(path.read_bytes().replace(b'\r\n',b'\n')).hexdigest()!=FILES[path.name]:
        raise ValueError('changed challenge set')
    p,cards = decode(json.loads(path.read_text())['stages'][0])
    return [(Process(),[CARDS[0],*cards[:3]]),(p,cards[4:10])]


def synthesize(stage,i):
    # Match the coupled model's validated clock and choke. Extend the discrete output bank.
    ni = 2+2*((i//3)%2)
    d = next(d for d in choices() if d.stage==stage and d.clock==500 and d.choke=='562'
             and d.inputs==ni and d.outputs==2 and d.scale==1+(i%2 if d.integrated else 0)
             and (d.integrated or (d.series,d.shunt,d.sense)==(1000,68,'hot')))
    if not d.integrated:
        d = replace(d,outputs=2+i%3)
    for q in options(d):
        parts = build(q)
        records(parts)
        auxiliary(q,parts)
    return d


def solve(job,reference):
    start = perf_counter()
    rows = []
    path,sha,_,d = job
    for i,(p,cards) in enumerate(scenarios()):
        if reference:
            domain,a = geometry(job,p)
            solver = Coupled(domain,domain.thermal(True,.6),d,a,True)
            batch = run_points(solver,cards)[0]
            del solver,domain,a
        else:
            stage = Stage(job,p,cards[:2])
            batch = dict(points=[r for c in cards for r in stage.solve(c)])
            del stage
        rows.extend((i,r) for r in points({'batch':batch},d,'batch',cards))
    if digest(path)!=sha:
        raise ValueError('board changed')
    results = {q.key:envelope(rows,q) for q in options(d)}
    return dict(seconds=perf_counter()-start,rows=rows,results=results)


def worker(task,*,cache_dir=None):
    out,stage,i,seed = task
    start = perf_counter()
    d = synthesize(stage,i)
    name = f'{stage[0]}{i:03d}'
    path = out/(name+'.kicad_pcb')
    stack = 'standard' if (i//3+i)%2 else 'thin'
    width = (.55,.75,.85,.65)[i%4] if d.integrated else (.65,.8,1.)[(i+i//6)%3]
    half = None if d.integrated else (2.5,3.1,3.6)[(i//2)%3]
    errors = []
    parts = build(d)
    for trial in range(24):
        t = seed+100*i+trial+(1000000 if d.integrated else 0)
        snapshot = {}
        try:
            if d.integrated:
                pos = place(parts,t)
                lines = recover(parts,pos,t,width,errors)
                if not lines:
                    continue
                routes = (pos,*lines)
                path.write_text(render(parts,pos,stack,*lines))
                warnings = inspect(path,parts,stack)
            else:
                routes = generate(d,t,width)
                _,warnings = fill(path,d,routes,half,stack,snapshot=snapshot)
            sha = digest(path)
            data = dict(name=name,seed=t,choice=asdict(d),stack=stack,width=width,half=half,
                        sha=sha,warnings=warnings,route_s=perf_counter()-start,errors=errors)
            if cache_dir is not None:
                from screen12 import save_screen
                return save_screen(out,cache_dir,data,routes,d,snapshot=snapshot)
            job = path,sha,stack,d
            for ref in (bool(i%2),not bool(i%2)):
                data['direct' if ref else 'fast'] = solve(job,ref)
        except (ArithmeticError,ValueError,RuntimeError) as e:
            errors.append([t,type(e).__name__,str(e)[:150]])
            continue
        write(out/(name+'.routes'),routes)
        write(out/(name+'.json'),data)
        print(name,trial,round(perf_counter()-start,2),file=sys.stderr,flush=True)
        return name
    write(out/(name+'.failed'),errors)
    print('FAILED',name,errors[-1],file=sys.stderr,flush=True)
    return None


def generate_run(out,stages,seed=124000,workers=4):
    out.mkdir(parents=True,exist_ok=False)
    tasks = [(out,s,i,seed) for i in range(40) for s in stages if s=='discrete' or i<8]
    start = perf_counter()
    with ProcessPoolExecutor(workers) as pool:
        names = list(pool.map(worker,tasks))
    summary = dict(names=names,seed=seed,workers=workers,wall_s=perf_counter()-start,
                   scenarios=[dict(process=asdict(p),cards=[asdict(c) for c in cs]) for p,cs in scenarios()])
    write(out/'run.json',summary)
    return summary
