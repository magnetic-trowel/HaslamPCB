# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Routed multi-corner trace screen. No converter or pack qualification."""
from collections import defaultdict
import numpy as np

# 23 V step down, 13 V step up, dark discharge, simultaneous supply.
# Conditional regulated endpoints, 94% conversion for setting excitations only.
def cases():
    drive=defaultdict(dict)
    pv=np.array([2.86,2.86,0,2.86])
    sys=pv*[23,13,0,23]*.94/14.2
    load=np.array([0,0,5,5])
    bat=sys-load
    coil=np.maximum(pv,sys)
    def add(net,ref,pins,amp):
        for pin in pins:
            drive[net][ref+'.'+str(pin)]=amp/len(pins)
    def pair(n,a,b,i):
        drive[n]={a:i,b:-i}
    pair('PV','J1.1','F1.1',pv)
    pair('PVF','F1.2','D1.2',pv)
    pair('VAC','D1.1','R1.1',pv)
    add('BUS','R1',[2],pv)
    add('BUS','Q1',range(5,9),-pv)
    add('SW1','Q1',range(1,4),pv)
    add('SW1','Q2',range(5,9),coil-pv)
    add('SW1','L1',[1],-coil)
    add('SW2','L1',[2],coil)
    add('SW2','Q3',range(1,4),-sys)
    add('SW2','Q4',range(5,9),sys-coil)
    add('SYS','Q3',range(5,9),sys)
    add('SYS','Q5',range(1,4),-load)
    add('SYS','R2',[1],-bat)
    pair('BATS','R2.2','F2.1',bat)
    pair('BAT','F2.2','J2.1',bat)
    add('LOAD','Q5',range(5,9),load)
    add('LOAD','J3',[1],-load)
    return dict(drive)


DRIVE=cases()
HEAT={'D1':1.1,'Q1':.26,'Q2':.14,'Q3':.23,'Q4':.08,'L1':.34,'Q5':.21,'U4':.27,'U3':.09}


def unpack(b):
    layers=b.stackup.copper
    return ([(t.net,(-layers.index(t.layer))%4,t.start,t.end) for t in b.tracks],
            [dict(net=v.net,x=v.x,y=v.y,size=v.size,drill=v.drill) for v in b.vias])


def expand(b,tracks,vias):
    from haslam.stage.shoulder import allocate
    return allocate(b,tracks,vias,DRIVE)


