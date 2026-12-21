# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Split-domain placement, power routing and post-export copper isolation checks."""
from math import hypot
from random import Random
import shapely as sh
import maze10
from route15c import Policy
from board15 import emit,extract,require,load
from mount5 import saved_fills

PRIMARY = {'VIN','PGND','DRAIN','FB'}
SECONDARY = {'SEC','OUT','SGND'}

# Balanced drives: primary charge, primary clamp, secondary rectification,
# source replenishment and delivered output current. Distinct return nets.
DRIVES = [
    [('C1.1','T1.1'),('T1.2','U1.3'),('U1.2','C1.2')],
    [('D2.2','T1.1'),('T1.2','D2.1')],
    [('T1.3','D1.1'),('D1.2','C2.1'),('C2.2','T1.4')],
    [('J1.1','C1.1'),('C1.2','J1.2')],
    [('C2.1','J2.1'),('J2.2','C2.2')]]


def parts():
    # Explicit research lands. U1 includes the primary switch. U2 includes
    # secondary error sensing, reference, emitter and isolated receiver.
    def device(name,nets,xy,pad,body):
        return dict(package=name,value=name,body=body,
                    lands=[[i,*pt,*pad] for i,pt in enumerate(xy,1)],
                    pins={str(i):n for i,n in enumerate(nets,1)})
    def pair(name,nets,spacing=3.6):
        return device(name,nets,[(-spacing/2,0),(spacing/2,0)],(1.5,2.4),(spacing+1.6,2.6))
    def rows(x,y):
        return [(-x,-y),(-x,y),(x,-y),(x,y)]
    return dict(T1=device('M18-WOUND',['VIN','DRAIN','SEC','SGND'],rows(8,3),(2,3),(18,12)),
        U1=device('M18-SW',['VIN','PGND','DRAIN','FB'],rows(2,1.3),(1.3,1.5),(5.4,4.6)),
        U2=device('M18-ISO',['FB','PGND','OUT','SGND'],rows(5.5,1.5),(1.2,1.6),(12.4,5.)),
        C1=pair('M18-CIN',['VIN','PGND']),C2=pair('M18-COUT',['OUT','SGND']),
        D1=pair('M18-RECT',['SEC','OUT']),D2=pair('M18-BLOCK-CLAMP',['DRAIN','VIN']),
        J1=pair('M18-IN',['VIN','PGND'],5),J2=pair('M18-OUT',['OUT','SGND'],5))


