# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A cell's overshoot is its loop's L di/dt with the ring of the switch node's capacitance (haslam.excite.harm.edge_ring)."""
import math

import numpy as np
import pytest
from scipy.integrate import solve_ivp
from scipy.special import erfc

from haslam.excite import harm as HA
from haslam.intent import advise as AD


def _ode(L, C, I, t_i, R):
    """The loop's own equations: C dv/dt = i_L - i_ch, L di_L/dt = V - v - R i_L with the channel current i_ch an erf
    edge of 10-90 % time t_i from I to 0. The largest -L di_L/dt."""
    s = t_i / 2.5631031310892007
    ich = lambda t: I * 0.5 * erfc(t / math.sqrt(2) / s)
    T = 2 * math.pi * math.sqrt(L * C)
    r = solve_ivp(lambda t, y: [(-y[1] - R * y[0]) / L, (y[0] - ich(t)) / C], (-6 * s, 6 * s + T), [I, -R * I],
                  method="LSODA", max_step=min(s, T) / 40, rtol=1e-8, atol=1e-10)
    return float(np.max(r.y[1] + R * r.y[0]))


@pytest.mark.parametrize("x", [0.05, 0.2, 0.35, 0.5, 0.84, 1.23, 2.77])
@pytest.mark.parametrize("Q", [0.4, 3.0, 20.0])
def test_overshoot_edge_is_the_loops_ring_at_every_edge_time(x, Q):
    L, C, I = 1.5e-9, 200e-12, 2.0
    t, R = x * 2 * math.pi * math.sqrt(L * C), math.sqrt(L / C) / Q
    val = dict(I_A=I, D=0.0, t_i_s=t, C_sw_F=C, R_on_ohm=R, V_V=12.0, V_max_V=30.0)
    _, d = HA.pair_u("overshoot", 1.0, 0j, L, val)
    assert d["volts"] == pytest.approx(_ode(L, C, I, t, R), rel=2e-3)


def test_edge_ring_has_both_limits():
    L, C, I = 1e-9, 100e-12, 1.0
    T, z0 = 2 * math.pi * math.sqrt(L * C), math.sqrt(L / C)
    assert HA.edge_ring(L, C, I, 20 * T) == pytest.approx(L * I / (20 * T), rel=0.03)      # the erf edge's steepest slope
    assert HA.edge_ring(L, C, I, 1e-3 * T) == pytest.approx(I * z0, rel=1e-3)
    assert HA.edge_ring(L, C, I, 1e-3 * T, z0 / 10) == pytest.approx(I * z0 * math.exp(-math.pi / 40), rel=5e-3)
    assert HA.edge_ring(L, None, I, T) == L * I / T and HA.edge_ring(0.0, C, I, T) == 0.0


def test_more_loop_is_never_less_overshoot():
    v = [HA.edge_ring(L * 1e-9, 200e-12, 1.0, 3e-9, 0.05) for L in np.geomspace(0.05, 50, 80)]
    assert all(b > a for a, b in zip(v, v[1:]))


def test_only_a_cells_own_overshoot_rings():
    val = dict(I_A=1.0, D=0.5, t_i_s=2e-9, C_sw_F=200e-12, I_pk_A=1.4)
    for kind in ("victim", "supply"):
        assert HA.peak_at(kind, 0.01, 1e-9, val) == HA.peak(0.01, 1e-9, 1.0, 0.5, 2e-9, 1.4)
    assert HA.peak_at("overshoot", 0.01, 1e-9, val)[2] > HA.peak(0.01, 1e-9, 1.0, 0.5, 2e-9, 1.4)[2]


def test_the_advice_reproduces_a_stored_overshoot():
    f = 1e8
    c = dict(I_A=1.0, D=0.5, t_i_s=2e-9, C_sw_F=200e-12, I_pk_A=1.4, V_V=12.0, V_max_V=30.0)
    v = HA.pair_u("overshoot", 1.0, 0.01, 1e-9, c)[1]["volts"]
    ob = dict(id="overshoot.peak", values=[v],
              transfer=dict(fund=dict(f_Hz=1e6, z=[0.01, 0.0]), edge=dict(f_Hz=f, z=[0.0, 2 * math.pi * f * 1e-9])))
    assert AD._reproduces(ob, [c])
