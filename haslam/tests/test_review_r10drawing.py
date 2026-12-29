# SPDX-License-Identifier: GPL-3.0-or-later
"""Contract tests for new routed drawings. Native CAD still checks a physical copy."""
import json

import pytest
from haslam.review import drawing
from haslam.review.__main__ import main
from haslam.review.dc import Snapshot

BASE="""(kicad_pcb (version 20260101)
  (layers (0 "F.Cu" signal) (2 "B.Cu" signal))
  (gr_rect (start 0 0) (end 20 12) (stroke (width 0.05) (type default))
    (fill no) (layer "Edge.Cuts"))
  (footprint "Port" (layer "F.Cu") (at 2 4)
    (property "Reference" "J1") (property "Value" "Feed")
    (pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (net "P"))
    (pad "2" smd rect (at 0 2) (size 1 1) (layers "F.Cu") (net "N")))
  (footprint "Port" (layer "F.Cu") (at 18 4)
    (property "Reference" "J2") (property "Value" "Load")
    (pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (net "P"))
    (pad "2" smd rect (at 0 2) (size 1 1) (layers "F.Cu") (net "N")))
  {extra})"""
STOP="""(footprint "Pin" (layer "F.Cu") (at 10 4)
    (property "Reference" "K1")
    (pad "1" smd rect (at 0 0) (size 2 2) (layers "F.Cu") (net "KEEP")))"""
TRACE=["P","F.Cu",.35,"J1.1","J2.1"]


def blank(tmp_path,extra=""):
    f=tmp_path/"source.kicad_pcb"
    f.write_text(BASE.format(extra=extra))
    return f


def test_draw_anchors_checked_and_round_trip_cli(tmp_path,capsys):
    before=blank(tmp_path)
    spec=dict(traces=[TRACE,["N","F.Cu",.3,"J1.2","#1"],["N","B.Cu",.75,"#1","#2"],
                      ["N","F.Cu",.3,"#2","J2.2"]],
              vias=[["N",["J1.2",1.7,0],.8,.35],["N",[16.3,6],.8,.35]])
    plan=tmp_path/"sketch.json"
    plan.write_text(json.dumps(spec))
    report=tmp_path/"paths.json"
    assert main([str(before),"--paths",str(plan)])==0
    text=capsys.readouterr().out
    report.write_text(text)
    result=json.loads(text)
    assert result["options"][0]["id"]=="exact"
    assert main(["--report",str(report),"--next"])==0
    assert json.loads(capsys.readouterr().out)["count"]==1
    target=tmp_path/"copy"
    assert main([str(before),"--report",str(report),"--variant","exact","--stage",str(target)])==0
    receipt=json.loads(capsys.readouterr().out)
    board=Snapshot(target/"board.kicad_pcb")
    assert len(board.board.tracks)==4 and len(board.board.vias)==2
    assert not board.connectivity["split_nets"] and not board.connectivity["possible_shorts"]
    assert receipt["board_sha256"]==board.saved.board_sha256
    assert before.read_text()==BASE.format(extra="")
    with pytest.raises(ValueError,match="posed blank"):
        drawing.plan(board,spec,checks={},intent=None)
    result["options"][0]["geometry"]["tracks"][0]["width"]=3.
    with pytest.raises(ValueError,match="changed drawing"):
        drawing.write(Snapshot(before),result,"exact",tmp_path/"changed")


def test_detour_preserves_width_and_endpoints(tmp_path):
    s=Snapshot(blank(tmp_path,STOP))
    blocked=drawing.plan(s,dict(traces=[TRACE]),checks={},intent=None)
    assert not blocked["options"] and blocked["initial"]["conflict_count"]
    plan=drawing.plan(s,dict(traces=[TRACE],steer=["P"]),checks={},intent=None)
    option=plan["options"][0]
    assert option["changes"] and option["id"].startswith("path")
    tracks=option["geometry"]["tracks"]
    assert tracks[0]["start"]==[2.,4.] and tracks[-1]["end"]==[18.,4.]
    assert all(r["width"]==.35 for r in tracks)
    drawing.write(s,json.loads(json.dumps(plan)),option["id"],tmp_path/"out")
    new=Snapshot(tmp_path/"out/board.kicad_pcb")
    assert not new.connectivity["possible_shorts"]
    assert len(new.connectivity["terminal_groups"]["P"])==1


def test_shares_room_without_touching_a_protected_edge(tmp_path):
    s=Snapshot(blank(tmp_path))
    request=dict(traces=[["P","F.Cu",2.,"J1.1","J2.1"],["N","F.Cu",2.,"J1.2","J2.2"]])
    assert not drawing.plan(s,request,checks={},intent=None)["options"]
    r=drawing.plan(s,dict(request,minimum_mm={"P":.6,"N":.6}),checks={},intent=None)
    a,b=r["options"][0]["geometry"]["tracks"]
    assert .6<=a["width"]==pytest.approx(b["width"],abs=1.e-6)
    assert a["width"]<2.
    protected=dict(preserve_nets=["N"])
    with pytest.raises(ValueError,match="route_sensitive"):
        drawing.plan(s,request,checks=protected,intent=None)
    authorized=dict(request,route_sensitive=["N"])
    for params in (dict(steer=["N"]),dict(minimum_mm={"N":.6})):
        with pytest.raises(ValueError):
            drawing.plan(s,dict(authorized,**params),checks=protected,intent=None)
    fit=drawing.plan(s,dict(authorized,minimum_mm={"P":.6}),checks=protected,intent=None)
    assert fit["options"][0]["geometry"]["tracks"][1]["width"]==2.


def test_rejects_inconsistent_names_and_layers(tmp_path):
    s=Snapshot(blank(tmp_path))
    for t in (["P","B.Cu",.3,"J1.1","J2.1"],["P","F.Cu",.3,"J1.2","J2.1"],
              ["P","F.Cu",.3,"J1.1","#1"],["P","F.Cu",.3,[1,2],[1,2]]):
        with pytest.raises(ValueError):
            drawing.expand(s,dict(traces=[t]))
