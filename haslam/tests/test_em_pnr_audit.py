# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.em.pnr prices against exact values: the cases of the math audit's not-checked list
(docs/research/math-audit-2612.md; tools/research/math-audit-2612/nc_pnr_*.py reproduce each)."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "research" / "physics"))


def test_a_cut_of_the_return_pour_next_to_its_trace_costs_what_the_calibration_says():
    """A trace in a ground pour over a plane; a cut of the pour beside the trace interrupts its return there.
    The router's cost is C(h) X^2 with X the pour current crossing the cut. The window summed the layer's whole
    sheet current, the trace's own included, so beside the trace the product was negative and clamped to zero:
    0.92 pH where the exact loop change is 6.2 pH."""
    import em_t1_check as C
    from haslam.em import solve as ES
    from haslam.em.pnr import PhysRouter
    m0 = C.board_cut(0.2, h=0.2)
    _, info = ES.potentials(m0, {"as": 1.0, "ag": -1.0}, float("inf"))
    R = object.__new__(PhysRouter)
    R.mesh, R.ref_ids = m0, {m0.nets.index("GND")}
    key = ("s", "loop")
    R.K = {key: R._sheet_currents(info["net"], info["I"])}
    R.wts = {(key, key): 1.0}
    sel = np.ix_(np.arange(m0.ny), np.arange(m0.nx))
    _, cy = R._cut_costs(0, "CUTTER", {}, sel, (m0.ny, m0.nx))
    X, Y = m0.centres()
    col = int(np.argmin(abs(X[0] - 15.0)))
    rows = np.nonzero((Y[:, 0] > 10.7) & (Y[:, 0] < 12.0))[0]
    Xc = R.K[key][0][0][rows, col].sum()
    want = R.CUT_C * 0.2 ** R.CUT_B * Xc ** 2
    assert cy[rows, col].sum() == pytest.approx(want, rel=0.25)


@pytest.mark.parametrize("w,hu,hd,exact", [(0.25, 0.2, 0.2, 0.2661), (0.15, 0.2, 0.2, 0.3390), (0.25, 0.5, 0.5, 0.4285),
                                           (0.25, 0.1, 1.2, 0.2370), (2.0, 0.2, 0.2, 0.0565)])
def test_a_track_between_two_planes_has_the_stripline_inductance(w, hu, hd, exact):
    """exact: nH/mm of a 2-D method-of-moments solve with the two-plane Green's function, t = 0.035 mm
    (tools/research/math-audit-2612/nc_pnr_line_inductance.py). Two microstrips in parallel read 0.60-0.84 of it."""
    from haslam.em.pnr import strip_L_per_mm, stripline_L_per_mm
    L = float(stripline_L_per_mm(w, hu, hd, 0.035)) * 1e9
    assert L == pytest.approx(exact, rel=0.03)
    old = 1 / (1 / strip_L_per_mm(w, hu, 0.035) + 1 / strip_L_per_mm(w, hd, 0.035)) * 1e9
    assert old < 0.85 * exact


def test_the_stripline_capacitance_and_inductance_are_one_line():
    """A centred zero-thickness strip in air: L' C' = mu0 eps0, and C' is Cohn's 169.7 pF/m at eps_r 4.5,
    w 0.25, h 0.2 (a whole microstrip per side read 263.5)."""
    from haslam.em import cprice as CP
    from haslam.em.pnr import MU0, stripline_L_per_mm
    C = 2 * float(CP.stripline_half_C_per_mm(0.25, 0.2, 4.5))
    assert C * 1e15 == pytest.approx(169.7, rel=1e-3)
    C_air = 2 * float(CP.stripline_half_C_per_mm(0.25, 0.2, 1.0))
    L = float(stripline_L_per_mm(0.25, 0.2, 0.2, 1e-6))
    assert L * C_air == pytest.approx(MU0 * CP.EPS0 * 1e-6, rel=0.01)
