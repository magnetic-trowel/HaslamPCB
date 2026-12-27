# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare the sheet gate's neighborhood search with exhaustive integration."""
import numpy as np
import pytest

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
