# SPDX-License-Identifier: GPL-3.0-or-later
"""Confirm the heat trend even when mesh two already needed a retry."""
import pytest

from haslam.review import heat, heat_mesh as fem
from test_review_r14heat import scenario


@ pytest.mark.parametrize("layered", (False, True))
def test_third_thermal_sample_has_real_support(monkeypatch,layered):
    s,surface = scenario()
    domain=surface[0]
    monkeypatch.setattr(fem,"MAX_UNKNOWNS",160)
    calls=[]

    def deposit(_,spec,m,results,signals,pitch,*,fine):
        assert m.area.sum()==pytest.approx(domain.area)
        assert all(flags.all() for flags in m.copper.values())
        m.power[0]=.15*m.land([domain])/domain.area
        _,data=m.solve()
        calls.append((pitch,data))
        return data

    monkeypatch.setattr(heat,"_distribute",deposit)
    spec={"solver":"layered"} if layered else {}
    # A ten-division background at the second pitch cannot fit. Retry
    # the regular grid pair first, then find a denser third background.
    row=heat._capacity_sample(s,spec,(10.,10.),surface,{},{},2.,True)
    prior=row["refinement"]
    assert prior["thermal_grid"]["step_mm"]==2.
    b=heat._confirm_sample(s,spec,(10.,10.),surface,{},{},.5,prior)
    assert b["thermal_grid"]["capacity_retries"]
    assert .5<b["thermal_grid"]["step_mm"]<2.
    assert b["triangles"]>prior["triangles"]>row["triangles"]
    assert len({d["mesh_sha256"] for _,d in calls})==3
    # The first solve at step 2 also fits before step 1 fails. The
    # retried pair repeats the coarse electrical load on background 4.
    assert [h for h,_ in calls]==[2.,2.,1.,.5]
    assert calls[0][1]["mesh_sha256"]==prior["mesh_sha256"]
    film=domain.area*1.e-6*10
    link=domain.area*1.e-6*.3/.001465
    exact=.15*(film+link)/(film*(film+2*link))
    for _,d in calls:
        assert d["nodes"]<=fem.MAX_UNKNOWNS
        assert d["peak_rise_K"]==pytest.approx(exact,rel=1e-8)
        assert d["balance"]<1.e-8 and d["residual"]<1.e-8


@ pytest.mark.parametrize("stop", ("unsupported","same","fewer","budget","available"))
def test_confirmation_never_substitutes_an_unsupported_temperature(monkeypatch,stop):
    s,surface=scenario()
    prior=dict(triangles=100,mesh_sha256="prior",thermal_grid=fem.grid(*surface[:2],2.))
    report=dict(checks={"heat":{"board":{"refinement":prior}}},results={})
    ranked=dict(issues=[],samples={"board_rise_K":[6.,7.]},confirmation={})
    monkeypatch.setattr(fem,"geometry",lambda _:surface)
    monkeypatch.setattr(heat,"validate",lambda _:(10.,10.))
    calls=[]

    def sample(*args,grid,**kwargs):
        key=tuple(grid["divisions"])
        assert key not in calls
        calls.append(key)
        if stop=="unsupported":
            raise ValueError("unsupported contact")
        if len(calls)==1 or stop=="budget":
            raise fem.GridBudget("contour limit")
        return dict(triangles=99 if stop=="fewer" else 101,
                    thermal_grid=grid,mesh_sha256="prior" if stop=="same" else "new",
                    peak_board_C=35.,peak_rise_K=10.,contact_rise_K={})

    monkeypatch.setattr(heat,"sample",sample)
    heat.confirm(s,report,ranked,{},{},.5)
    if stop=="available":
        assert not ranked["issues"]
        assert ranked["samples"]["board_rise_K"]==[6.,7.,10.]
        info=ranked["confirmation"]["thermal"]
        assert info["electrical_pitch_mm"]==.5
        assert info["thermal_grid"]["capacity_retries"]==[dict(step_mm=.5,reason="contour limit")]
    else:
        assert ranked["issues"]
        assert ranked["samples"]["board_rise_K"]==[6.,7.]
        if stop=="unsupported":
            assert len(calls)==1


@ pytest.mark.parametrize("recurring", (False,True))
def test_false_recurrence_must_pass_original_equations(monkeypatch,recurring):
    from types import SimpleNamespace

    import numpy as np
    from haslam.review.heat_layered import Layered

    a=np.diag([1.,3.])
    rhs=np.array([1.,-1.])
    system=SimpleNamespace(matrix=a,sink=1.,apply=lambda v:v.copy(),factor_bytes=0)
    norm=np.linalg.norm
    calls=[]

    def drift(x):
        # Simulate a recursive residual declaring convergence too early.
        # Leave the true residual and the original matrix untouched.
        calls.append(None)
        if len(calls)==3 or (recurring and len(calls)==5):
            return 0.
        return norm(x)

    monkeypatch.setattr(np.linalg,"norm",drift)
    if recurring:
        with pytest.raises(fem.ConditioningError,match="residual"):
            Layered.solve(system,rhs)
        assert system.info is None
    else:
        result=Layered.solve(system,rhs)
        np.testing.assert_allclose(result,np.linalg.solve(a,rhs),rtol=1.e-10,atol=1.e-12)
        assert system.info["residual_restart"]==1
        assert system.info["restart_defect"]>1.e-6
        assert system.info["relative_residual"]<=1.e-6
