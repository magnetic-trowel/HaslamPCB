# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fabricated two-layer copper shared by field and thermal assembly. mm unless noted."""
from dataclasses import dataclass
import numpy as np
import shapely as sh
from mount5 import load,saved_fills,pad_shape,place_geom,si
from mesh2 import Copper,Barrel,Contact,build
from thermal86 import Domain,Native,triangulate
from bench86 import condition
from feedback9b import port_drives


@dataclass(frozen=True)
class Process:
    foil: float = 1.          # relative to specified finish
    etch: float = 0.          # radial removal, negative for growth
    dx: float = 0.            # global drill registration
    dy: float = 0.
    plating: float = .020
    core: float = 1.
    er: float = 4.2
    conductivity: float = 1.

    def __post_init__(self):
        if (not np.isfinite(list(vars(self).values())).all() or self.er<1 or
                min(self.foil,self.plating,self.core,self.conductivity)<=0):
            raise ValueError('invalid build')


# Deliberate sensitivity examples only. Positive and negative registration vectors.
BUILDS = (Process(),Process(.9,.012,.03,-.02,.016,1.08,3.95,.9),
          Process(1.1,-.012,-.03,.02,.024,.92,4.45,1.1))


def shape_board(path,p,*,board=None,fills=None):
    b = load(path) if board is None else board
    s = b.stackup
    if s.source!='file' or s.copper!=['F.Cu','B.Cu'] or b.graphics or b.copper:
        raise ValueError('expected explicit two-layer staging board')
    layers = s.copper
    shapes,pads = {},{}
    def add(net,layer,g):
        shapes.setdefault((net,layer),[]).append(g)
    # KiCad may serialize by a fresh UUID. Stabilize polygon overlay,
    # simplification and mesh order before assigning any field unknowns.
    for f in sorted(b.footprints,key=lambda f:f.ref):
        for pad in sorted(f.pads,key=lambda a:a.number):
            if pad.kind!='smd' or pad.shape not in ('rect','circle') or 'F.Cu' not in pad.layers:
                raise ValueError('unsupported land')
            g = place_geom(pad_shape(pad,'F.Cu'),f.x,f.y,f.rot,f.side)
            key = f.ref+'.'+pad.number
            net = pad.net or '@'+key
            add(net,'F.Cu',g)
            contact = g.buffer(-p.etch,join_style='mitre')
            if not contact.area:
                raise ValueError('lost contact')
            if key in pads:
                prior_net,prior = pads[key]
                if prior_net!=net:
                    raise ValueError('conflicting repeated pad')
                contact = prior.union(contact)
            pads[key] = net,contact
    for t in sorted(b.tracks,key=lambda t:(t.net or "",t.layer,t.start,t.end,t.width)):
        if t.mid or t.width<=2*p.etch:
            raise ValueError('unsupported or vanished track')
        add(t.net,t.layer,sh.LineString([t.start,t.end]).buffer(t.width/2,quad_segs=8))
    for net,layer,g in (saved_fills(path) if fills is None else fills):
        add(net,layer,g)
    holes = []
    for v in sorted(b.vias,key=lambda v:(v.net or "",v.x,v.y,v.size,v.drill)):
        if v.type!='through' or v.drill<=0 or v.size/2-p.etch<=np.hypot(p.dx,p.dy)+v.drill/2+p.plating:
            raise ValueError('insufficient annulus')
        for layer in layers:
            add(v.net,layer,sh.Point(v.x,v.y).buffer(v.size/2,quad_segs=4))
        holes.append((v.net,v.x+p.dx,v.y+p.dy,(v.drill+p.plating)/2))
    copper = {}
    for key,parts in shapes.items():
        g = sh.union_all(parts)
        if p.etch:
            g = g.buffer(-p.etch,join_style='mitre')
        copper[key] = g.simplify(.015)
    for net,g in pads.values():
        copper[net,'F.Cu'] = copper[net,'F.Cu'].union(g)
    outline = sh.union_all(b.outline)
    for layer in layers:
        polys = [g for (net,l),g in copper.items() if l==layer]
        if polys:
            a,c = sh.STRtree(polys).query(polys,predicate='intersects')
            if np.any(a!=c) or not all(outline.covers(g) and g.area for g in polys):
                raise ValueError('short, lost copper or edge violation')
    return outline,copper,pads,holes,np.array(s.cu_thickness)*p.foil,s.gaps[0]*p.core


