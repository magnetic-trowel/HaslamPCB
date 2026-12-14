# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import numpy as np
import pytest

from haslam.stage.port_moves import buck_spectrum, impedances, solve


def example():
    ac, _ = buck_spectrum(1.2, 3., .6, 64)
    z = impedances(180000*np.arange(1, 65), [(.001, 67e-9, None), (.002, 2e-9, 10e-6)])
    return [1.2, 0., 3.], ac[:, 0], z, ac[:, 1:]


def test_parseval_and_fourier_phase():
    ac, tail = buck_spectrum(1.2, 3., .6, 256)
    np.testing.assert_allclose((abs(ac)**2).sum(0)+tail, [3.612-1.44, .03])
    assert tail[0] < .004
    t = (np.arange(100000)+.5)/100000
    wave = .6*(np.where(t < .4, t/.4, (1-t)/.6)-.5)
    direct = np.fft.fft(np.column_stack([(3+wave)*(t < .4), wave]), axis=0)
    # The midpoint samples are offset by half a step from FFT index zero.
    direct[1:17] *= np.exp(-1j*np.pi*np.arange(1, 17)[:, None]/len(t))
    np.testing.assert_allclose(ac[:16], np.sqrt(2)*direct[1:17]/len(t), atol=1e-8)
    with pytest.raises(ValueError):
        buck_spectrum(3., 3., .6, 4)


def test_resonance_not_bounded_by_remote_endpoint():
    dc, pulse, z, _ = example()
    r = np.diag([.001, .001])
    out = solve(r, dc[:2], pulse, z, np.empty((len(pulse), 0)))
    expected = pulse*(z[:, 1]+.001)/(z.sum(1)+.002)
    np.testing.assert_allclose(out.amps[1:, 0], expected)
    assert out.rms(np.eye(2))[0] > np.sqrt(3.612)
    assert out.loss_W == pytest.approx(.001*(abs(out.amps)**2).sum())


def test_derivative_against_direct_kkt():
    r = np.array([[12., 1., -1.], [1., 5., .3], [-1., .3, 4.]])*.001
    d = np.array([[.3, .2, -.2], [.2, .1, .15], [-.2, .15, 0.]])*.001
    args = example()
    result = solve(r, *args)
    dc, pulse, z, fixed = args
    c = np.array([[1., 1., 0.], [0., 0., 1.]])
    for j, v in enumerate(z):
        matrix = np.block([[r + np.diag([*v, 0]), c.T], [c, np.zeros((2, 2))]])
        x = np.linalg.solve(matrix, np.r_[np.zeros(3), pulse[j], fixed[j]])
        np.testing.assert_allclose(x[:3], result.amps[j+1], atol=1e-12)
    eps = 1e-4
    delta = (solve(r+eps*d, *args).loss_W-solve(r-eps*d, *args).loss_W)/(2*eps)
    p = result.predict(r+d, gained_mm2=0., lost_mm2=0., matched=True)
    assert p.delta["loss"] == pytest.approx(delta, abs=1e-10)
    assert abs((result.frozen*d).sum()-delta) > 1e-6
    assert not result.predict(r, gained_mm2=0., lost_mm2=0., matched=False).valid


def test_bad_evidence_and_one_branch():
    with pytest.raises(ValueError):
        impedances([1.], [(-1., 0., None)])
    for r in [np.diag([1., -1., 1.]), np.ones((2, 2)), np.full((3, 3), np.nan)]:
        with pytest.raises(ValueError):
            solve(r, *example())
    a = solve([[.1]], [1.], [1j], [[1.]], np.empty((1, 0)))
    assert a.loss_W == pytest.approx(.2)
    with pytest.raises(ValueError):
        a.rms([[1j]])
