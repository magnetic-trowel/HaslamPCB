# SPDX-License-Identifier: GPL-3.0-or-later
"""Protect the geometry and pose ordering through bulk placement operations."""
from collections import defaultdict
import random

import numpy as np
import shapely as sh

from haslam.review.layout_cost import _obstructed
from haslam.review.layout_search import _clear_positions, _free_bands, _SNAP
from haslam.route.taut_geom import Mesh


def test_channels_match_ordered_scalar_triangulation():
    rng = random.Random(739)
    shapes = [sh.Polygon(), sh.box(0,0,1,1), sh.box(0,0,1.e-10,1.e-10)]
    for n in range(1,15):
        board = sh.box(0,0,14,10)
        cuts = [sh.Point(rng.uniform(-1,15),rng.uniform(-1,11)).buffer(rng.uniform(.1,2),quad_segs=4)
                for _ in range(n)]
        shapes.extend(sh.get_parts(board.difference(sh.union_all(cuts))))
    for area in shapes:
        mesh=Mesh(area)
        pts,triangles,polys={},[],[]
        for poly in sh.constrained_delaunay_triangles(area).geoms:
            a,b,c = points = list(poly.exterior.coords)[:-1]
            ids = [pts.setdefault(k,len(pts)) for k in points]
            cross = (b[0]-a[0])*(c[1]-a[1]) - (c[0]-a[0])*(b[1]-a[1])
            if abs(cross)<1.e-18:
                continue
            if cross<0:
                ids.reverse()
                ids = ids[-1:]+ids[:-1]
            triangles.append(ids)
            polys.append(sh.Polygon((a,c,b) if cross<0 else points))
        assert len(triangles)==len(mesh.tris)
        assert mesh.xy==list(pts)
        assert [t.v for t in mesh.tris]==triangles
        assert mesh.polys==polys
        edges=defaultdict(list)
        for i,t in enumerate(triangles):
            for a,b in zip(t,t[1:]+t[:1]):
                edges[frozenset((a,b))].append(i)
        for i,t in enumerate(triangles):
            for j,(a,b) in enumerate(zip(t,t[1:]+t[:1])):
                others=[v for v in edges[frozenset((a,b))] if v!=i]
                assert mesh.tris[i].nb[j]==(others[0] if len(others)==1 else None)
                if others:
                    assert type(mesh.tris[i].nb[j]) is int
            assert mesh.locate(polys[i].centroid.coords[0])==i


def test_swept_events_match_closed_boundary_reference():
    rng=random.Random(21)
    outline=sh.box(0,0,51,51).difference(sh.box(18,7,31,11))
    for n in (0,1,5,70,500):
        rects=[(x,y,x+rng.randrange(1,7),y+rng.randrange(1,6))
               for x,y in ((rng.randrange(50),rng.randrange(50)) for _ in range(n))]
        xs,xy=range(-1,53),[(x,y) for x in range(51) for y in range(52)]
        # Compare the scalar predicate at exact tangencies and in the hole.
        expected=[p for p in xy if not any(a<p[0]<b and c<p[1]<d for a,c,b,d in rects)
                  and outline.covers(sh.box(p[0],p[1],p[0]+1,p[1]+1))]
        assert list(_clear_positions(xy,rects,outline,(0,0,1,1)))==expected
        for y in (-1,2,8.,21.55,53):
            bottom=51
            oracle=[]
            for x in range(52):
                spans=sorted((c,d) for a,c,b,d in rects if a<x<b)
                lo=hi=max(0,min(y,bottom))
                for a,b in spans:
                    if a<hi<b:
                        hi=b+_SNAP
                for a,b in sorted(spans,key=lambda q:-q[1]):
                    if a<lo<b:
                        lo=a-_SNAP
                oracle.extend((x,z) for z in (lo,hi,0,bottom) if 0<=z<=bottom)
            assert list(_free_bands(xs,y,(0,0,51,bottom),rects))==oracle