def network(lines,width,holes,pins,drive,*,basis=False,contacts=()):
    """Voltage solve on snapped route graph, with barrel and terminal shorts."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.linalg import spsolve
    m={}
    def key(p,z):
        return (round(p[0]*8,4),round(p[1]*8,4),z)
    def node(p,z):
        return m.setdefault(key(p,z),len(m))
    edges=[]
    for (_,z,a,c),w in zip(lines,width):
        edges.append((node(a,z),node(c,z),1.724e-5*np.hypot(c[0]-a[0],c[1]-a[1])/(w*(.0152 if z==2 else .035))))
    # A filled barrel can leave an SMD contact without a top track.
    for name in dict.fromkeys((*drive,*contacts)):
        x,y,dual=pins[name]
        if not dual and any((x,y)==(u,v) for u,v,_ in holes):
            node((x,y),0)
    heights=[0,1.54,1.31]
    for x,y,drilled in holes:
        links=[(z,m[key((x,y),z)]) for z in (0,2,1) if key((x,y),z) in m]
        for (u,a),(v,c) in zip(links,links[1:]):
            edges.append((a,c,1.724e-5*abs(heights[u]-heights[v])/(np.pi*drilled*.025)))
    a,c,r=np.array(edges).T
    a,c=a.astype(int),c.astype(int)
    mat=coo_matrix((np.r_[1/r,1/r,-1/r,-1/r],(np.r_[a,c,a,c],np.r_[a,c,c,a])),shape=(len(m),)*2).tocsc()
    rhs=np.zeros((len(m),4))
    for name,amp in drive.items():
        x,y,dual=pins[name]
        k=next(m[key((x,y),z)] for z in ([0,1,2] if dual else [0]) if key((x,y),z) in m)
        rhs[k]+=amp
    volts=np.vstack((spsolve(mat[:-1,:-1],rhs[:-1]),np.zeros(4)))
    amps=(volts[a]-volts[c])/r[:,None]
    if not np.allclose(mat@volts,rhs,atol=1e-7):
        raise ArithmeticError('KCL failure')
    if basis=='moments':
        nodes=np.array([(x/8,y/8,heights[z]) for x,y,z in m])
        return amps,r,nodes[a],nodes[c],{key:volts[i,0] for key,i in m.items()}
    if basis:
        return amps,r
    return (amps**2*r[:,None]).sum(axis=0),amps[:len(lines)],r[:len(lines)]


def score(b,tracks,vias,cache,as_built=False,*,routed=None):
    if routed is not None:
        lines,width=routed
    elif as_built:
        lines,width=tracks,np.array([t.width for t in b.tracks])
    else:
        lines,width=expand(b,tracks,vias)
    pins={}
    barrels=defaultdict(list)
    for f in b.footprints:
        for p in f.pads:
            x,y=round(p.x*8)/8,round(p.y*8)/8
            pins[f.ref+'.'+p.number]=(x,y,bool(p.drill))
            if p.drill:
                barrels[p.net].append((x,y,1.3))
    for v in vias:
        barrels[v['net']].append((v['x'],v['y'],v['drill']))
    bynet=defaultdict(list)
    for i,t in enumerate(lines):
        bynet[t[0]].append(i)
    loss={}
    flow=np.zeros((len(lines),4))
    heat=np.zeros(len(lines))
    hits=0
    for net,drive in DRIVE.items():
        ix=bynet[net]
        strokes=tuple(lines[i] for i in ix)
        key=(strokes,width[ix].tobytes(),tuple(barrels[net]),tuple(pins[k] for k in drive))
        if key not in cache:
            cache[key]=network(strokes,width[ix],barrels[net],pins,drive)
        else:
            hits+=1
        loss[net],flow[ix],r=cache[key]
        heat[ix]=(flow[ix]**2).mean(axis=1)*r
    # Reciprocal test current on the error sense trace. Commutation currents
    # circulate between the two switches in each half bridge (separate modes).
    for net,src,sink in [('FB',['R6.2'],['U1.12']),
                         ('SW1',['Q1.'+str(j) for j in range(1,4)],['Q2.'+str(j) for j in range(5,9)]),
                         ('SW2',['Q3.'+str(j) for j in range(1,4)],['Q4.'+str(j) for j in range(5,9)])]:
        drive={k:np.ones(4)*sign/len(names) for names,sign in [(src,1),(sink,-1)] for k in names}
        ix=bynet[net]
        _,amps,_=network([lines[i] for i in ix],width[ix],barrels[net],pins,drive)
        flow[ix,0]=amps[:,0]
    return lines,width,loss,flow,heat,hits

def response(b,detail,refs,step=1.0):
    from haslam.stage.feedback import Response
    from scipy.spatial import cKDTree
    lines,width,loss,flow,heat,hits=detail
    pos={f.ref:(f.x,f.y) for f in b.footprints}
    xy=np.array(list(pos.values()))
    owner=np.array([refs.index(r) if r in refs else len(refs) for r in pos])
    tree=cKDTree(xy)
    def near(p):
        return owner[tree.query(p)[1]]
    coords=np.array([t[2:] for t in lines])
    def wire(net):
        pts=[]
        for i,(n,z,a,c) in enumerate(lines):
            if net!=n or abs(flow[i,0])<1e-7:
                continue
            d=coords[i,1]-coords[i,0]
            size=max(1,int(np.ceil(np.linalg.norm(d)/step)))
            height=[.2355,-1.305,-1.05][z]
            pts.extend((coords[i,0]+d*((j+.5)/size),flow[i,0]*d/size,height) for j in range(size))
        return tuple(map(np.array,zip(*pts)))
    active=heat>1e-9
    return Response(xy,owner,np.array([HEAT.get(r,0.) for r in pos]),coords[active].mean(axis=1),
                    heat[active],near,[wire('SW1'),wire('SW2')],wire('FB'),np.sqrt(390000*.035/24))


def measure(board,tracks,vias,cache,step=1.):
    detail=score(board,tracks,vias,cache)
    refs=[f.ref for f in board.footprints if f.ref in HEAT or f.ref in ('R1','R2','F1','F2','R6','R7') if not f.locked]
    model=response(board,detail,refs,step)
    zero=np.zeros((len(refs)+1,2))
    return (np.array([sum(detail[2].values()).mean(),model.thermal(zero)[0],
                     .1*np.sqrt(model.noise(zero)[0])]),detail,model,refs)
