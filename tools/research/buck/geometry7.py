# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""M7 parametric module and differential host. Dimensions in mm."""
from dataclasses import dataclass,replace,asdict
import hashlib
from itertools import combinations
from pathlib import Path
import numpy as np
from shapely import union_all
from shapely.geometry import LineString,Point,box
from coupon6 import Fixture,PCB,PADS,PORTS,NAMES,CONTACTS,pads,tracks
from mount5 import geometry,extrude,GRANT,BAND,load,pad_shape,place_geom
from joint_heat5 import board_model

POP = 'BAAA'
HOST = ('J3','J4')
NETS = ('','VIN','GND','OUT','','SW','P','N')
PORT_KEY = tuple(tuple(group) for group in PORTS)
BOUNDS = np.array([[7.75,8.25],[.4,.74],[.35,1.05]])


@dataclass(frozen=True)
class Design:
    x: float = 8.
    width: float = .56
    via: float = .7
    route: str = 'back'
    angle: int = 0
    return_width: float = .5
    rail: float = .6
    host_shift: float = 0.

    def snap(self,grid=.01):
        if self.route not in ('back','front','parallel','double') or self.angle not in (0,90):
            raise ValueError("unsupported topology")
        z = np.round(np.rint(self.vector()/grid)*grid,5)
        if not np.isfinite(z).all() or np.any(z<BOUNDS[:,0]) or np.any(z>BOUNDS[:,1]):
            raise ValueError("outside routing window")
        extra = np.round(np.rint(np.array([self.return_width,self.rail,self.host_shift])/grid)*grid,5)
        w,r,s = map(float,extra)
        if not (.4<=w<=1.2 and .4<=r<=.8 and -1.5<=s<=.9):
            raise ValueError("outside return or host window")
        return replace(self,x=float(z[0]),width=float(z[1]),via=float(z[2]),
                       return_width=w,rail=r,host_shift=s)

    def vector(self):
        return np.array([self.x,self.width,self.via])


def render(d,grid=.01):
    d = d.snap(grid)
    lines = [PCB.read_text().split('  (gr_rect')[0],
        '  (gr_rect (start -3 -4) (end 15 12) (stroke (width 0.05) (type default)) (fill none) (layer "Edge.Cuts"))']
    for ref in PADS:
        terminals = list(pads(ref))
        angle = d.angle if ref=='C4' else 0
        x,y,_ = terminals[0]
        if ref in HOST:
            y += d.host_shift
        if d.angle and ref in ('C2','C3'):
            x = {'C2':4.55,'C3':5.6}[ref]
        if ref=='C4':
            x,y = (d.x-1.6,3) if angle else (d.x,2)
        lines += [f'  (footprint "Control" (layer "F.Cu") (at {x} {y} {angle})',
                  f'    (property "Reference" "{ref}" (at 0 -1) (layer "F.SilkS") (hide yes) (effects (font (size 0.6 0.6) (thickness 0.1))))']
        for i,(u,v,net) in enumerate(terminals,1):
            dx,dy = u-terminals[0][0],v-terminals[0][1]
            lines.append(f'    (pad "{i}" smd rect (at {dx} {dy} {angle}) (size 0.8 0.8) (layers "F.Cu") (net {net} "{NETS[net]}"))')
        lines.append('  )')
    def segment(a,b,w,net,layer='F.Cu'):
        lines.append(f'  (segment (start {a[0]:.4f} {a[1]:.4f}) (end {b[0]:.4f} {b[1]:.4f}) (width {w}) (layer "{layer}") (net {net}))')
    for i,(x,y,u,v,w,n) in enumerate(tracks(d.width)):
        if n in (6,7):
            y,v = y+d.host_shift,v+d.host_shift
        if n in (3,5):
            w = d.rail
        if i not in (1,2,3):
            segment((x,y),(u,v),w,n)
    if d.angle:
        segment((d.x-1.6,2),(d.x-1.6,3),.35,1)
        segment((d.x+.4,3),(d.x+.4,4),.35,2)
    x = d.via
    segment((x,4),(9.5,4),d.width,2)
    segment((x,8),(5,8),d.rail,2)
    if d.route in ('front','parallel'):
        segment((x,4),(x,8),d.rail,2)
    if d.route!='front':
        for u in ([x,x+.75] if d.route=='double' else [x]):
            if u>1.35:
                raise ValueError("via inside source land keepout")
            segment((u,4),(u,8),d.return_width,2,'B.Cu')
            for y in (4,8):
                lines.append(f'  (via (at {u:.4f} {y}) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net 2))')
    return '\n'.join(lines+[')',''])


