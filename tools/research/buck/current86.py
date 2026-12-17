# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent current-sensitive remesh followed by the finer thermal solve."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import perf_counter
import json
from bench86 import solve,load,load_mesh,digest,condition


def replay(source,out,r):
    path = source/(r['id']+'.kicad_pcb')
    target = out/(r['id']+'.current')
    if digest(path)!=r['sha256']:
        raise ValueError('changed board')
    if target.exists():
        if json.loads(target.read_text())['sha256']!=r['sha256']:
            raise ValueError('stale result')
        return
    mesh = condition(load_mesh(path,.95))
    outline = load(path).outline[0]
    t = perf_counter()
    screen,other = solve(mesh,outline,True,next_mesh=True)
    prep = perf_counter()-t
    check = solve(other,outline,False)
    target.write_text(json.dumps(dict(check,id=r['id'],sha256=r['sha256'],prep=prep,mark_s=screen['mark_s'],
                                     faces=[len(mesh.xyz),len(other.xyz)]),allow_nan=False))


def study(source,out,workers=3):
    seeds = json.loads((source/'manifest.json').read_text())['seeds']
    errors = {}
    t = perf_counter()
    with ProcessPoolExecutor(workers) as pool:
        jobs = {r['id']:pool.submit(replay,source,out,r) for s in seeds
                for r in json.loads((source/f'{s}.json').read_text())}
        for i,(key,f) in enumerate(jobs.items(),1):
            try:
                f.result()
            except (ValueError,ArithmeticError,RuntimeError) as exc:
                errors[key] = str(exc)[:100]
                print(key,errors[key],flush=True)
            if i%25==0:
                print(i,round(perf_counter()-t),flush=True)
    if errors:
        raise ArithmeticError(errors)


if __name__=='__main__':
    import sys
    study(*map(Path,sys.argv[1:]))
