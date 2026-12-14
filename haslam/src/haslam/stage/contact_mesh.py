# SPDX-License-Identifier: GPL-3.0-or-later
"""Conform clipped triangle edges without adding copper across gaps."""

import itertools

import numpy as np
from scipy.spatial import cKDTree


def conform(tri, perimeter, *, check=False):
    # Test edges that have no opposing triangle. At a grid-aligned
    # width step an adjacent clipped cell can introduce hanging nodes.
    points, ids = np.unique(tri.reshape(-1, 2), axis=0, return_inverse=True)
    ids = ids.reshape(-1, 3)
    edges = np.stack((ids, np.roll(ids, -1, axis=1)), axis=-1).reshape(-1, 2)
    lo, hi = np.sort(edges, axis=1).T
    _, indices, counts = np.unique(
        lo.astype(np.int64) * len(points) + hi, return_index=True, return_counts=True
    )
    if np.any(counts > 2):
        raise ValueError("nonmanifold mesh")
    boundary = indices[counts == 1]
    a, b = points[edges[boundary]].transpose(1, 0, 2)
    length = np.linalg.norm(b - a, axis=1)
    if np.isclose(length.sum(), perimeter, atol=2e-7 * len(length), rtol=0):
        return tri, points, ids
    if check:
        raise ValueError("unmatched mesh perimeter")
    tree = cKDTree(points)
    near = tree.query_ball_point((a + b) / 2, length / 2 + 1e-10)
    splits = {}
    for k, start, end, candidates in zip(boundary, a, b, near):
        if len(candidates) <= 2:
            continue
        candidates = [c for c in candidates if c not in edges[k]]
        d = end - start
        q = points[candidates] - start
        pos = (q @ d) / (d @ d)
        gap = abs(q[:, 0] * d[1] - q[:, 1] * d[0])
        keep = (pos > 0) & (pos < 1) & (gap < 1e-12 * np.linalg.norm(d))
        if keep.any():
            splits[int(k)] = points[np.asarray(candidates)[keep][np.argsort(pos[keep])]]
    if not splits:
        raise ValueError("unresolved mesh boundary")
    affected = sorted({k // 3 for k in splits})
    fan = []
    for i in affected:
        center = tri[i].mean(0)
        for j in range(3):
            chain = [tri[i, j], *splits.get(i * 3 + j, ()), tri[i, (j + 1) % 3]]
            fan.extend([center, x, y] for x, y in itertools.pairwise(chain))
    return conform(
        np.concatenate([np.delete(tri, affected, axis=0), fan]), perimeter, check=True
    )


def checked_mesh(metal, pitch_mm):
    """Retry clipping at finer coordinate precision, retaining the same pitch.

    The shared clipper uses a fixed 1e-7 lattice in its input units.
    Changing units *before* clipping resolves tiny slots without snapping
    original boundaries. Return only a conforming, single sheet with all
    original voids accounted for.
    """
    import shapely as sh

    from haslam.physics.copper_sheet import _triangles

    for scale in (1, 1000):
        scaled = (
            metal
            if scale == 1
            else sh.transform(metal, lambda xy, factor=scale: xy * factor)
        )
        raw = _triangles(scaled, pitch_mm * scale)
        try:
            tri, points, ids = conform(raw if scale == 1 else raw / scale, metal.length)
            _verify_sheet(metal, tri, 2e-7 / scale)
            return tri, points, ids
        except (ValueError, sh.errors.GEOSException):
            if scale == 1000:
                raise


def _verify_sheet(metal, tri, tol):
    import shapely as sh

    reconstructed = sh.coverage_union_all(sh.polygons(tri))
    if (
        reconstructed.geom_type != "Polygon"
        or not reconstructed.is_valid
        or len(reconstructed.interiors) != len(metal.interiors)
        or (metal ^ reconstructed).area > tol * metal.length
    ):
        raise ValueError("changed sheet topology")
    if metal.interiors:
        holes = sh.polygons(
            sh.get_interior_ring(metal, np.arange(len(metal.interiors)))
        )
        actual = sh.polygons(
            sh.get_interior_ring(reconstructed, np.arange(len(metal.interiors)))
        )
        tree = sh.STRtree(actual)
        i, j = tree.query(holes, predicate="intersects")
        if (
            len(i) != len(holes)
            or len(np.unique(i)) != len(i)
            or len(np.unique(j)) != len(j)
            or np.any(sh.area(holes[i] & actual[j]) <= 0)
        ):
            raise ValueError("changed sheet holes")


def nested_mesh(metal, pitch_mm, levels):
    """Uniform conforming red refinement of the actual clipped triangles.

    No new clipping, lattice rounding or independent axis construction.
    Shared edges use exactly the same midpoint irrespective of orientation.
    """
    if type(levels) is not int or levels < 0:
        raise ValueError("invalid subdivision level")
    tri, points, ids = checked_mesh(metal, pitch_mm)
    for _ in range(levels):
        a, b, c = tri.transpose(1, 0, 2)
        d, e, f = (a + b) * 0.5, (b + c) * 0.5, (c + a) * 0.5
        tri = np.concatenate(
            [np.stack(t, axis=1) for t in ((a, d, f), (d, b, e), (f, e, c), (d, e, f))]
        )
        old_size = len(points)
        tri, points, ids = conform(tri, metal.length, check=True)
        if len(points) <= old_size or np.any(
            np.diff(np.sort(ids, axis=1), axis=1) == 0
        ):
            raise ValueError("subdivision lost precision")
    return tri, points, ids
