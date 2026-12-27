# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Two-layer rectilinear tree routing with variable width and via keepouts."""
from queue12e import search,workspace
from random import Random
import numpy as np
from numba import njit
from circuit9 import board
from escape10 import fanout
from catalog9b import nets_for,STACKS

# Board interior is x=11..69, y=11..59. Distances in tenths of a mm.
POWER = ('VIN','GND','SW','OUT')


@njit(cache=True)
def mask(obstacles,net,width):
    # Clearance at each grid point for a .2 mm track, a preferred-width
    # track, and a .6 mm through via. No holes on component lands.
    grid = np.zeros((3,481,581),np.uint8)
    for x,y,u,v,layer,n,kind in obstacles:
        if n==net and kind==0:
            continue
        for l in range(3):
            if l<2 and ((l!=layer and layer!=2) or n==net):
                continue
            margin = (4.999 if l==2 else 1.999+width*5)
            if l==2 and kind==2 and n==net:
                margin = 5.
            for b in range(max(0,int(y-margin)),min(481,int(v+margin)+1)):
                for a in range(max(0,int(x-margin)),min(581,int(u+margin)+1)):
                    gap = max(x-a,a-u,y-b,b-v)
                    if gap<margin:
                        grid[l,b,a] = 2 if l==2 or gap<2.999 else max(grid[l,b,a],1)
    return grid


@njit(cache=True)
def launch_site(obstacles,net,x,y,direction):
    # Probe only the three short escape rays, in the original order.
    for dx,dy in ((direction,0),(0,1),(0,-1)):
        for k in range(1,18):
            a,b = x+k*dx,y+k*dy
            if not (0<=a<=580 and 0<=b<=480):
                break
            blocked,drill = False,False
            for u,v,w,h,layer,n,kind in obstacles:
                if n==net and kind==0:
                    continue
                gap = max(u-a,a-w,v-b,b-h)
                if n!=net and layer!=1 and gap<2.999:
                    blocked = True
                    break
                if gap<(5. if kind==2 and n==net else 4.999):
                    drill = True
            if blocked:
                break
            if not drill:
                return a,b
    return -1,-1


def path(grid,tree,start,via_cost,bend,bounds):
    return search(grid,tree,start,via_cost,bend,bounds,1,*workspace())


