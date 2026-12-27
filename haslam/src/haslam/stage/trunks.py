# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Plan source-to-sink trees and price free space before signal escape."""
import math
from collections import defaultdict
import numpy as np
from numba import njit
from .gridhost import reserve


@njit(cache=True)
def clearance(grid):
    # Chamfer distance to existing pad, fanout and board boundaries.
    result=np.empty(grid.shape,np.int16)
    for z in range(grid.shape[0]):
        a=result[z]
        nx,ny=a.shape
        for x in range(nx):
            d=12
            for y in range(ny):
                d=0 if grid[z,x,y] else min(12,d+1)
                if x:
                    d=min(d,a[x-1,y]+1)
                a[x,y]=d
        for x in range(nx-1,-1,-1):
            d=12
            for y in range(ny-1,-1,-1):
                d=min(a[x,y],d+1)
                if x+1<nx:
                    d=min(d,a[x+1,y]+1)
                a[x,y]=(12-d)**2//9
    return result


@njit(cache=True)
def halo(mat,path,radius,cost):
    nx,ny=mat.shape[1:]
    for x,y,z in path:
        for i in range(max(0,x-radius),min(x+radius+1,nx)):
            for j in range(max(0,y-radius),min(y+radius+1,ny)):
                value=cost*(radius**2-(i-x)**2-(j-y)**2)//(radius**2)
                mat[z,i,j]=max(mat[z,i,j],value)


