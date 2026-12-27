# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Route and heat-aware extensions to the finite-menu host exchange."""
from copy import deepcopy
from functools import lru_cache
import math
from shapely.geometry import LineString, Point
from shapely import STRtree

from .negotiate import Exchange
from .resources import clearance


def grow(board, space, module):
    """Search local trace cross sections without shifting endpoints or switch copper."""
    m = deepcopy(module)
    edits = []
    for i,t in enumerate(m['tracks']):
        role,layer = t['net'],t['layer']
        if role not in ('vin','vout','gnd'):
            continue
        net = m['nets'][role]
        line = LineString([t['a'],t['b']])
        gap = max(.2,clearance(board,net))
        blocks = [p for (n,l),p in space.pads.items() if l==layer and n!=net]
        blocks.extend(Point(v['x'],v['y']).buffer(v['size']/2) for v in m['vias'] if v['net']!=role)
        blocks.extend(LineString([s['a'],s['b']]).buffer(s['width']/2) for s in m['tracks']
                      if s['layer']==layer and s['net']!=role)
        w = t['width']
        # The cell must still fit in its original reservation. Let the
        # limiting copper, line length and cell edge determine useful width.
        free = min((line.distance(p) for p in blocks),default=math.inf)-gap
        hull = space.body.convex_hull
        if not hull.covers(line):
            continue
        radius = min(free,line.distance(hull.boundary),line.length/2)
        new = math.floor(2*radius*1000-1)/1000
        if new>w:
            edits.append((i,w,new))
            t['width'] = new
    m['growth'] = edits
    return m


@lru_cache(maxsize=1024)
def path_cost(line, obstacle, width):
    """Squares lost to pinches, or copper detour around a blocked chord."""
    if line.distance(obstacle)>=width/2:
        return 0.
    a,b = map(Point,(line.coords[0],line.coords[-1]))
    g = obstacle.envelope.buffer(width/2,join_style='mitre')
    corners = list(g.exterior.coords)[:-1]
    costs = []
    for u in corners:
        for v in corners:
            route = LineString([a,u,v,b])
            if route.disjoint(obstacle):
                costs.append(route.length)
    # A blocked chord may still escape on the opposite side. Charge the
    # detour around the entire obstacle if neither end is accessible.
    return max(0,min(costs,default=line.length+g.length)-line.length)


class RouteExchange(Exchange):
    def __init__(self, path, board, offer, menu, *, evolve=True):
        super().__init__(path,board,offer,menu)
        if evolve:
            variants = {k:[grow(board,self.spaces[k,i],m) for i,m in enumerate(group)]
                        for k,group in menu.items()}
            super().__init__(path,board,offer,variants)
        self.contacts = {}
        self.fixed = [Point(p.x,p.y).buffer(max(p.size)/2+.2)
                      for f in board.footprints if f.locked for p in f.pads]

        self.tree = STRtree(self.fixed)

    def bid(self,cell,j,pose):
        cached = (cell,j,pose) in self.cache
        b = super().bid(cell,j,pose)
        if cached or not b:
            return b
        # Estimate available transverse space along the feed, excluding
        # its own connector. Compete for real space, even for a plane bid.
        for _,line,w,c,_ in b.feeds:
            end = Point(line.coords[-1])
            for idx in self.tree.query(line,predicate="dwithin",distance=w/2):
                obstacle=self.fixed[idx]
                if not obstacle.contains(end):
                    b.screen += c*path_cost(line,obstacle,w)
            if not self.reserved.is_empty:
                b.screen += c*path_cost(line,self.reserved,w)
        for reject in self.offer['cells'][cell].get('failed',[]):
            if b.module['variant']==reject['variant'] and list(pose)==reject['pose']:
                self.cache[cell,j,pose]=None
                return None
        return b

    def compose(self,bids,resource):
        group = super().compose(bids,resource)
        if not group:
            return None
        watts=0.
        for b in bids:
            watts += b.screen
            for _,line,w,c,_ in b.feeds:
                for other in bids:
                    if other is not b:
                        watts += c*path_cost(line,other.core,w)
        group['feed'] = watts
        return group

    def contact(self,b):
        """Parallel via barrels and lateral sheet paths from heat source."""
        key = id(b.module)
        if key not in self.contacts:
            stack = self.board.stackup
            vias = [v for v in b.module['vias'] if v['net']=='gnd']
            g = 0.
            for v in vias:
                barrel = stack.gaps[0]/(math.pi*v['drill']*.025)
                radius = math.hypot(v['x'],v['y'])
                spread = math.log1p(2*radius/v['size'])/(2*math.pi*stack.cu_thickness[0])
                g += .39/(barrel+spread)
            # Substrate path in parallel, averaged over the occupied core.
            self.contacts[key] = g+.0003*b.core.area/stack.gaps[0]
        return self.contacts[key]

    def price(self,group):
        row = super().price(group)
        if row is None:
            return None
        for i,b in enumerate(row['bids']):
            patch = row['zones'].get(('B.Cu',b.module['nets']['gnd']))
            if patch is None:
                continue
            # The additional cooled area is in series with the contact.
            # Add only the incremental resistance over perfect spreading.
            h = 2*self.offer['film_W_m2K']*1e-6
            local = h*b.core.area
            remote = h*max(0,patch.area-b.core.area)
            real = local+remote/(1+remote/self.contact(b))
            row['temperatures'][i] += b.heat*(1/real-1/(local+remote))
        row['vector'][1]=max(row['temperatures'])
        return row
