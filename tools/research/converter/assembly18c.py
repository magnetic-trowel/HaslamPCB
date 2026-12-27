# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Physical terminal geometry for a primary-sensing flyback and parallel capacitor bank."""
from random import Random
from math import dist
import numpy as np
import shapely as sh
from supply18c import FLY,device
from island18 import orient,maze10,Policy
from board15 import extract,emit,load,require,Return,saved_fills
from host18b import blocks,geometry,audit
from guards18c import measure

PRIMARY = {'P1','P2','VIN','PGND','DRAIN','CLIP','INT','RFB','RREF','TC'}
POWER = {'P1','P2','S1','S2','VIN','PGND','DRAIN','CLIP','OUT','SGND','SEC'}


def pair(name,a,b,pitch,w,h):
    return dict(package=name,value=name,body=[pitch+w+.1,h+.1],
        lands=[[1,-pitch/2,0,w,h],[2,pitch/2,0,w,h]],pins={'1':a,'2':b})


def components(count,vo,winding):
    p = dict(U1=device(FLY,['VIN','INT','VIN','PGND','DRAIN','RFB','RREF','TC','PGND'],[6.4,5.1]),
        T1=dict(package='MSD1260',value=winding,body=[12.3,12.3],
                lands=[[1,-4.25,-1.75,4,2],[2,-4.25,1.75,4,2],[3,4.25,1.75,4,2],[4,4.25,-1.75,4,2]],
                pins={'1':'VIN','2':'DRAIN','3':'SEC','4':'SGND'}),
        C1=pair('CIN50V','VIN','PGND',2.9,1.3,2.7),
        C9=pair('1uF','INT','PGND',1.6,.9,1.1),
        R1=pair(f'{10000*(vo+.4):g}','DRAIN','RFB',1.6,.9,1.1),
        R3=pair('DNP','TC','RREF',1.6,.9,1.1),
        R2=pair('10k','RREF','PGND',1.6,.9,1.1),
        D1=pair('SMA60V','SEC','OUT',4.1,1.7,1.9),
        D2=pair('CLAMP','VIN','CLIP',4.1,1.7,1.9),
        D3=pair('BLOCK','DRAIN','CLIP',4.1,1.7,1.9),
        J1=pair('IN','VIN','PGND',2.54,1.6,2),
        J2=pair('OUT','OUT','SGND',2.54,1.6,2))
    for i in range(count):
        p['C'+str(2+i)] = pair('C1210C107M4PACTU','OUT','SGND',2.9,1.3,2.7)
    return p


def ports(count):
    return [[('C1.1','T1.1'),('T1.2','U1.5'),('U1.9','C1.2')],
        [('D2.1','T1.1'),('T1.2','D3.1'),('D3.2','D2.2')],
        [('T1.3','D1.1'),('D1.2','C2.1'),('C2.2','T1.4')],
        [('J1.1','C1.1'),('C1.2','J1.2')],[('C2.1','J2.1'),('J2.2','C2.2')]]+[
        [('C2.1',f'C{k}.1'),(f'C{k}.2','C2.2')] for k in range(3,count+2)]


def place(p,host,gap,seed,parent):
    rng = Random(seed)
    line,left,holes = geometry(host,gap)
    board = sh.box(11,11,69,59)
    pos = dict(host['ports'])
    angles = {k:90 for k in pos}
    def box(k,x,y,a):
        w,h = orient(p[k],a)['body']
        return sh.box(x-w/2,y-h/2,x+w/2,y+h/2)
    boxes = {k:box(k,*xy,90) for k,xy in pos.items()}
    require(all(board.covers(g) and g.disjoint(holes) for g in boxes.values()),'blocked port')
    anchors = []
    for y in range(18,53):
        cut = line.intersection(sh.LineString([(10,y),(70,y)]))
        x = round(cut.centroid.x*10)/10
        body = box('T1',x,y,0)
        if not board.covers(body) or holes.intersects(body) or any(body.distance(g)<.35 for g in boxes.values()):
            continue
        if all(sh.box(x+a-w/2,y+b-h/2,x+a+w/2,y+b+h/2).distance(line)>=gap/2
               for _,a,b,w,h in p['T1']['lands']):
            anchors.append((x,y,body))
    require(anchors,'no winding site across reserved corridor')
    x,y,boxes['T1'] = rng.choice(anchors)
    if parent and rng.random()<.7:
        x,y,boxes['T1'] = min(anchors,key=lambda t:dist(t[:2],parent['T1']))
    pos['T1'] = (x,y)
    angles['T1'] = 0
    seq = ['U1','D1','C1','D3','D2','C9','R1','R2']
    seq.extend(k for k in p if k not in pos and k not in seq)
    targets = {}
    def register(k):
        a,b = pos[k]
        for n,u,v,*_ in orient(p[k],angles[k])['lands']:
            targets.setdefault(p[k]['pins'][str(n)],[]).append((a+u,b+v))
    for k in pos:
        register(k)
    for k in seq:
        primary = set(p[k]['pins'].values())<=PRIMARY
        choices = []
        for angle in (0,90,180,270):
            q = orient(p[k],angle)
            for _ in range(22):
                a = x+(-1 if primary else 1)*rng.randint(10,40)/2
                b = y+rng.randint(-25,25)/2
                if parent and k in parent and rng.random()<.5:
                    a,b = [round(t*2+rng.randint(-4,4))/2 for t in parent[k]]
                g = box(k,a,b,angle)
                if not board.covers(g) or holes.intersects(g) or g.distance(line)<gap/2 or left.covers(g)!=primary:
                    continue
                if any(g.distance(f)<.35 for f in boxes.values()):
                    continue
                cost = rng.random()*2
                for n,u,v,*_ in q['lands']:
                    net = q['pins'][str(n)]
                    if net in targets:
                        w = 3 if net in ('SEC','DRAIN','INT','RREF','RFB','CLIP') else 1
                        cost += w*min(dist((a+u,b+v),pt) for pt in targets[net])
                choices.append((cost,(a,b),angle,g))
        require(choices,'placement '+k)
        _,pos[k],angles[k],boxes[k] = min(choices,key=lambda e:e[0])
        register(k)
    return pos,angles,sh.union_all(list(boxes.values())).envelope.area


