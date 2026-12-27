# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Reserve signal corridors against the switching-edge current paths."""
import numpy as np
from .trunks import Kelvin,halo
from .gridhost import route
from .shoulder import allocate,shoulders


class Protected(Kelvin):
    def __init__(self,*args,aggressors,sensitive,**kw):
        super().__init__(*args,**kw)
        self.aggressors=set(aggressors)
        self.sensitive=set(sensitive)|set(self.landings)

    def prepare(self,board,nets,*args):
        edges=super().prepare(board,nets,*args)
        self.names=list(nets)
        self.watch=[e for e in edges if self.names[e[1]-1] in self.sensitive]
        return edges

    def order(self,edges,rng,priority,grid):
        order=super().order(edges,rng,priority,grid)
        self.noisy=np.zeros_like(self.room)
        self.quiet=np.zeros_like(self.room)
        for _,n,a,b in self.watch:
            count=int(max(abs(a[0]-b[0]),abs(a[1]-b[1])))+1
            xy=np.rint(np.linspace(a[:2],b[:2],count)).astype(int)
            for z in range(len(grid)):
                halo(self.quiet,np.c_[xy,np.full(count,z)],12,8 if z==0 else 3)
        self.mixed=None
        # Give feedback first choice among the non-power branches.
        priority=self.sensitive - self.landings.keys()
        return sorted(order,key=lambda e:0 if e in self.trunks else 1 if self.names[e[1]-1] in priority else 2)

    def price(self,e):
        fee=super().price(e)
        net=self.names[e[1]-1]
        if e in self.trunks and net in self.aggressors:
            return np.maximum(self.quiet,fee)
        if net in self.sensitive:
            if self.mixed is None:
                self.mixed=np.maximum(fee,self.noisy)
            return self.mixed
        return fee

    def claim(self,e,path):
        super().claim(e,path)
        if self.names[e[1]-1] in self.aggressors:
            halo(self.noisy,path,24,62)
            for z in range(len(self.noisy)):
                adjacent=path.copy()
                adjacent[:,2]=z
                halo(self.noisy,adjacent,12,18)
            self.mixed=None


def distribute(board,drive,senses,seed,*,aggressors,sensitive,price,tries):
    plan=Protected(board,drive,senses,aggressors=aggressors,sensitive=sensitive,price=price)
    tr,vs,k=route(plan.board,seed,tries=tries,plane='GND',wire=.16,diam=.46,gap=.16,
                  fanout=True,layers=3,planner=plan)
    lines,width=allocate(plan.board,tr,vs,drive)
    original,physical=plan.reconnect(lines,vs)
    shifted,new=shoulders(plan.board,lines,width,vs,[n for n in drive if n not in aggressors])
    final,_=plan.reconnect(shifted,vs)
    return (final,new),(original,width),physical,k,(plan,shifted,new,vs)


def pours(state,drive,breadth=.65,*,exclude=(),switches=False,store=None):
    """Morphological closing around connected DC branches, clipped by KiCad.

    Exclude private sensing branches before mapping back to physical names.
    Limit the add-on to trunks, preserving original trace and pad continuity.
    """
    import shapely as sh
    from haslam.route.critical_recheck import pad_poly
    plan,lines,widths,vias=state
    bounds=plan.board.outline[0].buffer(-.54)
    for void in exclude:
        bounds=bounds.difference(void)
    paths=sh.linestrings(np.array([t[2:] for t in lines]))
    labels=np.array([t[0] for t in lines])
    layers=np.array([t[1] for t in lines])
    zones=[]
    for net in drive:
        if not switches and net in plan.aggressors:
            continue
        private=[n for n,x in plan.physical.items() if x==net]
        for z in range(len(plan.board.stackup.copper)):
            ix=(labels==net)&(layers==z)
            if not np.any(ix):
                continue
            radius=widths[ix]/2+(breadth[ix] if np.ndim(breadth) else breadth)
            def grow():
                shape=sh.union_all(sh.buffer(paths[ix],radius,quad_segs=3))
                return shape.buffer(.6,quad_segs=3).buffer(-.6,quad_segs=3).intersection(bounds)
            if store is None:
                shape=grow()
            else:
                key=(sh.to_wkb(paths[ix]).tolist(),radius.tobytes(),bounds.wkb)
                shape=sh.from_wkb(store.fetch('polygon',key,lambda:grow().wkb))
            if private:
                ob=list(paths[np.isin(labels,private)&(layers==z)])
                ob.extend(sh.Point(v['x'],v['y']).buffer(.23) for v in vias if v['net'] in private)
                if z==0:
                    ob.extend(pad_poly(f,p) for f in plan.board.footprints for p in f.pads if p.net in private)
                if ob:
                    shape=shape.difference(sh.union_all(ob).buffer(.42,quad_segs=3))
            shape=shape.simplify(.08)
            # A simplified chord may cross the edge of an internal opening.
            # Clip last and leave a small margin for serialization and refill.
            for void in exclude:
                shape=shape.difference(void.buffer(.02))
            for part in sh.get_parts(shape):
                if part.geom_type!='Polygon' or part.area<2.:
                    continue
                zones.append(dict(net=net,layer=plan.board.stackup.copper[-z],
                    outline=list(part.exterior.coords)[:-1],holes=[list(q.coords)[:-1] for q in part.interiors]))
    return zones
