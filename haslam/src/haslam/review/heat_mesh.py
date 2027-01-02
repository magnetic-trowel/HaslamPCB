# SPDX-License-Identifier: GPL-3.0-or-later
"""Conforming sheet FEM with interlayer dielectric and explicit plated walls.

Node coordinates are in mm. Sheet conductances are W/K. There is one degree
of freedom per vertex and copper level, even where only laminate is present.
A common planar subdivision preserves slots and narrow traces on every layer.
"""
from hashlib import sha256
import math

import numpy as np
from scipy.sparse import coo_matrix, diags
from scipy.sparse.linalg import spsolve, MatrixRankWarning
import shapely as sh
import warnings

from haslam.materials import K_CU, K_FR4_IN, K_FR4_THROUGH, VIA_PLATING_MM
from haslam.physics.copper_sheet import grid_floor, index_vertices

# 0.1 nm overlay precision, also used for the electrical sheets. These are
# allocation limits on the offline screen, never a fabrication or heat limit.
SNAP = 1e-7
MAX_UNKNOWNS = 160_000
MAX_GRID = 55_000


def merge(shapes):
    return sh.union_all(list(shapes),grid_size=SNAP)


def surface_only(g):
    # Tangent fills can leave a line or point in a clipped polygon
    # collection. Its GEOS boundary is undefined. Keep every area component.
    if g.geom_type=="GeometryCollection":
        return merge(surface_only(x) for x in g.geoms if x.area)
    return g if g.area else sh.Polygon()


def geometry(s):
    layers = tuple(s.z)
    if not s.board.outline or len(layers)<2:
        raise ValueError("need a closed board outline and multilayer stack")
    if any(set(v.layers)!=set(layers) for v in s.board.vias):
        raise ValueError("partial depth holes require a depth-resolved heat model")
    if any(not math.isfinite(x) or x<=0 for x in (*s.thickness.values(), *s.board.stackup.gaps)):
        raise ValueError("nonpositive stack dimension")
    if any(row.status!="saved_unverified" for row in s.saved.layers):
        raise ValueError("refill all copper before evaluating heat")
    if any(s.connectivity.get(k) for k in ("possible_shorts","split_nets","refill_required")):
        raise ValueError("resolve connectivity and fill issues before evaluating heat")
    plated = [g for _,g in s._plated.get(layers[0],())]
    holes = merge([*s._holes,*plated])
    board = merge(s.board.outline)
    # The model puts one complete wall around every plated bore. A partial
    # rim at an edge or routed slot cannot carry that assumed conductance.
    sh.prepare(board)
    for hole in plated:
        if not board.contains_properly(sh.set_precision(hole,SNAP)):
            p = hole.centroid
            raise ValueError(f"incomplete plated wall at ({p.x:g}, {p.y:g}) mm. "
                             "Check edge cuts and slots. Edge plating requires a separate model.")
    domain = surface_only(sh.difference(board,holes,grid_size=SNAP))
    if not domain.area or not domain.is_valid:
        raise ValueError("invalid board surface")
    if plated and not math.isclose(holes.area,math.fsum(g.area for g in (*s._holes,*plated)),
                                  rel_tol=2e-6,abs_tol=1.e-9):
        raise ValueError("overlapping plated holes")
    metal = {}
    for layer in layers:
        surface = merge(g for _,g,_ in s._shapes.get(layer,()))
        metal[layer] = surface_only(sh.intersection(surface,domain,grid_size=SNAP))
    return domain, metal, plated


class GridBudget(ValueError):
    """Regular subdivisions and mandatory material contours exceed memory."""


class ConditioningError(ValueError):
    """Rejected thermal solve. No node temperatures may be used."""


def grid(domain,metal,pitch):
    """Bound only the regular background grid. Keep every material contour."""
    a,b,c,d = domain.bounds
    if not math.isfinite(pitch) or pitch<=0:
        raise ValueError("expected a positive thermal mesh pitch")
    floor = grid_floor(c-a,d-b,MAX_GRID/len(metal))
    step = max(pitch,floor)
    return dict(step_mm=step,floor_mm=floor,
                divisions=[max(1,math.ceil(span/step)) for span in (c-a,d-b)])


