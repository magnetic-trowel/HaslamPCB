# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The conforming Delaunay mesher gives up on walls it cannot hold instead of doubling its points every round, and the
ground solver meshes pour fills with the planner's mesher (mesh.triangulate)."""
import numpy as np
import shapely

from haslam.elastic import ground, mesh


def test_overlapping_walls_give_up_without_doubling_the_points():
    # two collinear walls over the same stretch, their vertices offset: midpoint splits never make them Delaunay edges
    pts = np.array([[0, 0], [10, 0], [0.3, 0], [9.7, 0], [0, 5], [10, 5], [0, -5], [10, -5]], float)
    segs = np.array([[0, 1], [2, 3], [4, 5], [6, 7], [0, 4], [1, 5], [0, 6], [1, 7]])
    S, segs2, pts2 = mesh._conform(pts, segs)
    assert S is None
    assert len(pts2) < 4 * len(pts)          # (it reached 2**12 x before: ~4000 points from 8)


def test_walls_that_conform_still_do():
    sq = np.array([[0, 0], [4, 0], [4, 4], [0, 4], [2, 2]], float)
    segs = np.array([[0, 1], [1, 2], [2, 3], [3, 0]])
    S, _, _ = mesh._conform(sq, segs)
    assert S is not None and len(S) >= 4


def test_ground_meshes_with_the_planners_mesher(monkeypatch):
    fill = shapely.box(0, 0, 10, 6).difference(shapely.box(3, 2, 5, 4))
    called = []
    for name in ("_triangulate", "_triangulate_cells"):
        f = getattr(mesh, name)
        monkeypatch.setattr(mesh, name, lambda free, seg, f=f, name=name: called.append(name) or f(free, seg))
    for m in ("cells", "delaunay"):
        monkeypatch.setattr(mesh, "MESH", m)
        called.clear()
        verts, tris, _ = ground._mesh(fill, 1.0)
        assert len(tris) and called[0] == ("_triangulate_cells" if m == "cells" else "_triangulate")
        u, v = verts[tris[:, 1]] - verts[tris[:, 0]], verts[tris[:, 2]] - verts[tris[:, 0]]
        area = np.abs(u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]).sum() / 2
        assert abs(area - fill.area) < 1e-6 * fill.area          # the fill, covered once
