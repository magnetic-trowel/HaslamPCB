# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.physics.ipc2152: inner tracks by Brooks and Adam's fit of IPC-2152's inner charts."""
import numpy as np
import pytest

from haslam.physics import ipc2152 as I52

MIL = 0.0254
# Points of IPC-2152's own 2 oz inner chart (Figure A-28, page 44, "2 oz Air Int Poly 07"), read off its reproduction in
# Brooks and Adam 2015, Figure A3-2, not off their equations: cross-section (mil^2), current (A), rise (K)
CHART_2OZ = [(50, 2.21, 10), (50, 3.09, 20), (50, 6.72, 100), (150, 3.89, 10), (150, 5.52, 20), (150, 12.46, 100),
             (350, 6.19, 10), (350, 10.87, 30), (650, 8.66, 10), (650, 15.46, 30), (650, 28.98, 100)]
# The same authors' digitized chart data for 0.5 and 1 oz (solid lines of their Appendix 4; the equations are the dashed
# ones), read by eye: width (mil), current (A), rise (K); and their 2020 worked point (20 mil, 1 oz, 2.8 A: 32.4 K,
# from a regression over 44 points of the standard's tables, signalintegrityjournal.com article 1596)
DATA_HALF_OZ = [(10, 2.05, 100), (15, 2.73, 100), (20, 3.2, 100), (50, 1.75, 10), (50, 3.0, 30), (50, 4.6, 75),
                (100, 2.98, 10), (100, 8.9, 100), (200, 4.08, 10), (500, 6.42, 10), (500, 21.0, 100)]
DATA_1OZ = [(5, 2.2, 100), (10, 3.3, 100), (15, 4.05, 100), (20, 4.8, 100), (20, 2.8, 32.4), (50, 2.6, 10),
            (50, 4.5, 30), (100, 4.0, 10), (100, 12.6, 100), (200, 5.72, 10), (500, 9.15, 10), (500, 16.5, 30)]


def test_the_fit_meets_the_standards_own_2_oz_inner_chart():
    for area, amps, rise in CHART_2OZ:
        assert I52.inner_dT(amps, area / 2.7 * MIL, 2.7 * MIL) == pytest.approx(rise, rel=0.15), (area, amps)


def test_the_fit_meets_the_digitized_half_and_one_ounce_data():
    """Up to 16 % cool on the narrowest 0.5 oz tracks, up to 40 % hot on wide ones (the largest K is used there)."""
    for w, amps, rise in DATA_1OZ:
        assert I52.inner_dT(amps, w * MIL, 1.35 * MIL) == pytest.approx(rise, rel=0.15), (w, amps)
    for w, amps, rise in DATA_HALF_OZ:
        assert 0.8 < I52.inner_dT(amps, w * MIL, 0.65 * MIL) / rise < 1.45, (w, amps)


def test_ipc2152s_conservative_chart_asks_for_wider_tracks_than_the_inner_fit():
    """The standard's one design chart for inner and outer tracks, in SMPS.us's fit (another author's, as printed in the
    calculator at resources.altium.com/p/using-ipc-2152-calculator-designing-standards): area (mil^2) =
    (117.6 dT^-0.913 + 1.15) I^(0.84 dT^-0.108 + 1.159). It asks for up to 1.4x the inner fit's width, and at up to 5 A
    for less than IPC-2221's inner width, which the router and the width gate keep."""
    from haslam.route.critical_physics import ipc2221_width
    for t in (0.0152, 0.035):
        for amps in (0.5, 1.0, 2.0, 3.0, 5.0):
            chart = (117.6 * 10 ** -0.913 + 1.15) * amps ** (0.84 * 10 ** -0.108 + 1.159) * MIL ** 2 / t
            assert 1.0 < chart / I52.inner_width(amps, 10.0, t) < 1.4, (t, amps)
            assert chart < ipc2221_width(amps, 10.0, t, internal=True)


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
    The fit reads above it by 1.1-1.6x; IPC-2221's halved current reads 3x and more. On a 0.8 mm board the solver
    gives the fit's width its full 10 K, so the fit has no margin there."""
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
