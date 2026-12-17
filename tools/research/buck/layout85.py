# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Continuous-angle shortcuts, parallel routes and connected KiCad zones."""
from dataclasses import replace
from itertools import combinations
from random import Random
from math import dist
import json
import os
import subprocess
from shapely import union_all
from shapely.geometry import Point,LineString,box,Polygon
from layout84 import family as trees, pins, placement, signature
from geometry7 import NETS,inspect,digest
from mount5 import saved_fills
from release7 import reopen

LAYERS = ('F.Cu','B.Cu')
DOMAIN = box(-2.65,-3.65,14.65,11.65)


def copper(b,l,exclude=()):
    for i,((a,c,n,k),w) in enumerate(zip(b.traces,b.widths,strict=True)):
        if l==k and i not in exclude:
            yield n,LineString([a,c]).buffer(w/2)
    for x,y,n in b.vias:
        yield n,Point(x,y).buffer(.3)
    if l==0:
        for x,y,n,_ in pins(b.sites):
            yield n,box(x-.4,y-.4,x+.4,y+.4)


def snap(p):
    return tuple(round(x,3) for x in p)


def shortcut(b,rng):
    # Trim a degree-two corner by independently chosen distances. Leave
    # branches, pad endpoints, via launches and the L1 escape intact.
    fixed = {(x,y,0) for x,y,_,_ in pins(b.sites)}
    fixed.update((x,y,l) for x,y,n in b.vias for l in range(2))
    pairs = list(combinations(range(1,len(b.traces)),2))
    rng.shuffle(pairs)
    for i,j in pairs:
        a,c,n,l = b.traces[i]
        d,e,m,k = b.traces[j]
        common = {a,c}&{d,e}
        if n>5 or (m,k)!=(n,l) or not common:
            continue
        p, = common
        if (*p,l) in fixed or sum(l==z and p in (x,y) for x,y,_,z in b.traces)!=2:
            continue
        a = a if c==p else c
        e = e if d==p else d
        if a[0]==e[0] or a[1]==e[1]:
            continue
        barriers = [g for net,g in copper(b,l) if net!=n]
        for _ in range(8):
            def trim(q):
                f = rng.uniform(.3,.83)
                return snap([x+f*(y-x) for x,y in zip(p,q)])
            u,v = trim(a),trim(e)
            if abs(abs(u[0]-v[0])-abs(u[1]-v[1]))<.08:
                continue
            w = min(b.widths[i],b.widths[j])
            g = LineString([u,v]).buffer(w/2)
            if any(g.distance(h)<.21 for h in barriers):
                continue
            t = list(b.traces)
            t[i],t[j] = (a,u,n,l),(v,e,n,l)
            return replace(b,traces=tuple(t)+((u,v,n,l),),widths=b.widths+(w,))
    raise ValueError('no corner')


def loops(g):
    return sum(len(p.interiors) for p in getattr(g,'geoms',[g]))


def bypass(b,rng):
    order = list(range(1,len(b.traces)))
    rng.shuffle(order)
    for i in order:
        a,c,n,l = b.traces[i]
        length = dist(a,c)
        if length<2.5 or n>5:
            continue
        dx,dy = [(y-x)/length for x,y in zip(a,c)]
        shapes = list(copper(b,l))
        old = union_all([g for k,g in shapes if k==n])
        for sign in rng.sample([-1,1],2):
            for gap in (1.35,1.,.84):
                w = rng.choice([.28,.4,.52])
                def point(t,h):
                    return snap((a[0]+t*dx-sign*h*dy,a[1]+t*dy+sign*h*dx))
                offset = rng.uniform(.32,.63)
                path = [a,point(offset,gap),point(length-offset,gap),c]
                g = LineString(path).buffer(w/2)
                if not DOMAIN.covers(g) or any(g.distance(h)<.21 for k,h in shapes if k!=n):
                    continue
                if loops(old.union(g))!=loops(old)+1:
                    continue
                extra = tuple((x,y,n,l) for x,y in zip(path,path[1:]))
                return replace(b,traces=b.traces+extra,widths=b.widths+(w,)*3),n,l
    raise ValueError('no bypass')


