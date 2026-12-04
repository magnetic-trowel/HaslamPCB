# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.em.reduce and haslam.excite.spectrum: the reduced model against direct solves, energy conservation,
and the whole-spectrum totals."""
import numpy as np
import pytest

from haslam.em import reduce as RD
from haslam.em import solve as ES
from haslam.em.mesh import Layer, Mesh
from haslam.excite import spectrum as SP


def _line(pitch=0.5):
    """A 20 mm microstrip over a plane, driven at its near end (with a 1 kOhm shunt), an RC load at its
    far end (0.2 Ohm + 2 nF: a series resonance with the line's inductance, Q about 10)."""
    m = Mesh.over(0, -3, 22, 3, pitch, [Layer("T", 0.235, 0.035, 2), Layer("G", 0, 0.035, 2)])
    m.rect(1, "GND", 0, -3, 22, 3)
    m.rect(0, "S", 1, -0.5, 21, 0.5)
    X, Y = m.centres()
    near, far = (X > 1) & (X < 1 + pitch) & (abs(Y) < 0.5), (X < 21) & (X > 21 - pitch) & (abs(Y) < 0.5)
    for nm, lay, mask in (("s0", 0, near), ("g0", 1, near), ("s1", 0, far), ("g1", 1, far)):
        m.terminal(nm, lay, mask=mask)
    m.part("s1", "g1", name="load", zf=lambda w: 0.2 + 1 / (1j * w * 2e-9))
    m.part("s0", "g0", name="shunt", zf=lambda w: 1e3 + 0j)
    return m


@pytest.fixture(scope="module")
def model():
    m = _line()
    op = ES.Operator(ES.Network(m))
    ports = [{"s0": 1.0, "g0": -1.0}, {"s1": 1.0, "g1": -1.0}]
    return RD.Reduced(op, ports, log=lambda *a: None).build(3e8, fmin=1e3, tol=1e-4, f0=(0.0, 10e6), max_snapshots=10)


def test_model_resolves_the_resonance_between_its_snapshots(model):
    fs = np.logspace(6, np.log10(3e8), 600)
    z = np.array([abs(model.Z(f)[0, 0]) for f in fs])
    k = int(np.argmin(z))                                  # the driving point dips at the series resonance
    f0 = fs[k]
    assert 10e6 < f0 < 200e6 and z[k] < 0.2 * np.median(z)
    assert min(abs(np.log(f0 / g)) for g in model.freqs if g > 0) > 0.05      # not on a snapshot
    for f in (3e4, 2e6, f0, 1.5e8):
        sy = ES.System(model.op, f)
        X, _ = sy.solve_many(model.P, tol=1e-10, maxiter=3000)
        Zd = model.P.T @ (X[model.nb:] / sy.kap)
        Zr = model.Z(f)
        assert np.max(np.abs(Zr - Zd)) <= 1e-3 * np.max(np.abs(Zd)), f


def test_unconverged_solves_and_models_are_flagged(model):
    """solve_many's columns stopped at maxiter looked converged, and build() stopped at max_snapshots
    without recording that its error was still above tol (physics-frequency-coverage.md: stop at
    estimated error < tol)."""
    from types import SimpleNamespace

    from haslam.excite.wideband import _model_doubts
    sy = ES.System(model.op, 2e6)
    assert len(sy.solve_many(model.P, tol=1e-10, maxiter=3000)) == 2          # the old shape by default
    _, its, conv = sy.solve_many(model.P, tol=1e-10, maxiter=3000, with_converged=True)
    assert conv.all()
    _, its, conv = sy.solve_many(model.P, tol=1e-14, maxiter=1, with_converged=True)
    assert not conv.any() and (its == 1).all()
    assert model.converged and model.estimated_error < 1e-4 and _model_doubts(model, model.estimated_error, 1e-4) == []
    short = RD.Reduced(model.op, [{"s0": 1.0, "g0": -1.0}, {"s1": 1.0, "g1": -1.0}], log=lambda *a: None)
    short.build(3e8, fmin=1e3, tol=1e-9, f0=(0.0, 10e6), max_snapshots=2)
    assert short.converged is False and short.estimated_error > 1e-9
    assert any("estimated error" in n for n in _model_doubts(short, short.estimated_error, 1e-9))
    stuck = SimpleNamespace(unconverged=[1e8], converged=False)
    assert any("iteration limit" in n for n in _model_doubts(stuck, 1e-5, 1e-3))


def test_the_error_estimate_sees_a_reduced_solve_that_is_not_exact(model, monkeypatch):
    """The estimate's second term: an error in the reduced solve itself (rounding, where the model is
    ill-conditioned) changes Z at first order, which the residual-times-correction term alone cannot see."""
    f = 2e6
    sy = ES.System(model.op, f)
    X, _ = sy.solve_many(model.P, tol=1e-12, maxiter=3000)
    Zd = model.P.T @ (X[model.nb:] / sy.kap)
    exact = model.solve(f)
    rng = np.random.default_rng(0)
    dY = 1e-3 * np.abs(exact).max() * rng.standard_normal(exact.shape)
    monkeypatch.setattr(model, "solve", lambda g: exact + dY if g == f else RD.Reduced.solve(model, g))
    true = np.abs(model.Z(f) - Zd)
    est = model.error(f)
    assert true.max() > 1e3 * np.abs(model.Pr.T @ exact - Zd).max()          # the perturbation dominates
    assert 0.3 < est.max() / true.max() < 3


def test_dc_is_the_limit_of_low_frequencies(model):
    """At DC the load's capacitor is open: the far port sees the line and the 1 kOhm shunt, continuous with
    1 Hz (the load's 80 MOhm there shunts it by 1e-5), and the model holds at 10 Hz against a direct solve."""
    from haslam.em.mesh import OPEN, Lumped
    assert Lumped("a", "b", zf=lambda w: 0.2 + 1 / (1j * w * 2e-9)).z(0.0) == OPEN
    z0, z1 = model.Z(0.0)[1, 1], model.Z(1.0)[1, 1]
    assert abs(z0.real - 1e3) < 1.0 and abs(z1 - z0) < 1e-4 * abs(z0)
    sy = ES.System(model.op, 10.0)
    X, _ = sy.solve_many(model.P, tol=1e-12, maxiter=3000)
    Zd = model.P.T @ (X[model.nb:] / sy.kap)
    assert np.max(np.abs(model.Z(10.0) - Zd)) <= 1e-9 * np.max(np.abs(Zd))


def test_delivered_power_is_copper_plus_parts(model):
    for f in (0.0, 1e5, 4.1e7, 2e8):
        pw = model.powers(f)
        lost = pw["copper"] + pw["parts"].sum(0)
        assert np.allclose(pw["delivered"], lost, rtol=1e-3), f


def test_trapezoid_series_rebuilds_the_waveform():
    I, D, tr, fsw = 2.0, 0.3, 20e-9, 1e6
    n = np.arange(1, 20001)
    c0, c = I * D, SP.trapezoid(I, D, tr, fsw, n)
    t = np.linspace(0, 1 / fsw, 400, endpoint=False)
    x = c0 + 2 * np.real(np.exp(2j * np.pi * fsw * np.outer(t, n)) @ c)
    # the trapezoid: rising from t = -tr/2 to tr/2, falling from D T - tr/2 to D T + tr/2
    T = 1 / fsw
    ref = np.clip(np.minimum((t + tr / 2) / tr, (D * T + tr / 2 - t) / tr), 0, 1) * I
    ref = np.maximum(ref, np.clip((t - (T - tr / 2)) / tr, 0, 1) * I)          # the next period's rise
    assert np.max(np.abs(x - ref)) < 2e-3 * I


def test_totals_conserve_energy_and_parseval(model):
    r = SP.totals(model, 0, [1], I=1.0, D=0.4, t_r=5e-9, f_sw=2e6, f_max=3e8)
    assert r["balance"] < 1e-3
    assert r["delivered"] == pytest.approx(r["copper"] + sum(r["parts"].values()), rel=1e-3)
    # the waveform's mean square is the observer's RMS squared (Parseval of the synthesis)
    assert np.mean(r["wave"][0] ** 2) == pytest.approx(r["rms"][0] ** 2, rel=1e-9)
    assert 0 < r["left_out"] < 0.05


def test_a_rings_magnetic_moment_is_its_current_times_its_area():
    p = 0.25
    m = Mesh.over(-6, -6, 6, 6, p, [Layer("C", 0, 0.035, 1)])
    for x0, y0, x1, y1 in ((-5, -5, 5, -4), (-5, 4, 5, 5), (-5, -5, -4, 5), (4, -5, 5, 5)):
        m.rect(0, "R", x0, y0, x1, y1)
    m.lab[0, m.cell(4.5, -0.1)[0]:m.cell(4.5, 0.1)[0] + 1, :] = np.where(
        np.arange(m.nx)[None, :] >= m.cell(4.0, 0)[1], -1, m.lab[0, m.cell(4.5, -0.1)[0]:m.cell(4.5, 0.1)[0] + 1, :])
    X, Y = m.centres()
    lo, hi = m.cell(4.5, -0.1)[0], m.cell(4.5, 0.1)[0]
    m.terminal("a", 0, mask=(X > 4) & (np.arange(m.ny)[:, None] == lo - 1))
    m.terminal("b", 0, mask=(X > 4) & (np.arange(m.ny)[:, None] == hi + 1))
    op = ES.Operator(ES.Network(m))
    md = RD.Reduced(op, [{"b": 1.0, "a": -1.0}], log=lambda *a: None)
    md.snapshot(0.0)
    mz = md.moment(md.solve(0.0))[:, 0]
    assert abs(mz[2]) == pytest.approx(81e-6, rel=0.05)
    assert abs(mz[0]) + abs(mz[1]) < 1e-3 * abs(mz[2])


@pytest.mark.parametrize("order", [[0, 1], [1, 0]])
def test_vertical_loop_moment_is_current_times_area(order):
    """Top-layer track, two vias, bottom-layer return: |m_y| = I * (span * height) whichever layer a via lists
    first (a via branch used to take the landing order as its direction and +dz as its moment)."""
    from haslam.em.mesh import Network
    m = Mesh.over(0, 0, 10, 2, 0.25, [Layer("T", 1.535, 0.035, 1), Layer("B", 0, 0.035, 1)])
    m.rect(0, "A", 1, 0.5, 4.75, 1.5)
    m.rect(0, "A", 5.25, 0.5, 9, 1.5)
    m.rect(1, "A", 1, 0.5, 9, 1.5)
    m.via(1.625, 1.125, order, "A", drill=0.3)
    m.via(8.375, 1.125, order, "A", drill=0.3)
    X, _ = m.centres()
    m.terminal("p", 0, mask=(X > 4.5) & (X < 4.75) & (m.lab[0] >= 0))
    m.terminal("n", 0, mask=(X > 5.25) & (X < 5.5) & (m.lab[0] >= 0))
    net = Network(m)
    op = ES.Operator(net)
    _, info = ES.potentials(m, {"p": 1.0, "n": -1.0}, 1e3, net=net, op=op, tol=1e-9)
    red = RD.Reduced(op, [{"p": 1.0, "n": -1.0}], log=lambda s: None)
    mom = (red._element_moments().T @ info["I"]).real
    area = 6.75e-3 * 1.535e-3
    assert abs(mom[1]) == pytest.approx(area, rel=0.1)
    assert abs(mom[0]) < 1e-3 * area and abs(mom[2]) < 1e-3 * area
    assert (net.vseg[:, 4] < net.vseg[:, 5]).all()


def test_calibration_never_scales_the_estimate_down():
    """Started from DC alone, the first calibration sample (true error 1.0 where the estimate said 180) used to
    scale every later estimate by 0.0055: the build stopped claiming 1.3e-4 with a true error of 1.3e-2."""
    from haslam.em.mesh import Network
    m = Mesh.over(0, -2, 8, 2, 0.25, [Layer("T", 0.235, 0.035, 2), Layer("G", 0, 0.035, 2)])
    m.rect(1, "GND", 0, -2, 8, 2)
    m.rect(0, "S", 1, -0.25, 7, 0.25)
    X, Y = m.centres()
    near = (X < 1.25) & (X > 1) & (abs(Y) < 0.25)
    far = (X > 6.75) & (X < 7) & (abs(Y) < 0.25)
    for name, layer, mask in (("s", 0, near), ("g", 1, near), ("se", 0, far), ("ge", 1, far)):
        m.terminal(name, layer, mask=mask)
    m.part("se", "ge", R=0.05, L=2e-9, C=100e-9)
    net = Network(m)
    op = ES.Operator(net)
    red = RD.Reduced(op, [{"s": 1.0, "g": -1.0}], log=lambda s: None)
    red.build(3e8, fmin=1e3, tol=1e-3)
    assert red.converged
    for f in (4e7, 3e8):
        out, _ = ES.potentials(m, {"s": 1.0, "g": -1.0}, f, net=net, op=op, tol=1e-9)
        Zf = out["s"] - out["g"]
        assert abs(red.Z(f)[0, 0] - Zf) < 1e-3 * abs(Zf)
