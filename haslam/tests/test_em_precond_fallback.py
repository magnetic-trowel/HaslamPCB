# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.em.solve: a window whose 2 x 2-cell preconditioner cannot be built keeps its resolution with 1 x 1 blocks
(the same converged solution), instead of failing the solve."""
import numpy as np
import pytest

from haslam.em import solve as ES
from haslam.em.mesh import Layer, Mesh


def _mesh():
    m = Mesh.over(0, -2, 8, 2, 0.25, [Layer("T", 0.0, 0.035, 1), Layer("B", 1.5, 0.035, 1)])
    m.paint_line(0, "A", [(0.5, 0.0), (7.5, 0.0)], 0.6)
    m.paint_line(1, "A", [(0.5, 0.5), (7.5, 0.5)], 0.6)
    m.terminal("p", 0, xy=(0.6, 0.0), net="A")
    m.terminal("q", 0, xy=(7.4, 0.0), net="A")
    m.terminal("r", 1, xy=(0.6, 0.5), net="A")
    m.terminal("s", 1, xy=(7.4, 0.5), net="A")
    m.part("q", "s", R=1e-3, name="loopback")
    return m


def test_a_failed_preconditioner_falls_back_to_one_cell_blocks(monkeypatch):
    monkeypatch.setattr(ES, "PATCH", 2)                  # the fallback exists where the blocks span more than one cell
    ES.Operator._cache.clear()
    ES.Operator._full.clear()
    m = _mesh()
    v2, i2 = ES.potentials(m, {"p": 1.0, "r": -1.0}, 1e6)
    real = ES.System._precond
    calls = []

    def fail_big(self, patch=None):
        calls.append(patch)
        if patch is None:
            raise MemoryError("the 2 x 2 blocks do not fit")
        return real(self, patch)
    monkeypatch.setattr(ES.System, "_precond", fail_big)
    v1, i1 = ES.potentials(_mesh(), {"p": 1.0, "r": -1.0}, 1e6)
    assert calls == [None, 1] and i1["sys"].precond_patch == 1
    assert v1["p"] - v1["r"] == pytest.approx(v2["p"] - v2["r"], rel=1e-6)       # the same solution, solver tolerance


def test_one_cell_blocks_cut_from_the_patch_tables_equal_patch_one_built_directly(monkeypatch):
    monkeypatch.setattr(ES, "PATCH", 2)
    ES.Operator._cache.clear()
    ES.Operator._full.clear()
    s2 = ES.System(ES.Operator(ES.Network(_mesh())), 1e6)
    s2._precond(1)
    monkeypatch.setattr(ES, "PATCH", 1)
    ES.Operator._cache.clear()
    ES.Operator._full.clear()
    s1 = ES.System(ES.Operator(ES.Network(_mesh())), 1e6)
    assert np.allclose(s2.Zn_inv.toarray(), s1.Zn_inv.toarray(), rtol=1e-12, atol=0)
