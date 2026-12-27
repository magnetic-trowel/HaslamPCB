# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional partial-panel correction to the layered electrostatic solve."""
from __future__ import annotations

import numpy as np

from haslam.em.static import Electrostatic


class AreaPanels(Electrostatic):
    """Correct the singular self term of partial cells by their recorded area.

    A charge spread over a centred square of side p*sqrt(f) has a singular
    potential 1/sqrt(f) times that of the full panel at its centre. Adding
    the difference to the diagonal preserves symmetry and positive energy.
    The smooth stackup term and interactions between panels remain at grid
    resolution. This is an approximation, especially for narrow traces.
    """

    def __init__(self, m, stack, z_sheet):
        active = m.lab >= 0
        f = m.cov
        if not np.all(np.isfinite(f[active]) & (f[active] >= 0) & (f[active] <= 1)):
            raise ValueError("invalid electrostatic panel coverage")
        super().__init__(m, stack, z_sheet)
        # A labelled cell of zero recorded coverage can carry a forced pin
        # or line endpoint. Keep the base panel and count these explicitly.
        self.unknown = int(np.count_nonzero(active & (f == 0)))
        self.edges = np.nonzero(active & (f > 0) & (f < 1))
        self_term = np.array([self._t00(l) for l in range(self.L)])
        self.delta = self_term[self.edges[0]] * (1 / np.sqrt(f[self.edges]) - 1)
        self.residuals = []

    def apply(self, Q):
        potential = super().apply(Q)
        potential[self.edges] += self.delta * Q[self.edges]
        return potential

    def _cg(self, v, idx, t0, tol, maxiter, q0=None):
        if not np.isfinite(tol) or tol <= 0 or not np.any(v):
            raise ValueError("positive tolerance and a meshed drive required")
        q, it = super()._cg(v, idx, t0, tol, maxiter, q0)
        Q = np.zeros(self.m.lab.shape)
        Q[idx] = q
        r = float(np.linalg.norm(self.apply(Q)[idx] - v) / np.linalg.norm(v))
        if not np.isfinite(r) or r > tol:
            raise ArithmeticError(f"electrostatic residual {r:g} exceeds {tol:g}")
        self.residuals.append(r)
        return q, it
