# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Planar host constraints in the local module frame, mm. Both copper layers."""
import shapely as sh
from math import isfinite
from catalog13 import require


def geometry(host,gap):
    require(isinstance(host,dict) and set(host)=={'seam','keepouts','ports'},'invalid host fields')
    def pt(p):
        require(isinstance(p,list) and len(p)==2 and all(type(a) in (int,float) and isfinite(a) for a in p),
                'invalid host point')
        return p
    require(isinstance(host['seam'],list) and len(host['seam'])>=2
            and isinstance(host['keepouts'],list),'invalid host geometry')
    line = sh.LineString([pt(p) for p in host['seam']])
    board = sh.box(10,10,70,60)
    require(line.is_simple and board.covers(line) and line.coords[0][1]==10 and line.coords[-1][1]==60
            and line.bounds[0]>10+gap/2 and line.bounds[2]<70-gap/2 and
            all(10<y<60 for x,y in list(line.coords)[1:-1]),'invalid primary/secondary split')
    left = sh.Polygon([*line.coords,(10,60),(10,10)])
    require(left.is_valid,'invalid partition')
    shapes = []
    for loop in host['keepouts']:
        require(isinstance(loop,list) and len(loop)>=3,'invalid polygon')
        poly = sh.Polygon([pt(p) for p in loop])
        require(poly.is_valid and poly.area>0 and board.covers(poly),'invalid keepout')
        shapes.append(poly)
    require(isinstance(host['ports'],dict) and set(host['ports'])<={'J1','J2'},'invalid port map')
    for p in host['ports'].values():
        pt(p)
    return line,left,sh.union_all(shapes)


def blocks(host,gap):
    line,_,holes = geometry(host,gap)
    for poly in [line.buffer(gap/2),*sh.get_parts(holes)]:
        for y in range(11,59):
            for piece in sh.get_parts(poly.intersection(sh.box(11,y,69,y+1))):
                if piece.is_empty:
                    continue
                a,b,c,d = piece.bounds
                require(all(map(isfinite,(a,b,c,d))),'nonfinite host obstacle')
                yield ((a-11)*10,(b-11)*10,(c-11)*10,(d-11)*10,2,-2,1)


def audit(board,host,gap,fills,primary):
    from fab11 import place_geom,pad_shape
    line,left,holes = geometry(host,gap)
    groups = [[],[]]
    def add(net,g,r=0.):
        i = int(net not in primary)
        require(g.distance(line)>=gap/2+r-1e-7 and (holes.is_empty or g.distance(holes)>r)
                and (left.disjoint(g) if i else left.covers(g)),'host copper intrusion')
        groups[i].append((g,r))
    for f in board.footprints:
        if f.ref in host['ports']:
            require(sh.Point(f.x,f.y).distance(sh.Point(host['ports'][f.ref]))<1e-6,'moved fixed port')
        for pad in f.pads:
            add(pad.net,place_geom(pad_shape(pad,'F.Cu'),f.x,f.y,f.rot,f.side))
    for t in board.tracks:
        add(t.net,sh.LineString([t.start,t.end]),t.width/2)
    for v in board.vias:
        add(v.net,sh.Point(v.x,v.y),v.size/2)
    for net,_,g in fills:
        add(net,g)
    # Each side's closest edge to the seam gives a certified lower bound.
    return sum(min(g.distance(line)-r for g,r in items) for items in groups)
