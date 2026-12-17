# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import numpy as np
import pytest

from haslam.stage import loop_matrix


@pytest.mark.parametrize("phase", [1, -1, 1j, -.6j])
def test_shared_bank_matches_independent_nodal_solution(phase):
    # Independent series arms for two sources and two sinks.
    paths = tuple((("p"+i, "t"+j), ("r"+j, "g"+i)) for j in "01" for i in "01")
    d = np.array([[1,0,1,0], [0,1,1,0], [1,0,0,1], [0,1,0,1]], float)
    r = np.array([.01, .02, .001, .003])
    l = np.array([2., 1., .4, .8])*1e-9
    f = 1e6
    field = loop_matrix.LoopMatrix(paths, f, (d*r) @ d.T, (d*l) @ d.T, 3)
    loads = np.array([1., phase])
    z = r + 2j*np.pi*f*l
    y = 1/(z[:2]+[.002, .003])
    v = loads.sum()/y.sum()
    case = [(.002, 0., None), (.003, 0., None)]
    result = loop_matrix.simultaneous(field, case, loads)
    np.testing.assert_allclose(result["branch_A"], y*v, atol=1e-13)
    np.testing.assert_allclose(result["sink_V"], v+z[2:]*loads, atol=1e-13)
    assert result["copper_W"] == pytest.approx(r @ abs(np.r_[y*v, loads])**2)
    from dataclasses import replace
    with pytest.raises(ValueError):
        loop_matrix.simultaneous(replace(field, patterns=paths[:2]+paths[2:][::-1]), case, loads)
