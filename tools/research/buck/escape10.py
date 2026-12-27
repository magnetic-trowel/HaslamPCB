# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Order-preserving package fanout for M9 two-row controller lands."""
from functools import lru_cache
from itertools import pairwise
from haslam.route.escape import fit

# Grid units are 0.1 mm. A virtual via helps keep a pin reachable.
# Through holes are only committed if the subsequent tree changes layer.
TRACE,CLEAR,VIA = 2,2,6


def overlap(a,b):
    return max(a[0]-b[2],a[1]-b[3],b[0]-a[2],b[1]-a[3])<CLEAR-1e-7


def box(x,y,u,v,r):
    return (min(x,u)-r,min(y,v)-r,max(x,u)+r,max(y,v)+r)


@lru_cache(maxsize=64)
def plan(lands,phase):
    """Bounded matching of ordered exits to direct, staggered or spread sites.

    Use pad geometry in the local frame. Preserve opposing row order and
    check each escape against every other land and earlier assignment.
    """
    pads = {}
    for i,x,y,w,h in lands:
        pads[i] = (10*x-5*w,10*y+phase-5*h,10*x+5*w,10*y+phase+5*h)
    result = {}
    for side in (-1,1):
        row = sorted((10*y+phase,i,x*10,w,h) for i,x,y,w,h in lands if side*x>0)
        if len(row)<2:
            raise ValueError('expected two controller rows')
        pitch = min(b[0]-a[0] for a,b in pairwise(row))
        if fit((2*pitch-10*max(p[4] for p in row))/10,TRACE/10,CLEAR/10)<1:
            raise ValueError('pin escape below clearance floor')
        options = {}
        for j,(y,i,x,w,h) in enumerate(row):
            start = (round(x),round(y))
            offset = j-(len(row)-1)/2
            depth = min(j,len(row)-1-j)
            candidates = []
            for step in (pitch,VIA+CLEAR+1):
                yy = round(phase+offset*step)
                bend = round(x+side*(5*w+4+(depth*5 if yy!=start[1] else 0)))
                for extra in (0,9,18):
                    end = bend+side*(4+extra)
                    points = [start,(bend,start[1]),(bend,yy),(end,yy)]
                    segs = [(a,b) for a,b in pairwise(points) if a!=b]
                    shapes = [box(*a,*b,TRACE/2) for a,b in segs]+[box(end,yy,end,yy,VIA/2)]
                    if any(overlap(s,q) for k,q in pads.items() if k!=i for s in shapes):
                        continue
                    candidates.append((abs(end-x)+abs(yy-y),segs,shapes))
            options[i] = sorted(candidates)
        order = sorted(options,key=lambda i:len(options[i]))
        budget = 1024
        def match(k,used):
            nonlocal budget
            if k==len(order):
                return True
            i = order[k]
            for _,segs,shapes in options[i]:
                budget -= 1
                if budget<0:
                    return False
                if not any(overlap(a,b) for a in shapes for b in used):
                    result[i] = tuple(segs)
                    if match(k+1,used+shapes):
                        return True
            return False
        if not match(0,[]):
            raise ValueError('no compatible escape assignment in budget')
    return result


def fanout(part):
    lands = tuple(map(tuple,part['lands']))
    # Perimeter packages with center thermal pads can supply radial exits.
    # Round only the exit to the maze grid. The launch stays on the pad.
    if 'exits' in part:
        side = tuple(r for r in lands if abs(r[1])>1)
        phase = .5 if all(abs(abs(y*10)%1-.5)<1e-6 for _,x,y,_,_ in side) else 0.
        paths = plan(side,phase).copy()
        for i,x,y,w,h in lands:
            if i in paths:
                continue
            if str(i) not in part['exits']:
                continue
            u,v = part['exits'][str(i)]
            paths[i] = (((round(10*x),round(10*y+phase)),(round(10*u),round(10*v+phase))),)
        return phase,paths
    # Align half-pitch rows to the maze grid.
    phase = .5 if all(abs(abs(y*10)%1-.5)<1e-6 for _,x,y,_,_ in lands if x) else 0.
    return phase,plan(lands,phase)
