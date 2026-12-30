# SPDX-License-Identifier: GPL-3.0-or-later
"""The sheet and thermal solves must use identical vertex numbering."""
import numpy as np
from haslam.physics.copper_sheet import index_vertices
from haslam.review.heat_mesh import tessellate
import shapely as sh


def test_sorted_inverse_is_independent_of_dtype_and_order():
    gen = np.random.default_rng(79221)
    rows = gen.integers(-15,16,size=(7029,2)).astype(float)/1e7
    for xy in (rows,rows[::-1],rows[:,::-1],np.zeros((6,2)),rows[:1]):
        nodes, inverse = np.unique(xy,axis=0,return_inverse=True)
        for dtype in (np.int32,np.intp):
            pts, ids = index_vertices(xy, dtype)
            assert ids.dtype == np.dtype(dtype)
            np.testing.assert_array_equal(nodes, pts)
            np.testing.assert_array_equal(inverse.ravel(), ids)
            np.testing.assert_array_equal(xy, pts[ids])


def test_constrained_vertices_keep_indices_at_slots_and_phase_shifts():
    box=sh.box(-1,-1,5,4)
    slot=sh.buffer(sh.LineString([(0,.25),(3,3)]),.06)
    copper={"F.Cu":sh.difference(box,slot),"B.Cu":sh.box(0,.3,3,.4)}
    for shifted in (True,False):
        pts,ix,_,_,_,faces=tessellate(box,copper,.3,shift=shifted)
        raw=sh.get_coordinates(faces).reshape(-1,4,2)[:,:3].round(7).reshape(-1,2)
        control,ids=np.unique(raw,axis=0,return_inverse=True)
        np.testing.assert_array_equal(control,pts)
        np.testing.assert_array_equal(ids.ravel(),ix.ravel())
        assert ix.dtype==np.dtype(np.intp)
