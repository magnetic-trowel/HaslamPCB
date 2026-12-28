# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare the sheet gate's neighborhood search with exhaustive integration."""
import math

import numpy as np
import pytest
import shapely as sh

from haslam import materials as mat
from haslam.physics import copper_sheet
from haslam.physics.copper_sheet import _sustained_density


def test_low_center_between_two_crowded_contacts_can_win():
    pts = np.column_stack((np.arange(5) * .09, np.zeros(5)))
    current = np.array([0., 10., 4., 9., 0.])
    area = np.array([10., 1., 1., 1., 10.])
    value, index = _sustained_density(pts, area, current, 6.)
    assert index == 2
    assert value == pytest.approx(np.sqrt(197 / 3))


def test_density_matches_all_centers_on_graded_mesh():
    rng = np.random.default_rng(224)
    pts = rng.random((731, 2)) ** 2
    area = rng.uniform(.01, 1, len(pts))
    current = rng.random(len(pts)) * 2
    current[::43] *= 4
    values = []
    for p in pts:
        near = np.linalg.norm(pts - p, axis=1) <= .1
        values.append(np.sqrt(np.average(current[near]**2, weights=area[near])))
    for incumbent in (0., 1., 10.):
        value, index = _sustained_density(pts, area, current, incumbent)
        assert value == pytest.approx(max(incumbent, max(values)))
        if max(values) > incumbent:
            assert values[index] == pytest.approx(value)
        else:
            assert index is None


def _perforated(k, side=60.):
    """A plane with k x k round holes over a quarter of each pitch, as under dense vias or a connector field."""
    pitch = side / k
    holes = [sh.Point(pitch * (i + .5), pitch * (j + .5)).buffer(pitch / 4, quad_segs=8)
             for i in range(k) for j in range(k)]
    return sh.box(0, 0, side, side).difference(sh.union_all(holes))


def test_a_detailed_plane_is_solved_however_many_triangles_it_takes():
    # Refusing one left the widening of the whole net unjudged, and so undone.
    k, side = 45, 60.
    plane = _perforated(k, side)
    pads = [("a", sh.box(0, 0, .5, side), ("F.Cu",)), ("b", sh.box(side - .5, 0, side, side), ("F.Cu",))]
    r = copper_sheet.evaluate("N", [], [], pads, {"F.Cu": [plane]}, {"a": 1., "b": -1.}, {"F.Cu": .035}, 1.6,
                              {"F.Cu": 1e-5}, electrical_only=True)
    assert len(copper_sheet._triangles(plane, .25)) > 80000
    f = math.pi / 16                                # Hole share of the area; Rayleigh's square array of holes.
    c = f + .3058 * f**5
    expected = mat.RHO_CU_OHM_MM / .035 * (side - 1) / side * (1 + c) / (1 - c)
    # Linear elements can only underestimate a resistance, here by the coarse cells of a wide plane.
    assert .92 * expected < r["drop"] < expected


def test_clipping_by_tiles_gives_the_same_cells_as_clipping_the_whole_plane():
    # The bar's lower side lies on a tile's side: one tile holds copper and, along its edge, only a line.
    plane = _perforated(7, 20.).union(sh.LineString([(3, 3), (31, 17.3)]).buffer(.11)).union(
        sh.box(18, 24, 30, 26)).union(sh.box(18, 19, 19, 24))
    left = bottom = np.arange(0, 32, .5)
    cells = sh.box(left, bottom[:, None], left + .5, bottom[:, None] + .5).ravel()
    hit = np.flatnonzero(sh.intersects(plane, cells))
    near = copper_sheet._local(plane, left, left + .5, bottom, bottom + .5, hit)
    assert not np.any(sh.get_type_id(near) == 7)
    assert np.all(sh.area(sh.symmetric_difference(sh.intersection(cells[hit], near),
                                                  sh.intersection(cells[hit], plane))) < 1e-12)
