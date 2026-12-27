# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""DC tests use closed-form values independent of the sheet discretization."""
import math

import numpy as np
import pytest
from shapely import LineString, Polygon, box
from shapely.affinity import rotate

from haslam.em.cut_sheet import solve


def strip(angle, width):
    parts = (box(0, 0, 4, width), LineString([(0, 0), (0, width)]), LineString([(4, 0), (4, width)]))
    return [rotate(g, angle, origin=(0, 0)) for g in parts]


@ pytest.mark.parametrize("angle", [0, 22.5, 45, 67.5, 90])
@ pytest.mark.parametrize("width", [.45, .08])
def test_exact_affine_field_even_for_subcell_strip(angle, width):
    geom = strip(angle, width)
    for phase, fraction in [((.032, .039), 0.), ((.032, .039), .2), ((0, 0), .2)]:
        row = solve(*geom, pitch=.25, origin=phase, merge_fraction=fraction, ohm_per_square=.003)
        assert row["resistance_ohm"] == pytest.approx(.003 * 4 / width, rel=1e-9)
        assert row["components_before"] == row["components_after"] == 1
        assert row["area_mm2"] == pytest.approx(4 * width)
        assert row["perimeter_mm"] == pytest.approx(8 + 2 * width)
        assert row["relative_residual"] < 1e-9
        if fraction == 0:
            assert row["fragments"] == row["volumes"]


def test_bend_converges_against_continuum_across_grid_phases():
    # Equipotential radial ends of an annular sector. Current density is
    # proportional to 1/r, hence G = ln(r_outer/r_inner) / sector angle.
    angle = math.pi / 2
    t = np.linspace(0, angle, 31)
    inner = np.column_stack([np.cos(t), np.sin(t)])
    arc = Polygon(np.vstack([inner, 2 * inner[::-1]]))
    electrodes = [LineString([p, 2*p]) for p in (inner[0], inner[-1])]
    reference = angle / math.log(2)
    previous = math.inf
    for h in [.25, .125, .0625]:
        errors = []
        for phase in [0., .2, .5]:
            r = solve(arc, *electrodes, pitch=h, origin=(h*phase, h*phase), merge_fraction=.15)
            assert r["fragments"] > r["volumes"]
            errors.append(abs(r["resistance_ohm"] / reference - 1))
        assert max(errors) < previous / 2
        previous = max(errors)
    assert previous < .002


def test_subcell_slit_has_no_conduction_across_it():
    # Both arms can occupy the same grid square. Even with a 2 µm slit,
    # current travels down each 3.6 mm leg to the closed end and back.
    u = box(0, 0, 4, .8).difference(box(0, .399, 3.6, .401))
    a = LineString([(0, 0), (0, .399)])
    b = LineString([(0, .401), (0, .8)])
    for h in [.4, .2, .1]:
        r = solve(u, a, b, pitch=h, origin=(.1, .03), merge_fraction=.1)
        assert r["resistance_ohm"] > 2 * 3.6 / .399
    with pytest.raises(ValueError, match="connected sheet"):
        solve(u.difference(box(3.5, .399, 4, .401)), a, b, pitch=.1)


def test_no_point_connection_or_partial_contact_snapping():
    sheet, a, b = strip(0, .45)
    with pytest.raises(ValueError, match="connected sheet"):
        solve(sheet.union(box(4, .45, 5, 1)), a, b, pitch=.25)
    with pytest.raises(ValueError, match="complete boundary"):
        solve(sheet, LineString([(0, 0), (0, .12)]), b, pitch=.25)
    with pytest.raises(ValueError, match="overlapping"):
        solve(sheet, a, a, pitch=.25)
