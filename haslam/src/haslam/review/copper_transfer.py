# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Rank optional interlayer contacts by voltage imbalance on the solved sheet.

A via beside a busy via and a via between currently disconnected face
patches can save very different amounts of power. Screen a new barrel as
a rank-one conductance between active mesh nodes. Update the voltage at
every candidate after each accepted contact. Rebuild the sheet with the
actual drill, annulus and feeding metal before reporting a prediction.
"""
from dataclasses import dataclass, replace
import math

import numpy as np
import shapely as sh
from scipy import sparse
from scipy.sparse.csgraph import connected_components
from scipy.sparse.linalg import splu

from haslam.board.model import Track, Via
from haslam.materials import RHO_CU_OHM_MM, barrel_area_mm2
from . import distribute as D
from .edits import resolved_weight
from .copper_reuse import ContactScreen
from .guide import Space

# Limits on local search work, not pass/fail thresholds for a design.
_PORTS = 48
_GRID_POINTS = 4096
_FACES = ("F.Cu", "B.Cu")


def _matrix(mesh):
    """Recreate the resistive operator for the projection's exact node labels."""
    _, n, blocks, barrels, *_ = mesh
    rows, cols, data = [], [], []
    for ix, element, _, _, _, _, thickness, _ in blocks:
        rows.append(np.repeat(ix, 3, axis=1).ravel())
        cols.append(np.tile(ix, (1, 3)).ravel())
        data.append(element.ravel() * (thickness / RHO_CU_OHM_MM))
    if barrels:
        a, b, area, length = map(np.asarray, zip(*(row[:4] for row in barrels)))
        g = area / (length * RHO_CU_OHM_MM)
        rows.extend([a, a, b, b])
        cols.extend([a, b, a, b])
        data.extend([g, -g, -g, g])
    matrix = sparse.coo_matrix((np.concatenate(data), (np.concatenate(rows), np.concatenate(cols))),
                               shape=(n, n)).tocsr()
    if not np.isfinite(matrix.data).all():
        raise ValueError("nonfinite contact conductance")
    return matrix


def _sequence(matrix, keep, endpoints, resistance, voltage, *, objective=None):
    """Greedy sequence with exact interaction for this *fixed* mesh and access model.

    For incidence columns B, R = Bᵀ G⁻¹ B + diag(Rvia). For each independent
    drive, D = Bᵀ V. Connecting port i saves Dᵢ² / Rᵢᵢ. Eliminate it with
    the Schur complement before evaluating the next contact. The independent
    drives already carry their RMS weights. They must never be summed as DC.
    With a transfer objective, use exactly two signed unit-current solves
    and minimize the magnitude of the resulting common-path voltage.
    """
    if objective is not None and (not math.isfinite(objective) or voltage.shape[1]!=2):
        raise ValueError("signed transfer needs one drive and one receiver")
    m = len(endpoints)
    if not m:
        return
    incidence = np.asarray(endpoints)
    if incidence.ndim==2:
        indices = incidence.astype(int)
        factors = np.broadcast_to([1.,-1.],indices.shape)
    else:
        indices = incidence[:,0].astype(int)
        factors = incidence[:,1]
    ports = sparse.csc_matrix((factors.ravel(),(indices.ravel(),np.repeat(np.arange(m),indices.shape[1]))),
                              shape=(len(keep),m))
    drop = ports.T @ voltage
    ports = ports[keep]
    if np.any(~np.isfinite(drop)) or not np.all(np.asarray(resistance)>0):
        raise ValueError("invalid contact drop or resistance")
    try:
        lu = splu(matrix[keep][:,keep].tocsc())
    except RuntimeError as exc:
        raise ValueError("singular contact response") from exc
    # Keep the dense part O(mesh nodes), not O(nodes × candidate sites).
    response = np.diag(np.asarray(resistance,dtype=float))
    for start in range(0, m, 4):
        s = slice(start, start+4)
        response[:,s] += ports.T @ lu.solve(ports[:,s].toarray())
    if not np.isfinite(response).all():
        raise ValueError("invalid contact response")
    response = (response+response.T)/2
    for _ in range(m):
        if not np.all(response.diagonal()>0):
            raise ValueError("nonpositive contact impedance")
        if objective is None:
            power = np.einsum("ij,ij->i", drop, drop)/response.diagonal()
        else:
            # Bilinear victim voltage from independent source and adjoint
            # unit sense drives. Preserve the sign across each elimination.
            delta = drop[:,0]*drop[:,1]/response.diagonal()
            power = abs(objective)-np.abs(objective-delta)
        best = int(power.argmax())
        if power[best] <= 0:
            break
        yield best, float(power[best])
        if objective is not None:
            objective -= float(delta[best])
        column = response[:,best].copy()
        correction = column/column[best]
        drop -= np.outer(correction,drop[best])
        response -= np.outer(correction,column)
        drop[best] = 0.
        response[:,best] = response[best,:] = 0.
        response[best,best] = 1.


