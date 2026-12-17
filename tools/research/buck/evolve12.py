# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Choose diverse survivors from stressed measurements and mutate their actual routes."""
from time import perf_counter
from dataclasses import asdict
from catalog9b import Choice,build
from fresh12 import inspect,render,recover,fill,write,digest
from place10 import mutate
from pour10 import route,corridor
from pareto10 import diversify
from screen12 import save_screen
from run12 import read
from design12 import AXES


def parents(pool,used):
    chosen = []
    for stage,count in [('discrete',4),('integrated',2)]:
        scores = {}
        for name,data in pool.items():
            if name in used or data['choice']['stage']!=stage:
                continue
            valid = [r['metrics'] for r in data['fast']['results'].values() if not r['reasons']]
            if valid:
                scores[name] = [valid[0][a] for a in AXES]
        chosen.extend(diversify(scores,{k:k for k in scores},min(len(scores),count)))
    return chosen


def edit(task):
    out,cache,parent,name,index,seed = task
    start = perf_counter()
    info = read(out/(parent+'.json'))
    if digest(out/(parent+'.kicad_pcb'))!=info['sha']:
        raise ValueError('changed parent')
    d = Choice(**info['choice'])
    parts = build(d)
    pos,tracks,vias = read(out/(parent+'.routes'))
    path = out/(name+'.kicad_pcb')
    errors = []
    for i in range(16):
        t = seed+i
        half,width = info['half'],info['width']
        snapshot = {}
        try:
            if index%2==0 and i<10:
                # A moved part invalidates the maze obstacles and all routed nets.
                xy = mutate(parts,pos,t)
                width = round(width+(.08 if t%2 else -.08),3)
                if d.integrated:
                    lines = recover(parts,xy,t,width,errors)
                    if not lines:
                        continue
                else:
                    lines = route(parts,xy,t,width,reserve=bool(t%2),plane=corridor(xy,3.6))
                routes = (xy,*lines)
                kind = 'move'
            elif not d.integrated:
                attempt = i-10 if index%2==0 else i
                half = round(half+(.2 if attempt%2==0 else -.2)*(1+attempt//2),3)
                if not 2.0<=half<=3.6:
                    continue
                routes = (pos,tracks,vias)
                kind = 'pour'
            else:
                # Change a single power net while retaining the other centerlines.
                nets = sorted({r[-2] for r in tracks if r[-1]>.2})
                if not nets:
                    raise ValueError('no adjustable power net')
                net = nets[i%len(nets)]
                change = .05 if i<len(nets) else -.05
                traces = [(*r[:-1],round(r[-1]+change,3)) if r[-2]==net and r[-1]>.2
                          else r for r in tracks]
                routes = (pos,traces,vias)
                kind = 'trace'
            if d.integrated:
                path.write_text(render(parts,routes[0],info['stack'],*routes[1:]))
                warnings = inspect(path,parts,info['stack'])
            else:
                _,warnings = fill(path,d,routes,half,info['stack'],snapshot=snapshot)
            data = dict(name=name,seed=t,parent=parent,edit=kind,choice=asdict(d),
                        stack=info['stack'],width=width,half=half,sha=digest(path),
                        warnings=warnings,route_s=perf_counter()-start,errors=errors)
            return save_screen(out,cache,data,routes,d,snapshot=snapshot)
        except (ArithmeticError,RuntimeError,ValueError) as e:
            errors.append([t,type(e).__name__,str(e)[:140]])
    write(out/(name+'.failed'),errors)
    return None


def evolve(out,cache,initial,executor,seed=126000):
    names = list(initial)
    used = set()
    for generation in range(2):
        pool = {n:read(out/(n+'.json')) for n in names if n}
        selected = parents(pool,used)
        tasks = [(out,cache,p,p[0]+str(100+10*generation+i),i,seed+1000*generation+i*30)
                 for i,p in enumerate(selected)]
        names.extend(executor.map(edit,tasks))
        used.update(selected)
    return names
