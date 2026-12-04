# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A track with no loops has an exact port impedance, sum(R) + jw 1^T (L + Lc) 1; the solver must return it.
COCG used to stop on these at a rounding-noise recurrence residual and report convergence with a wrong answer."""
import numpy as np
import pytest

from haslam.em import solve as S
from haslam.em.mesh import Layer, Mesh, Network


@pytest.mark.parametrize("pitch,w,length", [(0.125, 0.15, 10), (0.125, 0.25, 5), (0.25, 0.25, 20), (0.1, 0.15, 5)])
@pytest.mark.parametrize("f", [1e6, 1e8])
def test_loop_free_track_impedance_is_the_series_sum(pitch, w, length, f):
    m = Mesh.over(0, 0, length, 1, pitch, [Layer("F", 0, 0.035, 1)])
    m.paint_line(0, "A", [(0.3, 0.5), (length - 0.3, 0.5)], w)
    m.terminals["a"] = [(0, *m.cell(0.3, 0.5))]
    m.terminals["b"] = [(0, *m.cell(length - 0.3, 0.5))]
    net = Network(m)
    op = S.Operator(net)
    one = np.ones(net.n_br, complex)
    exact = net.R.sum() + 1j * 2 * np.pi * f * (one @ (op.L_apply(one) + net.Lc_apply(one))).real
    out, info = S.potentials(m, {"a": 1.0, "b": -1.0}, f, net=net, op=op)
    assert info["converged"]
    assert abs(out["a"] - out["b"] - exact) < 1e-6 * abs(exact)
    for k, (o, i) in enumerate(S.potentials_many(m, [{"a": 1.0, "b": -1.0}, {"a": 2.0, "b": -2.0}], f, net=net, op=op)):
        assert i["converged"]
        assert abs((o["a"] - o["b"]) / (k + 1) - exact) < 1e-6 * abs(exact)


def test_dc_into_a_capacitor_is_converged_at_its_rounding_floor():
    """A port whose only DC path is a capacitor: the potentials are ~1e15 and b - A x sits at their rounding,
    far above tol |b|. That solve is as converged as arithmetic allows and must not flag the reduced model."""
    from haslam.em import reduce as RD
    m = Mesh.over(0, -2, 8, 2, 0.25, [Layer("T", 0.235, 0.035, 2), Layer("G", 0, 0.035, 2)])
    m.rect(1, "GND", 0, -2, 8, 2)
    m.rect(0, "S", 1, -0.25, 7, 0.25)
    X, Y = m.centres()
    near = (X < 1.25) & (X > 1) & (abs(Y) < 0.25)
    far = (X > 6.75) & (X < 7) & (abs(Y) < 0.25)
    for name, layer, mask in (("s", 0, near), ("g", 1, near), ("se", 0, far), ("ge", 1, far)):
        m.terminal(name, layer, mask=mask)
    m.part("se", "ge", R=0.05, L=2e-9, C=100e-9)
    red = RD.Reduced(S.Operator(Network(m)), [{"s": 1.0, "g": -1.0}], log=lambda s: None)
    red.snapshot(0.0, tol=1e-6)
    assert not red.unconverged
