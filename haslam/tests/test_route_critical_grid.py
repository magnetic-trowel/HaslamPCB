# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.route.critical_grid rasters: the shortcuts of Grid.within (axis-aligned rectangles
in numpy, cached buffers) and of the board-outline test (blocks of cells decided at once)
give exactly the cells of the plain shapely tests, on random shapes and windows including
cell centres exactly on edges and exactly r from them."""
import math
import random

import numpy as np
import pytest
import shapely
from shapely import affinity
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box

from haslam.route import critical_grid as CG


def _within_ref(grid, geom, r):
    """Grid.within as it was before the shortcuts: every cell of the window against the
    circumscribed buffer."""
    out = np.zeros((grid.ny, grid.nx), bool)
    i0, i1, j0, j1 = grid._span(geom.bounds, r)
    if i0 > i1 or j0 > j1:
        return out
    X, Y = grid.coords(i0, i1, j0, j1)
    gt = geom.geom_type
    if gt == "Point":
        m = np.hypot(X - geom.x, Y - geom.y) <= r
    elif gt == "LineString" and len(geom.coords) == 2:
        (ax, ay), (bx, by) = geom.coords
        m = CG._seg_dist(X, Y, ax, ay, bx, by) <= r
    else:
        q = 4
        g = geom.buffer(r / math.cos(math.pi / (4 * q)), quad_segs=q) if r > 0 else geom
        if g.is_empty:
            return out
        m = shapely.contains_xy(g, X, Y)
        if r <= 0:
            m |= shapely.intersects_xy(g, X, Y)
    out[j0:j1 + 1, i0:i1 + 1] |= m
    return out


def _shape(rng, x0, y0, res):
    """A random shape near (x0, y0); half of the time with corners on cell centres."""
    snap = rng.random() < 0.5

    def c(v):
        return x0 + round((v - x0) / res) * res if snap else v

    cx, cy = c(x0 + rng.uniform(1, 3)), c(y0 + rng.uniform(1, 3))
    w, h = rng.uniform(0.05, 2.0), rng.uniform(0.05, 2.0)
    if snap:
        w, h = max(res, round(w / res) * res), max(res, round(h / res) * res)
    k = rng.randrange(9)
    if k <= 2:
        g = box(cx, cy, cx + w, cy + h, ccw=rng.random() < 0.5)
        if k == 1:          # same rectangle, ring starting at another corner
            cs = list(g.exterior.coords)[:4]
            s = rng.randrange(4)
            g = Polygon(cs[s:] + cs[:s])
        return g
    if k == 3:
        return affinity.rotate(box(cx, cy, cx + w, cy + h), rng.choice([90, 180, 30, 45, 1e-9]), origin=(cx, cy))
    if k == 4:
        return box(cx, cy, cx + w, cy + h).buffer(rng.uniform(0.01, 0.3), quad_segs=rng.choice([2, 4, 8]))
    if k == 5:
        return Point(cx, cy).buffer(w / 2, quad_segs=rng.choice([4, 8, 16]))
    if k == 6:
        return box(cx, cy, cx + w + 0.5, cy + h + 0.5).difference(box(cx + 0.2, cy + 0.2, cx + w + 0.3, cy + h + 0.3))
    if k == 7:
        return MultiPolygon([box(cx, cy, cx + w, cy + h), box(cx + w + 0.3, cy, cx + 2 * w + 0.3, cy + h)])
    return rng.choice([Point(cx, cy), LineString([(cx, cy), (cx + w, cy + h)]),
                       LineString([(cx, cy), (cx + w, cy), (cx + w, cy + h)])])


def test_within_matches_plain_buffer_test():
    rng = random.Random(7)
    n_rect = 0
    for _ in range(3000):
        res = rng.choice([0.05, 0.05, 0.0625, 0.03])
        x0, y0 = rng.choice([(0.0, 0.0), (rng.uniform(-50, 50), rng.uniform(-50, 50)), (100.137, -73.411)])
        geom = _shape(rng, x0, y0, res)
        n_rect += CG._shape(geom)[1] == "rect"
        grid = CG.Grid(x0 + rng.uniform(-0.5, 1.5), y0 + rng.uniform(-0.5, 1.5),
                       x0 + rng.uniform(2.5, 6), y0 + rng.uniform(2.5, 6), res)
        grid.x0, grid.y0 = (x0, y0) if rng.random() < 0.5 else (grid.x0, grid.y0)
        for r in (0.0, -0.05, 1e-7, res, 2 * res, 0.2 + 0.0001, rng.uniform(0.0, 1.5), rng.uniform(0.1, 0.5)):
            want = _within_ref(grid, geom, r)
            got = grid.within(geom, r)
            assert np.array_equal(got, want), (geom.wkt, r, grid.x0, grid.y0, grid.res)
            pre = np.zeros_like(want)
            pre[::3, ::2] = True
            assert np.array_equal(grid.within(geom, r, pre.copy()), want | pre)
    assert n_rect > 600


@pytest.mark.parametrize("t", [2, 3, 16])
def test_contains_grid_matches_contains_xy(t):
    rng = random.Random(t)
    for _ in range(300):
        res = rng.choice([0.05, 0.1, 0.0625])
        x0, y0 = rng.uniform(-5, 5), rng.uniform(-5, 5)
        # a board with a cut-out and a notch, edges often on cell centres
        a = x0 + rng.choice([round(rng.uniform(0, 1) / res) * res, rng.uniform(0, 1)])
        b = y0 + rng.choice([round(rng.uniform(0, 1) / res) * res, rng.uniform(0, 1)])
        board = box(a, b, a + rng.uniform(1, 6), b + rng.uniform(1, 6))
        board = board.difference(Point(a + 1, b + 1).buffer(rng.uniform(0.1, 0.6)))
        board = board.difference(box(a - 1, b + 0.5, a + 0.4, b + 0.7))
        g = board.buffer(-rng.uniform(0, 0.4), quad_segs=4)
        if g.is_empty:
            continue
        shapely.prepare(g)
        grid = CG.Grid(x0, y0, x0 + rng.uniform(0.1, 8), y0 + rng.uniform(0.1, 8), res)
        X, Y = grid.coords(0, grid.nx - 1, 0, grid.ny - 1)
        assert np.array_equal(CG._contains_grid(g, grid, t), shapely.contains_xy(g, X, Y))


def _buffer_shapes(rng, x0, y0, res):
    """Shapes as the router buffers them: poured fills with holes, bent tracks, several parts, rounded pads; half of
    them on the cells' lattice, so that rows and columns of cells run through vertices and along edges."""
    def pt():
        x, y = x0 + rng.uniform(0, 6), y0 + rng.uniform(0, 6)
        return (x0 + round((x - x0) / res) * res, y0 + round((y - y0) / res) * res) if snap else (x, y)
    snap = rng.random() < 0.5
    k = rng.randrange(5)
    if k == 0:
        return LineString([pt() for _ in range(rng.randrange(3, 9))])
    if k == 1:
        return shapely.convex_hull(shapely.MultiPoint([pt() for _ in range(5)])).buffer(0.01)
    if k == 2:
        return shapely.union_all([Point(*pt()).buffer(rng.uniform(0.1, 0.8)) for _ in range(5)])
    if k == 3:
        x, y = pt()
        g = box(x, y, x + 8 * res * rng.randrange(1, 9), y + 8 * res * rng.randrange(1, 9))
        return g.difference(shapely.union_all([Point(*pt()).buffer(rng.uniform(0.05, 0.6)) for _ in range(6)]))
    return affinity.rotate(box(x0 + 1, y0 + 1, x0 + 4, y0 + 1.6), rng.choice([0.001, 0.1, 30, 45, 89.999]))


