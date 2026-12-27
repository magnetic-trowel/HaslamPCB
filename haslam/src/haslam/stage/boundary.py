# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Local copper growth under a resistance, area and perimeter objective."""
import hashlib
import sqlite3
import numpy as np


class Store:
    """One content-addressed database per experiment and host. No object deserialization."""
    def __init__(self,path):
        self.db=sqlite3.connect(path)
        self.db.execute('CREATE TABLE IF NOT EXISTS objects(k BLOB PRIMARY KEY,v BLOB)')
        self.counts={}

    def fetch(self,kind,description,compute):
        digest=hashlib.sha256(repr(('boundary-v1',kind,description)).encode()).digest()
        item=self.db.execute('SELECT v FROM objects WHERE k=?',(digest,)).fetchone()
        counter=self.counts.setdefault(kind,[0,0])
        counter[1]+=1
        if item:
            counter[0]+=1
            return item[0]
        value=compute()
        self.db.execute('INSERT OR IGNORE INTO objects VALUES (?,?)',(digest,value))
        return value

    def flush(self):
        self.db.commit()


def evolve(state,drive,heat,stage,store,price=1.):
    """Relax local widths against I²R, smooth adjoining boundaries, clip at obstacles."""
    plan,lines,w,vs=state
    ends=np.array([t[2:] for t in lines])
    length=np.linalg.norm(ends[:,1]-ends[:,0],axis=1)
    hot=np.array([n in plan.aggressors for n,*_ in lines])
    mask=np.array([n in drive for n,*_ in lines])
    # R(w) = sheet resistance times length / width. Each unit area on a
    # switching node additionally charges its local plane capacitance.
    beta=heat*w/np.maximum(length,1e-8)
    ids=np.flatnonzero(mask)
    rho=np.where(hot,price*.00024,.000055)
    goal=np.sqrt(beta/rho)
    margin=np.maximum(0,(goal-w)*.5)
    # A small apron joins turns even on branches carrying only ripple.
    margin=np.where(mask,np.maximum(margin,np.where(hot,.22,.55)),0.)
    if stage==1:
        margin[hot]=0.
    if stage>=2:
        # Geometry graph, no smoothing across a different net or layer.
        groups={}
        for i in ids:
            for p in ends[i]:
                groups.setdefault((*lines[i][:2],*p),[]).append(i)
        links=np.array([(i,j) for group in groups.values() for i in group for j in group if i!=j],int).reshape(-1,2)
        i,j=links.T
        deg=np.bincount(i,minlength=len(w))
        for _ in range(5):
            adjacent=np.bincount(i,weights=margin[j],minlength=len(w))
            step=beta/np.maximum(.01,w+2*margin)**2-rho
            direction=step/rho+.4*(adjacent-deg*margin)
            margin=np.maximum(0,margin+.18*direction/(1+deg))
    # Clearance is resolved independently on each side, after growth.
    from .commutate import pours
    from .redistribute import spreading_width
    width=spreading_width(state,drive,margin,switches=stage>=2)
    polygons=pours(state,drive,margin,exclude=plan.voids,switches=stage>=2,store=store)
    return polygons,width,float(np.dot(length[hot],width[hot]))


def overlays(b,metal,loss,*,voids=(),exclude=(),layers=None):
    """Add parallel branches between plated contacts. Require refill and validation."""
    import shapely as sh
    zones=[]
    if layers is None:
        layers=(b.stackup.copper[-1],)
    # Keep away from narrow sensing leads and their vias on shared net names.
    guard=sh.union_all([sh.LineString([t.start,t.end]).buffer(.4) for t in b.tracks
                        if t.width<=.161 and t.net in loss]+list(voids))
    for layer in layers:
        used=sh.union_all([g for net in metal for g in metal[net].get(layer,[])])
        spare=b.outline[0].buffer(-.55).difference(guard.buffer(.04))
        for net in sorted(loss,key=lambda n:-np.mean(loss[n])):
            if net in exclude:
                continue
            vias=[sh.Point(v.x,v.y) for v in b.vias if v.net==net]
            if len(vias)<2:
                continue
            shape=sh.union_all([g for gs in metal.get(net,{}).values() for g in gs])
            # Allow extension through an existing same-net zone, never displace
            # foreign filled copper. Order new proposals by baseline loss.
            foreign=sh.union_all([g for n in metal if n!=net for g in metal[n].get(layer,[])])
            proposed=shape.buffer(.35).intersection(spare).difference(foreign.buffer(.25))
            for part in sh.get_parts(proposed.simplify(.075)):
                if part.geom_type!='Polygon' or part.difference(used).area<1.:
                    continue
                if sum(part.distance(v)<.2 for v in vias)<2:
                    continue
                part=part.intersection(spare)
                if part.geom_type!='Polygon' or part.is_empty:
                    continue
                zones.append(dict(net=net,layer=layer,outline=list(part.exterior.coords)[:-1],
                                  holes=[list(q.coords)[:-1] for q in part.interiors]))
                spare=spare.difference(part.buffer(.25))
    return zones