def validate(path,p,host,gap):
    b = load(path)
    require({f.ref for f in b.footprints}==set(p),'parts changed')
    for f in b.footprints:
        require({a.number:a.net for a in f.pads}==p[f.ref]['pins'],'wrong terminal map')
    return audit(b,host,gap,saved_fills(path),PRIMARY|{''})


def route(path,p,host,gap,seed,width,parent,pour):
    pos,angles,area = place(p,host,gap,seed,parent)
    q = {k:orient(p[k],angles[k]) for k in p}
    def block(pads,codes,tracks,vias,obstacles):
        obstacles.extend(blocks(host,gap))
    for n,first in enumerate(('DRAIN','INT','PGND','TC')):
        policy = Policy(q,pos,width,None,n)
        policy.power = POWER
        try:
            lines = maze10.route(q,pos,seed+n,width,first,planned=False,policy=policy,taps=block)
            break
        except ValueError:
            if n==3:
                raise
    zones = []
    if pour:
        # Clip local return planes to the exact keepouts and buffered seam.
        line,left,holes = geometry(host,gap)
        for net,k in [('PGND','U1'),('SGND','C2')]:
            x,y = pos[k]
            base = sh.box(x-7,y-7,x+7,y+7).intersection(sh.box(11,11,69,59))
            site = base.difference(line.buffer(gap/2+.3)).difference(holes.buffer(.3))
            for poly in sh.get_parts(site):
                if poly.covers(sh.Point(x,y)) and not poly.interiors:
                    zones.append(Return(net,'F.Cu',tuple(poly.exterior.coords)[:-1],{k:(x,y)},k))
        require(len(zones)==2,'blocked pour')
    b = emit(path,p,pos,'heavy' if seed%3 else 'standard',lines,None,angles=angles,zones=zones,stable=True)
    gap_min = validate(path,p,host,gap)
    quality = measure(path,POWER,pour)
    return dict(b,quality=quality,angles=angles,area_mm2=area,clearance_mm=gap_min,width=width)


def reduce_bank(f,count,direct):
    # Extra drives carry the instantaneous secondary excess into C3...Cn.
    # Minimize copper + ESR dissipation at fixed total AC bank current.
    R = f['R']
    shift = np.eye(5+count-1,5)
    B = np.vstack([-np.ones(count-1),np.eye(count-1)])
    A = R[5:,5:]+.008*B.T@B
    rhs = -R[5:,2]-.008*B[0]
    if direct:
        # Independent KKT constraint on the individual capacitor currents.
        Z = np.zeros((count,count))
        Z[1:,1:] = R[5:,5:]
        Z += .008*np.eye(count)
        block = np.block([[Z,np.ones((count,1))],[np.ones((1,count)),np.zeros((1,1))]])
        weights = np.linalg.solve(block,np.r_[0.,-R[5:,2],1.])[:-1]
    else:
        tail = np.linalg.solve(A,rhs)
        weights = np.r_[1-sum(tail),tail]
    require(abs(sum(weights)-1)<1e-8 and np.isfinite(weights).all(),'bank current balance')
    shift[5:,2] = weights[1:]
    shift[5:,4] = -weights[1:]
    return dict(f,R=shift.T@R@shift,L=shift.T@f['L']@shift,heat=shift.T@f['heat']@shift,
                weights=weights)


def field(path,m,count,direct=False,span=1.6):
    contacts = dict(m['contact_K_W'])
    contacts.pop('U2')
    for i in range(3,count+2):
        contacts[f'C{i}'] = contacts['C2']
    f = extract(path,dict(kind='flyback'),direct,span,port_drives=ports(count),thermal_contacts=contacts)
    return reduce_bank(f,count,direct)
