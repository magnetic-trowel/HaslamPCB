# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Analytic electrostatic references, conservation and optional solver coverage."""
from types import SimpleNamespace

import numpy as np
import pytest
from shapely.geometry import Point

from haslam.em import static
from haslam.em.mesh import Layer, Mesh
from haslam.excite import capacitive
from haslam.excite.cap_panels import AreaPanels


def test_disk_against_exact_self_capacitance_across_phases():
    # The isolated infinitely thin disk in free space has C=8 eps0 R.
    radius = 2.0
    exact = 8 * static.EPS0 * radius * 1e-3
    stack = static.Stack([0, .001], [1.])
    disk = Point(0, 0).buffer(radius, quad_segs=128)
    worst = []
    for pitch in (.5, .25, .125, .0625):
        full, partial = [], []
        for phase in (0, .25, .5, .75):
            lo = -3 + phase * pitch
            m = Mesh.over(lo, lo, 3, 3, pitch, [Layer("F.Cu", 0, .035)])
            m.paint(0, "disk", disk)
            for solver, result in [(static.Electrostatic, full), (AreaPanels, partial)]:
                cols, _ = solver(m, stack, [0]).capacitance(["disk"])
                result.append(cols["disk"]["disk"] / exact - 1)
        worst.append(max(map(abs, partial)))
        assert np.ptp(partial) < np.ptp(full)
        assert worst[-1] < max(map(abs, full))
    assert all(a > b for a, b in zip(worst, worst[1:]))
    assert worst[-1] < .002


def test_charging_capacitance_keeps_subthreshold_mutual():
    stack = SimpleNamespace(copper=["F.Cu", "B.Cu"], gaps=[1.], er=[1.], source="file")
    b = SimpleNamespace(stackup=stack)
    m = Mesh.over(0, 0, 4, 2, .25, [Layer("F.Cu", 1., .035), Layer("B.Cu", 0., .035)])
    m.rect(0, "SW", .1, .1, 1.1, 1.1)
    m.rect(1, "GND", 3., .5, 3.5, 1.)
    bm = SimpleNamespace(m=m)
    brief = dict(structures=[dict(kind="commutation_cell", sw="SW", id="a")])
    report = {}
    args = b, bm, None, brief, []
    legacy = capacitive.couplings(*args)
    couplings, world = capacitive.couplings(*args, area_panels=True, report=report)
    assert couplings == []
    omitted = report["self_F"]["SW"] - world["SW"]
    assert 0 < omitted < capacitive.MIN_C
    assert report["partial_panels"] > 0 and not report["unknown_panels"]
    assert max(report["relative_residuals"]) <= 1e-6
    # Independently drive all conductors to 1 V for the row sum.
    cw = capacitive.world(b, bm, area_panels=True)
    assert cw["SW"] == pytest.approx(world["SW"], rel=1e-5, abs=0.)
    assert capacitive.couplings(*args, area_panels=False) == legacy


def test_unconverged_solve_and_invalid_area_are_rejected():
    m = Mesh.over(0, 0, 3, 3, .25, [Layer("F.Cu", 0, .035)])
    m.rect(0, "S", .1, .1, 2.4, 2.4)
    st = static.Stack([0., .001], [1.])
    with pytest.raises(ArithmeticError, match="residual"):
        AreaPanels(m, st, [0]).capacitance(["S"], maxiter=1)
    m.cov[m.lab >= 0] = np.nan
    with pytest.raises(ValueError, match="coverage"):
        AreaPanels(m, st, [0])
