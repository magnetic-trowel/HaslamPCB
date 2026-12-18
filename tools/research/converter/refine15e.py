# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Measure finalist sensitivity independently of the population rankings."""
from pathlib import Path
from time import perf_counter
import sys
from kit13 import read,save
from board15 import file_hash,require,GEOSException
from broad15b import extract,coupled
from adaptive15e import estimate
from board15 import StageBoard


def refine(folder):
    result = read(folder/'result.json')
    records = {}
    for n in sorted(set(result['extrema'].values())):
        r = read(folder/(n+'.json'))
        path = folder/(n+'.kicad_pcb')
        require(file_hash(path)==r['sha'],'stale finalist')
        hot = max(r['rows'],key=lambda x:x['max_C'])
        data = []
        for adaptive,span,gib in [(False,1.5,4),(False,3.,10),(False,2.5,14),
                                  (True,3.5,4),(True,3.5,6),(True,3.5,8)]:
            start = perf_counter()
            entry = dict(adaptive=adaptive,pitch=span,grant_GiB=gib)
            data.append(entry)
            try:
                if not adaptive:
                    mesh = StageBoard(path,r['model']['kind'],span,True,repair_seams=True).mesh
                    entry.update(estimate=estimate(mesh),faces=len(mesh.xyz))
                    if entry['estimate']>gib<<30:
                        entry.update(excluded='workspace')
                        continue
                f = extract(path,r['model'],adaptive=adaptive,span=span,grant=gib<<30,repair_seams=True)
                x = coupled(r['model'],f,hot['vin'],hot['stress'])
                entry.update(history=f['mesh_history'],faces=f['faces'],seconds=perf_counter()-start,
                             **{k:x[k] for k in ('max_C','copper_W','loss_W','efficiency','ripple_V')})
                del f
            except (ArithmeticError,ValueError,RuntimeError,MemoryError,GEOSException) as exc:
                entry['excluded'] = str(exc)[:80]
            print(n,span,gib,entry.get('max_C',entry.get('excluded')),flush=True)
        records[n] = dict(sha=r['sha'],vin=hot['vin'],stress=hot['stress'],results=data)
    save(folder/'refined.json',records)


if __name__=='__main__':
    refine(Path(sys.argv[1]))
