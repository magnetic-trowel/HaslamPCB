# SPDX-License-Identifier: GPL-3.0-or-later
from types import SimpleNamespace

import numpy as np
import pytest

from haslam.stage import cycle_barrels, cycle_voltage as cv
from test_stage_cycle_energy import network


@pytest.mark.parametrize("buck", [False, True])
@pytest.mark.parametrize("width", [.002, .08])
def test_frequency_oracle(buck, width):
    m, a = network(buck)
    l = a["inductance_H"]
    l += np.outer([1, 2, -1, 1], [1, 2, -1, 1])*1e-9
    f = a["frequency_Hz"]
    lo, hi = cv.ripple(m, edge_s=width/f, tolerance_V=1e-6, **a)["vpp_V"]
    # Independent harmonic nodal solve. Subtract the instantaneous inductive
    # term before reconstruction to avoid Gibbs ringing at the four jumps.
    j = np.arange(1, 4097)
    w = 2j*np.pi*f*j[:, None, None]
    r = sum(m["sheets"].values())+a["resistance_ohm"]
    z = r+w*l+np.diag([0, 0, 1/10e-6, 1/220e-6])/w
    drive = np.column_stack(cycle_barrels.coefficients(3., .4, .6, buck, len(j)))
    rhs = np.zeros((len(j), 4, 1), complex)
    rhs[:, :2, 0] = drive
    y = z.copy()
    y[:, 0] = [1, 0, 0, 0]
    y[:, 1] = [0, 1, 1, 1]
    y[:, 2:] -= z[:, 1:2]
    current = np.linalg.solve(y, rhs)
    voltage = (z @ current)[:, 1, 0]
    parallel = np.linalg.inv(l[1:, 1:]).sum(0)
    feed = np.array([parallel @ l[1:, 0], 1])/parallel.sum()
    # Also remove the high-frequency resistive term. Its corners would
    # otherwise give only O(1/N) convergence at exactly the edge times.
    split = np.linalg.solve(l[1:, 1:], np.ones((3, 1))*feed)
    split[:, 0] -= np.linalg.solve(l[1:, 1:], l[1:, 0])
    h = np.vstack([np.array([1, 0]), split])
    ohmic = (h.T @ r @ h)[1]
    regular = voltage-w[:, 0, 0]*(drive @ feed)-drive @ ohmic
    coeff = regular*np.sinc(j*width)*np.exp(-1j*np.pi*j*width)
    size = 200000
    ac = np.fft.irfft(np.r_[0., coeff], n=size)*size/np.sqrt(2)

    def raw(i):
        t = (i % size)/size
        ramp = np.where(t < .4, t/.4-.5, .5-(t-.4)/.6)
        return (3+(.6 if buck else -.6)*ramp)*(feed[0]+feed[1]*(t < .4))

    def integral(t):
        on = np.minimum(t, .4)
        off = t-on
        slope = .6 if buck else -.6
        return ((ohmic[0]+ohmic[1])*on*(3+slope*(on/.4-1)/2)
                +ohmic[0]*off*(3+slope*(1-off/.6)/2))

    times = np.arange(size)/size
    before = times-width
    ac += (integral(times)-integral(before % 1)-np.floor(before)*integral(1.))/width
    # Include both one-sided limits exactly in derivative term.
    i = np.arange(size)
    def signal(side):
        return ac+(raw(i+side)-raw(i+side-round(size*width)))*f/width

    pp = np.ptp(np.r_[signal(0), signal(-1.e-7)])
    assert lo-3e-5 < pp < hi+3e-5
    assert 0 <= hi-lo <= 1e-6


def test_return():
    model, _ = network()
    vias = [SimpleNamespace(type="through", uuid=net, net=net, x=x, y=0., drill=.3)
            for net, x in zip("pg", [0., .6])]
    model["sections"] = [dict(net=v.net, via_uuid=v.uuid, start="a", end="b",
                              response=[0, sign, 0, 0]) for v, sign in zip(vias, [1, -1])]
    def project():
        return cv.vertical_H(model, vias, {"a": 0, "b": 1.6}, plating_mm=.02)[1, 1]

    near = project()
    vias[1].x = 3.
    assert 0 < near < project()
    last = model["sections"].pop()
    with pytest.raises(ValueError):
        project()
    model["sections"].extend([last, last])
    with pytest.raises(ValueError):
        project()


def test_guard():
    m, a = network()
    for edge in [0, -1, np.nan, .4/a["frequency_Hz"]]:
        with pytest.raises(ValueError):
            cv.ripple(m, edge_s=edge, **a)
    with pytest.raises(ArithmeticError):
        cv.ripple(m, edge_s=20e-9, budget=1, **a)


def test_common_witnesses():
    m, a = network()
    l = a.pop("inductance_H")
    other = l+np.diag([0., 10e-9, 0., 0.])
    report = cv.compare(m, m, control_H=l, candidate_H=other,
                        additional_H=499e-9, edge_s=25e-9, **a)
    assert report["reversal"] and not report["continuous_bound"]
    rows = report["samples"]
    assert rows[0]["added_H"] == 0 and rows[-1]["added_H"] == 499e-9
    for key in ("control_V", "candidate_V"):
        assert max(p[key][0] for p in rows) > max(rows[0][key][1], rows[-1][key][1])
    assert report["worst_delta"]["delta_V"][0] > 0
