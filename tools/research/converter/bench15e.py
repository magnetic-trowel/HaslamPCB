# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Interleaved same-wiring benchmarks for cold starts, search and direct checking."""
from pathlib import Path
import sys
from time import perf_counter
from collections import Counter
from kit13 import read,save
from broad15b import extract,simulate,field_options
from switch15 import metrics
from board15 import file_hash,require


def bench(folder):
    candidates = read(folder/'result.json')['stages']['paired']['added']
    groups = {}
    for name in candidates:
        a = read(folder/(name+'.adaptive'))
        if 'failure' in a or a.get('diagnostic'):
            continue
        r = read(folder/(name+'.json'))
        groups.setdefault(r['spread_mm'],name)
    elapsed = Counter()
    rows = []
    for j,(extent,n) in enumerate(sorted(groups.items())):
        child = read(folder/(n+'.json'))
        parent = read(folder/(child['parent']+'.json'))
        def run(mode):
            r = parent if mode=='baseline' else child
            direct = mode=='direct'
            options = field_options(r)
            if mode=='adaptive':
                options = dict(adaptive=True,span=3.5,grant=4<<30)
            path = folder/(r['name']+'.kicad_pcb')
            require(file_hash(path)==r['sha'],'changed board')
            m = r['model']
            t = perf_counter()
            f = extract(path,m,direct,repair_seams=True,**options)
            mid = perf_counter()
            points = simulate(m,f,[1.25,1.],direct,retry_transition=True)
            result = dict(seconds=perf_counter()-t,extract_s=mid-t,metrics=metrics(points),faces=f['faces'])
            return result
        modes = ['baseline','uniform','adaptive','direct']
        if not j:
            for mode in modes:
                run(mode)
        for i in range(2):
            row = dict(name=n,extent=extent,parent=parent['name'])
            for mode in modes[::1 if (i+j)%2==0 else -1]:
                row[mode] = run(mode)
                elapsed[mode] += row[mode]['seconds']
            rows.append(row)
        print(extent,n,elapsed,flush=True)
    record = dict(seconds=elapsed,rounds=rows)
    save(folder/'serial.json',record)
    return record


if __name__=='__main__':
    bench(Path(sys.argv[1]))