def decode(index):
    return index%581,(index//581)%481,index//(581*481)


def route(parts,pos,seed,preferred=.55,first=None,*,planned=True,reserve=False,plane=None,policy=None,taps=None):
    rng = Random(seed)
    nets = nets_for(parts)
    codes = {k:i for i,k in enumerate(sorted(nets),1)}
    obstacles,tracks,vias = [],[],[]
    pads = {k:[] for k in nets}
    terminal = {}
    # Direct pad routing does not require a feasible row fanout template.
    phase,escapes = fanout(parts['U1']) if planned else (0,{})
    ox,oy = round((pos['U1'][0]-11)*10),round((pos['U1'][1]-11)*10-phase)
    for ref,p in parts.items():
        for i,dx,dy,w,h in p['lands']:
            x,y = (pos[ref][0]+dx-11)*10,(pos[ref][1]+dy-11)*10
            net = p['pins'][str(i)]
            obstacles.append((x-w*5,y-h*5,x+w*5,y+h*5,0,codes.get(net,-1),1))
            if net and ref=='U1' and i in escapes:
                for (a,b),(u,v) in escapes[i]:
                    x,y = ox+u,oy+v
                    tracks.append((ox+a,oy+b,x,y,0,codes[net],.2))
                    obstacles.append((ox+min(a,u)-1,oy+min(b,v)-1,ox+max(a,u)+1,oy+max(b,v)+1,0,codes[net],0))
                obstacles.append((x-3,y-3,x+3,y+3,2,codes[net],0))
            # Q3A drain fingers already touch the common drain land.
            if net and not (ref.startswith('Q') and 5<=i<=8):
                pads[net].append((round(x),round(y),ref))
                terminal[net,round(x),round(y),ref] = f'{ref}.{i}'
    if plane:
        if plane.layer!='B.Cu':
            raise ValueError('two-layer router expects a back reference')
        def grid_point(xy):
            return tuple(round(10*(v-11)) for v in xy)
        stitches = {key:tuple(round((a-11)*10,5) for a in xy) for key,xy in plane.sites.items()}
        # Reserve the bounding box even for angled zone edges.
        corridor = grid_point([min(c) for c in zip(*plane.outline)]+[max(c) for c in zip(*plane.outline)])
        ground = codes[plane.net]
        used = set()
        obstacles.append((*corridor,1,ground,0))
        remaining = []
        for x,y,ref in pads[plane.net]:
            key = ref if ref in stitches else terminal[plane.net,x,y,ref]
            # A logical pad can have several copper rectangles. Launch its
            # stitch once. Keep additional lands in the normal net tree so
            # disconnected islands still have to pass routing and DRC.
            if key in stitches and key not in used:
                used.add(key)
                a,b = stitches[key]
                tracks.append((x,y,a,b,0,ground,.3))
                obstacles.append((min(x,a)-1.5,min(y,b)-1.5,max(x,a)+1.5,max(y,b)+1.5,0,ground,0))
                if (a,b,ground) not in vias:
                    vias.append((a,b,ground))
                    obstacles.append((a-3,b-3,a+3,b+3,2,ground,2))
                if key!=plane.anchor:
                    continue
            remaining.append((x,y,ref))
        if used!=stitches.keys():
            raise ValueError('missing return pad')
        pads[plane.net] = remaining
    if taps is not None:
        taps(pads,codes,tracks,vias,obstacles)
    if reserve:
        # Give small passive pads a reachable layer-change option. Reserve
        # copper only in the search mask. Do not emit unused vias or stubs.
        for key in sorted(nets):
            for x,y,ref in pads[key]:
                if ref[0] not in 'RCD':
                    continue
                n = codes[key]
                direction = 1 if x>(pos[ref][0]-11)*10 else -1
                a,b = launch_site(np.array(obstacles,float),n,x,y,direction)
                if a>=0:
                    obstacles.append((min(a,x)-1,min(b,y)-1,max(a,x)+1,max(b,y)+1,0,n,0))
                    obstacles.append((a-3,b-3,a+3,b+3,2,n,0))
    order = list(nets)
    rng.shuffle(order)
    ranks = ['HG','LG','SW','GND','VIN','OUT','BOOT','FB','SS','EN']
    order.sort(key=lambda k:-1 if k==first else ranks.index(k) if k in ranks else 30)
    via_cost,bend = rng.randint(180,360),rng.randint(20,46)
    if policy:
        order = policy.prepare(order,first,pads,codes,tracks,vias,obstacles)
    labels = workspace()
    stamp = 0
    for key in order:
        n = codes[key]
        wide = preferred if key in POWER else .2
        if policy:
            via_cost,bend,wide = policy.costs(key,preferred)
        left = pads[key].copy()
        rng.shuffle(left)
        left.sort(key=lambda p:p[2][0] not in 'QU')
        if policy:
            left.sort(key=lambda p:policy.priority(key,p[2]))
        tree = np.zeros(581*481*2,np.bool_)
        x,y,_ = left.pop(0)
        tree[y*581+x] = True
        done = [(x,y)]
        bounds = (x,y,x,y)
        # Same-net segments never block another branch. Only new drills
        # affect the via mask, so paint their open clearance rectangles below.
        g = mask(np.array(obstacles,float),n,wide)
        if policy:
            wide = .2
        while left:
            k = min(range(len(left)),key=lambda i:(
                policy.priority(key,left[i][2]) if policy else 0,
                min(abs(left[i][0]-x)+abs(left[i][1]-y) for x,y in done)))
            x,y,_ = left.pop(k)
            done.append((x,y))
            stamp += 1
            steps = search(g,tree,y*581+x,via_cost,bend,bounds,stamp,*labels)
            if not steps:
                raise ValueError('unrouted '+key)
            if len(steps)==1:
                continue
            tree[steps] = True
            points = list(map(decode,steps))
            xx,yy,_ = zip(*points)
            bounds = (min(bounds[0],min(xx)),min(bounds[1],min(yy)),max(bounds[2],max(xx)),max(bounds[3],max(yy)))
            i = 0
            while i<len(steps)-1:
                x,y,z = points[i]
                delta = steps[i+1]-steps[i]
                if abs(delta)==581*481:
                    vias.append((x,y,n))
                    g[2,max(0,y-7):y+8,max(0,x-7):x+8] = 2
                    obstacles.append((x-3,y-3,x+3,y+3,2,n,2))
                    i += 1
                    continue
                width = .2 if g[z,y,x] or g[z,points[i+1][1],points[i+1][0]] else wide
                j = i+1
                while j<len(steps)-1 and steps[j+1]-steps[j]==delta:
                    u,v,_ = points[j+1]
                    w = .2 if g[z,v,u] or g[z,points[j][1],points[j][0]] else wide
                    if width!=w:
                        break
                    j += 1
                u,v,_ = points[j]
                tracks.append((x,y,u,v,z,n,width))
                r = width*5
                obstacles.append((min(x,u)-r,min(y,v)-r,max(x,u)+r,max(y,v)+r,z,n,0))
                i = j
    if policy:
        return policy.finish(tracks,vias)
    return tracks,vias


def render(parts,pos,stack,tracks,vias,*,header=None):
    head = board(parts,nets_for(parts),positions=pos,header=header,**STACKS[stack])
    lines = [head.rstrip()[:-1].replace('F.SilkS','F.Fab')]
    for x,y,u,v,z,n,w in tracks:
        layer = ('F.Cu','B.Cu')[z]
        lines.append(f' (segment (start {11+x/10} {11+y/10}) (end {11+u/10} {11+v/10}) '
                     f'(width {w}) (layer "{layer}") (net {n}))')
    for x,y,n in vias:
        lines.append(f' (via (at {11+x/10} {11+y/10}) (size 0.6) (drill 0.3) '
                     f'(layers "F.Cu" "B.Cu") (net {n}))')
    return '\n'.join(lines+[')',''])
