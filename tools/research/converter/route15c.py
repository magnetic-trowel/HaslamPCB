# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Connect at minimum width, reuse legal net trees and spend leftover clearance on power."""
from collections import defaultdict
import numpy as np
from numba import njit
from kit13 import digest
from board15 import file_hash,load,nets_for,require
import maze10


def box(t):
    x,y,u,v,z,n,w = t
    r = w*5
    return min(x,u)-r,min(y,v)-r,max(x,u)+r,max(y,v)+r,z,n,0


def drill(v):
    x,y,n = v
    return x-3,y-3,x+3,y+3,2,n,2


@njit(cache=True)
def fits(new,obstacles):
    for a,b,c,d,l,n,k in new:
        for x,y,u,v,z,m,t in obstacles:
            if l!=z and l!=2 and z!=2:
                continue
            if n==m and (k!=2 or t==0):
                continue
            if max(a-u,b-v,x-c,y-d)<1.99999:
                return False
    return True


@njit(cache=True)
def expand(lines,obstacles,limit):
    # Sweep a 0.1 mm centreline, intersecting each edge's clearance
    # interval with the real foreign copper. Grow earlier trunks first.
    result = []
    count = len(obstacles)
    boxes = np.empty((count+int(np.sum(np.abs(lines[:,0]-lines[:,2])+np.abs(lines[:,1]-lines[:,3]))),7))
    boxes[:count] = obstacles
    for x,y,u,v,z,n,w in lines:
        steps = int(abs(x-u)+abs(y-v))
        if not steps:
            continue
        dx,dy = (u-x)/steps,(v-y)/steps
        room = np.full(steps,limit)
        for j in range(count):
            a,b,c,d,l,m,_ = boxes[j]
            if n==m or (l!=z and l!=2):
                continue
            if max(min(x,u)-c,min(y,v)-d,a-max(x,u),b-max(y,v))>=2+limit*5:
                continue
            for h in range(steps):
                i,k = x+dx*h,y+dy*h
                gap = max(min(i,i+dx)-c,min(k,k+dy)-d,a-max(i,i+dx),b-max(k,k+dy))
                room[h] = min(room[h],max(.2,(gap-2)/5))
        # Coalesce tapers to bound polygon complexity.
        for j in range(steps):
            s = room[j]
            if s<limit-1e-6:
                choice = .2
                for level in (.4,.8,1.4,2.):
                    if level<=s+1e-6:
                        choice = level
                room[j] = choice
            else:
                room[j] = limit
        j = 0
        while j<steps:
            end = j+1
            while end<steps and room[end]==room[j]:
                end += 1
            a,b = x+dx*j,y+dy*j
            c,d = x+dx*end,y+dy*end
            width = max(w,room[j])
            r = width*5
            boxes[count] = (min(a,c)-r,min(b,d)-r,max(a,c)+r,max(b,d)+r,z,n,0.)
            count += 1
            result.append((int(a),int(b),int(c),int(d),int(z),int(n),width))
            j = end
    return result


class Policy:

    def __init__(self,parts,pos,preferred,parent,attempt):
        self.parts,self.pos,self.limit = parts,pos,preferred
        self.parent,self.attempt = parent,attempt
        self.power = set(maze10.POWER)|{'LX'}
        self.kept = []
        self.signature = digest({k:[p['pins'],p['lands'],p.get('exits')] for k,p in parts.items()})

    def prepare(self,order,first,pads,codes,tracks,vias,obstacles):
        self.power_ids = {codes[k] for k in self.power if k in codes}
        self.pads = [b for b in obstacles if b[-1]==1]
        self.prefix = len(tracks)
        cache = self.parent and self.parent.get('skeleton')
        if cache and cache['signature']==self.signature and self.attempt==0:
            moved = {k for k,xy in self.pos.items() if tuple(xy)!=tuple(self.parent['pos'][k])}
            dirty = {net for k in moved for net in self.parts[k]['pins'].values()}
            old = defaultdict(list)
            holes = defaultdict(list)
            for t in cache['tracks']:
                old[t[5]].append(tuple(t))
            for v in cache['vias']:
                holes[v[2]].append(tuple(v))
            fixed = np.array(obstacles,float)
            for k in order:
                n = codes[k]
                if k in dirty or not old[n]:
                    continue
                new = [box(t) for t in old[n]]+[drill(v) for v in holes[n]]
                if fits(np.array(new,float),fixed):
                    self.kept.append(k)
                    tracks.extend(old[n])
                    vias.extend(holes[n])
                    obstacles.extend(new)
        ranks = (['LX','SW','VIN','OUT','GND'],['LX','SW','VIN','OUT'],[],['GND','SW','LX'])[self.attempt]
        def priority(k):
            if k==first:
                return -1
            return ranks.index(k) if k in ranks else 20 if k=='GND' else 10
        return sorted((k for k in order if k not in self.kept),key=priority)

    def costs(self,key,width):
        return (180,34,min(1.2,width)) if key in self.power else (95,26,.2)

    def priority(self,key,ref):
        return int(ref not in ('U1','L1','J1','J2','C1','C6','D1'))

    def finish(self,tracks,vias):
        self.skeleton = dict(signature=self.signature,tracks=tracks[self.prefix:],vias=vias)
        power = [t for t in tracks if t[5] in self.power_ids]
        other = [t for t in tracks if t[5] not in self.power_ids]
        fixed = self.pads+[box(t) for t in tracks]+[drill(v) for v in vias]
        power.sort(key=lambda t:-abs(t[0]-t[2])-abs(t[1]-t[3]))
        return other+expand(np.array(power,float),np.array(fixed,float),self.limit),vias


