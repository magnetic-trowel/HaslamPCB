# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Boundary quadrature diagnostics for the sheet-current mesh."""
import numpy as np
import pytest
from shapely import LineString, Polygon, box

from haslam.em.mesh import Layer, Mesh


def mesh(x=0., y=0., **opts):
    return Mesh.over(x, y, x + 10, y + 10, .1, [Layer("F.Cu", 0., .035)], **opts)


def test_default_still_samples_and_exact_option_is_local():
    # Half a cell divided exactly along the diagonal. Four samples on the
    # diagonal are excluded by contains_xy. Area clipping has no such bias.
    tri = Polygon([(0, 0), (1, 0), (1, 1)])
    ordinary = Mesh.over(0, 0, 1, 1, 1, [])
    exact = Mesh.over(0, 0, 1, 1, 1, [], exact_coverage=True)
    assert exact.coverage(tri)[0, 0] == pytest.approx(.5)
    assert ordinary.coverage(tri)[0, 0] == pytest.approx(6/16)


@ pytest.mark.parametrize("phase", [0., .013, .05])
def test_diagonal_and_hole_conserve_area_for_shifted_clipped_windows(phase):
    m = mesh(phase, phase, exact_coverage=True)
    # Exercise multiple tile batches, partial board overlap, a tiny slot in
    # the interior of a wide pour, and a shallow diagonal fragment.
    hole = box(2.081, 5.081, 2.086, 5.088)
    strip = LineString([(6.1, 1.14), (11.5, 2.52)]).buffer(.0123)
    g = box(-1, -.3, 5.8, 9.42).difference(hole).union(strip)
    values = m.coverage(g)
    assert np.all((values >= 0) & (values <= 1))
    assert values.sum() * m.pitch**2 == pytest.approx(
        g.intersection(box(phase, phase, phase + 10, phase + 10)).area, abs=1e-10)
    assert values[50, 20] == pytest.approx(1 - hole.area/m.pitch**2, abs=1e-12)


def test_coverage_does_not_bypass_minimum_occupancy():
    m = mesh(137.421666, 83., exact_coverage=True)
    for j, width in enumerate((.025, .024999)):
        x = m.x0 + 3*m.pitch
        y = m.y0 + j*m.pitch
        strip = box(x, y, x + width, y + m.pitch)
        assert m.coverage(strip)[j, 3] == pytest.approx(width/m.pitch)
        assert m.paint(0, "P", strip) == (1 if j == 0 else 0)


def test_a_strip_below_sampling_resolution_still_has_area():
    m = mesh(exact_coverage=True)
    g = box(1.001, 0., 1.005, 1.)
    assert mesh().coverage(g).sum() == 0
    assert m.coverage(g).sum() == pytest.approx(.4)
    assert not m.coverage(box(-1, -2, -.1, -.3)).any()