class Trunks:
    """Classify terminals by actual excitation, including reverse load cases.

    Sense pairs are (sense pin, shunt pin) names. Each sense wire is a
    leaf attached to its own contact, never an intermediate power node.
    """
    def __init__(self,drive,senses=(),*,escape=True,price=26):
        self.drive=drive
        self.senses=dict(senses)
        self.escape=escape
        self.cost=price

    def prepare(self,b,nets,grid,holes,taps,pitch,wire,diam,gap,plane):
        from .gridhost import tree
        self.pitch=pitch
        self.fine={(round(v["x"]/pitch),round(v["y"]/pitch)) for v in taps}
        self.trunks={}
        self.kelvin=set()
        groups=defaultdict(dict)
        additional=defaultdict(list)
        offsets=defaultdict(int)
        for f in b.footprints:
            for p in f.pads:
                group=groups[p.net]
                key=f.ref+'.'+p.number
                i=offsets[p.net]
                offsets[p.net]+=1
                if key in group:
                    # Each physical hole still needs a connection. Never
                    # inject the logical current twice or shift later pins.
                    additional[p.net].append((group[key][0],i))
                else:
                    group[key]=(i,p)
        # Use capped in-pad barrels only on lands large enough to fit them.
        for name,drive in self.drive.items():
            n=list(nets).index(name)+1
            for token in drive:
                i,p=groups[name][token]
                x,y,dual=nets[name][i]
                if not self.escape or dual or min(p.size)<diam+pitch or grid[0,x,y]!=n:
                    continue
                if any(math.hypot(v['x']-x*pitch,v['y']-y*pitch)<diam+gap for v in taps):
                    continue
                reserve(grid,holes,np.array([[x,y,0],[x,y,1]]),n,pitch,wire,diam,gap)
                taps.append(dict(net=name,x=x*pitch,y=y*pitch,size=diam,drill=round(diam/2,3)))
                nets[name][i]=(x,y,True)
        edges=[e for e in tree(nets) if list(nets)[e[1]-1] not in self.drive and list(nets)[e[1]-1]!=plane]
        for name,drive in self.drive.items():
            n=list(nets).index(name)+1
            pins={k:nets[name][i] for k,(i,p) in groups[name].items()}
            for first,other in additional[name]:
                a,c=nets[name][first],nets[name][other]
                if a[:2]!=c[:2]:
                    edges.append((math.dist(a[:2],c[:2]),n,a,c))
            def edge(a,c):
                return (math.dist(pins[a][:2],pins[c][:2]),n,pins[a],pins[c])
            root=max(drive,key=lambda k:max(abs(drive[k])))
            done=[root]
            left=[k for k in drive if k!=root]
            branches=[]
            while left:
                e,a,c=min((edge(a,c),a,c) for a in done for c in left)
                branches.append((e,a,c))
                done.append(c)
                left.remove(c)
            # Downstream currents define occupancy and routing priority.
            amps={k:np.asarray(v,dtype=float).copy() for k,v in drive.items()}
            for e,a,c in reversed(branches):
                self.trunks[e]=float(np.max(abs(amps[c])))
                amps[a]+=amps[c]
                edges.append(e)
            for pin,target in self.senses.items():
                if pin in pins:
                    if target not in drive or pin in done:
                        raise ValueError('invalid sense endpoint')
                    e=edge(target,pin)
                    self.kelvin.add(e)
                    edges.append(e)
            # Do not allow unrelated leaves to daisy-chain on a sense route.
            left=[k for k in pins if k not in done and k not in self.senses]
            while left:
                e,c=min((edge(a,c),c) for a in done for c in left)
                edges.append(e)
                done.append(c)
                left.remove(c)
        self.initial=clearance(grid)
        self.dense=[]
        # Space at a package escape has no substitute. Price it before
        # committing to a trunk, relaxing reservations near its boundary.
        for f in b.footprints:
            if any(min(p.size)<.4 for p in f.pads):
                x,y=round(f.x/pitch),round(f.y/pitch)
                radius=round((max(max(abs(p.x-f.x),abs(p.y-f.y)) for p in f.pads)+3.)/pitch)
                zone=np.s_[:,max(x-radius,0):x+radius,max(y-radius,0):y+radius]
                self.dense.append(zone)
                self.initial[zone]+=48
        return edges

    def order(self,edges,rng,priority,grid):
        self.room=self.initial.copy()
        self.reserved=np.zeros_like(self.room)
        def weight(e):
            if e in self.trunks:
                return -10000-self.trunks[e]*rng.uniform(.65,1.35)
            # Give forced escapes an early turn without pricing out logic.
            dense=e[2][:2] in self.fine or e[3][:2] in self.fine
            return e[0]*rng.uniform(.6,1.3)*(.18 if dense else 1)-priority[e]
        return sorted(edges,key=weight)

    def price(self,e):
        if e in self.trunks:
            return self.room
        for zone in self.dense:
            self.reserved[zone]=0
        return None if not self.cost else self.reserved

    def claim(self,e,path):
        if e in self.trunks:
            radius=max(3,round((.4+.24*self.trunks[e])/self.pitch))
            halo(self.reserved,path,radius,self.cost)
            halo(self.room,path,2*radius,self.cost//2)


class Kelvin(Trunks):
    """Private net identities until the final manufactured copper export.

    Relabel pads on an isolated copy of the blank board. The maze treats
    pickup wires like foreign copper everywhere except the contacted land.
    """
    def __init__(self,board,drive,senses,**options):
        from copy import deepcopy
        self.board=deepcopy(board)
        pins={f.ref+'.'+p.number:p for f in self.board.footprints for p in f.pads}
        self.landings={}
        self.physical={}
        for pickup,target in senses.items():
            p,q=pins[pickup],pins[target]
            if p.net!=q.net or target not in drive[p.net]:
                raise ValueError('unmatched Kelvin pair')
            alias='@sense/'+target
            self.physical[alias]=p.net
            self.landings[alias]=q
            p.net=alias
        super().__init__(drive,**options)

    def prepare(self,board,nets,grid,holes,taps,pitch,wire,diam,gap,plane):
        edges=super().prepare(board,nets,grid,holes,taps,pitch,wire,diam,gap,plane)
        self.entries={}
        for alias,p in self.landings.items():
            n=list(nets).index(alias)+1
            x,y=round(p.x/pitch),round(p.y/pitch)
            dst=(x,y,False)
            src=min(nets[alias],key=lambda q:math.dist(q[:2],dst[:2]))
            edge=(math.dist(src[:2],dst[:2]),n,src,dst)
            self.kelvin.add(edge)
            edges.append(edge)
            f=next(f for f in board.footprints if any(q is p for q in f.pads))
            angle=math.radians(getattr(f,'rot',0)+getattr(p,'lrot',0))
            c,s=abs(math.cos(angle)),abs(math.sin(angle))
            w,h=p.size
            a,b=[math.ceil((extent+gap+wire/2)/pitch)
                 for extent in [(c*w+s*h)/2,(s*w+c*h)/2]]
            self.entries[alias]=(np.s_[0,max(0,x-a):x+a+1,max(0,y-b):y+b+1],list(nets).index(p.net)+1)
        return edges

    def open_contact(self,grid,net,n):
        if net in self.entries:
            box,owner=self.entries[net]
            mask=grid[box]==owner
            grid[box][mask]=n
            return box,mask,owner

    @staticmethod
    def close_contact(grid,entry):
        box,mask,owner=entry
        grid[box][mask]=owner

    def reconnect(self,lines,vias):
        return ([(self.physical.get(n,n),z,a,c) for n,z,a,c in lines],
                [dict(v,net=self.physical.get(v['net'],v['net'])) for v in vias])


def route_power(board,drive,senses,seed,*,plane,spread,price=42,tries=6):
    """Research four-layer path for the filled/capped 160 um process.

    Map route indices 0,1,2 to front, back and In2. The caller pours
    the dedicated In1 return and checks connectivity after refill. The
    centered representation is retained for branch-current diagnostics.
    """
    from .gridhost import route
    from .shoulder import allocate,shoulders
    if len(board.stackup.copper)!=4 or not set(spread)<=set(drive):
        raise ValueError('requires four layers and excited spreading nets')
    plan=Kelvin(board,drive,senses,price=price)
    tr,vs,k=route(plan.board,seed,tries=tries,plane=plane,wire=.16,diam=.46,gap=.16,
                  fanout=True,layers=3,planner=plan)
    lines,width=allocate(plan.board,tr,vs,drive)
    original,physical=plan.reconnect(lines,vs)
    shifted,new=shoulders(plan.board,lines,width,vs,spread)
    final,_=plan.reconnect(shifted,vs)
    return (final,new),(original,width),physical,k
