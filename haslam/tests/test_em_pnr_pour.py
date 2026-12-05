# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The router's coplanar-pour branch (haslam.em.pnr.pour_L_per_mm) against a 2-D method of moments: the relief a
ground pour on one side of a track gives its loop over the plane (1 - L / L_plane), and its vanishing with distance
(the former 2 x two-sided CPW in parallel read 17 % at g = 2 mm, h = 0.2 mm, where the true relief is 0.02 %).
Reference values: tools/research/math-audit-2612/nc_pnr_line_inductance.py, section 3 (1 oz, air)."""
import pytest

from haslam.em.pnr import pour_L_per_mm, strip_L_per_mm

# (w, h, g) mm: MoM relief, %
MOM = {(0.15, 0.1, 0.1): 7.54, (0.25, 0.2, 0.5): 0.95, (0.25, 0.2, 2.0): 0.02, (0.25, 1.5, 0.2): 32.3,
       (0.5, 0.5, 1.0): 1.26, (1.0, 1.0, 3.0): 0.42, (1.0, 1.5, 0.1): 38.66, (0.2, 0.15, 0.05): 22.34,
       (0.6, 1.6, 0.08): 45.53, (3.0, 0.2, 0.3): 0.99}


def relief(w, h, g):
    Lp, Lb = float(strip_L_per_mm(w, h)), float(pour_L_per_mm(w, g, h))
    return 100 * Lp / (Lp + Lb)


@pytest.mark.parametrize("whg", sorted(MOM))
def test_pour_relief_matches_the_method_of_moments(whg):
    assert relief(*whg) == pytest.approx(MOM[whg], abs=2.5)


def test_pour_relief_vanishes_with_distance():
    r = [relief(0.25, 0.2, g) for g in (0.1, 0.2, 0.5, 1.0, 2.0, 5.0)]
    assert all(a > b for a, b in zip(r, r[1:]))
    assert r[-2] < 0.1 and r[-1] < 0.01
