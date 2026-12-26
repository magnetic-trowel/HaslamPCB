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


def test_partial_cells_retain_true_width_on_both_sides_of_chain_threshold():
    m = mesh(137.421666, 83., exact_coverage=True)
    for j, width in enumerate((.025, .024999)):
        x = m.x0 + 3*m.pitch
        y = m.y0 + j*m.pitch
        strip = box(x, y, x + width, y + m.pitch)
        assert m.coverage(strip)[j, 3] == pytest.approx(width/m.pitch)
        # The face-based mesh retains every occupied cell. MIN_COV governs
        # thin-chain takeover, not whether a polygon loses its edge cells.
        m.paint(0, "P", strip)
        assert m.cov[0, j, 3] == pytest.approx(width/m.pitch)
        assert (m.cov[0, j, 3] >= m.MIN_COV) == (j == 0)


def test_a_strip_below_sampling_resolution_still_has_area():
    m = mesh(exact_coverage=True)
    g = box(1.001, 0., 1.005, 1.)
    # The upstream sampler now retries missed cells on a finer lattice.
    assert mesh().coverage(g).sum() == pytest.approx(10/16)
    assert m.coverage(g).sum() == pytest.approx(.4)
    assert not m.coverage(box(-1, -2, -.1, -.3)).any()
    m.paint(0, "P", g)
    assert m.bars(0, "y")[0][:9, 10] == pytest.approx(np.full(9, .004))
    assert m.face_at["y"][0, 0, 10] == pytest.approx(-.47)


def test_exact_faces_do_not_bridge_slot_inside_a_cell():
    m = mesh(exact_coverage=True)
    g = box(0, 0, .3, .1).difference(box(.169, -.1, .171, .2))
    m.paint(0, "P", g)
    widths = m.bars(0, "x")[0]
    assert widths[0, 0] == pytest.approx(.1)
    assert widths[0, 1] == 0


def test_face_widths_match_direct_transverse_sections():
    from shapely.affinity import rotate
    for angle in (0., 22.5, 45., 67.5, 90.):
        m = mesh(113.135, 40.051, exact_coverage=True)
        g = rotate(box(m.x0+2, m.y0+4.808, m.x0+8, m.y0+5.078), angle)
        m.paint(0, "P", g)
        for o in ("x", "y"):
            widths = m.bars(0, o)[0].sum(axis=0 if o == "x" else 1)
            for i, width in enumerate(widths, 1):
                x, y = m.x0 + i*m.pitch, m.y0 + i*m.pitch
                line = LineString([(x, m.y0), (x, m.y0+10)] if o == "x"
                                  else [(m.x0, y), (m.x0+10, y)])
                # The outer boundary carries no current across itself.
                expected = line.intersection(g).difference(g.boundary).length
                assert width == pytest.approx(expected, abs=1e-10)