def test_vector_slab_length_is_bit_identical():
    rng=np.random.default_rng(7)
    p=rng.normal(size=(30,1,2))
    q=rng.normal(size=(30,1,2))
    q[:2]=p[:2]
    q[2:6,:,1]=p[2:6,:,1]
    boxes=rng.normal(size=(30,42,4))
    boxes[:,:,2:]=boxes[:,:,:2]+abs(boxes[:,:,2:])
    gap=rng.random((42,1))
    t=q-p
    scale=1/np.where(t==0,1.e-12,t)
    x=(boxes[:,:,:2]-gap-p)*scale
    y=(boxes[:,:,2:]+gap-p)*scale
    a=np.minimum(x,y).max(axis=2)
    b=np.maximum(x,y).min(axis=2)
    values=np.maximum(np.minimum(1.,b)-np.maximum(0.,a),0.)*np.linalg.norm(t,axis=2)
    np.testing.assert_array_equal(_obstructed(p,q,boxes,gap),values)


def test_stationary_and_moving_via_exit_tests_match_full_scan():
    from haslam.review.layout_cost import Geometry
    m = object.__new__(Geometry)
    rng = np.random.default_rng(31)
    for n, count in ((1,3), (12,150), (14,1), (35,1200)):
        moved = slice(n//3, max(n//3+1, 2*n//3))
        boxes = np.tile(rng.uniform(-4,4,(1,n,4)), (count,1,1))
        boxes[:,moved] = rng.uniform(-4,4,boxes[:,moved].shape)
        boxes[:,:,2:] = boxes[:,:,:2] + np.abs(boxes[:,:,2:])*.22
        m.returns = [(i,sh.box(-4,-4,4,4),("B.Cu",),1.,rng.uniform(.2,.8,n)) for i in range(n)]
        for raw,opt in zip(m._access(boxes),m._access(boxes,moved),strict=True):
            assert raw[:3] == opt[:3]
            np.testing.assert_array_equal(raw[-1],opt[-1])


def test_staged_seating_has_the_exhaustive_order_including_incumbent_ties():
    from types import SimpleNamespace
    from haslam.review.layout_seat import _Seating
    rng = np.random.default_rng(381)
    for bands in range(8):
        for trials in (1,2,79,415):
            # Positions encode an index, so each geometric test can recover the
            # unrestricted score for any subset selected by an earlier key.
            poses = [(i,0,0) for i in range(trials)]
            q = object.__new__(_Seating)
            def index(loc):
                return np.asarray(loc)[:,0].astype(int)
            q.m = SimpleNamespace(parts={"a":slice(0,1)}, boxes=lambda _:np.zeros((3,4)),
                                  local=lambda *_:np.zeros((1,4)),
                                  rank=lambda a,b,p: cost[index(p)])
            free = rng.integers(0,2,(trials,2,20),dtype=bool)
            paths,cost,cross = rng.integers(0,3,(3,trials)).astype(float)
            q.lane_pitch = rng.integers(1,10,20)*.125
            q.by_pin = (np.arange(20)<4) & bool(bands&1)
            q.by_net = (np.arange(20)>=15) & bool(bands&2)
            q.occupied = lambda *a, **k: np.zeros((2,20),bool)
            q.closed = lambda n,loc: free
            q.pairs = [1]
            q.crossings = lambda pos: cross[index(pos[:,0])]
            def priority(boxes, own, locations):
                values = paths[index(locations[:,0])]
                return values > values[0],values
            q.contours = SimpleNamespace(paths=bool(bands&4),priority=priority)
            if not q.contours.paths:
                paths[:] = 0.
            if not bands:
                free[:,0] = False
                cross[:] = 0.
            if trials>2:
                free[1]=free[0]
                for v in paths,cost,cross:
                    v[1]=v[0]
            best = np.lexsort((cost + free[:,1] @ q.lane_pitch,cross,free[:,0].sum(axis=1),
                               paths,paths>paths[0],free[:,0,q.by_net].sum(axis=1),
                               free[:,0,q.by_pin].sum(axis=1)))[0]
            assert q.choose({}, "a", poses) == poses[best]
