# SPDX-License-Identifier: GPL-3.0-or-later
"""A contour-rich board can exhaust the regular-grid allowance."""
import math
from types import SimpleNamespace

import pytest
import shapely as sh

from haslam.review import heat, heat_mesh as mesh


def scenario():
    layers = ["F.Cu", "B.Cu"]
    board = SimpleNamespace(stackup=SimpleNamespace(gaps=[1.465]))
    s = SimpleNamespace(z=dict(zip(layers,[.0175,1.5175])),
                        thickness=dict.fromkeys(layers,.035),board=board)
    domain = sh.box(0,0,10,10)
    return s,(domain,dict.fromkeys(layers,domain),[])


def test_capacity_retry_preserves_flux_and_contours(monkeypatch):
    for pitch in (1.,2.):
        with monkeypatch.context() as patch:
            _check_capacity(patch,pitch)


def _check_capacity(monkeypatch,pitch):
    s,surface = scenario()
    domain = surface[0]
    monkeypatch.setattr(mesh,"MAX_UNKNOWNS",160)

    def distribute(_,spec,m,results,signals,h,*,fine):
        # Exact uniform two-sheet solution. Neither flux nor shape is
        # allowed to vary when thermal background divisions change.
        assert m.area.sum()==pytest.approx(domain.area)
        assert all(bits.all() for bits in m.copper.values())
        m.power[0] = .15*m.land([domain])/domain.area
        _,row = m.solve()
        row.update(pitch=h,fine=fine)
        return row

    monkeypatch.setattr(heat,"_distribute",distribute)
    r = heat._capacity_sample(s,{},(10.,10.),surface,{},{},pitch,True)
    b = r["refinement"]
    assert r["thermal_grid"]["capacity_retries"]
    assert not b["same_mesh"] and b["denser"]
    assert r["pitch"]==pitch and b["pitch"]==pitch/2
    assert not r["fine"] and b["fine"]
    film = domain.area*1.e-6*10
    link = domain.area*1.e-6*.3/.001465
    exact = .15*(film+link)/(film*(film+2*link))
    for row in (r,b):
        assert row["nodes"]<=mesh.MAX_UNKNOWNS
        assert math.isclose(row["peak_rise_K"],exact,rel_tol=1.e-8)
        assert row["balance"]<1.e-8 and row["residual"]<1.e-8


def test_infeasible_contours_and_physical_refusals(monkeypatch):
    s,surface = scenario()
    monkeypatch.setattr(mesh,"MAX_UNKNOWNS",5)
    with pytest.raises(ValueError,match="budget"):
        heat._capacity_sample(s,{},(10.,10.),surface,{},{},1.,True)
    tried = []

    def reject(*args, **kw):
        tried.append(kw["grid"])
        raise ValueError("unsupported land")

    monkeypatch.setattr(heat,"sample",reject)
    with pytest.raises(ValueError,match="unsupported land"):
        heat._capacity_sample(s,{},(10.,10.),surface,{},{},1.,True)
    assert len(tried)==1
