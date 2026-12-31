# SPDX-License-Identifier: GPL-3.0-or-later
"""A refinement needs distinct regular spacing even if grid hashes differ."""
import math

import pytest
import shapely as sh

from haslam.review import heat, heat_mesh as fem
from test_review_r14heat import scenario


grid_cases = pytest.mark.parametrize


@grid_cases("limit", [.5, 1.])
@grid_cases("direction", [0., None, math.inf])
def test_straddle_changes_only_the_coarse_regular_mesh(monkeypatch, limit, direction):
    floor = math.nextafter(limit,direction) if direction is not None else limit
    monkeypatch.setattr(fem, "grid_floor", lambda *args: floor)
    domain = sh.box(0.,0.,21.,11.)
    g, h = fem.plan(domain, [domain]*2, 1.)
    assert h["step_mm"] == max(floor,.5)
    assert g["step_mm"] == 2*h["step_mm"]
    assert g["divisions"] != h["divisions"]
    assert ("adjustment" in g) == (floor > .5)


def test_caps_preserve_cutouts_flux_and_separate_pitches(monkeypatch):
    s, surface = scenario()
    domain = sh.difference(sh.Polygon([(0,0),(10,0),(8,7),(1,8)]),
                           sh.Point(2.,2.).buffer(.23))
    surface = domain,dict.fromkeys(surface[1],domain),[]
    monkeypatch.setattr(fem, "grid_floor", lambda *args: .98)

    def deposit(_,spec,m,results,signals,h,*,fine):
        assert m.area.sum() == pytest.approx(domain.area)
        assert all(bits.all() for bits in m.copper.values())
        m.power[0] = .15*m.land([domain])/domain.area
        _, result = m.solve()
        result.update(h=h, fine=fine)
        return result

    monkeypatch.setattr(heat,"_distribute",deposit)
    row = heat._capacity_sample(s,{},(10.,10.),surface,{},{},1.,True)
    fine = row["refinement"]
    assert [row["h"],fine["h"]] == [1.,.5]
    assert [r["thermal_grid"]["step_mm"] for r in (row,fine)] == [1.96,.98]
    assert fine["denser"] and not fine["same_mesh"]
    # Exact two-sheet response with heat uniformly injected on one face.
    film = domain.area*1.e-6*10.
    link = domain.area*1.e-6*.3/.001465
    exact = .15*(film+link)/(film*(film+2*link))
    for r in row,fine:
        assert r["peak_rise_K"] == pytest.approx(exact,rel=1.e-7)
        assert r["balance"] < 1.e-8 and r["residual"] < 1.e-8


def test_one_coarse_cell_and_two_fine_cells_keep_the_fine_floor(monkeypatch):
    domain = sh.box(0.,0.,1.,.75)
    monkeypatch.setattr(fem, "grid_floor",lambda *args: .98)
    a, b = fem.plan(domain,[domain]*2,1.)
    assert a["divisions"] == [1,1] and b["divisions"] == [2,1]
    assert [a["step_mm"],b["step_mm"]] == [1.96,.98]
