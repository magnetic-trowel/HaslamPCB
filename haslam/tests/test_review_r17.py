# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from haslam.review.evolution import validate
from haslam.review.layout_search import propose
from test_review_r10layout import fixture, LOADS, CHECKS


OPTS = dict(parent_sha256="a"*64,loss_W={"IN":.01},rounds=3)


@ pytest.mark.parametrize("bad",[dict(loss_W={"OUT":1}),dict(loss_W={"IN":float("inf")}),
                                dict(parent_sha256="x"),dict(rounds=True),dict(rounds=0)])
def test_stale_inputs(bad):
    with pytest.raises(ValueError,match="evolve"):
        validate({**OPTS,**bad},LOADS,3)


def test_author_then_revision(tmp_path):
    s=fixture(tmp_path)
    opts=dict(fixed=["J","P"],route_trials=True,limit=5)
    def run(**kw):
        return propose(s,{**opts,**kw},loads=LOADS,checks=CHECKS)
    anchor=run()["alternatives"][1]
    author=run(requested=anchor["place"],author_first=True)
    assert author["exit_plan"]["route_order"]==[anchor["id"]]
    result=run(requested=anchor["place"],evolve=OPTS)
    assert result["evolution"]["control"]==anchor["id"]
    rows=result["alternatives"]
    assert result["exit_plan"]["evolved"]==rows[1]["id"]!=anchor["id"]
    for row in rows[1:]:
        assert not set(opts["fixed"]) & set(row["place"])
        assert row["estimates"]["relative_feed_cost"]<rows[0]["estimates"]["relative_feed_cost"]
    held=run(requested={"U":[1e3,1e3,0]},evolve=OPTS)
    assert not held["alternatives"]


def test_magnetic_reference_ports():
    from haslam.review.alternatives_brief import magnetic_scope
    from haslam.review.selective import shortlist
    a,b,c="drive_copper_nH/x","copper_partial_pH/x","mutual_pH/x"
    data={a:dict(p=3,q=1),b:dict(p=[2,3],q=1),c:dict(p=2,q=4)}
    assert magnetic_scope(data,"p")["x"]==dict(drive_self=a,copper_transfer=b,closed_transfer=c,
                                                 closure_reversals=["q"])
    data[c]["q"]=[1,3]
    assert magnetic_scope(data,"p")["x"]["closure_reversals"]==[]
    view=dict(baseline="p",order=list("pqr"),measurements={a:[1,2,3],b:[1,2,3]})
    assert shortlist(view,[a,b])[1]=={a:list("pqr"),b:list("pqr")}
