# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Local KiCad pad-to-pad mounting multiports, mm at input and SI in M2."""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import numpy as np
from shapely import affinity,union_all
from shapely.geometry import LineString,Point,Polygon,box
from haslam.board.kicad_file import load
from haslam.board.sexpr import kids,first,value,parse
from haslam.board.transform import place_geom
from haslam.place.legalize import pad_shape
from haslam.em.kicad import layers_of,_arc_points
from broadband import BAND,GRANT
from mesh2 import Copper,Barrel,Contact,build
from prism import extrude
from banks5 import Bank

PCB = Path(__file__).with_name('banks5.kicad_pcb')
PORTS = ((('J1.1','J1.2'),('C1','C2','C3')),(('J2.1','J2.2'),('C6','C7')))


def saved_fills(path):
    """Use only actual saved fill polygons. Caller must refill after edits."""
    root = parse(Path(path).read_text(encoding='utf-8-sig'))
    nets = {n[1]:n[2] for n in kids(root,'net')}
    for zone in kids(root,'zone'):
        if first(zone,'keepout'):
            continue
        code = value(zone,'net')
        net = value(zone,'net_name') or nets.get(code,code)
        if not net:
            continue
        fills = list(kids(zone,'filled_polygon'))
        if not fills:
            raise ValueError("refill and save zones before extraction")
        for fill in fills:
            pts = [(float(x),float(y)) for _,x,y in kids(first(fill,'pts'),'xy')]
            yield net,value(fill,'layer'),Polygon(pts).buffer(0)


def si(g):
    return affinity.scale(g,.001,.001,origin=(0.,0.))


def geometry(path,bus,refs,*,window=None,plating=.020,sides=8,simplify=.015,
             span=1.,pins=None,inset=0.,drives=None):
    """Return local mesh and signed port drives for an ordered bank.

    Restrict to the two port nets. A window cuts both nets with insulating
    boundaries. Spans, plating and polygon simplification in mm.
    """
    b = load(path)
    if b.stackup.source=='default' or simplify<0 or not 0<plating<.2:
        raise ValueError("explicit board stack and valid plating required")
    layers = {l.name:l for l in layers_of(b.stackup)}
    heights = {name:(l.z+l.t/2)*.001 for name,l in layers.items()}
    pairs = [tuple(bus)]+[tuple((pins or {}).get(ref,(ref+'.1',ref+'.2'))) for ref in refs]
    if drives is not None:
        pairs = [pair for drive in drives for pair in drive]
    if any(len(p)!=2 for p in pairs) or len(pairs)<2:
        raise ValueError("supply explicit bus and device pad pairs")
    ports = {name:[] for p in pairs for name in p}
    pads = []
    for f in b.footprints:
        for p in f.pads:
            name = f.ref+'.'+p.number
            for l in p.layers:
                if l in layers:
                    g = place_geom(pad_shape(p,l),f.x,f.y,f.rot,f.side)
                    pads.append((p.net,l,g,p))
                    if name in ports:
                        ports[name].append((p.net,l,g))
    if any(len(v)!=1 for v in ports.values()):
        raise ValueError("expected one SMD land per terminal")
    if drives is None:
        nets = tuple(ports[n][0][0] for n in bus)
        if not all(nets) or nets[0]==nets[1] or any(tuple(ports[n][0][0] for n in pair)!=nets for pair in pairs):
            raise ValueError("port nets or polarity disagree")
        drives = [[(bus[0],a),(b,bus[1])] for a,b in pairs[1:]]
    else:
        nets = {v[0][0] for v in ports.values()}
        if not all(nets) or any(ports[a][0][0]!=ports[b][0][0] or a==b for a,b in pairs):
            raise ValueError("each driven copper path must stay on one net")
    clip = box(*window) if window is not None else None
    shapes = {}
    def add(net,l,g):
        if net in nets and l in layers:
            if clip is not None:
                g = g.intersection(clip)
            if g.area:
                shapes.setdefault((net,l),[]).append(g)
    for net,l,g,p in pads:
        if net in nets and (clip is None or clip.intersects(g)):
            if getattr(p,'drill',0):
                raise ValueError("unsupported plated pad in mounting region")
            add(net,l,g)
    for net,l,g in saved_fills(path):
        add(net,l,g)
    for net,per in (getattr(b,'copper',None) or {}).items():
        for l,polys in per.items():
            for poly in polys:
                add(net,l,poly)
    for t in b.tracks:
        if t.net in nets:
            pts = _arc_points(t) if t.mid else (t.start,t.end)
            add(t.net,t.layer,LineString(pts).buffer(t.width/2,quad_segs=8))
    vias = []
    for v in b.vias:
        if v.net not in nets:
            continue
        ring = Point(v.x,v.y).buffer(v.size/2,quad_segs=4)
        if clip is not None and not clip.intersects(ring):
            continue
        if clip is not None and not clip.contains(ring):
            raise ValueError("window cuts via")
        lo,hi = sorted(heights[l] for l in v.layers)
        for l,z in heights.items():
            if lo<=z<=hi:
                add(v.net,l,ring)
        vias.append(Barrel(v.net,(v.x*.001,v.y*.001),lo,hi,
                           (v.drill+plating)*.0005,plating*.001,sides))
    contacts = []
    for name,[(net,l,g)] in ports.items():
        if clip is not None and not clip.covers(g):
            raise ValueError("window cuts terminal")
        if inset<0 or g.buffer(-inset).is_empty:
            raise ValueError("invalid contact inset")
        face = g.buffer(-inset) if inset else g
        contacts.append(Contact(name,net,heights[l],si(face.simplify(simplify))))
    copper = []
    for (net,l),polys in shapes.items():
        merged = union_all(polys).simplify(simplify)
        # Preserve the exact active land boundaries through simplification.
        active = [c.shape for c in contacts if c.net==net and c.z==heights[l]]
        copper.append(Copper(net,heights[l],union_all([si(merged),*active]),layers[l].t*.001))
    return build(copper,contacts,vias,span=span*.001),drives


