# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The AMG node solver (haslam.em.solve.NodeAMG) changes only how the preconditioner's node system is solved: the
converged currents, and the stored inductance and dissipation read from them, equal the SuperLU solve's to the
solver tolerance."""
import numpy as np
import pytest

from haslam.em import solve as S
from haslam.em.mesh import Layer, Mesh, Network

pytest.importorskip("pyamg")


def _loop():
    m = Mesh.over(0, -2, 8, 2, 0.125, [Layer("T", 0.235, 0.035, 2), Layer("G", 0, 0.035, 2)])
    m.rect(1, "GND", 0, -2, 8, 2)
    m.rect(0, "S", 1, -0.25, 7, 0.25)
    X, Y = m.centres()
    near = (X < 1.25) & (X > 1) & (abs(Y) < 0.25)
    far = (X > 6.75) & (X < 7) & (abs(Y) < 0.25)
    for name, layer, mask in (("s", 0, near), ("g", 1, near), ("se", 0, far), ("ge", 1, far)):
        m.terminal(name, layer, mask=mask)
    m.part("se", "ge", R=0.01, L=0.5e-9)
    return m


@pytest.mark.parametrize("f", [1e6, 1e8])
def test_amg_node_solver_matches_lu(f):
    m = _loop()
    net = Network(m)
    op = S.Operator(net)
    out = {}
    for kind in ("lu", "amg"):
        with S.node_solver(kind):
            (v, info), = S.potentials_many(m, [{"s": 1.0, "g": -1.0}], f, net=net, op=op, light=True)
        assert info["converged"]
        I = info["I"]
        out[kind] = (S.stored_inductance(net, op, I), float(np.sum(net.R * np.abs(I) ** 2)), v["s"] - v["g"])
    for a, b in zip(out["lu"], out["amg"]):
        assert abs(a - b) <= 10 * S.TOL * abs(a)
