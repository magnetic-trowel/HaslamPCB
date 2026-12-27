# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Recompute four sheet meshes and signed edge pickup at four grid origins."""
import sys
from pathlib import Path
from compare19n6 import evaluate, verified
from operators19n15 import inputs
from haslam.excite.evaluate import board_window
from haslam.stage import polygon, population, convergence


def verify_member(f):
    b,fs=inputs(f,f.parent)
    levels=[polygon.extract(b,fs,h) for h in convergence.SPANS]
    population.save(f.with_suffix('.levels.json'),levels)
    population.save(f.with_suffix('.verified.json'),convergence.interval(levels))
    path=f.with_suffix('.kicad_pcb')
    data=[]
    for dx,dy in ((0,0),(.5,0),(0,.5),(.5,.5)):
        w=tuple(a+.24*x for a,x in zip(board_window(b),(dx,dy,dx,dy)))
        ev=evaluate.evaluate(str(path),signed=True,pitch=.24,window=w,cell_pitch=.12,
                             nsub=2,n_corners=2,fills=fs,log=lambda *_:None)
        if not (verified(ev) and ev['total']['complete'] and not ev['open_cells'] and not ev['dc_open_rails']):
            raise ValueError(f"Invalid field result for {path} at {dx}, {dy}")
        data.append(population.objectives(ev)['pickup.peak'])
    population.save(f.with_suffix('.phases.json'),data)


if __name__=="__main__":
    for name in sys.argv[1:]:
        verify_member(Path(name))
