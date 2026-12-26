# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Extra maze constraints for exceptional pairs on the local switching canvas."""

import numpy as np
import shapely as sh

from haslam.route.critical_recheck import pad_poly
from .integrate import pair_gap
from .gridhost import reserve


class PairMasks:
    def __init__(self,board,nets,grid,holes,pitch,wire,diam,gap,physical):
        self.scale=pitch,wire,diam
        self.fixed={}
        self.targets={}
        layers=[board.stackup.copper[-z] for z in range(len(grid))]
        pads=[(p,pad_poly(f,p)) for f in board.footprints for p in f.pads]
        for net in nets:
            name=physical.get(net,net)
            def required(other,kinds):
                foreign=physical.get(other,other)
                return max(pair_gap(board,name,foreign,l,a,b)
                           for l in layers for a in ("track","via") for b in kinds)
            land={other:required(other,("pad",)) for other in nets}
            needed=max(land.values())>gap
            for other in nets:
                space=required(other,("track","via"))
                if space>gap:
                    needed=True
                    self.targets.setdefault(other,[]).append((net,space))
            if not needed:
                continue
            block=np.zeros_like(grid)
            drill=np.zeros_like(holes)
            x,y=np.ogrid[:holes.shape[0],:holes.shape[1]]
            for p,g in pads:
                space=land[p.net]
                if space<=gap:
                    continue
                for z,l in enumerate(layers):
                    if l in p.layers:
                        block[z][sh.intersects_xy(g.buffer(space+wire/2+.015),x*pitch,y*pitch)]=-1
                drill[sh.intersects_xy(g.buffer(space+diam/2+.01),x*pitch,y*pitch)]=-1
            self.fixed[net]=block,drill
        self.reset()

    def reset(self):
        self.active={n:(a.copy(),b.copy()) for n,(a,b) in self.fixed.items()}

    def claim(self,net,path):
        for target,space in self.targets.get(net,()):
            reserve(*self.active[target],path,-1,*self.scale,space+.01)

    def view(self,grid,holes,net):
        if net not in self.active:
            return grid,holes
        block,drill=self.active[net]
        return np.where(block,-1,grid),np.where(drill,-1,holes)
