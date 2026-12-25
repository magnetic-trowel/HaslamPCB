# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.physics.ipc2152: inner tracks by Brooks and Adam's fit of IPC-2152's inner charts."""
import numpy as np
import pytest

from haslam.physics import ipc2152 as I52

# K, a, b, and the copper thickness (mils) of Brooks and Adam 2015, Appendix 6, by copper weight
APPENDIX_6 = {0.65: (130, 2.0, -1.10), 1.35: (200, 1.9, -1.10), 2.7: (300.3, 2.0, -1.15), 3.9: (300, 1.9, -1.15)}


def test_the_fit_is_the_published_one_at_each_tested_copper_weight():
    for th, (k, a, b) in APPENDIX_6.items():
        for amps, w in ((0.5, 5.0), (3.0, 50.0), (20.0, 500.0)):
            want = k * amps ** a * w ** b * th ** -1.52
            assert I52.inner_dT(amps, w * 0.0254, th * 0.0254) == pytest.approx(want, rel=1e-9)
    # the paper's own worked example (its Figure 6-2): a 100 mil, 2 oz inner track at 10 A runs 33 K hot
    assert I52.inner_dT(10.0, 2.54, 2.7 * 0.0254) == pytest.approx(33.0, abs=0.5)


def test_width_and_ampacity_invert_the_rise():
    for t in (0.0152, 0.0175, 0.025, 0.035, 0.05, 0.07, 0.105):
        for amps in (0.5, 2.0, 10.0):
            w = I52.inner_width(amps, 10.0, t)
            assert I52.inner_dT(amps, w, t) == pytest.approx(10.0)
            assert I52.inner_ampacity(w, t, 10.0) == pytest.approx(amps)
    assert I52.inner_width(0.0, 10.0, 0.035) == I52.inner_dT(0.0, 1.0, 0.035) == 0.0


def test_the_rise_is_continuous_in_copper_thickness():
    """Brooks and Adam give one fit per weight. Taking the nearest weight's steps the rise where it changes hands."""
    for amps, w in ((0.5, 0.15), (2.0, 1.0), (10.0, 10.0)):
        d = np.array([I52.inner_dT(amps, w, t) for t in np.geomspace(0.012, 0.12, 400)])
        assert np.all(np.diff(np.log(d)) < 0) and np.abs(np.diff(np.log(d))).max() < 0.02


def test_the_fit_is_hotter_than_the_heat_solver_and_ipc2221_far_hotter_still():
    """An independent check: haslam.em.thermal on IPC-2152's own case (long inner track, no plane, 1.78 mm board).
    The fit reads above it by 1.1-1.6x, so sizing by it keeps a margin; IPC-2221's halved current reads 3x and more."""
    from haslam.em import thermal as TH
    from haslam.em.mesh import Layer, Mesh
    from haslam.route.critical_physics import ipc2221_dT
    for w, amps, t in ((0.25, 1.0, 0.035), (1.0, 3.0, 0.035), (2.5, 5.0, 0.035), (0.5, 1.4, 0.0175)):
        p = min(w / 2, 0.5)
        m = Mesh.over(-60, 0, 60, 4 * p, p, [Layer("F", 1.78, t, 1), Layer("In", 0.89, t, 1), Layer("B", 0, t, 1)])
        on = abs(m.centres()[0]) < w / 2
        m.lab[1][on] = 0
        q = np.zeros(m.lab.shape)
        q[1][on] = amps ** 2 * 1.72e-8 / (w * t * 1e-6) * 4 * p * 1e-3 / on.sum()
        rise = TH.Thermal(m, [0.89, 0.89]).solve(q)[1][on].mean()
        rise /= 1 - 0.00393 * rise                                      # copper's resistance at the hot track
        assert 1.05 < I52.inner_dT(amps, w, t) / rise < 1.6, (w, amps, t)
        assert ipc2221_dT(amps, w, t, internal=True) > 3 * rise
