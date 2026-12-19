# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Variable congestion prices for the two-layer converter router."""
from numba import njit
import numpy as np
from queue12e import W,H,PLANE,RING,trapped


@njit(cache=True)
def prices(lines,load,net,width,strength):
    """Price lost width in the current free space, without changing DRC.
    A through hole consumes the corridor on both faces. A competing power
    connection has greater willingness to use that space than a signal.
    """
    out = np.zeros((3,H,W),np.uint8)
    peak = load.max()
    if peak<=0:
        return out
    for x,y,u,v,z,n,w in lines:
        n = int(n)
        if n==net or not load[n]:
            continue
        preferred = width*np.sqrt(load[n]/peak)
        if preferred<=w:
            continue
        dx,dy = u-x,v-y
        norm = dx*dx+dy*dy
        scale = strength*load[n]/(load[n]+load[net])
        for layer in (int(z),2):
            margin = 5 if layer==2 else 3
            radius = preferred*5+margin
            for b in range(max(0,int(min(y,v)-radius)),min(H,int(max(y,v)+radius)+1)):
                for a in range(max(0,int(min(x,u)-radius)),min(W,int(max(x,u)+radius)+1)):
                    t = max(0.,min(1.,((a-x)*dx+(b-y)*dy)/norm)) if norm else 0.
                    d = np.sqrt((a-x-t*dx)**2+(b-y-t*dy)**2)
                    if d>=radius:
                        continue
                    # Local excess squares relative to the target width.
                    attainable = max(w,(d-margin)/5)
                    deficit = (preferred/attainable-1)/(preferred/w-1)
                    penalty = (120 if layer==2 else 24)*scale*deficit
                    out[layer,b,a] = max(out[layer,b,a],min(120,round(penalty)))
    return out


def overlay(policy,namespace):
    import maze10
    strength = (1.,.5,.15,0.)[policy.attempt]
    if not strength:
        return
    extra = None
    def mask(obs,code,width):
        nonlocal extra
        tracks,codes = policy.route_context
        loads = np.zeros(max(codes.values())+1)
        for key,value in policy.reserve_loads.items():
            if key in codes:
                loads[codes[key]] = value
        extra = prices(np.asarray(tracks,float).reshape(-1,7),loads,code,policy.limit,strength)
        if getattr(policy,'quiet',False):
            hot = {codes[k] for k in ('SW','LX','BST1','BST2','BOOT') if k in codes}
            cold = {codes[k] for k in ('FB','COMP','CZ') if k in codes}
            avoid = hot if code in cold else cold if code in hot else set()
            if avoid:
                # Price projected exposure on both faces. Keep the cost soft
                # so a crossing is possible even in a narrow pin channel.
                for x,y,u,v,z,n,w in tracks:
                    if n not in avoid:
                        continue
                    radius = 10+5*(width+w)
                    lo,hi = max(0,int(min(x,u)-radius)),min(W,int(max(x,u)+radius+1))
                    a,b = max(0,int(min(y,v)-radius)),min(H,int(max(y,v)+radius+1))
                    dy,dx = np.ogrid[a:b,lo:hi]
                    t = np.clip(((dx-x)*(u-x)+(dy-y)*(v-y))/max(1,(u-x)**2+(v-y)**2),0,1)
                    d = np.hypot(dx-x-t*(u-x),dy-y-t*(v-y))
                    for face in range(3):
                        price = strength*(28 if face==z or face==2 else 14)
                        view = extra[face,a:b,lo:hi]
                        np.maximum(view,(price*np.maximum(0,1-d/radius)).astype(np.uint8),out=view)
        return maze10.mask(obs,code,width)
    def search(*args):
        return weighted(extra,*args)
    namespace.update(mask=mask,search=search)


# Adapted from buck/queue12e.search. Preserve its tie order and lower bound.
@njit(cache=True)
def weighted(extra,grid,tree,start,via_cost,bend,bounds,stamp,seen,dist,prev,heap):
    # Manhattan lower bound changes by at most 10. Each priority increment
    # fits in the ring, so two active priorities cannot alias. Preserve the
    # original (f, g, vertex) order, including equal-cost bend decisions.
    if min(bend,via_cost)<0 or max(via_cost,29+bend)+120>=RING or stamp<1:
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
                step = via_cost+extra[2,y,x]
                a,b = x,y
            else:
                a,b = x+int(delta==1)-int(delta==-1),y+int(delta==W)-int(delta==-W)
                blocked = grid[z,b,a]
                if blocked==2:
                    continue
                step = 10+blocked*8+z+extra[z,b,a]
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