def connect(parts,pos,seed,preferred,parent=None):
    first = None
    for j in range(4):
        policy = Policy(parts,pos,preferred,parent,j)
        try:
            lines = maze10.route(parts,pos,seed+j*10000000,preferred,first,reserve=j!=2,policy=policy)
            return lines,dict(skeleton=policy.skeleton,reused=policy.kept,passes=j+1)
        except ValueError as exc:
            if not str(exc).startswith('unrouted '):
                raise
            first = str(exc).split()[1]
    raise ValueError('unrouted')


def reinforce(path,parent,parts,limit):
    """Recover the existing trees from the saved board, including escape traces.

    Never narrow a segment. Keep drills, layer changes and endpoints immutable.
    The caller must refill zones and check the complete resulting board.
    """
    require(file_hash(path)==parent['sha'],'stale parent')
    require(limit>=parent['width'],'reinforcement cannot lower the width ceiling')
    b = load(path)
    codes = {net:i for i,net in enumerate(sorted(nets_for(parts)),1)}
    power = set(maze10.POWER)|{'LX'}
    def grid(value):
        i = round((value-11)*10)
        require(abs(value-11-i/10)<1e-6,'off-grid route')
        return i
    trunks,small,vias,obs = [],[],[],[]
    for ref,p in parts.items():
        cx,cy = parent['pos'][ref]
        for i,x,y,w,h in p['lands']:
            u,v = (cx+x-11)*10,(cy+y-11)*10
            obs.append((u-5*w,v-5*h,u+5*w,v+5*h,0,codes[p['pins'][str(i)]],1))
    for t in b.tracks:
        x,y = map(grid,t.start)
        u,v = map(grid,t.end)
        require(not t.mid and ((x==u)!=(y==v)) and t.width<=limit+1e-8,'unsupported segment')
        row = (x,y,u,v,('F.Cu','B.Cu').index(t.layer),codes[t.net],t.width)
        (trunks if t.net in power else small).append(row)
    for via in b.vias:
        require(via.size==.6 and via.drill==.3 and via.type=='through','unexpected via')
        vias.append((grid(via.x),grid(via.y),codes[via.net]))
    trunks.sort(key=lambda t:(-abs(t[0]-t[2])-abs(t[1]-t[3]),t))
    obs += [box(t) for t in trunks+small]+[drill(v) for v in vias]
    if 'distribution_bus' in parent and parent['pour']:
        x,y = np.asarray(parent['distribution_bus']['outline']).T
        obs.append(((min(x)-11)*10,(min(y)-11)*10,(max(x)-11)*10,(max(y)-11)*10,1,codes['GND'],0))
    grown = expand(np.array(trunks,float),np.array(obs,float),limit)
    def area(lines):
        return sum((abs(x-u)+abs(y-v))*w for x,y,u,v,z,n,w in lines)
    require(area(grown)>area(trunks)+1e-7,'no additional clearance')
    return small+grown,vias



def path_mohm(m,R):
    """DC copper power per squared output amp at low line, ideal CCM duty.

    Retain both switch intervals and the off-diagonal return terms.
    For a bridge at unity use the lossless pass-through reference state.
    """
    ratio = m['vo']/min(m['lines'])
    current = max(1.,ratio)
    def watts(a,b):
        j = np.array([ratio,1.,a*current,b*current,current])
        return float(j @ np.asarray(R) @ j)
    if ratio>=1:
        return 1000*(watts(1,1)+(ratio-1)*watts(1,0))/ratio
    return 1000*(ratio*watts(1,1)+(1-ratio)*watts(0,1))
