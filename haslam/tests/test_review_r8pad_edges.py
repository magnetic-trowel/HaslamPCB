# SPDX-License-Identifier: GPL-3.0-or-later
"""Existing edge risks must remain visible without changing a proposal."""
import json
import math

import pytest

from haslam.review import intent, pad_edges
from haslam.review.__main__ import main
from haslam.review.dc import Snapshot
from haslam.review.settle import propose
from test_review_dc import pad, pcb

FRAME = '(gr_rect (start -15 -10)(end 15 10)(stroke(width .05)(type default))(fill no)(layer "Edge.Cuts"))'
SLOT = ('(gr_poly (pts(xy 0 0)(xy 2.5 0)(xy 0 2.5))'
        '(stroke(width .05)(type default))(fill no)(layer "Edge.Cuts"))')


def setup(path,value):
    rules = {} if value is None else {"min_copper_edge_clearance":value}
    settings = dict(rules=rules,rule_severities={"copper_edge_clearance":"warning"})
    path.with_suffix(".kicad_pro").write_text(json.dumps(dict(board=dict(design_settings=settings))))


parametrize = pytest.mark.parametrize


@parametrize("mode",["--settle","--plan"])
def test_actions_reveal_fixed_edge_gap_without_rejecting_an_edit(tmp_path,capsys,mode):
    path=pcb(tmp_path,FRAME+pad("J",14.25)+pad("C",2))
    setup(path,.5)
    request=tmp_path/"request.json"
    move={"C":[2,2,90]}
    request.write_text(json.dumps({"fixed":["J"],"requested":move}))
    assert main([str(path),"--inspect",mode,str(request),"--actions"])==0
    report=json.loads(capsys.readouterr().out)
    item=report["inspect"]["overview"]["pad_edges"]
    assert item["checked"]==2 and item["below_minimum"]==1
    assert item["rule"]["minimum_mm"]==.5 and item["rule"]["severity"]=="warning"
    assert item["rule"]["source"].endswith("min_copper_edge_clearance")
    risk=report["placement"]["baseline"]["fixed_pad_edges"]
    assert risk["checked"]==1 and risk["advisory"]
    assert risk["witness"]["ref"]=="J" and risk["witness"]["pad"]=="1"
    assert risk["witness"]["fixed"] and risk["witness"]["clearance_mm"]==.25
    assert report["placement"]["alternatives"][0]["place"]==move
    assert "alerts" not in risk
    assert main([str(path),mode,str(request),"--next"])==0
    short=json.loads(capsys.readouterr().out)
    assert "fixed pad" in short["step"] and short["pad_edges"]==risk
    assert "trial" not in short and "placement_id" not in short
    setup(path,.2)
    assert main([str(path),mode,str(request),"--next"])==0
    routed=json.loads(capsys.readouterr().out)
    assert routed["placement_id"] and routed["split_nets"]==1 and "trial" not in routed
    setup(path,.5)
    snap=Snapshot(path)
    snap.board.footprints[0].locked=True
    result=propose(snap,move,limit=1)
    assert result["fixed_pad_edges"]["alerts"]==[risk["witness"]]
    assert result["alternatives"][0]["kind"]=="exact"
    assert "_edge_clearance_source" not in snap.board.rules.to_dict()


def test_actual_cutout_and_rotated_land_not_their_bounds(tmp_path):
    rotated=pad("Q",14,layer="B.Cu").replace("(at 0 0)","(at 0 0 45)")
    path=pcb(tmp_path,FRAME+SLOT+pad("A",2,2)+rotated+pad("T",-14))
    setup(path,.5)
    snap=Snapshot(path)
    result=intent.inspect(snap)["preflight"]["pad_edges"]
    assert result["summary"]["checked"]==3
    alerts={r["ref"]:r for r in result["alerts"]}
    assert set(alerts)=={"A","Q"}  # T exactly meets the declared clearance
    assert alerts["A"]["clearance_mm"]==pytest.approx(.5/math.sqrt(2),abs=1e-6)
    assert alerts["A"]["edge_xy_mm"]==[1.25,1.25]
    assert alerts["Q"]["layer"]=="B.Cu"
    assert alerts["Q"]["clearance_mm"]==pytest.approx(1-math.sqrt(.5),abs=1e-6)


def test_through_land_worst_layer_and_non_copper_exemptions(tmp_path):
    through=pad("H",13.45).replace("smd rect","thru_hole rect").replace(
        '(layers "F.Cu")','(drill .4)(layers "*.Cu" "*.Mask")')
    npth=through.replace('"H"','"NP"').replace("thru_hole","np_thru_hole").replace("13.45","-14.4")
    cast=pad("E",14.8).replace("(size 1 1)","(size 1 1)(property pad_prop_castellated)")
    path=pcb(tmp_path,FRAME+through+npth+cast)
    setup(path,.5)
    b=Snapshot(path).board
    b.footprints[0].pads[0].layer_shapes={"B.Cu":dict(shape="rect",size=(2.,1.),rratio=0.,offset=(.3,0.))}
    result=pad_edges.inspect(b)
    assert result["summary"]["checked"]==result["exempt_castellated"]==1
    item,=result["alerts"]
    assert item["ref"]=="H" and item["layer"]=="B.Cu"
    assert item["clearance_mm"]==.25


def test_missing_rule_is_not_the_readers_default_and_legacy_is_explicit(tmp_path):
    path=pcb(tmp_path,FRAME+pad("X",-14.25))
    def summary():
        return pad_edges.inspect(Snapshot(path).board)["summary"]
    for _ in range(2):
        s=summary()
        assert "uncertainty" in s["rule"] and s["rule"]["minimum_mm"] is None
        assert s["below_minimum"] is None and s["witness"]["clearance_mm"]==.25
        setup(path,None)
    setup(path,0)
    assert summary()["below_minimum"]==0
    legacy=pcb(tmp_path,FRAME+"(setup(edge_clearance 0.35))"+pad("P",-14.25),"legacy")
    old=pad_edges.inspect(Snapshot(legacy).board)["summary"]
    assert old["below_minimum"]==1 and old["rule"]["source"]=="setup.edge_clearance"


def test_conditions_unavailable_outline_and_outside_copper(tmp_path):
    path=pcb(tmp_path,FRAME+pad("X",14.9))
    setup(path,.5)
    b=Snapshot(path).board
    b.rules.custom=[dict(name="special",condition="A.Type == 'Pad'",constraints=[dict(type="edge_clearance",min=0)])]
    result=pad_edges.inspect(b)["summary"]
    assert result["rule"]["minimum_mm"] is None and result["rule"]["setup_mm"]==.5
    assert "uncertainty" in result["rule"]
    assert result["outside"]==1 and result["witness"]["outside"]
    b.outline=[]
    result=pad_edges.inspect(b)["summary"]
    assert not result["checked"] and "uncertainty" in result
