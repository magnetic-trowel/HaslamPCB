# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Current-weighted access to fixed terminals before host routing.

Build one distance surface per rail on each outer face. It is a
placement proposal, never proof of routability or measured dissipation.
In particular, the final router can change layers, share trunks and pour.
"""
from dataclasses import dataclass
import math
import numpy as np
import shapely as sh

from haslam.physics.feeds import edge_width
from .copper import _track_spec, _via_spec
from .integrate import board_inside
from .spread import centerline


def grid(inside, width, limit=65536):
    """A compute bound per rail. Disconnected samples defer to the other screens."""
    x,y,u,v = inside.bounds
    w,h = u-x,v-y
    pitch = max(width/2, math.sqrt(w*h/limit), max(w,h)/limit)
    return (x+pitch/2,y+pitch/2), pitch, (int(h/pitch),int(w/pitch))


def graph(free, pitch, demand):
    """Eight-way search, pricing the extra squares forced by narrow channels.

    For each mm of travel use a length term and a spreading term scaled
    by the current's requested strip width / available diameter. A neck
    increases cost even when there is still space for the minimum trace.
    """
    from scipy.ndimage import distance_transform_edt
    from scipy.sparse import csr_matrix
    # Exterior is blocked even where the outline fills the sampling box.
    radius = distance_transform_edt(np.pad(free,1))[1:-1,1:-1]*pitch
    price = pitch*(1+demand/(2*np.maximum(radius,pitch)))
    ids = np.arange(free.size).reshape(free.shape)
    pairs = []
    for a,b in ((ids[:,:-1],ids[:,1:]), (ids[:-1],ids[1:]),
                (ids[:-1,:-1],ids[1:,1:]), (ids[:-1,1:],ids[1:,:-1])):
        valid = free.ravel()[a] & free.ravel()[b]
        diagonal = a.shape == (free.shape[0]-1,free.shape[1]-1)
        if diagonal:
            # Do not squeeze a diagonal edge between touching obstacles.
            valid &= free[:-1,:-1] & free[1:,1:] & free[:-1,1:] & free[1:,:-1]
        i,j = a[valid],b[valid]
        cost = (price.ravel()[i]+price.ravel()[j])*.5
        if diagonal:
            cost *= math.sqrt(2)
        pairs.append((i,j,cost))
    i,j,cost = (np.concatenate(x) for x in zip(*pairs))
    return csr_matrix((cost,(i,j)),shape=(free.size,free.size))


@dataclass
class Surface:
    origin: tuple
    pitch: float
    cost: np.ndarray
    weight: float
    terminals: int

    def sample(self, points):
        """Only return finite costs for sampled connected ports."""
        ix,iy = np.rint((points-self.origin)/self.pitch).astype(int).T
        valid = (ix>=0)&(iy>=0)&(ix<self.cost.shape[1])&(iy<self.cost.shape[0])
        result = np.full(len(points),np.inf)
        result[valid] = self.cost[iy[valid],ix[valid]]
        return result


def surfaces(inside, blocked, terminals, width, thickness, via_mask, barrel):
    """Combine distances from fixed terminals. Each can choose its own detour.

    Through pads can be reached from either face but carry just one load.
    Each rail is screened as one feed trunk at a candidate entry point.
    Unresolved grids defer to the original proposals rather than dropping
    a terminal from the model.
    """
    from scipy.sparse import block_diag, csr_matrix
    from scipy.sparse.csgraph import dijkstra
    if not terminals or inside is None or inside.is_empty:
        return {}
    layers = list(blocked)
    origin,pitch,(ny,nx) = grid(inside,width,65536//len(layers))
    if not nx or not ny:
        return {}
    x,y = origin
    xs,ys = x+np.arange(nx)*pitch,y+np.arange(ny)[:,None]*pitch
    free = {layer: sh.contains_xy(inside.difference(sh.union_all(obstacles)).buffer(-width/2),xs,ys)
            for layer,obstacles in blocked.items()}
    sources = []
    size = nx*ny
    for px,py,amp,faces in terminals:
        ix,iy = round((px-x)/pitch),round((py-y)/pitch)
        if ix<0 or iy<0 or ix>=nx or iy>=ny:
            return {}
        seeds = [j*size+iy*nx+ix for j,l in enumerate(layers) if l in faces and free[l][iy,ix]]
        if not seeds:
            return {}
        sources.append((seeds,amp))
    t = thickness[0]
    demand = edge_width(max(abs(a) for _,a in sources),width,t)
    costs = block_diag([graph(free[l],pitch,demand)*t/thickness[j] for j,l in enumerate(layers)],format="csr")
    if len(layers)==2:
        # A through barrel needs a landing on both faces and room on every foil.
        reach = sh.contains_xy(via_mask,xs,ys) & free[layers[0]] & free[layers[1]]
        idx = np.flatnonzero(reach)
        vertical = barrel*demand*t
        costs += csr_matrix((np.full(len(idx),vertical),(idx,idx+size)),shape=costs.shape)
    total = np.zeros(costs.shape[0])
    weight = 0.
    for indices,a in sources:
        strength = a*a/(demand*t)
        total += strength*dijkstra(costs,directed=False,indices=indices,min_only=True)
        weight += strength
    if not weight:
        return {}
    return {layer: Surface(origin,pitch,m/weight,weight,len(sources))
            for layer,m in zip(layers,total.reshape(len(layers),ny,nx)) if np.isfinite(m).any()}


class Atlas:
    """One immutable host and current plan. Reuse distance maps across variants."""
    def __init__(self, board, feeds):
        self.board = board
        self.feeds = feeds
        self.maps = {}

    def build(self, net):
        from haslam.route.critical_recheck import pad_poly
        from haslam.materials import barrel_area_mm2
        b = self.board
        width,gap = _track_spec(b,net)[:2]
        size,drill,via_gap = _via_spec(b,net)
        cu = b.stackup.copper
        blocked = {cu[0]:[],cu[-1]:[]}
        terminals,via = [],[]
        for f in b.footprints:
            if not f.locked:
                continue
            for p in f.pads:
                faces = tuple(l for l in blocked if l in p.layers or "*.Cu" in p.layers)
                amp = self.feeds.get(f"{f.ref}.{p.number}")
                if p.net==net and amp and faces:
                    terminals.append((p.x,p.y,amp,faces))
                # No via-in-pad assumption, including same-net contacts.
                pad = pad_poly(f,p).buffer(max(gap,p.clearance or 0.))
                via.append(pad)
                if p.net!=net:
                    for layer in blocked:
                        if layer in faces or p.drill:
                            blocked[layer].append(pad)
        if not terminals:
            return {}
        def obstacle(shape,layers):
            via.append(shape)
            for layer in blocked:
                if layer in layers:
                    blocked[layer].append(shape)
        for track in b.tracks:
            if track.locked and track.net!=net:
                obstacle(centerline(track).buffer(track.width/2+gap),(track.layer,))
        for v in b.vias:
            if v.locked:
                obstacle(sh.Point(v.x,v.y).buffer(v.size/2+gap),v.layers if v.net!=net else ())
        for k in b.keepouts:
            if k.outline is not None and (k.tracks or k.vias):
                obstacle(k.outline,k.layers if k.tracks else ())
        for n,planes in (b.copper or {}).items():
            if n!=net:
                for layer,polys in planes.items():
                    for poly in polys:
                        obstacle(poly.buffer(gap),(layer,))
        inside = board_inside(b)
        if inside is None:
            return {}
        landing = inside.difference(sh.union_all(via)).buffer(-size/2-max(0.,via_gap-gap))
        thickness = [b.stackup.cu_thickness[cu.index(layer)] for layer in blocked]
        height = sum(b.stackup.gaps)+sum(b.stackup.cu_thickness)-sum(thickness)/2
        return surfaces(inside,blocked,sorted(terminals),width,thickness,landing,height/barrel_area_mm2(drill))

    def entries(self, module, names):
        """Match exported physical ports, without guessing a missing layer."""
        entries = {}
        if not self.feeds:
            return entries
        for port in module.get("ports",()):
            net,layer = module["nets"][port["net"]],port.get("layer")
            if net not in names or layer not in self.board.stackup.copper:
                continue
            if net not in self.maps:
                self.maps[net] = self.build(net)
            if layer in self.maps[net]:
                entries.setdefault(net,[]).append((self.maps[net][layer],port["x"],port["y"]))
        return entries

    def annotate(self,candidates):
        """Only compare equivalent observations. Missing maps never buy zero cost."""
        coverage = None
        scores = {}
        for c in candidates:
            key = c["path"],tuple(c["pose"])
            if key in scores:
                continue
            m = c["_m"]
            names = {v for k,v in m.get("nets",{}).items() if k in ("vin","vout","gnd")}
            if not names:
                return dict(used=False,reason="no mapped supply ports")
            entries = self.entries(m,names)
            if not entries or (coverage is not None and entries.keys()!=coverage):
                return dict(used=False,reason="unavailable or inconsistent current coverage")
            coverage = entries.keys()
            x,y,r = c["pose"]
            value = float(price(entries,np.array([[x,y]]),c["_sp"].mat(0,0,r))[0])
            if not math.isfinite(value):
                return dict(used=False,reason="unresolved port on the routing grid")
            scores[key] = value
        for c in candidates:
            c["obj"]["spatial"] = scores[c["path"],tuple(c["pose"])]
        return dict(used=bool(scores),nets=sorted(coverage or ()),poses=len(scores))


def price(entries, points, transform):
    """Equivalent travel in mm for ranking translations, never a loss axis."""
    penalty = np.zeros(len(points))
    denom = 0.
    matrix = np.asarray(transform[:4]).reshape(2,2)
    for ports in entries.values():
        lengths = np.full(len(points),np.inf)
        for s,x,y in ports:
            lengths = np.minimum(lengths,s.sample(points+matrix @ [x,y]))
        weight = ports[0][0].weight
        penalty += weight*lengths
        denom += weight
    return penalty/denom
