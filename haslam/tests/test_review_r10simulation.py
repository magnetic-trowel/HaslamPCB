# SPDX-License-Identifier: GPL-3.0-or-later
"""The standalone reviewer can consume a result without any circuit solver."""
from hashlib import sha256
import json

import pytest

from haslam.review.__main__ import main
from haslam.review.simulation import summarize
from haslam.sim.cli import setup_identity
from test_review_dc import pcb, pad, track
from test_review_r8assist import EDGE


def saved(tmp_path,name, *, width=.4,power=.11,volts=5,ref=None):
    d=tmp_path/name
    d.mkdir()
    board=pcb(d,EDGE+pad("A",0)+pad("B",11)+track(0,11,width))
    report=d/"eval.json"
    value=dict(typ=volts,lo=volts,hi=volts)
    test=dict(id="cell:rail",kind="cell",nets=["v"],status="pass",params={},problems=[],unknown=[],
              extraction=dict(layout="power"),info=dict(p_loss=dict(ideal=dict(typ=.12),routed=dict(typ=power))),
              requirements=[dict(meas="peak",ideal=dict(value),routed=dict(value),src="prior:assume")])
    data=dict(schema="haslam.sim.evaluation/1",board=dict(file="do not repeat",sha256=sha256(board.read_bytes()).hexdigest()),
              simulation_inputs=setup_identity(board,ref,None,None),testbench=dict(sha256="c"*64),
              summary={"pass":1},tests=[test],design_skipped={"C":"unused"})
    report.write_text(json.dumps(data))
    return board,report,data,test


def test_bound_circuit_comparison_is_separate_from_copper_and_retains_negative_deltas(tmp_path,capsys):
    a,x,_,_=saved(tmp_path,"a")
    b,y,_,_=saved(tmp_path,"b",ref=a,width=.8,power=.09)
    assert main([str(b),"--simulation",str(y),"--before",str(a),"--before-simulation",str(x)])==0
    data=json.loads(capsys.readouterr().out)
    assert "do not repeat" not in str(data) and "p_loss" in data["scope"]
    row,=data["tests"]
    m=next(v for v in row["measures"] if v["quantity"]=="p_loss")
    assert m["range_order"]=="lower" and m["change_typ"]==pytest.approx(-.02)
    assert row["inputs"]=={"prior":1} and data["coverage"]=={"observed":1}
    assert "winner" not in data
    b.write_bytes(b.read_bytes()+b"\n")
    with pytest.raises(ValueError,match="board has changed"):
        summarize(b,y)


def test_no_orphan_ideal_or_failed_measurement_credit(tmp_path):
    b,y,d,t=saved(tmp_path,"b")
    for change,reason in [({"problems":["simulator aborted"]},"simulator"),
                          ({"unknown":["current unknown"]},"missing_facts"),
                          ({"incomplete":["missing"]},"disconnected"),
                          ({"info":{"p_loss":{"ideal":{"typ":.11},"routed":{"typ":None}}}},
                           "incomplete_measurement")]:
        d["tests"]=[dict(t,**change)]
        y.write_text(json.dumps(d))
        r=summarize(b,y)
        assert r["coverage"]=={reason:1} and "measures" not in r["tests"][0]
    d["tests"]=[dict(t,params=dict(volts={"typ":4,"lo":3,"hi":5}))]
    y.write_text(json.dumps(d))
    assert summarize(b,y)["coverage"]=={"incomplete_measurement":1}
    t.pop("extraction")
    d["tests"]=[t]
    y.write_text(json.dumps(d))
    assert summarize(b,y)["coverage"]=={"no_routed_extraction":1}


def test_paired_circuit_requires_same_bench_ideal_response_and_setup(tmp_path):
    a,x,_,_=saved(tmp_path,"a")
    b,y,d,t=saved(tmp_path,"b",width=.7,ref=a)
    t["info"]["p_loss"]["ideal"]["typ"]=.1
    y.write_text(json.dumps(d))
    assert summarize(b,y,before=a,baseline=x)["tests"][0]["baseline_held"]==["different_ideal_response"]
    d["testbench"]["sha256"]="d"*64
    y.write_text(json.dumps(d))
    with pytest.raises(ValueError,match="different testbenches"):
        summarize(b,y,before=a,baseline=x)
    d["testbench"]["sha256"]="c"*64
    del d["simulation_inputs"]
    y.write_text(json.dumps(d))
    with pytest.raises(ValueError,match="common"):
        summarize(b,y,before=a,baseline=x)
    assert summarize(b,y)["setup"] is None


def test_changed_project_and_bad_counts_hold(tmp_path):
    b,y,d,t=saved(tmp_path,"b")
    d["summary"]={"error":1}
    y.write_text(json.dumps(d))
    with pytest.raises(ValueError,match="summary"):
        summarize(b,y)
    b.with_suffix(".kicad_dru").write_text("change")
    with pytest.raises(ValueError,match="rules"):
        summarize(b,y)
