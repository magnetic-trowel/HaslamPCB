# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.physics.line2d against exact striplines, closed forms and published field-solver cases."""
import math

import pytest
from scipy.special import ellipk

from haslam.physics import kernels as K
from haslam.physics.line2d import Section, impedance, solve, width_for

MIL = 0.0254


def ratio(k):
    return ellipk(1 - k * k) / ellipk(k * k)


@pytest.mark.parametrize("w", [0.1, 0.3, 1.0])
def test_stripline_is_cohns(w):
    b, er, t = 0.5, 4.4, 1e-4
    s = Section(w, None, t, (((b - t) / 2, er),), (((b + t) / 2, er),), True)
    assert impedance(s) == pytest.approx(30 * math.pi / math.sqrt(er) * ratio(math.tanh(math.pi * w / 2 / b)), rel=0.003)


@pytest.mark.parametrize("w,g", [(0.1, 0.05), (0.1, 0.5), (0.3, 0.15)])
def test_edge_coupled_stripline_is_cohns(w, g):
    b, er, t = 0.5, 4.4, 1e-4
    k = math.tanh(math.pi * w / 2 / b) / math.tanh(math.pi * (w + g) / 2 / b)
    s = Section(w, g, t, (((b - t) / 2, er),), (((b + t) / 2, er),), True)
    assert impedance(s) == pytest.approx(60 * math.pi / math.sqrt(er) * ratio(k), rel=0.004)


@pytest.mark.parametrize("u", [0.3, 1.0, 4.0])
def test_thin_microstrip_is_hammerstad_jensens(u):
    h, er = 0.2, 4.5
    ref = K.z0_air_hj(u * h, h) / math.sqrt(K.eps_eff_hj(u * h, h, er))
    z, eeff = solve(Section(u * h, None, 1e-4, ((h, er),)))
    assert z == pytest.approx(ref, rel=0.005) and eeff == pytest.approx(K.eps_eff_hj(u * h, h, er), rel=0.01)


# indierf.com, "90 ohm USB pair on JLCPCB" (read 2026-12-25): a finite-volume solve, copper 1.6 mil, mask 0.6 mil eps 3.8
@pytest.mark.parametrize("w,g,h,er,mask,z", [(7.49, 5, 7.1, 4.4, True, 90.0), (10.01, 8, 7.1, 4.4, True, 90.0), (8.80, 5, 7.1, 4.4, False, 90.0),
                                             (4.58, 5, 3.5, 4.1, True, 90.0), (7.49, 5, 7.1, 4.4, False, 95.8), (11.66, None, 7.1, 4.4, True, 50.0)])
def test_published_jlcpcb_lines(w, g, h, er, mask, z):
    s = Section(w * MIL, g and g * MIL, 1.6 * MIL, ((h * MIL, er),), mask=(0.6 * MIL, 0.6 * MIL, 3.8) if mask else None)
    assert impedance(s) == pytest.approx(z, rel=0.003)


def test_common_mode_and_delay_of_the_published_pair():
    s = Section(7.49 * MIL, 5 * MIL, 1.6 * MIL, ((7.1 * MIL, 4.4),), mask=(0.6 * MIL, 0.6 * MIL, 3.8))
    assert solve(s, "even")[0] == pytest.approx(75.20 / 2, rel=0.003)
    assert solve(s)[1] == pytest.approx(2.860, rel=0.003)


def test_what_moves_the_impedance_moves_it_the_right_way():
    base = Section(0.2, 0.15, 0.035, ((0.21, 4.4),), mask=(0.0305, 0.0152, 3.8))
    from dataclasses import replace
    z = impedance(base)
    assert impedance(replace(base, mask=None)) > z > impedance(replace(base, pour_gap=0.15))
    assert impedance(replace(base, etch=0.018)) > z > impedance(replace(base, t=0.07))
    assert impedance(replace(base, gap=0.3)) > z > impedance(replace(base, w=0.3))
    # a second plane, far off, hardly matters; near, it does
    inner = replace(base, mask=None, above=((1.1, 4.4),), top_plane=True)
    assert impedance(replace(inner, above=((0.25, 4.4),))) < impedance(inner)


def test_width_for_inverts_the_solve_and_says_none():
    s = Section(1.0, 0.15, 0.035, ((0.21, 4.4),), mask=(0.0305, 0.0152, 3.8))
    from dataclasses import replace
    w = width_for(s, 90.0, 0.09, 2.0)
    assert impedance(replace(s, w=w)) == pytest.approx(90.0, rel=0.002)
    assert width_for(s, 200.0, 0.09, 2.0) is None and width_for(s, 10.0, 0.09, 2.0) is None
