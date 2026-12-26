# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Conforming two-layer thermal verification with shared substrate and plated vias."""
from collections import defaultdict
import numpy as np
import shapely as sh
from scipy import sparse
from scipy.spatial import cKDTree
from scipy.sparse.linalg import spsolve
from haslam.em.thermal import K_CU, K_FR4, K_FR4_IN, T_PLATING
from haslam.route.critical_recheck import pad_poly
from thermal86 import operators,conduction,mass


def conform(board,fills,sources,losses,pitch,film=12.):
    outline = sh.union_all(board.outline)
    layers = board.stackup.copper
    metal = defaultdict(list)
    pads = {}
    for by in fills.values():
        for l,gs in by.items():
            metal[l].extend(gs)
    for t in board.tracks:
        if t.mid:
            raise ValueError('curved trace needs segmentation')
        metal[t.layer].append(sh.LineString((t.start,t.end)).buffer(t.width/2,quad_segs=8))
    for f in board.footprints:
        for p in f.pads:
            for l in set(layers)&set(p.layers):
                metal[l].append(pad_poly(f,p))
        if f.ref in sources:
            pads[f.ref]=sh.union_all([pad_poly(f,p) for p in f.pads])
    for v in board.vias:
        for l in v.layers:
            metal[l].append(sh.Point(v.x,v.y).buffer(v.size/2,quad_segs=8))
    foil = [sh.union_all(metal[l],grid_size=.001).intersection(outline) for l in layers]
    for g in foil:
        sh.prepare(g)
    x,y,u,v = outline.bounds
    network = [outline.boundary]+[g.boundary for g in foil+list(pads.values())]
    network.extend(sh.LineString([(a,y),(a,v)]) for a in np.arange(x+pitch,u,pitch))
    network.extend(sh.LineString([(x,a),(u,a)]) for a in np.arange(y+pitch,v,pitch))
    # Split all interfaces first. Each patch has a single material on each side.
    patches = sh.get_parts(sh.polygonize(sh.get_parts(sh.union_all(network,grid_size=.001))))
    patches = patches[sh.contains(outline,sh.point_on_surface(patches))]
    tris = sh.get_parts(sh.constrained_delaunay_triangles(patches))
    tri = sh.get_coordinates(tris).reshape(-1,4,2)[:,:3,:]
    points,ids = np.unique(tri.reshape(-1,2),return_inverse=True,axis=0)
    faces = ids.reshape(-1,3)
    a,b = tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]
    rev = a[:,0]*b[:,1]<a[:,1]*b[:,0]
    faces[rev] = faces[rev,::-1]
    area,grads = operators(points,faces)
    if abs(area.sum()-outline.area)>1e-4:
        raise ArithmeticError('thermal mesh area')
    n = len(points)
    center = tri.mean(axis=1)
    board_mass = mass(faces,area*1e-6,n)
    gap = board.stackup.gaps[0]*.001
    sides = []
    for geom,t in zip(foil,board.stackup.cu_thickness):
        cu = sh.contains_xy(geom,*center.T)
        sheet = gap*K_FR4_IN/2+K_CU*t*.001*cu
        sides.append(conduction(points,faces,area,grads,sheet,False)+film*board_mass)
    tree = cKDTree(points)
    barrels = np.zeros(n)
    for via in board.vias:
        ring = np.arange(16)*np.pi/8
        xy = np.c_[via.x+via.drill*.5*np.cos(ring),via.y+via.drill*.5*np.sin(ring)]
        np.add.at(barrels,tree.query(xy)[1],np.pi*via.drill*.001*T_PLATING*K_CU/(16*gap))
    link = K_FR4/gap*board_mass+sparse.diags(barrels)
    K = sparse.bmat([[sides[0]+link,-link],[-link,sides[1]+link]],format='csc')
    rhs = np.zeros((2,n))
    for layer,xy,w in losses:
        np.add.at(rhs[layers.index(layer)],tree.query(xy)[1],w)
    for ref,g in pads.items():
        mask = sh.contains_xy(g,*center.T)
        if not mask.any():
            raise ValueError('missing thermal pad '+ref)
        np.add.at(rhs[0],faces[mask],sources[ref]*area[mask,None]/(3*area[mask].sum()))
    T = spsolve(K,rhs.ravel(),permc_spec='MMD_AT_PLUS_A').reshape(2,n)
    if not np.isclose(film*(board_mass @ T.sum(axis=0)).sum(),rhs.sum(),rtol=1e-5):
        raise ArithmeticError('thermal imbalance')
    temps = {ref:float(T[0,sh.intersects_xy(g,*points.T)].max()+25) for ref,g in pads.items()}
    return dict(nodes=n,peak_C=float(T.max()+25),temps=temps), (points,faces,T+25)