def orient(part,a):
    def rotate(x,y,w,h):
        for _ in range(int(a//90)):
            x,y,w,h = y,-x,h,w
        return x,y,w,h
    return dict(part,lands=[[i,*rotate(*xy)] for i,*xy in part['lands']],
                body=rotate(0,0,*part['body'])[2:])


def place(seed,gap,loads,parent=None,host=None):
    rng = Random(seed)
    p = parts()
    y = rng.randint(26,43)
    pos = dict(T1=(40,y),U2=(40,y+rng.choice([-1,1])*rng.randint(10,13)),
               J1=(14,rng.randint(19,51)),J2=(66,rng.randint(19,51)))
    angles = dict(J1=90,J2=90)
    if parent:
        pos.update({k:parent['pos'][k] for k in pos})
        if rng.random()<.5:
            delta = rng.choice([-1,1])
            if 14<=pos['U2'][1]+delta<=56:
                for k in ('T1','U2'):
                    pos[k] = (40,pos[k][1]+delta)
    if host:
        from host18b import geometry
        seam,domain,holes = geometry(host,gap)
        pos.update(host['ports'])
        for k in ('T1','U2'):
            y0 = pos[k][1]
            cut = seam.intersection(sh.LineString([(10,y0),(70,y0)]))
            pos[k] = (round(cut.centroid.x*2)/2,y0)
    def rect(k,xy,angle):
        w,h = orient(p[k],angle)['body']
        return sh.box(xy[0]-w/2,xy[1]-h/2,xy[0]+w/2,xy[1]+h/2)
    boxes = {k:rect(k,xy,angles.get(k,0)) for k,xy in pos.items()}
    board = sh.box(11,11,69,59)
    require(all(board.covers(g) for g in boxes.values()),'anchor outside board')
    if host:
        from itertools import combinations
        require(all(not holes.intersects(g) for g in boxes.values()) and
                all(a.distance(b)>=.45 for a,b in combinations(boxes.values(),2)),'blocked anchor')
    links = [(a,b,loads[i]) for i,drive in enumerate(DRIVES) for a,b in drive]
    links.append(('U1.4','U2.1',.25))
    sequence = ['U1','D2','D1','C1','C2']
    rng.shuffle(sequence)
    for k in sequence:
        left = set(p[k]['pins'].values())<=PRIMARY
        center = (26 if left else 54,y)
        targets = []
        for a,b,weight in links:
            for start,end in ((a,b),(b,a)):
                ref,i = start.split('.')
                other,j = end.split('.')
                if ref!=k or other not in pos:
                    continue
                _,u,v,_,_ = orient(p[other],angles.get(other,0))['lands'][int(j)-1]
                targets.append((int(i)-1,pos[other][0]+u,pos[other][1]+v,weight))
        choices = []
        for a in ([0] if k=='U1' else [0,90,180,270]):
            q = orient(p[k],a)
            for _ in range(24):
                x,b = center[0]+rng.randint(-18,18)*.5,y+rng.randint(-25,25)*.5
                if parent and rng.random()<.6:
                    x,b = (t+rng.randint(-4,4)*.5 for t in parent['pos'][k])
                box = rect(k,(x,b),a)
                if not board.covers(box) or any(box.distance(g)<.45 for g in boxes.values()):
                    continue
                if host:
                    if (holes.intersects(box) or box.distance(seam)<gap/2 or left!=domain.covers(box)):
                        continue
                elif (left and box.bounds[2]>40-gap/2) or (not left and box.bounds[0]<40+gap/2):
                    continue
                score = sum(w*hypot(x+q['lands'][i][1]-u,b+q['lands'][i][2]-v) for i,u,v,w in targets)
                choices.append((score+rng.random(),a,(x,b),box))
        require(choices,'no legal placement')
        _,angles[k],pos[k],boxes[k] = min(choices,key=lambda c:c[0])
    return pos,angles


def barrier(path,minimum,host=None):
    """Exact planar projection. Include tracks, vias, fills and all pad corners."""
    b = load(path)
    require(not b.graphics and not b.copper and {f.ref for f in b.footprints}==set(parts()),
            'unexpected board features')
    by = {0:[],1:[]}
    def add(net,x0,x1):
        require(net in PRIMARY|SECONDARY,'unclassified copper')
        by[int(net in SECONDARY)].append((x0,x1))
    for f in b.footprints:
        expected = parts()[f.ref]['pins']
        require({pad.number:pad.net for pad in f.pads}==expected,'cross-domain pin remap')
        for pad in f.pads:
            from fab11 import place_geom,pad_shape
            x0,_,x1,_ = place_geom(pad_shape(pad,'F.Cu'),f.x,f.y,f.rot,f.side).bounds
            add(pad.net,x0,x1)
    for t in b.tracks:
        require(not t.mid,'arc outside planar audit')
        add(t.net,min(t.start[0],t.end[0])-t.width/2,max(t.start[0],t.end[0])+t.width/2)
    for v in b.vias:
        add(v.net,v.x-v.size/2,v.x+v.size/2)
    for n,_,g in saved_fills(path):
        add(n,g.bounds[0],g.bounds[2])
    if host:
        from host18b import audit
        return audit(b,host,minimum,saved_fills(path),PRIMARY)
    a,b = max(x[1] for x in by[0]),min(x[0] for x in by[1])
    require(a<=40-minimum/2+1e-7 and b>=40+minimum/2-1e-7,'barrier intrusion')
    return b-a


def route(path,seed,minimum,width,stack,loads,parent=None,host=None):
    p = parts()
    pos,angles = place(seed,minimum,loads,parent,host)
    oriented = {k:orient(part,angles.get(k,0)) for k,part in p.items()}
    def forbid(pads,codes,tracks,vias,obstacles):
        if host:
            from host18b import blocks
            obstacles.extend(blocks(host,minimum))
            return
        obstacles.append((290-5*minimum,0,290+5*minimum,480,2,-2,1))
    policy = Policy(oriented,pos,width,None,seed%3)
    policy.power = (PRIMARY|SECONDARY)-{'FB'}
    first = Random(seed).choice(['DRAIN','PGND','SGND','SEC'])
    lines = maze10.route(oriented,pos,seed,width,first,planned=False,policy=policy,taps=forbid)
    result = emit(path,p,pos,stack,lines,None,angles=angles,stable=True)
    return dict(result,angles=angles,stack=stack,barrier_mm=barrier(path,minimum,host),width_mm=width,
                vias=len(lines[1]),seed=seed)


def field(path,model,*,direct=False,span=1.6):
    return extract(path,dict(kind='flyback'),direct,span,
                   port_drives=DRIVES,thermal_contacts=model['contact_K_W'])
