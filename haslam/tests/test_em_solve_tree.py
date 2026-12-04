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
