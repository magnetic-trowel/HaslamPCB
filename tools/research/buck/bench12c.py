# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay M12b seed geometries. The screen workers receive no archived scores."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import perf_counter
from shutil import copyfile
from dataclasses import asdict
import sys
from catalog9b import Choice
from fresh12 import digest,write,scenarios,synthesize
from run12 import read,check
from screen12 import save_screen


def replay(task):
    out,data = task
    name = data['name']
    return save_screen(out,out/'cache',data,read(out/(name+'.routes')),Choice(**data['choice']))


def seeds(source,out):
    started = perf_counter()
    out.mkdir(parents=True)
    (out/'cache').mkdir()
    m = read(source/'manifest.json')
    check(source,m,'run.json')
    run = read(source/'run.json')
    tasks = []
    for name in run['names']:
        for ext in ('.json','.routes','.kicad_pcb'):
            check(source,m,name+ext)
            if ext!='.json':
                copyfile(source/(name+ext),out/(name+ext))
        raw = read(source/(name+'.json'))
        data = {k:raw[k] for k in ('name','seed','choice','stack','width','half','sha','warnings')}
        if asdict(synthesize(data['choice']['stage'],int(name[1:])))!=data['choice']:
            raise ValueError('seed population changed')
        tasks.append((out,data))
    with ProcessPoolExecutor(4) as pool:
        names = list(pool.map(replay,tasks))
    write(out/'seeds.json',dict(names=names,source=digest(source/'manifest.json'),wall_s=perf_counter()-started))


if __name__=='__main__':
    seeds(*map(Path,sys.argv[1:]))