class Fabricated(Domain):
    def __init__(self,path,d,p,span=1.5,*,snapshot=None,probes=()):
        inputs = dict(snapshot or {})
        if inputs:
            from hashlib import sha256
            if inputs.pop('sha')!=sha256(path.read_bytes()).hexdigest():
                raise ValueError('stale copper snapshot')
        outline,cu,pads,holes,foil,gap = shape_board(path,p,**inputs)
        self.outline = outline
        self.gap_m = gap*.001
        self.conductivity = p.conductivity
        self.spacing_mm = gap+sum(foil)/2
        self.top = self.spacing_mm
        self.thickness = foil*.001
        z = {'F.Cu':self.top*.001,'B.Cu':0.}
        self.drives = port_drives(d)
        names = sorted({k for drive in [*self.drives,*probes] for pair in drive for k in pair})
        contacts = [Contact(k,pads[k][0],z['F.Cu'],si(pads[k][1])) for k in names]
        nets = {c.net for c in contacts}
        sheets = [Copper(n,z[l],si(g),self.thickness[int(l=='B.Cu')])
                  for (n,l),g in cu.items() if n in nets]
        vias = [Barrel(n,(x*.001,y*.001),0.,self.top*.001,r*.001,p.plating*.001,8)
                for n,x,y,r in holes if n in nets]
        self.mesh = condition(build(sheets,contacts,vias,span=span*.001))
        disks = [sh.Point(x,y).buffer(r,quad_segs=2) for _,x,y,r in holes]
        self.holes = sh.union_all(disks)
        self.rim = np.array([[a,b] for g in disks for a,b in zip(g.exterior.coords,list(g.exterior.coords)[1:])]).reshape(-1,2,2)
        self.plating = np.full(len(self.rim),p.plating*.001)
        self.foils = [sh.union_all([g for (n,l),g in cu.items() if l==layer]).difference(self.holes)
                      for layer in z]
        # A zero-area point touch has no finite contact conductance. Separate
        # those vertices on the thermal mesh so they cannot share a FEM node.
        for i,g in enumerate(self.foils):
            parts = sh.get_parts(g)
            a,b = sh.STRtree(parts).query(parts,predicate='touches')
            if len(a):
                points = sh.union_all(sh.intersection(parts[a],parts[b]))
                if points.length:
                    raise ValueError('unexpected touching edge')
                self.foils[i] = g.difference(points.buffer(.002,quad_segs=1))
        self.patches = [len(sh.get_parts(g)) for g in self.foils]
        self.contacts = dict(U1=18.,L1=24.,**{k:35. for k in d.bank})
        if not d.integrated:
            self.contacts.update(Q1=18.,Q2=18.)
        self.pads = [sh.union_all([g for k,(_,g) in pads.items() if k.split('.')[0]==ref])
                     for ref in self.contacts]
        self.lines = [g.boundary for g in [outline,*self.foils,*self.pads,self.holes]]
        # Broadside overlap to fixed-potential copper. No fringing or coplanar C.
        overlap = sum(g.intersection(h).difference(self.holes).area for (n,l),g in cu.items() if n=='SW'
                      for (m,k),h in cu.items() if k!=l and m in ('VIN','GND','OUT'))
        self.switch_F = 8.8541878128e-12*p.er*overlap*1e-6/self.gap_m

    def thermal(self,reference=False,pitch=1.5,h=40.):
        tri = triangulate(self.lines,self.outline,pitch,holes=self.holes)
        return Native(self,tri,reference,h)
