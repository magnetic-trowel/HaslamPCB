# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Adaptive sweeps on the hashed M10 routing corpus."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import perf_counter
import json
from amr10 import adaptive
from loops10 import sample,geometry,digest,write
from auditloops10 import read

FREQ = [1e5,1e6,1e7,3e7]


def solve(root,k,span=1.,levels=1):
    path = root/(k+'.kicad_pcb')
    kind,i,_ = k.split('-')
    drives = sample(kind,int(i))[3]
    sha = digest(path)
    t = perf_counter()
    mesh,_ = geometry(path,(),(),drives=drives,span=span,inset=.05)
    result = adaptive(mesh,drives,FREQ,band=3e7,levels=levels)
    v = result.field.ports
    z = v.impedance(FREQ)
    seconds = perf_counter()-t
    if sha!=digest(path):
        raise ValueError('board changed')
    return dict(sha=sha,seconds=seconds,history=result.history,status=result.status,
                R=v.R.tolist(),real=z.real.tolist(),imag=z.imag.tolist())


def run(job):
    root,k,span,levels = job
    data = solve(root,k,span,levels)
    write(root/f'{k}.{span:g}.{levels}.amr',data)


if __name__=='__main__':
    import sys
    root = Path(sys.argv[1])
    rows = read(root,20)
    with ProcessPoolExecutor(int(sys.argv[4])) as pool:
        list(pool.map(run,[(root,k,float(sys.argv[2]),int(sys.argv[3])) for k in sorted(rows)]))
