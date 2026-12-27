# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Two-layer loop planner. All coordinates and design rules in board mm.

The caller supplies electrical intent (which nets share each return). Terminal
keys are opaque. Plane geometry, escape direction and branch order are derived.
"""
from dataclasses import dataclass
from itertools import pairwise
from collections import defaultdict,deque
import math
import numpy as np
import shapely as sh
from shapely.geometry import LineString,Point,Polygon
from shapely.ops import nearest_points
from return10 import Return


def from_board(board,groups,*,setback,front=(),back=(),**rules):
    """Plan an unrouted SMD region from a loaded board. Respect existing copper."""
    from mount5 import _arc_points
    if not board.outline or setback<0 or not board.stackup or board.stackup.copper!=['F.Cu','B.Cu']:
        raise ValueError('expected outlined two-layer board')
    bounds = sh.union_all(board.outline).buffer(-setback)
    blocks = {'F.Cu':list(front),'B.Cu':list(back)}
    for layer,shapes in blocks.items():
        shapes.extend(board.graphics.get(layer,[]))
        for per in board.copper.values():
            shapes.extend(per.get(layer,[]))
        for zone in board.zones:
            if layer in zone.layers:
                shapes.append(zone.outline)
        for rule in board.keepouts:
            if (layer in rule.layers or '*.Cu' in rule.layers) and (rule.tracks or rule.vias or rule.copperpour):
                shapes.append(rule.outline)
        for t in board.tracks:
            if t.layer==layer:
                points = _arc_points(t) if t.mid else (t.start,t.end)
                shapes.append(LineString(points).buffer(t.width/2))
        shapes.extend(Point(v.x,v.y).buffer(v.size/2) for v in board.vias)
    return plan(bounds,lands_from_board(board),groups,front=blocks['F.Cu'],back=blocks['B.Cu'],**rules)


@dataclass(frozen=True)
class Land:
    net: str
    shape: object

    @property
    def xy(self):
        p = self.shape.centroid
        if not self.shape.covers(p):
            p = self.shape.representative_point()
        return p.x,p.y


def copper(tracks,planes,codes,*,width,via=.6,drill=.3,clearance=.25,minimum=.2):
    """Emit routing S-expressions for a board using numeric KiCad net IDs."""
    if not 0<drill<via or width<=0:
        raise ValueError('invalid trace or drill dimensions')
    lines = []
    for net,paths in tracks.items():
        for line in paths:
            for (x,y),(u,v) in pairwise(line.coords):
                lines.append(f'(segment (start {x:.6f} {y:.6f}) (end {u:.6f} {v:.6f}) '
                             f'(width {width}) (layer "F.Cu") (net {codes[net]}))')
    for net,p in planes.items():
        lines.append(p.zone(codes[net],clearance,minimum))
        for x,y in p.sites.values():
            lines.append(f'(via (at {x} {y}) (size {via}) (drill {drill}) '
                         f'(layers "F.Cu" "B.Cu") (net {codes[net]}))')
    return '\n'.join(lines)


def lands_from_board(board):
    from mount5 import pad_shape,place_geom
    result = {}
    for f in board.footprints:
        for p in f.pads:
            key = f.ref+'.'+p.number
            if key in result or 'F.Cu' not in p.layers or getattr(p,'drill',0):
                raise ValueError('expected unique front SMD terminals')
            result[key] = Land(p.net,place_geom(pad_shape(p,'F.Cu'),f.x,f.y,f.rot,f.side))
    return result


def path(free,a,b):
    """Direct visibility, else walk triangle portals and pull the path taut."""
    line = LineString([a,b])
    if free.covers(line):
        return line
    cells = sh.get_parts(sh.constrained_delaunay_triangles(free))
    links = defaultdict(list)
    edges = {}
    source = target = None
    for i,cell in enumerate(cells):
        if cell.covers(Point(a)):
            source = i
        if cell.covers(Point(b)):
            target = i
        for u,v in pairwise(cell.exterior.coords):
            edge = tuple(sorted((u,v)))
            if edge in edges:
                j = edges[edge]
                mid = tuple((x+y)/2 for x,y in zip(u,v))
                links[i].append((j,mid))
                links[j].append((i,mid))
            edges[edge] = i
    if source is None or target is None:
        raise ValueError('terminal outside free corridor')
    q = deque([source])
    parent = {source:None}
    while q and target not in parent:
        i = q.popleft()
        for j,mid in links[i]:
            if j not in parent:
                parent[j] = i,mid
                q.append(j)
    if target not in parent:
        raise ValueError('no continuous corridor')
    points = [b]
    while target!=source:
        target,mid = parent[target]
        points.append(mid)
    out = [a]
    while points:
        for j,p in enumerate(points):
            if free.covers(LineString([out[-1],p])):
                out.append(p)
                del points[j:]
                break
        else:
            raise ValueError('portal precision failure')
    return LineString(out)


def tree(free,points):
    """Grow a shared trunk. Branches can tap the interior of existing tracks."""
    left = list(points)
    if not left:
        raise ValueError('no terminals')
    root = min(left,key=lambda a:sum(math.dist(a,b) for b in left))
    left.remove(root)
    trunk = Point(root)
    lines = []
    while left:
        a = min(left,key=lambda p:trunk.distance(Point(p)))
        left.remove(a)
        if trunk.distance(Point(a))<1e-8:
            continue
        b = nearest_points(Point(a),trunk)[1]
        segment = path(free,a,(b.x,b.y))
        lines.append(segment)
        trunk = trunk.union(segment)
    return lines,trunk


def stitches(targets,free,launch,drillable,spacing,trunk):
    """Order constrained pads first, then backtrack over conflicting hole sites."""
    options = {}
    for key,land in targets.items():
        x,y = land.xy
        rims = [land.shape.buffer(distance,quad_segs=4).exterior
                for distance in (spacing,spacing*1.5,spacing*2.5)]
        xy = sh.get_coordinates(sh.line_interpolate_point(np.array(rims)[:,None],
                                                         np.arange(32)/32,normalized=True)).round(4)
        points = sh.points(xy)
        ok = sh.covers(drillable,points)&sh.covers(free,points)
        xy = xy[ok]
        starts = np.broadcast_to((x,y),xy.shape)
        lines = sh.linestrings(np.stack((starts,xy),axis=1))
        legal = sh.covers(launch,lines)
        costs = sh.length(lines)+sh.distance(trunk,points[ok])
        candidates = [(float(cost),tuple(p)) for cost,p in zip(costs[legal],xy[legal])]
        if not candidates:
            raise ValueError('no stitch site '+key)
        options[key] = sorted(candidates)
    order = sorted(options,key=lambda k:len(options[k]))
    sites = {}
    budget = 10000
    def assign(i):
        nonlocal budget
        if i==len(order):
            return True
        key = order[i]
        for _,xy in options[key]:
            budget -= 1
            if budget<0:
                raise ValueError('stitch search budget exhausted')
            if all(math.dist(xy,p)>=spacing for p in sites.values()):
                sites[key] = xy
                if assign(i+1):
                    return True
                del sites[key]
        return False
    if not assign(0):
        raise ValueError('incompatible stitch sites')
    return sites


def plan(board,lands,groups,*,width,half,clearance=.25,via=.6,front=(),back=(),terminals=None):
    """Return {net: front centerlines}, {reference net: protected back zone}.

    groups maps each return net to its associated forward nets. Supply the
    usable board polygon after edge setbacks. Keepouts may be layer specific.
    """
    if (not board.is_valid or board.is_empty or not groups or
            not all(math.isfinite(k) and k>0 for k in (width,half,clearance,via)) or
            half<max(via,width)/2+.1):
        raise ValueError('invalid corridor rules')
    by_net = defaultdict(dict)
    for key,land in lands.items():
        if (not isinstance(land.shape,Polygon) or not land.shape.is_valid or
                not land.shape.area or not board.covers(land.shape)):
            raise ValueError('invalid terminal '+key)
        if terminals is None or key in terminals:
            by_net[land.net][key] = land
    nets = [n for g,signals in groups.items() for n in (g,*signals)]
    if terminals is not None and any(k not in lands or lands[k].net not in nets for k in terminals):
        raise ValueError('missing terminal or net intent')
    if len(set(nets))!=len(nets) or any(not n or len(by_net[n])<2 for n in nets):
        raise ValueError('missing or ambiguous net intent')
    tracks,planes = {},{}
    # Offset extra for chord error and KiCad coordinate quantization.
    def grow(g,r):
        return g.buffer(r*1.01+.005,quad_segs=8)
    occupied = list(front)
    underside = list(back)
    for ref,signals in groups.items():
        free = board.buffer(-half*1.01).difference(grow(sh.union_all(underside),half+clearance))
        sh.prepare(free)
        trunks = []
        for net in signals:
            other = occupied+[p.shape for p in lands.values() if p.net!=net]
            channel = free.difference(grow(sh.union_all(other),width/2+clearance))
            sh.prepare(channel)
            lines,trunk = tree(channel,[p.xy for p in by_net[net].values()])
            tracks[net] = lines
            occupied.append(trunk.buffer(width/2))
            trunks.append(trunk)
        blocked = sh.union_all(occupied+[p.shape for p in lands.values() if p.net!=ref])
        launch = board.buffer(-width/2).difference(grow(blocked,clearance+width/2))
        drillable = board.difference(grow(sh.union_all([blocked,*[p.shape for p in lands.values()]]),
                                          via/2+clearance))
        sh.prepare(launch)
        sh.prepare(drillable)
        targets = by_net[ref]
        guide = sh.union_all(trunks) if trunks else sh.union_all([p.shape for p in targets.values()])
        sites = stitches(targets,free,launch,drillable,via+clearance,guide)
        tracks[ref] = [LineString([targets[k].xy,p]) for k,p in sites.items()]
        occupied.extend(line.buffer(width/2) for line in tracks[ref])
        occupied.extend(Point(xy).buffer(via/2) for xy in sites.values())
        if not trunks:
            _,base = tree(free,sites.values())
        else:
            base = trunks[0]
            for extra in [*trunks[1:],*[Point(xy) for xy in sites.values()]]:
                if not base.intersects(extra):
                    a,b = nearest_points(base,extra)
                    base = base.union(path(free,(a.x,a.y),(b.x,b.y)))
                base = base.union(extra)
        face = base.buffer(half,quad_segs=4)
        if not isinstance(face,Polygon) or face.interiors:
            raise ValueError('corridor needs multiple outlines')
        if not board.covers(face) or any(face.distance(g)<clearance for g in underside):
            raise ValueError('corridor violates keepout')
        anchor = min(sites,key=lambda k:sum(math.dist(sites[k],p) for p in sites.values()))
        planes[ref] = Return(ref,'B.Cu',tuple(face.exterior.coords[:-1]),sites,anchor)
        underside.append(face)
    return tracks,planes
