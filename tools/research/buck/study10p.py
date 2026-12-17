# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Paired ground width control across placement, stack and capacitor banks."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import perf_counter
from dataclasses import asdict
from joint10 import solve,Choice
from pour10 import generate,fill
from evolve10 import digest,write


def run(job):
    out,i,pilot,screen_only = job
    start = perf_counter()
    d = Choice('discrete',500,'562',2+2*((i//3)%2),2+i%3,1,1000,68,'hot')
    stack = 'standard' if 6<=i<12 else 'thin'
    width = (.65,.8,1.)[(i//6+i)%3]
    errors = []
    for trial in range(12):
        seed = 8100+100*i+trial
        try:
            routes = generate(d,seed,width)
            pos,t,v = routes
            pair = []
            for j in (i%2,1-i%2):
                half = (2.5,3.6)[j]
                name = f'p{i:02d}-{j}'
                path = out/(name+'.kicad_pcb')
                area,warnings = fill(path,d,routes,half,stack)
                sha = digest(path)
                row = dict(id=name,area=area,warnings=warnings,half=half,sha=sha)
                for fast in ((True,) if screen_only else (i%2==j,i%2!=j)):
                    row['fast' if fast else 'full'] = solve(path,d,fast)
                if pilot:
                    row['pilot'] = solve(path,d,True,legacy=True)
                    row['coarse'] = solve(path,d,True,span=2.)
                if digest(path)!=sha:
                    raise ValueError('board changed')
                pair.append(row)
            result = dict(seed=seed,stack=stack,width=width,pos=pos,choice=asdict(d),vias=len(v),
                          length=sum(abs(a-x)+abs(b-y) for x,y,a,b,*_ in t)/10,
                          errors=errors,pair=sorted(pair,key=lambda r:r['id']),seconds=perf_counter()-start)
            write(out/f'p{i:02d}.json',result)
            print(i,seed,len(errors),flush=True)
            return
        except (ValueError,MemoryError,ArithmeticError,RuntimeError) as e:
            errors.append([seed,str(e)[:160]])
            print(i,seed,errors[-1],flush=True)
    raise RuntimeError(errors)


def study(out,workers=3,pilot=False,axes=(),count=18):
    from trade10 import read,project,prune
    if not 1<=count<=18:
        raise ValueError('unsupported study size')
    if axes:
        project({},axes)
        if pilot:
            raise ValueError('pilot requires the exhaustive audit')
    out.mkdir(exist_ok=True)
    if any(out.iterdir()):
        raise ValueError('use a fresh output directory')
    with ProcessPoolExecutor(workers) as pool:
        list(pool.map(run,[(out,i,pilot,bool(axes)) for i in range(count)]))
    if axes:
        screen = read(out,count,screen_only=True)[0]['fast']
        survivors = prune(project(screen,axes))
        # Share extraction across all surviving component choices on one board.
        refined = {}
        for board in sorted({screen[k]['board'] for k in survivors}):
            path = out/(board+'.kicad_pcb')
            ids = {k for k in survivors if screen[k]['board']==board}
            base = screen[min(ids)]
            if digest(path)!=base['sha']:
                raise ValueError('changed board')
            for row in solve(path,Choice(**base['choice']),False)['rows']:
                d = Choice(**row['choice'])
                key = f'{board}-{d.series}-{d.shunt}'
                if key in ids:
                    refined[key] = dict(screen[key],**row)
        if refined.keys()!=survivors:
            raise ValueError('incomplete verification')
        write(out/'selection.json',dict(axes=axes,verified=refined,exhaustive=False,
                                        front=sorted(prune(project(refined,axes)))))


if __name__=='__main__':
    import sys
    study(Path(sys.argv[1]),pilot='--pilot' in sys.argv,axes=[k for k in sys.argv[2:] if k!='--pilot'])
