# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fresh stress-first generation and direct verification for the M12 intent adapter."""
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from evolve12 import evolve
from fresh12 import worker,scenarios,write
from verify12 import selective
from run12 import read,seal,version


def finish(out,cache,initial,executor,seed_s,seed,workers,verify_margins=False):
    start = perf_counter()
    names = evolve(out,cache,initial,executor)
    evolution_s = perf_counter()-start
    write(out/'generation.json',dict(names=names,evolution_s=evolution_s))
    selective(out,names,executor,verify_margins=verify_margins)
    summary = dict(names=names,seed=seed,workers=workers,seed_s=seed_s,evolution_s=evolution_s,
                   wall_s=seed_s+perf_counter()-start,
                   scenarios=[dict(process=asdict(p),cards=[asdict(c) for c in cs]) for p,cs in scenarios()])
    write(out/'run.json',summary)
    return summary


def generate(out,stages,seed=124000,workers=3,*,verify_margins=False):
    start = perf_counter()
    out.mkdir(parents=True,exist_ok=False)
    # Submit larger capacitor banks first. Keep stable IDs independent of worker count.
    tasks = [(out,s,i,seed) for i in range(40) for s in stages if s=='discrete' or i<8]
    tasks.sort(key=lambda t:(t[1]=='integrated',-(t[2]%3+2*((t[2]//3)%2))))
    with TemporaryDirectory(dir=out) as cache,ProcessPoolExecutor(workers) as executor:
        from kernel12d import warmup
        warmup()
        initial = list(executor.map(partial(worker,cache_dir=Path(cache)),tasks))
        return finish(out,Path(cache),initial,executor,perf_counter()-start,seed,workers,verify_margins)


def benchmark(out):
    replay = read(out/'seeds.json')
    revision = version()
    with ProcessPoolExecutor(4) as pool:
        summary = finish(out,out/'cache',replay['names'],pool,replay['wall_s'],None,4)
    stages = sorted({read(out/(n+'.json'))['choice']['stage'] for n in replay['names']})
    return seal(out,summary,stages,revision,accelerated=True)


if __name__=='__main__':
    import sys
    benchmark(Path(sys.argv[1]))
