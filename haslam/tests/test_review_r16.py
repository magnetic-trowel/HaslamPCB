# SPDX-License-Identifier: GPL-3.0-or-later
import numpy as np
import pytest
import shapely as sh

from haslam.review.placement_sheet import Sheet, mutual
from haslam.review.layout_search import propose
from haslam.review.selective import shortlist, verify
from test_review_r10layout import fixture, LOADS, LOOP


def test_thin_slot_and_conservation():
    board=sh.box(-5,-5,5,5)
    full=board-sh.box(-.01,-5,.01,5)
    a,b=(-3.,0.),(3.,0.)
    with pytest.raises(ValueError,match="disconnected"):
        Sheet(full,1.).current(a,b)
    cut=board-sh.box(-.01,-5,.01,2.)
    edges=Sheet(cut,1.).current(a,b)
    flux=sum(w for p,q,w in edges if p[0]<0<q[0])
    assert flux==pytest.approx(1.)
    assert all(cut.covers(sh.LineString([p,q])) for p,q,w in edges if np.any(np.array(p)!=q))
    trace=[(a,b,1.)]
    assert mutual(trace,edges,1.)==pytest.approx(mutual(edges,trace,1.))
    assert mutual(trace,edges,1.)==pytest.approx(-mutual([(b,a,1.)],edges,1.))


def test_placement_and_heat_inputs(tmp_path):
    s=fixture(tmp_path)
    spec=dict(fixed=["P","J"],seed=201,limit=5,route_trials=True)
    loop=dict(drive=LOOP,receiver=[["SENSE","U.4","R.1"],["G","R.2","U.2"]])
    heat=dict(part_W={"U":.12,"C":.02},h_W_m2K=12.,ambient_C=20.)
    checks=dict(loops={"sense":loop},heat=heat)
    result=propose(s,spec,loads=LOADS,checks=checks)
    first=result["alternatives"][0]
    assert result["exit_plan"]["verify_pair"]==result["exit_plan"]["route_order"][:2]
    assert len(first["routing"]["preview"]["rise_K"])==2
    assert "preview_rise_K" in first["estimates"]
    assert "provisional" in result["exit_plan"]["advice"]
    heat["part_W"]["U"]*=2
    heat["part_W"]["C"]*=2
    again=propose(s,spec,loads=LOADS,checks=checks)["alternatives"][0]
    assert again["estimates"]["preview_rise_K"]==pytest.approx(2*first["estimates"]["preview_rise_K"])


def test_selective():
    ids=list("abcd")
    samples=[[1.,2.],[3.,4.],[3.5,5.],[6.,8.]]
    row=dict(order=ids,baseline="a",board_sha256=dict(zip(ids,ids)),holds={},charge={},
             measurements=dict(dc=samples,mutual_pH=samples),only_separated_minimum={"dc":"a"})
    assert shortlist(row,["dc"])[0]==ids[:3]
    assert shortlist(row,["mutual_pH"])[0]==ids
    def refine(spec):
        assert set(spec["boards"])==set("abc")
        return dict(row,board_sha256=spec["boards"],only_separated_minimum={"dc":"b"})
    verify(row,dict(boards=row["board_sha256"]),["dc"],refine)
    assert row["verification"]["conflicts"]==["dc"]
    assert row["holds"] and not row["only_separated_minimum"]
