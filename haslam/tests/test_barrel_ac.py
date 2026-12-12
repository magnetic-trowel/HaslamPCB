# SPDX-License-Identifier: GPL-3.0-or-later
import numpy as np
import pytest
from scipy import sparse
from haslam.physics import barrel, fastloop
from haslam import materials as mat


@pytest.mark.parametrize("hz", [400, 1e6])
@pytest.mark.parametrize("parallel", [True, False])
def test_signed_mutual_and_power(hz, parallel):
    h, d, spacing = 1.545, .3, .8
    A = mat.barrel_area_mm2(d)
    rho = mat.RHO_CU_OHM_MM
    r = rho * h / A
    # Two equal barrels. For the series case join their lower nodes.
    edges = [(0, 1), (0, 1) if parallel else (2, 1)]
    N = 2 if parallel else 3
    G = np.zeros((N, N))
    for i, j in edges:
        G[i, i] += 1/r
        G[j, j] += 1/r
        G[i, j] -= 1/r
        G[j, i] -= 1/r
    I = np.zeros(N)
    I[0], I[-1] = 1, -1
    bs = [(a, b, A, h, i * spacing, 0., 'F.Cu') for i, (a, b) in enumerate(edges)]
    V, amps, total, mutual = barrel.solve(sparse.csr_matrix(G), np.arange(N) != 0, I, bs, {'F.Cu': 0}, rho, hz)
    self_l = fastloop.m_self(h, (d + mat.VIA_PLATING_MM)/2)
    m = fastloop.m_self(h, spacing)
    assert mutual == pytest.approx(m / 2 if parallel else -2*m)
    assert total == pytest.approx((self_l + m)/2 if parallel else 2*(self_l-m))
    assert -V[-1] == pytest.approx((r/2 if parallel else 2*r) + 2j*np.pi*hz*1e-9*total)
    assert np.sum(abs(amps)**2) * r == pytest.approx((I@V).real)