@pytest.mark.parametrize("seed", range(4))
def test_polygon_scanline_gives_shapelys_cells(seed):
    if CG.kernels() is CG.PY:
        pytest.skip("needs numba")
    rng = random.Random(seed)
    cells = 0
    for _ in range(300):
        res = rng.choice([0.025, 0.05, 0.1])
        x0, y0 = rng.uniform(-200, 200), rng.uniform(-200, 200)
        g = _buffer_shapes(rng, x0, y0, res)
        b = CG._buffered(g, rng.choice([1e-6, 0.05, 0.1, 0.127, 0.3, res, 2 * res]))
        if b.is_empty:
            continue
        # a window on the lattice, or one whose rows and columns sit within rounding of the shape's vertices
        vx, vy = shapely.get_coordinates(b)[rng.randrange(shapely.get_num_coordinates(b))]
        off = rng.choice([0.0, 1e-13, 5e-8, 1e-7, 2e-7, 1e-6]) * rng.choice([-1, 1])
        ax, ay = (x0, y0) if rng.random() < 0.5 else (vx + off, vy + off)
        xs, ys = ax + np.arange(-40, 90) * res, ay + np.arange(-40, 90) * res
        X, Y = np.meshgrid(xs, ys)
        want = shapely.contains_xy(b, X, Y)
        got = CG._poly_within(b, xs, ys)
        assert (got == want).all(), (g.wkt, res, int((got != want).sum()))
        cells += int(want.sum())
    assert cells > 10_000


def test_without_numba_the_polygon_raster_is_shapelys(monkeypatch):
    monkeypatch.setenv("HASLAM_NO_NUMBA", "1")
    monkeypatch.setattr(CG, "_poly_within", lambda *a: pytest.fail("scanline without numba"))
    grid = CG.Grid(0, 0, 5, 5, 0.1)
    g = LineString([(1, 1), (3, 1), (3, 3)])
    assert (grid.within(g, 0.2) == _within_ref(grid, g, 0.2)).all()


def test_space_query_is_the_numpy_box_test(monkeypatch):
    """The compiled query returns the numpy test's items in its order, with boxes that only touch and empty layers."""
    from types import SimpleNamespace

    from haslam.route import critical_space as CS
    rng = random.Random(3)
    sp = CS.Space.__new__(CS.Space)
    sp._arr = {}

    def boxes(n):
        out = []
        for _ in range(n):
            x, y = rng.randrange(20) * 0.25, rng.randrange(20) * 0.25
            out.append(SimpleNamespace(bbox=(x, y, x + rng.randrange(4) * 0.25, y + rng.randrange(4) * 0.25)))
        return out
    sp.items = {"A": boxes(200), "B": boxes(1), "C": []}
    qs = [(la, b.bbox, rng.choice([0.0, 0.25, 0.1])) for la in ("A", "B", "C", "none") for b in boxes(100)]
    fast = [sp.query(*q) for q in qs]
    monkeypatch.setattr(CS, "_KERNELS", [None])
    assert fast == [sp.query(*q) for q in qs] and any(fast)