def family(seed):
    tree,cuts,_ = trees(seed)
    rng = Random(850000+seed)
    b = shortcut(tree[0],rng)
    parallel,n,l = bypass(b,rng)
    choices = [(a,c,k,z) for a,c,k,z in b.traces if k!=n and k<6 and dist(a,c)>=2]
    if not choices:
        raise ValueError('no pour')
    a,c,net,layer = rng.choice(choices)
    x,y = [(p+q)/2 for p,q in zip(a,c)]
    def zone(radius):
        return net,layer,tuple(map(snap,box(x-radius,y-radius,x+radius,y+radius)
                                    .intersection(DOMAIN).exterior.coords[:-1]))
    pour = zone(rng.uniform(1.9,3.4))
    kind = ('parallel','angle','pour')[seed%3]
    if kind=='parallel':
        pair = [(b,pour),(parallel,pour)]
    elif kind=='angle':
        # Preserve the bypass and its endpoints. Pick a second corner.
        more = shortcut(b,rng)
        if any(p not in {v for t in more.traces for v in t[:2]} for p in
               (parallel.traces[-3][0],parallel.traces[-1][1])):
            raise ValueError('bypass endpoint')
        pair = [(parallel,pour),(replace(more,traces=more.traces+parallel.traces[-3:],
                                         widths=more.widths+parallel.widths[-3:]),pour)]
    else:
        pair = [(parallel,pour),(parallel,zone(1.35))]
    return pair,dict(kind=kind,placement=placement(b.sites),tree=signature(cuts),branch=(n,l))


def render(b,zone):
    n,l,poly = zone
    pts = ' '.join(f'(xy {x} {y})' for x,y in poly)
    return b.render()[:-2]+f'''  (zone (net {n}) (net_name "{NETS[n]}") (layer "{LAYERS[l]}") (hatch edge 0.5)
    (connect_pads yes (clearance 0.25)) (min_thickness 0.2)
    (fill yes (thermal_gap 0.3) (thermal_bridge_width 0.3))
    (polygon (pts {pts})))
)
'''


def equivalent(a,b):
    """Compare same-placement candidates by net and foil before remeshing."""
    from layout84 import Routed
    if a['sites']!=b['sites'] or a['vias']!=b['vias'] or abs(a['area']-b['area'])>1e-6:
        return False
    def polygons(r):
        board = Routed(r['sites'],r['traces'],r['widths'],r['vias'])
        groups = {}
        for layer in range(2):
            for net,g in copper(board,layer):
                groups.setdefault((net,layer),[]).append(g)
        net,layer,_ = r['zone']
        groups[net,layer].extend(Polygon(p,h) for p,*h in r['fills'])
        return {k:union_all(v) for k,v in groups.items()}
    x,y = polygons(a),polygons(b)
    return x.keys()==y.keys() and all(x[k].symmetric_difference(y[k]).area<1e-12 for k in x)


def save(path,b,zone,branch):
    path.write_text(render(b,zone))
    cli = os.environ.get('HASLAM_KICAD_CLI','kicad-cli')
    out = path.with_suffix('.drc')
    subprocess.run([cli,'pcb','drc','--refill-zones','--save-board','--format','json',
                    '-o',str(out),str(path)],check=True,capture_output=True,timeout=60)
    result = json.loads(out.read_text(encoding='utf-8-sig'))
    if result['violations'] or result['unconnected_items']:
        raise ValueError('DRC')
    inspect(path)
    sha = digest(path)
    drc = reopen(path,sha)
    n,l,_ = zone
    fills = list(saved_fills(path))
    if not fills or any((k,z)!=(NETS[n],LAYERS[l]) for k,z,_ in fills):
        raise ValueError('fill identity')
    g = union_all([f for _,_,f in fills])
    if not DOMAIN.buffer(.001).covers(g):
        raise ValueError('fill boundary')
    shapes = list(copper(b,l))
    metal = union_all([v for k,v in shapes if k==n])
    if any(not p.intersects(metal) for p in getattr(g,'geoms',[g])):
        raise ValueError('island')
    if any(g.distance(v)<.15 for k,v in shapes if k!=n):
        raise ValueError('pour clearance')
    added = g.difference(metal).area
    if added<.25:
        raise ValueError('empty pour')
    k,z = branch
    holes = loops(union_all([p for net,p in copper(b,z) if net==k]))
    return dict(id=path.stem,sha256=sha,drc=drc,sites=b.sites,traces=b.traces,widths=b.widths,
                vias=b.vias,zone=zone,added=added,area=b.area()+added,holes=holes,
                fills=[[list(p.exterior.coords),*[list(h.coords) for h in p.interiors]]
                       for p in getattr(g,'geoms',[g])])
