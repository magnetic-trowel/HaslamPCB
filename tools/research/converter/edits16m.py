# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Randomized local edits against a cold GEOS-clipped fixed-grid solve."""
from pathlib import Path
from time import perf_counter
from tempfile import TemporaryDirectory
import sys
import numpy as np
import shapely as sh
from local16m import Local,retain
from field16l import core
from surface16k import surface,partition
from joint16 import save,require


def experiment(seed=319079,count=256):
    rng = np.random.default_rng(seed)
    h = .4
    bounds = (0.,0.,10.4,8.)
    y,x = np.indices((20,26))
    boxes = sh.box(x*h,y*h,(x+1)*h,(y+1)*h)
    def direct(cu):
        levels = []
        for layer in ('F.Cu','B.Cu'):
            items = []
            for (n,z),g in cu.items():
                if z!=layer:
                    continue
                area = sh.area(sh.intersection(boxes,g))/h**2
                j,i = np.where(area>1.e-12)
                items.append((j,i,np.full(len(j),names.index(n)),area[j,i]))
            levels.append(tuple(map(np.concatenate,zip(*items))))
        grid = names,boxes.shape,levels
        return surface(grid,h,gap,4.1,backend='reverse',adaptive=core(grid,h,gap,4.1,4,True))
    measurements = []
    with TemporaryDirectory() as folder:
        path = Path(folder)/'probe.kicad_pcb'
        for k in range(count):
            gap = rng.uniform(.45,1.5)
            line = sh.LineString([(1.,rng.uniform(1.,7.)),(5.,rng.uniform(1.,7.)),(9.,rng.uniform(1.,7.))])
            pad = sh.Point(line.coords[1]).buffer(.38)
            width = rng.uniform(.14,.66)
            victim = line.buffer(width/2)|pad
            diff = rng.uniform(-.25,.25,2)
            changed = sh.LineString([line.coords[0],np.array(line.coords[1])+diff,line.coords[2]])
            edited = changed.buffer(width*rng.uniform(.3,.8))|sh.Point(changed.coords[1]).buffer(.38)
            src = sh.LineString([(1.,rng.uniform(1.,7.)),(9.,rng.uniform(1.,7.))]).buffer(.45)
            ground = sh.box(.1,.1,10.3,7.9)-src.buffer(.23)
            if k%2:
                ground -= sh.LineString([(2,.1),(rng.uniform(2.,8.),7.4)]).buffer(.18)
            cu = {('FB','F.Cu'):victim,('SW','B.Cu'):src,('GND','B.Cu'):ground}
            grid = partition(cu,h,bounds)
            names = grid[0]
            C = surface(grid,h,gap,4.1,adaptive=core(grid,h,gap,4.1,4,True),capture=retain(path,bounds,h))
            field = Local(path)
            cu['FB','F.Cu'] = edited
            start = perf_counter()
            exact = direct(cu)
            elapsed = perf_counter()-start
            goal = exact[0,2]-C[0,2]
            row = dict(full_s=elapsed,delta_F=goal,levels={})
            error = np.inf
            for halo in (0,1,3,6):
                start = perf_counter()
                approx,n = field.delta([(('FB',0),edited-victim,1.),(('FB',0),victim-edited,-1.)],halo)
                dt = perf_counter()-start
                residual = np.trace(C+approx-exact)
                require(-1.e-24<=residual<=error+1.e-24,'energy did not converge')
                error = residual
                row['levels'][halo] = (approx[0,2],n,dt)
            measurements.append(row)
    result = dict(seed=seed,count=count,full_s=sum(r['full_s'] for r in measurements),levels={})
    for h in (0,1,3,6):
        a,b = np.array([(r['delta_F'],r['levels'][h][0]) for r in measurements]).T
        result['levels'][str(h)] = dict(sign_correct=int(np.sum(a*b>0)),
                max_error_F=float(max(abs(a-b))),median_error_F=float(np.median(abs(a-b))),
                mean_nodes=float(np.mean([r['levels'][h][1] for r in measurements])),
                solve_s=sum(r['levels'][h][2] for r in measurements))
    return result


if __name__=='__main__':
    data = experiment()
    print(data,flush=True)
    save(Path(sys.argv[1])/'edits.json',data)
