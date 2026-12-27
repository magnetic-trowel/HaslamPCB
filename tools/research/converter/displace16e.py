# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Displace a local component group, regenerate board-frame escapes and reroute."""
from dataclasses import asdict
from math import dist
from random import Random
from time import perf_counter
from itertools import combinations
import shapely as sh

from board15 import emit,thermal_zone,require
from geometry16 import Driven,GEOSException,SubprocessError,maze10
from evolve16d import body,transform,shapes,ANGLES
from package15b import parts,network
from escape10 import fanout
from kit13 import save
from return10 import Return


def legalize(p,pos,angles,anchors):
    """Keep fixed interfaces. Move colliding neighbors to nearby legal sites."""
    fixed = [k for k,v in p.items() if v['package']=='wire']
    order = list(dict.fromkeys(fixed+list(anchors)+list(p)))
    board = sh.box(11,11,69,59)
    offsets = sorted(((x*.5,y*.5) for x in range(-16,17) for y in range(-16,17)),
                     key=lambda xy:xy[0]**2+xy[1]**2)
    result,used = {},[]
    for k in order:
        x,y = pos[k]
        origin = body(p[k],(x,y),angles.get(k,0))
        for u,v in offsets[:1] if k in fixed or k in anchors else offsets:
            g = sh.affinity.translate(origin,u,v)
            if not board.covers(g) or any(g.distance(other)<.55 for other in used):
                continue
            result[k] = (x+u,y+v)
            used.append(g)
            break
        else:
            raise ValueError('no legal displacement')
    return result


def escapes(part,xy,angle,extension):
    """Map ordered escape chains into the board frame. Snap only maze endpoints."""
    phase,chains = fanout(part)
    result = {}
    for pin,chain in chains.items():
        def world(pt):
            return transform((pt[0]/10,(pt[1]-phase)/10),xy,angle)
        path = [world(chain[0][0])]+[world(end) for _,end in chain]
        # Stagger adjacent exit lengths when a controller row hits a blocker.
        if extension and pin%2:
            a,b = path[-2:]
            path.append(tuple(v+extension*(v-u)/dist(a,b) for u,v in zip(a,b)))
        path[-1] = tuple(round(c,1) for c in path[-1])
        result[pin] = path
    if angle%90:
        # Continue normally past the land before spreading the row. This
        # preserves pitch at the pad and separates grid access at the tips.
        for i,x,y,w,h in part['lands']:
            if str(i) not in part['exits']:
                continue
            a,b = part['exits'][str(i)]
            dx,dy = a-x,b-y
            end = (a+(.85+extension)*(1 if dx>0 else -1),b*1.38) if abs(dx)>abs(dy) else (
                   a*1.38,b+(.85+extension)*(1 if dy>0 else -1))
            result[i] = [transform((x,y),xy,angle),transform((a,b),xy,angle),
                         tuple(round(c,1) for c in transform(end,xy,angle))]
    return result


def portals(p,pos,angles,bus,extension):
    def insert(pads,codes,tracks,vias,obs):
        # Replace the nominal maze terminals before routing. Local pin offsets
        # remain untouched in the exported library footprints.
        obs.clear()
        for group in pads.values():
            group.clear()
        def grid(pt):
            return tuple(round(10*(v-11),5) for v in pt)
        def launch(a,b,n,w):
            x,y = grid(a)
            u,v = grid(b)
            if (x,y)==(u,v):
                return
            tracks.append((x,y,u,v,0,n,w))
            r = 5*w
            steps = max(1,int(max(abs(x-u),abs(y-v)))) if x!=u and y!=v else 1
            for j in range(steps):
                px,py = x+j*(u-x)/steps,y+j*(v-y)/steps
                qx,qy = px+(u-x)/steps,py+(v-y)/steps
                obs.append((min(px,qx)-r,min(py,qy)-r,max(px,qx)+r,max(py,qy)+r,0,n,0))
        used = set()
        if bus:
            x,y,u,v = sh.Polygon(bus.outline).bounds
            obs.append((*grid((x,y)),*grid((u,v)),1,codes[bus.net],0))
        for k,part in p.items():
            angle = angles.get(k,0)
            paths = escapes(part,pos[k],angle,extension) if 'exits' in part else {}
            land = {}
            for (i,*_), (net,g,pt) in zip(part['lands'],shapes(part,pos[k],angle),strict=True):
                x,y,u,v = g.bounds
                obs.append((*grid((x,y)),*grid((u,v)),0,codes.get(net,-1),1))
                if i not in land or g.area>land[i][0]:
                    land[i] = g.area,net,pt
            for i,(_,net,pt) in land.items():
                if not net:
                    continue
                n = codes[net]
                if i in paths:
                    path = paths[i]
                    for a,b in zip(path,path[1:]):
                        launch(a,b,n,.2)
                    pt = path[-1]
                if bus and net==bus.net:
                    key = k if k in bus.sites else f'{k}.{i}'
                    if key in bus.sites and key not in used:
                        used.add(key)
                        end = bus.sites[key]
                        launch(pt,end,n,.3)
                        u,v = grid(end)
                        if (u,v,n) not in vias:
                            vias.append((u,v,n))
                            obs.append((u-3,v-3,u+3,v+3,2,n,2))
                        if key!=bus.anchor:
                            continue
                x,y = map(round,grid(pt))
                require(0<=x<=580 and 0<=y<=480,'exit outside staging area')
                if i in paths:
                    obs.append((x-3,y-3,x+3,y+3,2,n,0))
                pads[net].append((x,y,k))
        if bus:
            require(used==bus.sites.keys(),'missing rotated stitch')
    return insert


