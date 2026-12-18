# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Paired M15b vs M15c fixed-placement trials, including failures."""
from concurrent.futures import ProcessPoolExecutor
from random import Random
from pathlib import Path
from time import perf_counter
import sys
import numpy as np
from scipy.sparse.linalg import splu
from board15 import StageBoard,Dense,emit,place,mutate,recover,GEOSException,SubprocessError
from package15b import parts,BODIES,filter_limits
from place10 import BODY
from pipeline15b import SPECS,synthesize,WIDTHS
from kit13 import save
from catalog13 import require
from route15c import connect
import maze10


def dc(path,m,*,repair_seams=False):
    # Independent sparse mixed DC solve. Unit output current at minimum line.
    d = StageBoard(path,m['kind'],1.5,True,repair_seams=repair_seams)
    f = Dense(d.mesh,0,grant=2<<30)
    b = np.zeros((f.matrix.shape[0],5))
    for j,drive in enumerate(d.drives):
        for a,c in drive:
            i,k = f.names.index(a),f.names.index(c)
            require(f.component[i]==f.component[k],'disconnected')
            b[f.e+i,j] += 1.
            b[f.e+k,j] -= 1.
    mask = np.ones(len(b),bool)
    mask[f.e+f.gauges] = False
    x = np.zeros_like(b)
    x[mask] = splu(f.matrix[mask][:,mask].tocsc()).solve(b[mask])
    require(abs(f.matrix @ x-b).max()<1e-8,'KCL')
    R = b.T @ x
    np.linalg.cholesky(R)
    ratio = m['vo']/min(m['lines'])
    require(ratio>1,'boost corner required')
    # Include pulsed rectifier and return currents, with cross terms.
    def ohms(closed):
        amps = np.array([ratio,1.,ratio,ratio*closed,ratio])
        return float(amps @ R @ amps)
    return 1000*((1-1/ratio)*ohms(0)+ohms(1)/ratio)


def pair(job):
    folder,rail,i,m = job
    seed = 915300+101*i
    rng = Random(seed)
    p = parts(m)
    BODY.update(BODIES)
    pos = place(p,seed)
    width = rng.choice(WIDTHS)
    stack = rng.choice(['standard','heavy','thin'])
    pour = dict(net=rng.choice(['GND','VIN','OUT']),radius=rng.choice([5,7,9,11])) if i%2 else None
    key = rail+str(i)
    row = dict(id=key,rail=rail,seed=seed,kind=m['kind'],stack=stack,width=width,pour=pour)
    maze10.POWER = ('VIN','GND','SW','OUT','LX')
    parent = None
    for mode in (['old','new'] if i%2 else ['new','old']):
        path = folder/(key+mode+'.kicad_pcb')
        state = row[mode] = {}
        t = perf_counter()
        try:
            if mode=='old':
                lines = recover(p,pos,seed,width,[])
                require(lines,'unrouted')
            else:
                lines,info = connect(p,pos,seed,width)
            state['maze_s'] = perf_counter()-t
            emit(path,p,pos,stack,lines,pour)
            state['route_s'] = perf_counter()-t
            if mode=='new':
                parent = dict(pos=pos,**info)
            state['mohm'] = dc(path,m)
        except (ArithmeticError,ValueError,GEOSException,SubprocessError,MemoryError) as e:
            state.setdefault('maze_s',perf_counter()-t)
            state.setdefault('route_s',perf_counter()-t)
            state['failure'] = str(e)[:80]
    if parent:
        changed = mutate(p,pos,seed+1)
        for mode in (['fresh','edit'] if i%2 else ['edit','fresh']):
            t = perf_counter()
            try:
                _,info = connect(p,changed,seed+1,width,parent if mode=='edit' else None)
                row[mode] = dict(seconds=perf_counter()-t,reused=len(info['reused']),passes=info['passes'])
            except ValueError:
                row[mode] = dict(seconds=perf_counter()-t,failure=True)
    save(folder/(key+'.json'),row)
    return key


def tasks(folder,count):
    models = {k:[m for m in synthesize(spec) if not filter_limits(m)] for k,spec in SPECS.items()}
    for i in range(count):
        for k,options in models.items():
            yield folder,k,i,options[i%len(options)]


if __name__=='__main__':
    folder = Path(sys.argv[1])
    folder.mkdir(exist_ok=True,parents=True)
    with ProcessPoolExecutor(int(sys.argv[3])) as pool:
        missing = [job for job in tasks(folder,int(sys.argv[2]))
                   if not (folder/(job[1]+str(job[2])+'.json')).exists()]
        for i,key in enumerate(pool.map(pair,missing)):
            if i%20==0:
                print(i,key,flush=True)
