# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Time a full request against either checkout. Run from a clean process per trial."""
from collections import Counter
from pathlib import Path
from time import perf_counter
import json
import sys


def instrument():
    import fresh12, evolve12, pour10, evolve10, accelerate12
    import subprocess
    times = Counter()

    def watch(module, name, label):
        original = getattr(module,name)
        def timed(*a,**kw):
            start = perf_counter()
            try:
                return original(*a,**kw)
            finally:
                times[label+'_s'] += perf_counter()-start
                times[label+'_calls'] += 1
        setattr(module,name,timed)

    for module in (pour10,evolve10,evolve12):
        watch(module,'route','maze')
    for module in (pour10,fresh12):
        watch(module,'place','placement')
    watch(evolve12,'mutate','mutation')
    for module in (fresh12,evolve12):
        watch(module,'fill','fill')
        watch(module,'inspect','inspect')
    watch(subprocess,'run','subprocess')
    watch(fresh12,'synthesize','synthesis')
    # Include retries in the eventual survivor, even failed solver attempts.
    import screen12
    save = screen12.save_screen

    def record(out,cache,data,*args,**kwargs):
        name = save(out,cache,data,*args,**kwargs)
        (out/(name+'.timing')).write_text(json.dumps(dict(times)))
        times.clear()
        return name
    screen12.save_screen = evolve12.save_screen = record


if __name__ in ('__main__','__mp_main__'):
    start = perf_counter()
    source,out = map(Path,sys.argv[1:3])
    sys.path.insert(0,str(source.resolve()))
    instrument()

if __name__=='__main__':
    from design12 import design
    from run12 import read,write
    result = design(read(source/'intent12.json'),detail=True,accelerated=out)
    wall = perf_counter()-start
    run = read(out/'run.json')
    stages = {}
    for phase in ('seed','evolution'):
        total = Counter()
        for n in run['names']:
            if not n:
                raise ValueError('failed candidate')
            row = read(out/(n+'.json'))
            if ('parent' in row)!=(phase=='evolution'):
                continue
            total.update(read(out/(n+'.timing')))
            total.update(route_s=row['route_s'],screen_s=row['fast']['seconds'],
                         retries=len(row['errors']),layouts=1)
            for k in ('fast','direct'):
                if k in row:
                    total.update({a:t for a,t in row[k]['stats'].items() if a.endswith('_s')})
        stages[phase] = dict(total)
    profile = dict(total_s=wall,request_s=result['request_seconds'],seed_s=run['seed_s'],
                   evolution_s=run['evolution_s'],verification_s=read(out/'selection.json')['seconds'],
                   stages=stages,version=read(out/'manifest.json')['solver'])
    write(out/'profile.json',profile)
    write(out/'result.json',result)
    print(profile)