def candidates(p,parent,method,seed):
    rng = Random(seed)
    orig = parent['pos']
    angles = parent.get('angles',{})
    hub = next(k for k,v in p.items() if 'exits' in v)
    if method=='migrate':
        donor = parent['donor']
        refs = [k for k,v in p.items() if len(v['lands'])==2 and v['package']!='wire']
        rng.shuffle(refs)
        for first in refs[:5]:
            group = sorted(refs,key=lambda k:dist(donor['pos'][first],donor['pos'][k]))[:3]
            pos,rot = dict(orig),dict(angles)
            for k in group:
                pos[k] = [a+b-c for a,b,c in zip(orig[hub],donor['pos'][k],donor['pos'][hub])]
                rot[k] = donor.get('angles',{}).get(k,0)
            yield pos,rot,[hub,first]
    elif method=='rewire':
        for _ in range(3):
            yield orig,angles,[]
    elif method=='controller':
        # Cycle all 15 alternative orientations, including the non-cardinals.
        other = [a for a in ANGLES if a!=angles.get(hub,0)]
        start = seed%len(other)
        for a in other[start:]+other[:start]:
            yield orig,dict(angles,**{hub:a}),[hub]
    else:
        refs = [k for k,v in p.items() if len(v['lands'])==2 and v['package']!='wire']
        rng.shuffle(refs)
        swaps = [(i,j) for i,j in combinations(refs,2) if p[i]['pins']!=p[j]['pins']]
        swaps.sort(key=lambda ij:dist(orig[ij[0]],orig[ij[1]])*rng.uniform(.6,1.4))
        for i,j in swaps:
            yield dict(orig,**{i:orig[j],j:orig[i]}),angles,[i,j]


def reconnect(out,job,method):
    name,m,demand,seed,parent,stack,width,pour = job
    path = out/(name+'.kicad_pcb')
    p = parts(m)
    start = perf_counter()
    bus = Return(**parent['distribution_bus']) if pour else None
    errors = []
    for j,(raw,angles,anchors) in enumerate(candidates(p,parent,method,seed)):
        if j>=5:
            break
        try:
            pos = legalize(p,raw,angles,anchors)
            first = None
            for attempt in range(3):
                policy = Driven(p,pos,width,attempt,demand)
                try:
                    search = maze10.route
                    if method in ('rewire','migrate'):
                        from corridor16g import router
                        policy.graded = policy.quiet = True
                        policy.reserve_loads = demand['loads']
                        # Change tree root order, layer-change cost and departure width.
                        costs = policy.costs
                        def branch(key,preferred):
                            via,bend,wide = costs(key,preferred)
                            return (70,155,285)[(seed+j+attempt)%3],bend,wide
                        policy.costs = branch
                        first = first or sorted(policy.power)[(seed+j)%len(policy.power)]
                        search = router(policy)
                    lines = search(p,pos,seed+j+attempt*100000,width,first,planned=False,
                        taps=portals(p,pos,angles,bus,.45 if attempt==2 else 0.),policy=policy)
                    break
                except ValueError as e:
                    if not str(e).startswith('unrouted '):
                        raise
                    first = str(e).split()[1]
            else:
                raise ValueError('unrouted '+first)
            hub = next(k for k,v in p.items() if 'exits' in v)
            spread = thermal_zone(bus,pos[hub],7)
            opening = {}
            if demand.get('continuous'):
                from paths16k import early
                lines,opening = early(lines,p,pos,bus,width,demand['loads'],policy=demand,angles=angles)
            g = emit(path,p,pos,stack,lines,None,bus=bus,spread=spread,angles=angles)
            if bus:
                g.update(distribution_bus=asdict(bus))
            changed = [k for k in pos if tuple(parent['pos'][k])!=tuple(pos[k])]
            r = dict(g,name=name,model=m,seed=seed,parent=parent['name'],stack=stack,width=width,
                     pour=pour,style='regenerated',intent=demand,compensation=network(m),
                     repair_seams=True,failures=errors,route_s=perf_counter()-start,angles=angles,
                     requested=method,mutation=dict(method=method,work=opening,anchors=anchors,moved=changed,
                     controller_angle=angles.get(hub,0)))
            save(out/(name+'.route'),r)
            return r,errors
        except (ValueError,ArithmeticError,GEOSException,SubprocessError) as e:
            errors.append(str(e)[:100] if not isinstance(e,SubprocessError) else 'DRC execution')
    return None,errors
