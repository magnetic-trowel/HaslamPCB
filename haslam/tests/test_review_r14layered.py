# SPDX-License-Identifier: GPL-3.0-or-later
"""Layered heat must reproduce the original operator, including signed probes."""
from types import SimpleNamespace

import numpy as np
import pytest
import shapely as sh
from scipy.sparse.linalg import spsolve

from haslam.review import heat, heat_mesh as fem, heat_layered as pcg, heat_contacts
from haslam.review.dc import Snapshot
from test_review_r10heat_contacts import saved, LOADS, SPEC
from test_review_r14pins import study


def geometry(levels):
    layers=["F.Cu",*[f"In{k}.Cu" for k in range(1,levels-1)],"B.Cu"]
    gaps=np.linspace(.08,.55,levels-1)
    z=np.cumsum(np.r_[.0175,gaps+.035])
    board=SimpleNamespace(stackup=SimpleNamespace(gaps=gaps))
    snapshot=SimpleNamespace(board=board,z=dict(zip(layers,z)),thickness=dict.fromkeys(layers,.035))
    domain=sh.box(0,0,22,11)
    drill=sh.Point(4.1,7.1).buffer(.18,quad_segs=7)
    domain=domain.difference(drill)
    plane=domain.difference(sh.buffer(sh.LineString([(6,2.1),(13,10.2)]),.19))
    neck=sh.buffer(sh.LineString([(2,9),(20,1)]),.115)
    metal={k:(plane if j%2 else neck) for j,k in enumerate(layers)}
    return snapshot,domain,metal,[drill]


def test_all_dofs_and_signed_responses_agree_with_direct():
    for layers in (2,4,6):
        case=geometry(layers)
        for shift in (False,True):
            m=fem.Mesh(*case,1.23,(14.,0.),shift=shift,layered=True)
            m.power[0]=.2*m.land([sh.box(0,0,3,2)])/6.
            m.power[-1,-1]+=.15
            before=m.matrix.copy()
            theta,data=m.solve()
            assert data["linear_solver"]["iterations"]>0
            assert data["linear_solver"]["relative_residual"]<=1.e-6
            direct=spsolve(before,m.power.ravel())
            np.testing.assert_allclose(theta.ravel(),direct,rtol=1.e-7,atol=1.e-8)
            assert not (m.matrix-before).nnz
            rng=np.random.default_rng(layers)
            a,b=rng.standard_normal((2,len(direct)))
            y=m.layered.apply(a)
            assert a @ y>0
            assert b @ y==pytest.approx(a @ m.layered.apply(b),rel=1.e-9,abs=1.e-9)
            # A hypothetical conductive lead between outer surfaces is
            # never allowed to use the old matrix for the residual.
            ix=np.arange(3,dtype=int)
            solid=heat_contacts._with_core(before,[(ix,ix+(layers-1)*m.n,np.full(3,.03))])
            b-=b.mean()
            probe=m.layered.solve(b,matrix=solid)
            np.testing.assert_allclose(probe,spsolve(solid,b),rtol=1.e-6,atol=1.e-5)
            assert np.allclose(m.layered.solve(np.zeros_like(a)),0.)


def test_opt_in_cannot_skip_budget_residual_and_link_checks(monkeypatch):
    case=geometry(4)
    m=fem.Mesh(*case,2.,(10.,10.))
    with monkeypatch.context() as patch:
        # Only the layered path has a reserve for more than two planes.
        patch.setattr(fem,"MAX_UNKNOWNS",3*m.n)
        with pytest.raises(fem.GridBudget):
            fem.Mesh(*case,2.,(10.,10.))
        extended=fem.Mesh(*case,2.,(10.,10.),layered=True)
        assert not (extended.matrix-m.matrix).nnz and extended.hash==m.hash
        patch.setattr(pcg,"NODE_LIMIT",m.n)
        with pytest.raises(fem.GridBudget):
            fem.Mesh(*case,2.,(10.,10.),layered=True)
    with monkeypatch.context() as patch:
        patch.setattr(pcg,"FACTOR_BYTES",0)
        with pytest.raises(fem.GridBudget):
            pcg.Layered(m)
    with pytest.raises(ValueError,match="solver"):
        heat.validate(dict(SPEC,solver="unsupported"))
    with pytest.raises(ValueError,match="incompatible"):
        extended.solve(factor="direct")
    with pytest.raises(ValueError,match="one vector"):
        extended.layered.solve(np.ones((m.power.size,1)))
    with pytest.raises(ValueError,match="one vector"):
        extended.layered.apply(np.ones((m.power.size,1)))
    with pytest.raises(ValueError,match="probe matrix"):
        extended.layered.solve(np.ones(m.power.size),matrix=m.matrix[:2,:2])
    with pytest.raises(ValueError,match="nonfinite"):
        extended.layered.solve(np.full(m.power.size,np.nan))
    with monkeypatch.context() as patch:
        patch.setattr(pcg,"MAX_STEPS",0)
        with pytest.raises(ValueError,match="iteration limit"):
            extended.layered.solve(np.ones(m.power.size))
    with monkeypatch.context() as patch:
        patch.setattr(pcg,"RELATIVE_TARGET",1.e20)
        with pytest.raises(ValueError,match="residual"):
            extended.layered.solve(np.ones(m.power.size))
    m.matrix[0,0]=np.nan
    with pytest.raises(ValueError,match="matrix"):
        pcg.Layered(m)


def test_end_to_end_contacts_and_lands_keep_independent_checks(tmp_path):
    path=saved(tmp_path)
    path.write_text(path.read_text().replace('  (pad "1" thru_hole',
        '  (pad "2" smd rect (at 0 2) (size .6 1) (layers "F.Cu"))\n  (pad "1" thru_hole'))
    s=Snapshot(path)
    for contacts in (None,"lands","lands_and_pin"):
        opts=dict(SPEC,pin_sharing="area_and_equal")
        if contacts:
            opts["through_contacts"]=contacts
        direct=study(s,opts,LOADS)
        alt=study(s,dict(opts,solver="layered"),LOADS)
        assert len(heat.notice(alt)["linear_solver"])==2
        for a,b in [(alt,direct),(alt["refinement"],direct["refinement"])]:
            for u,v in [(a,b),(a["pin_sharing"]["equal"],b["pin_sharing"]["equal"])]:
                assert u["linear_solver"]["method"]=="layered_pcg"
                assert "linear_solver" not in v
                assert u["mesh_sha256"]==v["mesh_sha256"]
                assert u["board_W"]==pytest.approx(v["board_W"],rel=1.e-12)
                assert u["peak_rise_K"]==pytest.approx(v["peak_rise_K"],rel=1.e-7)
                np.testing.assert_allclose(list(u["contact_rise_K"].values()),
                                           list(v["contact_rise_K"].values()),rtol=1.e-7)
                if contacts:
                    assert u["through_contacts"]["status"]=="ok"
                    assert v["through_contacts"]["status"]=="ok"
                    probes=v["through_contacts"]["probes"]
                    assert probes.keys()==u["through_contacts"]["probes"].keys()
                    for name,reference in probes.items():
                        got=u["through_contacts"]["probes"][name]
                        assert got.keys()==reference.keys()
                        for key,value in reference.items():
                            if isinstance(value,(float,int)):
                                assert got[key]==pytest.approx(value,rel=1.e-6,abs=1.e-6)