def plan(domain,metal,pitch):
    """Select two thermal grids from geometry alone, before either solve.

    Preserve the requested twofold change in regular spacing when the
    fine level reaches its floor. A cap between the requested pitches
    can otherwise yield nearly identical grids with different hashes.
    For a one-cell pair, try bisecting the longer span. Electrical field
    pitches and all post-solve checks stay independent.
    """
    first,last = grid(domain,metal,pitch),grid(domain,metal,pitch/2)
    same = first["divisions"] == last["divisions"]
    if not same and last["step_mm"] == pitch/2:
        return first,last
    if same and first["divisions"] == [1,1]:
        a,b,c,d = domain.bounds
        step = max(c-a,d-b)
        reason = "Both requests fit in one cell. Bisect the longer span."
    else:
        step = 2*last["step_mm"]
        reason = ("Both requests reach the same subdivisions. Double the capped thermal step first."
                  if same else "Fine thermal grid limited. Double its regular step for the coarse sample.")
    pair = grid(domain,metal,step),grid(domain,metal,step/2)
    if pair[0]["divisions"] == pair[1]["divisions"]:
        return first,last
    for item in pair:
        item["adjustment"] = reason
    return pair


def tessellate(domain,metal,pitch,*,shift=False,layered=False):
    """Node the union of boundaries once. Classification is exact per triangle."""
    a,b,c,d = domain.bounds
    nx,ny = grid(domain,metal,pitch)["divisions"]
    if shift:
        # Split the first and last strip. Keep all physical contours and
        # maximum edge spacing unchanged.
        xs = a + (np.arange(nx)+.5)*(c-a)/nx
        ys = b + (np.arange(ny)+.5)*(d-b)/ny
    else:
        xs = np.linspace(a,c,nx+1)[1:-1]
        ys = np.linspace(b,d,ny+1)[1:-1]
    lines = [domain.boundary, *(p.boundary for p in metal.values() if not p.is_empty)]
    for x in xs:
        lines.append(sh.LineString([(x,b),(x,d)]))
    for y in ys:
        lines.append(sh.LineString([(a,y),(c,y)]))
    if sh.get_num_coordinates(sh.GeometryCollection(lines))>6*MAX_UNKNOWNS:
        raise ValueError("thermal contour budget exceeded")
    network = merge(lines)
    if sh.get_num_coordinates(network)>8*MAX_UNKNOWNS:
        raise GridBudget("thermal subdivision budget exceeded")
    cells = sh.get_parts(sh.polygonize([network]))
    sh.prepare(domain)
    cells = cells[sh.contains(domain,sh.point_on_surface(cells))]
    faces = sh.get_parts(sh.constrained_delaunay_triangles(cells))
    tri = sh.get_coordinates(faces).reshape(-1,4,2)[:,:3].round(7)
    limit = MAX_UNKNOWNS
    if layered:
        from .heat_layered import NODE_LIMIT
        # Keep one planar factor no larger than a stock two-layer case.
        # No increase in the linework or regular grid allocation above.
        limit = min(NODE_LIMIT,MAX_UNKNOWNS*len(metal)//2)
    if not len(tri) or len(tri)*len(metal)>2*limit:
        raise GridBudget("unsupported thermal mesh size")
    pts, index = index_vertices(tri.reshape(-1,2), dtype=np.intp)
    ix = index.reshape(-1,3)
    if len(pts)*len(metal)>limit:
        raise GridBudget("thermal node budget exceeded")
    edge = np.roll(tri,1,axis=1)-np.roll(tri,-1,axis=1)
    area = abs(edge[:,0,0]*edge[:,1,1]-edge[:,0,1]*edge[:,1,0])/2
    if np.any(area<=0.) or not math.isclose(area.sum(),domain.area,rel_tol=1e-6,abs_tol=1e-8):
        raise ValueError("thermal mesh area mismatch")
    mask = {}
    cx,cy = tri.mean(axis=1).T
    for layer,g in metal.items():
        sh.prepare(g)
        bits = mask[layer] = sh.contains_xy(g,cx,cy)
        if not math.isclose(area[bits].sum(),g.area,rel_tol=1e-5,abs_tol=1e-6):
            raise ValueError("thermal copper partition mismatch on "+layer)
    return pts,ix,edge,area,mask,faces


class Mesh:
    def __init__(self,s,domain,metal,barrels,pitch,films,*,shift=False,layered=False):
        pts,ix,edge,area,mask,faces = tessellate(domain,metal,pitch,shift=shift,layered=layered)
        self.pts,self.ix,self.area,self.faces = pts,ix,area,faces
        self.copper = mask
        self.n = n = len(pts)
        self.layers = layers = tuple(s.z)
        self.hash = sha256(pts.tobytes()+ix.tobytes()).hexdigest()
        self._index = None
        self.power = np.zeros((len(layers),n))
        self.sink = np.zeros_like(self.power)
        vertex_area = self.lump(np.ones(len(area)))
        self.sink[0] = vertex_area*films[0]*1e-6
        self.sink[-1] = vertex_area*films[1]*1e-6

        # Cross sectional barrel area. Subdivide each plated rim using actual
        # mesh nodes. Do not use the land area for a hollow plated via.
        wall = np.zeros(n)
        self.barrels = []
        if barrels:
            points = sh.points(pts)
            tree = sh.STRtree(points)
            for hole in barrels:
                line = hole.exterior
                ids = tree.query(line,predicate="dwithin",distance=3*SNAP)
                if len(ids)<3:
                    raise ValueError("unresolved plated wall")
                distance = sh.line_locate_point(line,points[ids])
                order = np.argsort(distance)
                ids = ids[order]
                steps = np.diff(distance[order],append=distance[order[0]]+line.length)
                ds = (steps+np.roll(steps,1))/2
                # Offset the outer wall by plating thickness on a round drill
                # or convex capsule slot. Its perimeter changes linearly.
                t = VIA_PLATING_MM
                share = ds/line.length
                wall[ids] += share*(line.length+math.pi*t)*t
                self.barrels.append((hole.centroid,ids,share))
        self.wall_mm2 = float(wall.sum())
        gaps = np.asarray(s.board.stackup.gaps,float)
        if len(gaps)!=len(layers)-1:
            raise ValueError("unknown laminate gaps")
        ply = (np.r_[0,gaps]+np.r_[gaps,0])/2
        # P1 in-plane stiffness. The omitted 90-degree rotation cancels in
        # the gradient inner product. Physical units convert mm to m here.
        block = (edge @ edge.transpose(0,2,1))/(4*area[:,None,None])
        row = np.repeat(ix,3,axis=1).ravel()
        col = np.tile(ix,(1,3)).ravel()
        rows,cols,values = [],[],[]
        diagonal = self.sink.copy()
        for j,l in enumerate(layers):
            k = (K_FR4_IN*ply[j]+K_CU*s.thickness[l]*mask[l])*1e-3
            rows.append(row+j*n)
            cols.append(col+j*n)
            values.append((block*k[:,None,None]).ravel())
            if j:
                link = (K_FR4_THROUGH*vertex_area/gaps[j-1]+
                        K_CU*wall/(s.z[l]-s.z[layers[j-1]]))*1e-3
                a = np.arange(n)+(j-1)*n
                rows.extend([a,a+n])
                cols.extend([a+n,a])
                values.extend([-link,-link])
                diagonal[j-1] += link
                diagonal[j] += link
        matrix = coo_matrix((np.concatenate(values),(np.concatenate(rows),np.concatenate(cols))),
                            shape=(self.power.size,)*2)
        self.matrix = matrix.tocsc()+diags(diagonal.ravel(),format="csc")
        self.layered = None
        if layered:
            # Release assembly arrays before allocating the planar factors.
            del matrix,rows,cols,values,row,col,block,edge
            from .heat_layered import Layered
            self.layered = Layered(self)

    def lump(self,weights):
        return np.bincount(self.ix.ravel(),weights=np.repeat(self.area*weights/3.,3),minlength=self.n)

    @property
    def index(self):
        if self._index is None:
            self._index = sh.STRtree(self.faces)
        return self._index

    def overlap(self, shape, layer):
        """Contact areas on laminate triangles, optionally requiring face copper."""
        ids = self.index.query(shape,predicate="intersects")
        if layer is not None:
            ids = ids[self.copper[layer][ids]]
        return ids,sh.area(sh.intersection(self.faces[ids],shape))

    def land(self, polygons, *, layer=None):
        """Positive thermal load over the actual contact, including cut cells."""
        ids,areas = self.overlap(merge(polygons),layer)
        if not areas.sum()>0:
            raise ValueError("component heat pad has no land on board")
        weights = np.bincount(self.ix[ids].ravel(),weights=np.repeat(areas/3,3),minlength=self.n)
        return weights

    def sheet(self, layer, xy, watts):
        # Joule sources arrive at electrical element centroids. Barycentric
        # weights conserve both total heat and first spatial moments.
        pts = np.asarray(xy,float)
        points = sh.points(pts)
        point,face = self.index.query(points,predicate="intersects")
        ids = np.full(len(pts),-1)
        ids[point] = face
        missing = ids<0
        if missing.any():
            a,f = self.index.query_nearest(points[missing],max_distance=4*SNAP,all_matches=False)
            ids[np.flatnonzero(missing)[a]] = f
        if (ids<0).any():
            x,y = pts[np.flatnonzero(ids<0)[0]]
            raise ValueError(f"current field lies outside thermal surface on {layer} at ({x:g}, {y:g}) mm. "
                             "Check outline, slots and drill clearances.")
        idx = self.ix[ids]
        tri = self.pts[idx]
        a = tri[:,0]-tri[:,2]
        b = tri[:,1]-tri[:,2]
        r = pts-tri[:,2]

        def cross(u,v):
            return u[:,0]*v[:,1]-u[:,1]*v[:,0]
        area = cross(a,b)
        u,v = cross(r,b)/area,cross(a,r)/area
        w = np.maximum(0.,np.stack([u,v,1-u-v],axis=1))
        w /= w.sum(axis=1,keepdims=True)
        self.power[self.layers.index(layer)] += np.bincount(
            idx.ravel(),weights=(w*np.asarray(watts)[:,None]).ravel(),minlength=self.n)

    def via(self,x,y,layer,watts):
        if not watts:
            return
        hits = [(ids,share) for p,ids,share in self.barrels
                if abs(p.x-x)<5*SNAP and abs(p.y-y)<5*SNAP]
        j = self.layers.index(layer)
        if len(hits)!=1 or j+1>=len(self.layers):
            raise ValueError("unresolved barrel heat location")
        ids,share = hits[0]
        self.power[j:j+2,ids] += watts/2*share

    def solve(self, *, factor=None):
        if self.layered is not None:
            if factor is not None and factor is not self.layered:
                raise ValueError("incompatible thermal factors")
            factor = self.layered
        total = float(self.power.sum())
        if not (math.isfinite(total) and total>0 and (self.power>=0).all()):
            raise ValueError("provide positive finite board heat sources")
        with warnings.catch_warnings():
            warnings.simplefilter("error",MatrixRankWarning)
            try:
                rhs = self.power.ravel()
                theta = spsolve(self.matrix,rhs) if factor is None else factor.solve(rhs)
            except (RuntimeError,MatrixRankWarning) as exc:
                raise ValueError("thermal factorization failed") from exc
        rejected = float(self.sink.ravel() @ theta)
        error = abs(rejected-total)/total
        residual = np.max(abs(self.matrix @ theta - self.power.ravel()))/total
        if (not np.isfinite(theta).all() or error>1e-6 or residual>1e-6 or
                theta.min() < -1e-8*theta.max()):
            raise ConditioningError("thermal passivity, residual or energy check failed")
        j,i = np.unravel_index(theta.argmax(),self.power.shape)
        point = self.pts[i]
        data = dict(peak_rise_K=float(theta.max()), xy_mm=point.tolist(), layer=self.layers[j],
                    board_W=total,rejected_W=rejected,balance=error,residual=float(residual),
                    sheet_nodes=self.n,nodes=self.power.size,mesh_sha256=self.hash,
                    board_mm2=float(self.area.sum()), plated_mm2=self.wall_mm2,
                    plated_holes=len(self.barrels), triangles=len(self.ix))
        if self.layered is not None:
            data["linear_solver"] = self.layered.info
        return theta.reshape(self.power.shape),data
