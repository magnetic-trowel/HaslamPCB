# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exact bounded-increment A* for the two-layer router."""
import numpy as np
from numba import njit

W,H = 581,481
PLANE = W*H
RING = 512


def workspace():
    # Reuse labels across nets. Zero stamps mark untouched vertices.
    return (np.zeros(2*PLANE,np.int32),np.empty(2*PLANE,np.int32),
            np.empty(2*PLANE,np.int32),np.empty((RING,64),np.int64))


@njit(cache=True)
def trapped(grid,start,target,seen,marker):
    """Prove a single goal unreachable when it is surrounded by a small pocket.

    Walk predecessor edges. A blocked cell cannot be entered laterally, but
    can still be the launch point or be entered by a legal via. Exhausting
    scratch space means unknown, in which case the full forward search runs.
    """
    fifo = np.empty(256,np.int32)
    fifo[0] = target
    seen[target] = marker
    i,end = 0,1
    while i<end:
        p = fifo[i]
        if p==start:
            return False
        i += 1
        z,y,x = p//PLANE,(p%PLANE)//W,p%W
        for delta in (1,-1,W,-W,PLANE*(1-2*z)):
            if abs(delta)==PLANE:
                if grid[2,y,x]:
                    continue
            elif (grid[z,y,x]==2 or (delta==1 and x==W-1) or (delta==-1 and x==0)
                  or (delta==W and y==H-1) or (delta==-W and y==0)):
                continue
            q = p+delta
            if seen[q]!=marker:
                if end==len(fifo):
                    return False
                fifo[end] = q
                seen[q] = marker
                end += 1
    return True


@njit(cache=True)
def search(grid,tree,start,via_cost,bend,bounds,stamp,seen,dist,prev,heap):
    # Manhattan lower bound changes by at most 10. Each priority increment
    # fits in the ring, so two active priorities cannot alias. Preserve the
    # original (f, g, vertex) order, including equal-cost bend decisions.
    if min(bend,via_cost)<0 or max(via_cost,29+bend)>=RING or stamp<1:
        raise ValueError('invalid search bounds')
    xmin,ymin,xmax,ymax = bounds
    if xmin==xmax and ymin==ymax:
        goal = ymin*W+xmin
        if tree[goal] and not tree[goal+PLANE] and trapped(grid,start,goal,seen,-stamp):
            return [start][:0]
    x,y = start%W,(start%PLANE)//W
    priority = 10*(max(0,xmin-x,x-xmax)+max(0,ymin-y,y-ymax))
    counts = np.zeros(RING,np.int32)
    counts[priority%RING] = 1
    heap[priority%RING,0] = start
    active = 1
    seen[start],dist[start],prev[start] = stamp,0,-1
    while active:
        while not counts[priority%RING]:
            priority += 1
        slot = priority%RING
        size = counts[slot]-1
        counts[slot] = size
        active -= 1
        key = heap[slot,0]
        tail = heap[slot,size]
        i = 0
        while 2*i+1<size:
            j = 2*i+1
            if j+1<size and heap[slot,j+1]<heap[slot,j]:
                j += 1
            if tail<=heap[slot,j]:
                break
            heap[slot,i] = heap[slot,j]
            i = j
        heap[slot,i] = tail
        p,cost = key & 1048575,key>>20
        if cost!=dist[p]:
            continue
        if tree[p]:
            out = [p]
            while p!=start:
                p = int(prev[p])
                out.append(p)
            return out
        z = p//PLANE
        y,x = (p%PLANE)//W,p%W
        for delta in (1,-1,W,-W,PLANE*(1-2*z)):
            if ((delta==1 and x==W-1) or (delta==-1 and x==0) or
                (delta==W and y==H-1) or (delta==-W and y==0)):
                continue
            q = p+delta
            if abs(delta)==PLANE:
                if grid[2,y,x]:
                    continue
                step = via_cost
                a,b = x,y
            else:
                a,b = x+int(delta==1)-int(delta==-1),y+int(delta==W)-int(delta==-W)
                blocked = grid[z,b,a]
                if blocked==2:
                    continue
                step = 10+blocked*8+z
                if prev[p]>=0 and p-prev[p]!=delta:
                    step += bend
            g = cost+step
            if seen[q]==stamp and g>=dist[q]:
                continue
            seen[q],dist[q],prev[q] = stamp,g,p
            lower = max(0,xmin-a,a-xmax)+max(0,ymin-b,b-ymax)
            slot = (g+10*lower)%RING
            # Two planes fit in 20 bits. Grow only on unusually broad waves.
            key = (g<<20)|q
            i = int(counts[slot])
            if i==heap.shape[1]:
                bigger = np.empty((RING,i*2),np.int64)
                bigger[:,:i] = heap
                heap = bigger
            counts[slot] += 1
            active += 1
            while i:
                j = (i-1)//2
                if heap[slot,j]<=key:
                    break
                heap[slot,i] = heap[slot,j]
                i = j
            heap[slot,i] = key
    return [start][:0]
