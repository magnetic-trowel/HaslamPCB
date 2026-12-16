# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""M8b.3 independent buck board families. Layout coordinates in mm."""
from dataclasses import dataclass,replace
from pathlib import Path
import numpy as np
from geometry7 import PORTS,PADS,PCB,NETS,inspect
from mount5 import geometry

WIDTHS = (.28,.40,.52,.64,.74)


@dataclass(frozen=True)
class Board:
    sites: dict
    traces: tuple
    widths: tuple

    def render(self):
        lines = [PCB.read_text().split('  (gr_rect')[0],
            '  (gr_rect (start -3 -4) (end 15 12) (stroke (width 0.05) (type default)) (fill none) (layer "Edge.Cuts"))']
        for ref,(x,y,dx,dy) in self.sites.items():
            lines += [f'  (footprint "Control" (layer "F.Cu") (at {x} {y})',
                      f'    (property "Reference" "{ref}" (at 0 -1) (layer "F.SilkS") (hide yes) (effects (font (size 0.6 0.6) (thickness 0.1))))']
            for i,net in enumerate(PADS[ref][2]):
                lines.append(f'    (pad "{i+1}" smd rect (at {i*dx} {i*dy}) (size 0.8 0.8) (layers "F.Cu") (net {net} "{NETS[net]}"))')
            lines.append('  )')
        for (a,b,net),w in zip(self.traces,self.widths,strict=True):
            lines.append(f'  (segment (start {a[0]} {a[1]}) (end {b[0]} {b[1]}) (width {w}) (layer "F.Cu") (net {net}))')
        return '\n'.join(lines+[')',''])

    def area(self):
        from shapely import union_all
        from shapely.geometry import box,LineString
        shapes = []
        for ref,(x,y,dx,dy) in self.sites.items():
            for i in range(len(PADS[ref][2])):
                a,b = x+i*dx,y+i*dy
                shapes.append(box(a-.4,b-.4,a+.4,b+.4))
        return union_all(shapes+[LineString([a,b]).buffer(w/2)
                         for (a,b,_),w in zip(self.traces,self.widths)]).area


def family(seed):
    rng = np.random.default_rng(83000+seed)
    sign = (-1,1)[seed%2]
    # Leave room for a 1.5 mm inductor and three output packages on its side.
    ux = int(rng.integers(18,68))*.1
    if sign<0:
        ux = 12-ux
    sites = {}
    def put(ref,x,y,dx=0,dy=2):
        sites[str(ref)] = (round(float(x),2),round(float(y),2),dx,dy)
    put('U1',ux,2)
    def jitter():
        return int(rng.integers(-3,4))*.1
    # Choose positions with hard spacing and random package assignment.
    def distribute(refs,candidates,y):
        for ref in rng.permutation(refs):
            x = float(rng.choice(candidates))
            put(ref,x,y+jitter())
            candidates = candidates[np.abs(candidates-x)>1.09]
    xs = np.arange(0,121)*.1
    distribute(['J1','C1','C2','C3','C4'],xs[abs(xs-ux)>1.09],2)
    lx = ux+sign*rng.choice([1.2,1.5,1.8,2.1])
    out_y = 6+int(rng.integers(-4,12))*.1
    put('L1',lx,out_y+jitter(),sign*1.5,0)
    start = lx+sign*1.5
    # Spread out the output bank on a separate row. J2 can be on either end.
    end = 13 if sign>0 else -1
    if abs(end-start)<3.6:
        raise ValueError('output space')
    q = np.sort(rng.uniform(0,abs(end-start)-3.6,3))
    for ref,x in zip(rng.permutation(['J2','C6','C7']),start+sign*(q+np.arange(1,4)*1.2)):
        put(ref,x,out_y+jitter())
    y = -1.5+int(rng.integers(-5,8))*.1
    put('J3',rng.integers(-1,4),y,0,1)
    put('J4',rng.integers(9,14),y+jitter(),0,1)
    traces = []
    def pin(ref,i):
        x,y,dx,dy = sites[ref]
        return round(x+dx*i,2),round(y+dy*i,2)
    def chain(net,pts):
        pts = sorted(pts)
        traces.extend((a,b,net) for a,b in zip(pts,pts[1:]))
        return pts
    top = ['C1','C2','C3','C4','J1','U1']
    bottom = ['C6','C7','J2']
    taps = {}
    if seed//4%2:
        # Rotate one input capacitor into the channel between the rails.
        cap = 'C4'
        x = sites[cap][0]
        if any(abs(sites[r][0]-x)<1.62 for r in top if r!=cap):
            raise ValueError('rotation space')
        put(cap,x-sign,3,2*sign,0)
        for j in (0,1):
            taps[cap,j] = (pin(cap,j)[0],2+j*2)
    chain(1,[taps.get((ref,0),pin(ref,0)) for ref in top])
    g = chain(2,[taps.get((ref,1),pin(ref,1)) for ref in top])
    chain(5,[pin('U1',2),pin('L1',0)])
    chain(3,[pin('L1',1)]+[pin(ref,0) for ref in bottom])
    h = chain(2,[pin(ref,1) for ref in bottom])
    # Route around the outside of both banks.
    side = seed//2%2
    u,v = (g[0],h[0]) if side==0 else (g[-1],h[-1])
    x = (-2.,14.)[side]
    path = [u,(x,u[1]),(x,v[1]),v]
    traces.extend((a,b,2) for a,b in zip(path,path[1:]))
    for i in range(2):
        chain(6+i,[pin('J3',i),pin('J4',i)])
    for (ref,j),a in taps.items():
        traces.append((a,pin(ref,j),1+j))
    widths = tuple(map(float,rng.choice(WIDTHS,19)))+(.4,.4)+(.32,)*len(taps)
    board = Board(sites,tuple(traces),widths)
    # Include edits of both polarities on several nets. Host is fixed within a family.
    edits = []
    for ids in (range(5),range(5,10),[10],range(11,14),range(14,16),range(16,19)):
        i = int(rng.choice(ids))
        w = list(widths)
        w[i] = float(rng.choice([v for v in WIDTHS if abs(v-w[i])>=.2]))
        edits.append(replace(board,widths=tuple(w)))
    return [board]+edits


def load_mesh(path,span=1.4):
    return geometry(path,(),(),span=span,drives=PORTS)[0]