def _states(view, net, drives, pitch):
    """Use only the driven connected component, never a floating sheet's gauge."""
    mesh = None
    columns = []
    for injection, weight in drives:
        result = view.solve(net,injection,pitch=pitch,_closed=True,_projection=True)
        if "error" in result:
            raise ValueError(result["error"])
        _, assembly, v = result["projection"]
        if mesh is None:
            mesh = assembly
            matrix = _matrix(mesh)
            ref = mesh[0][next(p for p,a in injection.items() if a)]
            labels = connected_components(matrix,directed=False)[1]
            active = labels==labels[ref]
            keep = active.copy()
            keep[ref] = False
        if assembly[1]!=mesh[1] or any(not active[mesh[0][p]] for p,i in injection.items() if i):
            raise ValueError("drives differ in mesh or connected component")
        amps = sum(i for i in injection.values() if i>0)
        columns.append(v * (amps*math.sqrt(weight)))
    return mesh, matrix, keep, active, np.column_stack(columns)


def _style(view,net):
    existing = [(v.size,v.drill) for v in view.board.vias
                if v.net==net and v.type=="through" and list(v.layers)==list(view.z)]
    if existing:
        return min(existing)
    if net not in view.board.nets:
        return
    settings = view.board.rules.netclasses.get(view.board.nets[net].netclass)
    if settings and settings.via_diameter and settings.via_drill:
        return settings.via_diameter,settings.via_drill


@dataclass
class Link:
    via: Via
    arms: list
    ends: tuple
    resistance: float


def _coordinates(lands,metal,pitch,offset):
    """Cover pad boundaries and overlapping sheets. Bound work on big planes."""
    for _,_,pad in lands:
        ring = pad.buffer(offset,quad_segs=6).exterior
        n = min(_GRID_POINTS,max(1,math.ceil(2*ring.length/pitch)))
        yield from ring.interpolate(np.arange(n)/n,normalized=True)
    for region in D._areas(metal[0].intersection(metal[1])):
        x,y,x1,y1 = region.bounds
        step = max(pitch,math.sqrt((x1-x)*(y1-y)/_GRID_POINTS),max(x1-x,y1-y)/_GRID_POINTS)
        xs = np.arange(x+step/2,x1,step)
        ys = np.arange(y+step/2,y1,step)
        if xs.size and ys.size:
            xx,yy = np.meshgrid(xs,ys)
            selected = sh.contains_xy(region,xx,yy)
            yield from sh.points(xx[selected],yy[selected])
        yield region.representative_point()


class PairAccess:
    """Local to one rail, mesh and unchanged reserved board during a pair sweep."""
    def __init__(self,view,solid,net,mesh,active):
        self.view = view
        self.solid = solid
        self.mesh = mesh
        self.active = active
        self.net = net
        self.space = Space(solid)
        self.screen = ContactScreen(solid)
        self.layers = {}
        self.index = {}
        self.clear = {}

    def metal(self,layer):
        if layer not in self.layers:
            rows = self.view._shapes.get(layer,())
            self.layers[layer] = sh.union_all([g for n,g,_ in rows if n==self.net])
        return self.layers[layer]

    def tree(self,layer,tri,valid):
        if layer not in self.index:
            self.index[layer] = sh.STRtree(sh.polygons(tri[valid]))
        return self.index[layer]

    def contacts(self,via):
        # Style, net, coordinates and all-layer span determine the clearance.
        key = via.x,via.y,via.net,via.size,via.drill,tuple(via.layers)
        if key not in self.clear:
            self.clear[key] = self.screen.contacts(via)
        return self.clear[key]