@dataclass
class Mount:
    refs: tuple
    digest: str
    mesh: object
    assembly: tuple
    ports: object

    def reduced(self,order=4):
        """Increase order until both complex and dissipative parts agree."""
        if order==0:
            return self.ports
        freq = np.geomspace(1e4,self.ports.band,101)
        ref = self.ports.impedance(freq)
        def norm(z):
            return np.linalg.norm(z,axis=(1,2))
        while order<=16:
            trial = self.ports.compact(order)
            delta = trial.impedance(freq)-ref
            if max(np.max(norm(delta)/norm(ref)),
                   np.max(norm(delta.real)/norm(ref.real)))<.001:
                return trial
            order += 2
        return self.ports


def extract(path,bus,refs,*,depth=2,grant=GRANT,**kwargs):
    digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    mesh,drives = geometry(path,bus,refs,**kwargs)
    assembly = extrude(mesh,drives,depth,band=BAND,grant=grant,assembly=True)
    from diffusion import reduce
    field = reduce(*assembly[0])
    if hashlib.sha256(Path(path).read_bytes()).hexdigest()!=digest:
        raise ValueError("PCB changed during extraction")
    return Mount(tuple(refs),digest,mesh,assembly,field.ports)


class Mounted:
    """Reusable snapshot. Keep only port spectra across operating points."""
    def __init__(self,provider,mounts,order=4):
        if len(mounts)!=2 or mounts[0].digest!=mounts[1].digest:
            raise ValueError("expected two banks from the same PCB")
        a,b = (m.mesh for m in mounts)
        for net in set(a.nets).intersection(b.nets):
            # Two separate operators cannot both own the same return.
            # Require disjoint local windows for a common plane.
            x,y = (m.xyz[np.asarray(m.nets)==net,:,:2].reshape(-1,2) for m in (a,b))
            if np.all(np.minimum(x.max(0),y.max(0))>np.maximum(x.min(0),y.min(0))):
                raise ValueError("overlapping bank regions on "+net)
        self.digest = mounts[0].digest
        self.provider = provider
        self.models = getattr(provider,'models',{})
        self.fields = tuple((m.refs,m.reduced(order)) for m in mounts)

    def __call__(self,*conditions):
        result = []
        for bank,(refs,field) in zip(self.provider(*conditions),self.fields,strict=True):
            if bank.mutual or bank.field is not None or any(p.mount_L or p.mount_R for p in bank.parts):
                raise ValueError("mount already included")
            if tuple(p.ref for p in bank.parts)!=refs:
                raise ValueError("ordered references differ from PCB ports")
            result.append(Bank(bank.parts,field=field))
        return tuple(result)
