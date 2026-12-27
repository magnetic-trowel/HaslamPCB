# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Multilayer grid search for empty rectangular hosts. Units in millimetres."""
import heapq
import math
import random
from collections import defaultdict
import numpy as np
import shapely as sh
from numba import njit
from haslam.route.critical_recheck import pad_poly


@njit(cache=True)
def pathfind(grid,holes,dist,prev,touched,start,end,net,dual_a,dual_b,price=None,power=False):
    nl,nx,ny=grid.shape
    plane=nx*ny
    x,y=start
    u,v=end
    src=x*ny+y
    dist[src]=0
    prev[src]=-1
    touched[0]=src
    count=1
    queue=[(0,0,src)]
    for off in range(plane,nl*plane if dual_a else plane,plane):
        dist[src+off]=0
        prev[src+off]=-1
        touched[count]=src+off
        count+=1
        heapq.heappush(queue,(0,0,src+off))
    goal=-1
    while queue:
        # Abandon a failed priced negotiation before it floods the entire
        # three-layer board. Two-layer local grids need the entire search
        # space because there is no independent power or return plane.
        if price is not None and nl>2 and count>nx*ny//4:
            break
        _,cost,i=heapq.heappop(queue)
        if dist[i]!=cost:
            continue
        z=i//plane
        a,b=i%plane//ny,i%ny
        if a==u and b==v and (z==0 or dual_b):
            goal=i
            break
        for step_id in range(8+nl):
            dx,dy=((1,0),(-1,0),(0,1),(0,-1),(1,1),(-1,-1),(1,-1),(-1,1),(0,0))[min(8,step_id)]
            p,q=a+dx,b+dy
            if p<0 or p>=nx or q<0 or q>=ny:
                continue
            side=z
            if dx==dy==0:
                if holes[a,b] and holes[a,b]!=net:
                    continue
                side=step_id-8
                if side==z:
                    continue
                step=180
            else:
                step=14 if dx*dy else 10
                if prev[i]!=-1 and i-prev[i]!=dx*ny+dy:
                    step+=6
            if grid[side,p,q] and grid[side,p,q]!=net:
                continue
            if price is not None:
                # Signal routes pay for crossing reserved copper. Barrels
                # consume room across every layer of a high-current corridor.
                if side!=z:
                    for layer in range(nl):
                        step+=4*price[layer,p,q]
                else:
                    step+=price[z,p,q]
                    if power and z>1:
                        step+=7
            j=plane*side+p*ny+q
            new=cost+step
            if new>=dist[j]:
                continue
            if dist[j]==100000000:
                touched[count]=j
                count+=1
            dist[j]=new
            prev[j]=i
            X,Y=abs(u-p),abs(v-q)
            estimate=11*max(X,Y)+4*min(X,Y)+(180 if side and not dual_b else 0)
            if price is not None:
                estimate+=(12 if power else 1)*max(X,Y)
            heapq.heappush(queue,(new+estimate,new,j))
    for k in range(count):
        dist[touched[k]]=100000000
    result=[]
    while goal>=0:
        result.append((goal%plane//ny,goal%ny,goal//plane))
        goal=prev[goal]
    if not result:
        return np.empty((0,3),np.int64)
    return np.asarray(result,dtype=np.int64).reshape((-1,3))


@njit(cache=True)
def breakpoints(path):
    """Retain corners and every layer transition, including stacked jumps."""
    ids=np.empty(len(path),np.int64)
    size=0
    for j in range(1,len(path)):
        if j+1<len(path) and path[j,2]==path[j-1,2]:
            if (2*path[j,0]==path[j-1,0]+path[j+1,0] and
                2*path[j,1]==path[j-1,1]+path[j+1,1] and path[j,2]==path[j+1,2]):
                continue
        ids[size]=j
        size+=1
    return ids[:size]


def mark(mat,mask,net):
    old=mat[mask]
    mat[mask]=np.where((old==0)|(old==net),net,-1)


def blocks(board,pitch,wire=.2,via=.6,clearance=.2,layers=2):
    x,y,w,h=board.outline[0].bounds
    if (x,y)!=(0,0) or len(board.stackup.copper)<layers or not board.outline[0].equals(sh.box(x,y,w,h)):
        raise ValueError('requires rectangular host at origin')
    nx,ny=int(w/pitch)+1,int(h/pitch)+1
    grid=np.zeros((layers,nx,ny),np.int32)
    holes=np.zeros((nx,ny),np.int32)
    nets=defaultdict(list)
    xx,yy=np.arange(nx)*pitch,np.arange(ny)*pitch
    for m,edge in [(layer,.61) for layer in grid]+[(holes,.81)]:
        m[(xx<edge)|(xx>w-edge),:]=-1
        m[:,(yy<edge)|(yy>h-edge)]=-1
    for f in board.footprints:
        for pad in f.pads:
            g=pad_poly(f,pad)
            dual=bool(pad.drill)
            # Netless lands still reserve their full copper clearance and
            # drill exclusion. They must never become a shared route tree.
            n=-1
            if pad.net:
                nets[pad.net].append((round(pad.x/pitch),round(pad.y/pitch),dual))
                n=list(nets).index(pad.net)+1
            a,b,c,d=g.bounds
            i,j=slice(*np.searchsorted(xx,[a-.6,c+.6])),slice(*np.searchsorted(yy,[b-.6,d+.6]))
            X,Y=xx[i,None],yy[None,j]
            holes[i,j][sh.intersects_xy(g.buffer(via/2+clearance+.01),X,Y)]=-1
            mask=sh.intersects_xy(g.buffer(wire/2+clearance+.015),X,Y)
            for l in range(layers if dual else 1):
                mark(grid[l,i,j],mask,n)
    for n,pins in enumerate(nets.values(),1):
        for i,(x,y,dual) in enumerate(pins):
            if grid[0,x,y]!=n:
                pts=[(a,b,dual) for a in range(x-1,x+2) for b in range(y-1,y+2) if grid[0,a,b]==n]
                if pts:
                    pins[i]=min(pts,key=lambda p:math.dist(p[:2],(x,y)))
    return grid,holes,nets


@njit(cache=True)
def reserve(grid,holes,path,n,pitch,wire=.2,diam=.6,gap=.2):
    size=math.ceil((diam+gap+.01)/pitch)
    last=-1
    for x,y,z in path:
        via=last>=0 and last!=z
        last=z
        for i in range(max(0,x-size),min(x+size+1,holes.shape[0])):
            for j in range(max(0,y-size),min(y+size+1,holes.shape[1])):
                r=((i-x)**2+(j-y)**2)*pitch*pitch
                if r<(diam+gap+.0001 if via else (diam+wire)/2+gap+.0001)**2:
                    if via or holes[i,j]!=0 and holes[i,j]!=n:
                        holes[i,j]=-1
                    else:
                        holes[i,j]=n
                if r<((diam+wire)/2+gap+.0001 if via else wire+gap-.00001)**2:
                    for k in range(grid.shape[0]):
                        if via or k==z:
                            grid[k,i,j]=n if grid[k,i,j] in (0,n) else -1


def tree(nets):
    edges=[]
    for n,(net,pins) in enumerate(nets.items(),1):
        if not net:
            continue
        todo=pins[:]
        done=[todo.pop(0)]
        while todo:
            length,a,b=min((math.dist(a[:2],b[:2]),a,b) for a in done for b in todo)
            edges.append((length,n,a,b))
            todo.remove(b)
            done.append(b)
    return edges


def route(board,seed,tries=28,pitch=.125,plane=None,*,wire=.2,diam=.6,gap=.2,fanout=False,layers=2,retain=None,priority_nets=(),planner=None):
    """Return tracks on layer indices 0..layers-1 and through barrels.

    Fanout assumes axis-aligned numeric peripheral pins and filled/capped
    vias to a continuous reference plane. The caller maps route layers to
    the stack and must validate the result after pouring. Retained nets
    must include every original terminal, path and via on the same lattice.
    """
    if not (1<=layers<=len(board.stackup.copper) and 0<pitch<=.25 and
            0<wire<=diam<=.6 and 0<gap<=.2 and tries>0):
        raise ValueError('unsupported grid rules')
    if board.tracks or board.vias or board.zones:
        raise ValueError('expected no incoming copper')
    base,mask,nets=blocks(board,pitch,wire,diam,gap,layers)
    if hasattr(planner,"exclude"):
        planner.exclude(base,mask,pitch)
    dist=np.full(base.size,100000000,dtype=np.int32)
    prev=np.empty_like(dist)
    touched=np.empty_like(dist)
    stubs,taps=[],[]
    if fanout and plane:
        for f in board.footprints:
            # Plane taps have no later maze escape. Give them priority over
            # optional staggered barrels on the surrounding signal lands.
            for p in sorted(f.pads,key=lambda pad:pad.net!=plane):
                if min(p.size)>=.4 or not p.net or (len(nets[p.net])<2 and p.net not in getattr(planner,'landings',())):
                    continue
                x,y=round(p.x/pitch),round(p.y/pitch)
                dx,dy=(int(np.sign(p.x-f.x)),0) if (p.size[0]>p.size[1]) != (abs((f.rot+p.lrot)%180-90)<45) else (0,int(np.sign(p.y-f.y)))
                n=list(nets).index(p.net)+1
                length=round((1.+.875*((int(p.number) if p.number.isdecimal() else sum(map(ord,p.number)))%2))/pitch)
                # When the staggered ground escape is blocked, shortening
                # the stub is safer than putting a barrel on a fine land.
                lengths=[length]
                if p.net==plane:
                    lengths.extend(sorted(range(1,round(2.5/pitch)+1),key=lambda q:abs(q-length)))
                for steps in lengths:
                    path=np.array([(x+dx*i,y+dy*i,0) for i in range(steps+1)])
                    a,b,_=path[-1]
                    if 0<=a<mask.shape[0] and 0<=b<mask.shape[1] and not mask[a,b] and all(base[0,i,j] in (0,n) for i,j,_ in path):
                        break
                else:
                    if p.net==plane:
                        raise ValueError('no safe fine-pitch ground escape')
                    continue
                reserve(base,mask,np.vstack([path,[a,b,1]]),n,pitch,wire,diam,gap)
                taps.append(dict(x=a*pitch,y=b*pitch,net=p.net,size=diam,drill=round(diam/2,3)))
                stubs.append((p.net,0,(x*pitch,y*pitch),(a*pitch,b*pitch)))
                pins=nets[p.net]
                if (x,y,False) not in pins:
                    raise ValueError('fanout origin shifted')
                pins[pins.index((x,y,False))]=(a,b,True)
    if fanout and plane:
        # Filled/capped ground vias. Skip plated holes and escaped fine pins.
        n=list(nets).index(plane)+1
        for x,y,dual in nets[plane]:
            if dual:
                continue
            if any(np.hypot(t['x']-x*pitch,t['y']-y*pitch)<diam+gap for t in taps):
                raise ValueError('ground via clearance')
            reserve(base,mask,np.array([[x,y,0],[x,y,1]]),n,pitch,wire,diam,gap)
            taps.append(dict(x=x*pitch,y=y*pitch,net=plane,size=diam,drill=round(diam/2,3)))
    fixed=set()
    if retain:
        # Only reuse entire nets from this same lattice and stack. Regenerate
        # fanout and ground taps above, including those on displaced parts.
        frozen,barrels=retain
        fixed={t[0] for t in frozen}
        names=list(nets)
        for net,z,a,b in frozen:
            if (net,z,a,b) in stubs:
                continue
            if not 0<=z<layers or not np.allclose(np.rint(np.array([a,b])/pitch)*pitch,[a,b],rtol=0,atol=1e-8):
                raise ValueError('stale routing cache')
            n=names.index(net)+1
            u,v=np.rint(np.array([a,b])/pitch).astype(int)
            if np.any(np.minimum(u,v)<0) or np.any(np.maximum(u,v)>=mask.shape):
                raise ValueError("path outside grid")
            delta=v-u
            steps=max(abs(delta))
            if any(x not in (0,steps) for x in abs(delta)):
                raise ValueError('non-octilinear cache')
            path=np.column_stack((u+np.arange(steps+1)[:,None]*np.sign(delta),np.full(steps+1,z)))
            if np.any(~np.isin(base[z,path[:,0],path[:,1]],(0,n))):
                raise ValueError('frozen path blocked')
            reserve(base,mask,path,n,pitch,wire,diam,gap)
            stubs.append((net,z,a,b))
        for v in barrels:
            if v in taps:
                continue
            x,y=round(v['x']/pitch),round(v['y']/pitch)
            n=names.index(v['net'])+1
            if not (0<=x<mask.shape[0] and 0<=y<mask.shape[1]) or mask[x,y] not in (0,n):
                raise ValueError('frozen via blocked')
            reserve(base,mask,np.array([[x,y,0],[x,y,1]]),n,pitch,wire,diam,gap)
            taps.append(v)
    edges=[e for e in tree(nets) if list(nets)[e[1]-1]!=plane and list(nets)[e[1]-1] not in fixed]
    # Escape dense pads before longer buses enclose the approach.
    escapes={(round(p.x/pitch),round(p.y/pitch)) for f in board.footprints for p in f.pads if min(p.size)<.4}
    if fanout:
        escapes.update((round(v["x"]/pitch),round(v["y"]/pitch)) for v in taps)
    rng=random.Random(seed)
    priority=defaultdict(float)
    # Fine-pitch exposed returns cannot rely on a minimum-width pour
    # between adjacent pins. Reserve an escape to the plane before buses.
    starter=[]
    if plane and plane in nets and not fanout:
        n=list(nets).index(plane)+1
        for x,y,dual in nets[plane]:
            if (x,y) not in escapes:
                continue
            for a,c in sorted(((x+i,y+j) for i in range(-14,15) for j in range(-14,15)),
                              key=lambda q:math.dist(q,(x,y))):
                if not mask[a,c]:
                    starter.append((0,n,(x,y,False),(a,c,True)))
                    break
    if planner is not None:
        if retain or not fanout:
            raise ValueError('power planning requires fresh fanout')
        edges=planner.prepare(board,nets,base,mask,taps,pitch,wire,diam,gap,plane)
    for trial in range(tries):
        grid,holes=base.copy(),mask.copy()
        tracks,vias=stubs[:],taps[:]
        order=planner.order(edges,rng,priority,grid) if planner is not None else starter+sorted(edges,key=lambda e:e[0]*rng.uniform(.6,1.3)*(.08 if list(nets)[e[1]-1] in priority_nets else 1)*(.18 if e[2][:2] in escapes or e[3][:2] in escapes else 1)-priority[e])
        for edge in order:
            length,n,a,b=edge
            net=list(nets)[n-1]
            walk,drill=grid,holes
            if getattr(planner,"pair_masks",None) is not None:
                walk,drill=planner.pair_masks.view(grid,holes,net)
            args=(walk,drill,dist,prev,touched,a[:2],b[:2],n,a[2],b[2])
            if planner is None:
                path=pathfind(*args)
            else:
                entry=planner.open_contact(walk,net,n) if hasattr(planner,"open_contact") else None
                fee=planner.price(edge)
                path=planner.replay(edge,walk,drill) if hasattr(planner,'replay') else None
                if path is None:
                    path=pathfind(*args,fee,edge in planner.trunks) if fee is not None else pathfind(*args)
            if not len(path):
                priority[edge]=length+1+rng.uniform(1,10)
                break
            if edge in starter:
                if drill[b[0],b[1]] not in (0,n):
                    break
                path=np.vstack((np.array([[b[0],b[1],1]]),path))
            reserve(grid,holes,path,n,pitch,wire,diam,gap)
            if planner is not None:
                planner.claim(edge,path)
                if entry is not None:
                    planner.close_contact(walk,entry)
            first=0
            for j in breakpoints(path):
                x,y,z=path[j]
                if z!=path[j-1][2]:
                    vias.append(dict(x=x*pitch,y=y*pitch,net=net,size=diam,drill=round(diam/2,3)))
                else:
                    tracks.append((net,z,tuple(v*pitch for v in path[first][:2]),(x*pitch,y*pitch)))
                first=j
        else:
            return tracks,vias,trial+1
    raise ValueError('unrouted '+str((net,a,b,base[0,b[0],b[1]],n)))
