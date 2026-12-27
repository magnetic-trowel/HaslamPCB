# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Cold mesh and independent full vertical convolution control on exported finalists."""
import sys,time
from pathlib import Path
from operators19n15 import paired,inputs
from haslam.stage import polygon,convergence,population,robust_return
from haslam.excite import evaluate
from haslam.physics.coverage import verified


def verify(path):
    b,fills=inputs(path,path.parent)
    levels=[]
    for h in convergence.SPANS:
        levels.append(polygon.extract(b,fills,h))
        population.save(path.with_suffix(".levels.json"),levels)
    population.save(path.with_suffix(".verified.json"),convergence.interval(levels))
    population.save(path.with_suffix(".paired.json"),paired(path,path.parent))


def edge(paths):
    from compare19n15 import read,promotion
    def solve(tag,h,phase):
        b,fills=data[tag]
        w=tuple(a+h*x for a,x in zip(evaluate.board_window(b),phase*2))
        ev=evaluate.evaluate(str(tag.with_suffix(".kicad_pcb")),signed=True,pitch=h,
                             window=w,cell_pitch=h/2,nsub=2,n_corners=2,fills=fills,log=lambda *_:None)
        assert verified(ev) and ev["total"]["complete"] and not ev["open_cells"] and not ev["dc_open_rails"]
        return population.objectives(ev)
    data={p:inputs(p,p.parent) for p in paths}
    bounds={p:promotion.box(read(p.with_suffix(".axes.json"))) for p in paths}
    phases={p:[solve(p,.24,d)["pickup.peak"] for d in ((0,0),(.5,0),(0,.5),(.5,.5))] for p in paths}
    boxes,extra=robust_return.refine_edges(bounds,phases,solve)
    for p in paths:
        population.save(p.with_suffix(".edge.json"),dict(phases=phases[p],bounds=boxes[p],fine=extra.get(p)))


if __name__=="__main__":
    paths=list(map(Path,sys.argv[2:]))
    if sys.argv[1]=="edge":
        edge(paths)
    else:
        for p in paths:
            verify(p)