def _collect(view,net,mesh,active,voltage,drives,solid,*,objective=None,layers=_FACES,pool=None):
    if pool is not None and not (pool.view is view and pool.solid is solid and pool.net==net
                                 and pool.mesh is mesh and pool.active is active):
        raise ValueError("contact pool belongs to a different rail or mesh")
    style = _style(view,net)
    if not style:
        return []
    size,drill = style
    rules = view.board.rules
    margin = max(rules.max_error,2.e-6)
    spacing = max(size,drill+rules.hole_to_hole)+2*margin
    used = {p for row,_ in drives for p,a in row.items() if a}
    lands = [(p,ll[0],pad) for p,pad,ll in view.pads[net] if p in used and len(ll)==1
             and ll[0] in layers and pad.geom_type=="Polygon"]
    metal = ([pool.metal(l) for l in layers] if pool is not None else
             [sh.union_all([g for n,g,_ in view._shapes.get(l,()) if n==net]) for l in layers])
    if any(g.is_empty for g in metal):
        return []
    raw = _coordinates(lands,metal,spacing,size/2+2*margin)
    xy = np.asarray(list(dict.fromkeys((round(p.x,6),round(p.y,6)) for p in raw)))
    if not len(xy):
        return []
    pts = sh.points(xy)
    ends = np.zeros((len(pts),6),dtype=int)
    weights = np.zeros((len(pts),6))
    arms = [[],[]]
    depths = [view.z[l] for l in layers]
    h = view.board.stackup.thickness if None in depths else abs(depths[0]-depths[1])
    barrel = RHO_CU_OHM_MM*h/barrel_area_mm2(drill)
    rs = np.full(len(pts),barrel)
    possible = np.ones(len(pts),bool)
    for side,layer in enumerate(layers):
        block = next((b for b in mesh[2] if b[5]==layer),None)
        if block is None:
            return []
        ix,_,_,grad,tri,_,thickness,_ = block
        valid = np.flatnonzero(active[ix[:,0]])
        if not len(valid):
            return []
        # Barycentric ports prevent gauge errors on disconnected islands.
        # A point on a shared edge has the same trace from either triangle.
        tree = pool.tree(layer,tri,valid) if pool is not None else sh.STRtree(sh.polygons(tri[valid]))
        pos,face = tree.query(pts,predicate="covered_by")
        cells = valid[face]
        columns = slice(3*side,3*(side+1))
        ends[pos,columns] = ix[cells]
        w = np.einsum("ijk,ik->ij",grad[cells],xy[pos]-tri[cells].mean(axis=1))+1/3
        weights[pos,columns] = w
        supported = np.zeros(len(pts),bool)
        supported[pos] = True
        for p,ll,pad in lands:
            if ll!=layer:
                continue
            use = ~supported & sh.dwithin(pad,pts,spacing)
            if not use.any():
                continue
            ends[use,3*side] = mesh[0][p]
            weights[use,3*side] = 1.
            length = sh.distance(pts[use],pad)
            rs[use] += RHO_CU_OHM_MM*length/(size*thickness)
            arms[side].append((use,pad))
            supported |= use
        possible &= supported
    weights[:,3:] *= -1
    delta = np.einsum('ij,ijk->ik',weights,voltage[ends])
    if objective is None:
        scores = np.einsum("ij,ij->i",delta,delta)/rs
    else:
        scores = np.sign(objective)*delta[:,0]*delta[:,1]/rs
    possible &= scores>0
    candidates = np.flatnonzero(possible)
    if not len(candidates):
        return []
    space = pool.space if pool is not None else Space(solid)
    screen = pool if pool is not None else ContactScreen(solid)
    chosen = []
    occupied = []
    for i in candidates[np.argsort(-scores[candidates],kind="stable")]:
        x,y = xy[i].tolist()
        if any(math.hypot(x-a,y-b)<spacing for a,b in occupied):
            continue
        via = Via("",net,x,y,size,drill,list(view.z))
        if screen.contacts(via) is None:
            continue
        feed = []
        for side,layer in enumerate(layers):
            pad = next((g for mask,g in arms[side] if mask[i]),None)
            if pad is None:
                continue
            a,b = (x,y), tuple(round(v,6) for v in pad.centroid.coords[0])
            t = Track("",net,layer,size,a,b)
            width,_ = space.room(t)
            if width is not None:
                t = replace(t,width=min(size,math.floor((width-2.e-6)*1.e6)/1.e6))
            if t.width < max(rules.track_min,drill):
                break
            feed.append(t)
        else:
            chosen.append(Link(via,feed,(ends[i],weights[i]),float(rs[i])))
            occupied.append((x,y))
            if len(chosen)>=_PORTS:
                break
    return chosen


def contacts(view,net,drives,pitch,*,solid=None,objective=None):
    """Return a knee in loss or absolute transfer versus drill count."""
    if objective is not None and (len(drives)!=2 or not math.isfinite(objective)):
        raise ValueError("signed transfer needs one drive and one receiver")
    if not (set(_FACES)<=view.z.keys() and _style(view,net)):
        return []
    if any(not any(t.net==net and t.layer==layer for t in view.board.tracks) and
           not view.fills.get(net,{}).get(layer) for layer in _FACES):
        return []
    mesh,matrix,keep,active,voltage = _states(view,net,drives,pitch)
    links = _collect(view,net,mesh,active,voltage,drives,solid or view,objective=objective)
    return [(links[i],benefit) for i,benefit in _knee(matrix,keep,voltage,links,objective=objective)]


def _knee(matrix,keep,voltage,links,*,objective=None):
    """Ordered marginal benefits for an independent or merged contact pool."""
    sequence = list(_sequence(matrix,keep,[l.ends for l in links],
                              [l.resistance for l in links],voltage,objective=objective))
    total = float(np.sum(voltage*(matrix @ voltage))) if objective is None else abs(objective)
    sequence = [(i,saving) for i,saving in sequence if resolved_weight(saving,total)]
    if not sequence:
        return []
    gains = np.cumsum([benefit for i,benefit in sequence])
    fraction = np.arange(1,len(sequence)+1)/len(sequence)
    count = 1+int(np.argmax(gains/gains[-1]-fraction))
    return sequence[:count]