def inspect(path):
    """Independent polygon checks after snapping, before meshing."""
    b = load(path)
    outline = b.outline[0].buffer(-.25)
    copper,bodies = {},[]
    def add(layer,net,g):
        if not outline.covers(g):
            raise ValueError("edge setback")
        copper.setdefault((layer,net),[]).append(g)
    for f in b.footprints:
        lands = []
        for p in f.pads:
            g = place_geom(pad_shape(p,'F.Cu'),f.x,f.y,f.rot,f.side)
            add('F.Cu',p.net,g)
            lands.append(g)
        bodies.append(union_all(lands).envelope)
    if any(a.distance(b)<.15-1e-8 for a,b in combinations(bodies,2)):
        raise ValueError("component overlap")
    for t in b.tracks:
        if t.width<.2 or t.mid:
            raise ValueError("unsupported track")
        add(t.layer,t.net,LineString([t.start,t.end]).buffer(t.width/2))
    for v in b.vias:
        if v.drill<.2 or v.size-v.drill<.3:
            raise ValueError("via annulus")
        for layer in v.layers:
            add(layer,v.net,Point(v.x,v.y).buffer(v.size/2))
    shapes = {k:union_all(p) for k,p in copper.items()}
    for ((l,n),a),((m,o),c) in combinations(shapes.items(),2):
        if l==m and n!=o and a.distance(c)<.15-1e-8:
            raise ValueError("net clearance")
    for (layer,net),g in shapes.items():
        # Reject floating islands and narrow necks before a field solve.
        pieces = list(getattr(g,'geoms',[g]))
        for part in pieces:
            eroded = part.buffer(-.099)
            if eroded.is_empty or eroded.geom_type!='Polygon':
                raise ValueError("sliver or neck")
            if len(pieces)>1 and not any(v.net==net and part.covers(Point(v.x,v.y)) for v in b.vias):
                raise ValueError("island")
    return len(b.vias)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def compose(module,host):
    """Union independent mesh partitions before integrating mutual terms."""
    if set(module.nets)&set(host.nets):
        raise ValueError("shared nets require a monolithic extraction")
    offset = len(module.electrodes)
    return replace(module,xyz=np.concatenate((module.xyz,host.xyz)),
                   thickness=np.r_[module.thickness,host.thickness],
                   sheet=np.r_[module.sheet,host.sheet],nets=module.nets+host.nets,
                   electrodes=module.electrodes+host.electrodes,
                   pads=module.pads+tuple(i+offset if i>=0 else -1 for i in host.pads))


def partition(path,span,host=False):
    drives = [PORTS[1]] if host else PORTS[:1]+PORTS[2:]
    return geometry(path,(),(),span=span,drives=drives)[0]


def extract(path,span,mode,cache=None):
    if mode=='monolithic':
        mesh = geometry(path,(),(),span=span,drives=PORTS)[0]
    elif mode in ('composed','isolated'):
        mesh = compose(partition(path,span),partition(path,span,True))
    else:
        raise ValueError("unknown integration mode")
    args,geo = extrude(mesh,PORTS,2,band=BAND,grant=GRANT,assembly=True,cache=cache)
    if mode=='isolated':
        # Remove magnetic cross terms only. Keep the receiver impedance
        # and common thermal substrate as controls.
        _,depth,B,avg = geo[:4]
        host = np.isin(mesh.nets,['P','N'])
        tang = np.asarray(abs(B).T @ np.repeat(host.astype(float),3)).ravel()>0
        vertical = np.asarray(abs(avg).T @ np.tile(host.astype(float),depth)).ravel()>0
        pick = np.r_[np.tile(tang,depth),vertical]
        if not pick.any() or pick.all():
            raise ValueError("missing host partition")
        args[1][pick[:,None]!=pick[None,:]] = 0.
    return args,geo


class Layout(Fixture):
    def __init__(self,path,span=.9,mode='composed',ports=PORT_KEY,expected=None,*,cache=None):
        self.digest = digest(path)
        if ports!=PORT_KEY or (expected is not None and expected!=self.digest):
            raise ValueError("stale board or port order")
        self.span,self.route = span,mode
        self.vias = inspect(path)
        work = None if cache is None else cache.copy()
        self.incremental = work is not None
        self.a = extract(path,span,mode,work)
        self.board,self.transfer = board_model(path,self.a,{k:CONTACTS.get(k,35.) for k in NAMES},
                                               pitch=.2,h=40.,cache=work)
        self.mask = None
        self.configure(POP)
        if digest(path)!=self.digest:
            raise ValueError("changed during extraction")
        if cache is not None:
            cache.update(work)

    def configure(self,pop):
        if pop!=POP:
            raise ValueError("fixed M7 population")
        super().configure(pop)
