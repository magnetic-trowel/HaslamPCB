# SPDX-License-Identifier: GPL-3.0-or-later
"""Blank-board proposals need no CAD process. Native campaign tests routing separately."""
import json

import pytest
import shapely as sh

from haslam.review.dc import Snapshot
from haslam.review.layout_search import propose
from haslam.review.settle import _Scene
from test_review_dc import pad, pcb, track


FRAME = '(gr_rect (start -10 -6)(end 10 6)(stroke(width .05)(type default))(fill no)(layer "Edge.Cuts"))'
LOADS = {"IN":{"J.1":1., "U.1":-1.}}
LOOP = [["IN","C.1","U.1"],["G","U.2","C.2"]]
CHECKS = {"loops":{"bypass":{"drive":LOOP}}, "compact_nets":["OUT"], "preserve_nets":["SENSE"]}


def part(ref,x,nets):
    lands = "".join(f'(pad "{i}" smd rect (at {x0} {y0}) (size .8 .8) '
                    f'(layers "F.Cu") (net "{net}"))'
                    for i,((x0,y0),net) in enumerate(zip([(-1,-1),(-1,1),(1,-1),(1,1)],nets),1))
    return f'(footprint "Package" (layer "F.Cu") (at {x} 0)(property "Reference" "{ref}") {lands})'


def fixture(tmp_path):
    return Snapshot(pcb(tmp_path,FRAME+pad("J",-8,net="IN")+pad("P",8,net="OUT")+
                    part("U",0,["IN","G","OUT","SENSE"])+part("C",0,["IN","G"])+
                    part("R",0,["SENSE","G"])+pad("X",0,net="AUX")))


def test_unrelated_part_and_sensitive_port_both_leave_the_placeholder(tmp_path):
    s = fixture(tmp_path)
    before = s.board.to_dict()
    request = dict(fixed=["P","J"],seed=201)
    report = propose(s,request,loads=LOADS,checks=CHECKS)
    assert report["alternatives"] and report["frontier"] and report["drive_closed"]
    assert report["conflicts"] and report["request"]["drive"]==LOOP
    assert report["held"]==["J","P"]
    assert report["sensitive_nets"]==["SENSE"]
    scene = _Scene(s.board,["C","R","U","X"],{"J","P"},set())
    for row in report["alternatives"]:
        assert not (row["place"].keys() & {"J","P"})
        assert not scene.check(s,{**scene.origin,**row["place"]})
        assert row["estimates"]["weighted_feed_mm"]>0
        assert row["estimates"]["sensitive_span_mm"]>0
        assert row["estimates"]["compact_span_mm"]>0
    assert report==json.loads(json.dumps(report, allow_nan=False))
    assert propose(s,request,loads=LOADS,checks=CHECKS)==report
    assert s.board.to_dict()==before


def test_guided_alternative_does_not_contaminate_independent_start(tmp_path):
    s = fixture(tmp_path)
    args = dict(fixed=["J","P"],limit=8,seed=347)
    original = propose(s,args,loads=LOADS,checks=CHECKS)
    request = {"C":[-4,0,90],"R":[4,0,90],"X":[0,4,90],"U":[0,0,0]}
    guided = propose(s,dict(args,requested=request),loads=LOADS,checks=CHECKS)
    baseline = next(x for x in original["alternatives"] if x["kind"]=="automatic")
    assert any(x["id"]==baseline["id"] for x in guided["alternatives"])
    assert any(x["correction"]["rms_mm"]==0 for x in guided["alternatives"])
    assert any(x["correction"]["rms_mm"]>0 for x in guided["alternatives"])


def test_no_declared_physics_does_not_invent_electrical_scores(tmp_path):
    s = Snapshot(pcb(tmp_path,FRAME+pad("A",-4)+pad("B",4)))
    report = propose(s,{"fixed":["A"]})
    assert report["alternatives"]
    for row in report["alternatives"]:
        assert row["estimates"]["drive_mm"] is None
        assert row["estimates"]["weighted_feed_mm"] is None
        assert "A" not in row["place"]
        assert "drive_mm" not in report["frontier_axes"]


def test_respect_fixed_references_locked_plating_and_unknowns(tmp_path):
    s = fixture(tmp_path)
    for f in s.board.footprints:
        if f.ref=="P":
            f.locked=True
    for ref in ("J","P","unknown"):
        blocked = propose(s,{"fixed":["J"],"requested":{ref:[0,0,0]}})
        assert blocked["conflicts"][0]["ref"]==ref and not blocked["alternatives"]
    with pytest.raises(ValueError,match="fixed"):
        propose(s,{"fixed":["unknown"]})
    with pytest.raises(ValueError,match="balance"):
        propose(s,{},loads={"IN":{"U.1":1}})
    with pytest.raises(ValueError,match="unknown"):
        propose(s,{},checks={"compact_nets":["NOWHERE"]})
    with pytest.raises(ValueError,match="terminal"):
        propose(s,{"drive":[["IN","U.1","U.2"]]})


parametrize = pytest.mark.parametrize


@parametrize("invalid", [
    None, {"requested":{"U":[0,0]}}, {"requested":{"C":[False,1,2]}}, {"limit":False},
    {"seed":"a"}, {"lock":"P"}, {"drive":[[]]}, {"requested":{"C":[float("nan"),0,0]}}])
def test_reject_ambiguous_requests(tmp_path,invalid):
    with pytest.raises(ValueError):
        propose(fixture(tmp_path), invalid)


@parametrize("item",[track(-2,2),'(via (at 0 0)(size .7)(drill .3)(layers "F.Cu" "B.Cu")(net "V"))'])
def test_existing_route_is_never_orphaned(tmp_path,item):
    s = Snapshot(pcb(tmp_path,FRAME+pad("A",-2)+pad("B",2)+item))
    report = propose(s,{})
    assert "unrouted" in report["reason"] and not report["alternatives"]


def test_moving_body_cannot_cross_board_slot(tmp_path):
    s = Snapshot(pcb(tmp_path,FRAME+pad("A",-8)+pad("B",5)))
    s.board.outline = [sh.box(-10,-6,10,6).difference(sh.box(-9,-5,1,5))]
    report = propose(s,{"fixed":["B"]})
    assert report["alternatives"]
    for item in report["alternatives"]:
        x,y,_ = item["place"]["A"]
        assert s.board.outline[0].covers(sh.box(x-.5,y-.5,x+.5,y+.5))

def test_pad_shadow_is_segment_cropped_and_diagonal(tmp_path):
    import numpy as np
    from haslam.review.layout_cost import _obstructed, _proximity

    boxes = np.array([[[1.,-1.,3.,1.],[8.,-1.,11.,1.],[1.,3.,3.,4.]]])
    lengths = _obstructed([0.,0.],[10.,0.],boxes,0.)
    assert lengths[0] == pytest.approx([2.,2.,0.])
    diag = _obstructed([0.,0.],[1.,1.],np.array([[[.25,.25,.75,.75]]]),0.)
    assert diag[0,0]==pytest.approx(.5*2**.5)
    risk = _proximity([0.,0.],[5.,0.],np.array([[[2.,1.],[2.,2.]]]),np.ones(2))
    assert risk[0,0]>risk[0,1]>0


def test_nearby_unrelated_part_obstructs_nonincident_current_path(tmp_path):
    s = Snapshot(pcb(tmp_path,FRAME+pad("A",-6)+pad("B",6)+pad("C",0,net="OTHER")))
    report = propose(s,{"fixed":["A","B"],"requested":{"C":[0,0,0]}},
                     loads={"V":{"A.1":1.,"B.1":-1.}})
    original = next(r for r in report["alternatives"] if not r["place"])
    assert original["estimates"]["direct_obstruction_mm"]>0
    assert original["routing"]["check_detour"]["blocker"]=="C.1"
    assert any(p["estimates"]["direct_obstruction_mm"]==0 for p in report["alternatives"])


def test_plane_access_uses_supplied_rules_and_board_side(tmp_path):
    from haslam.board.model import NetClass, Zone
    s = Snapshot(pcb(tmp_path,FRAME+pad("A",-6)+pad("B",6)+pad("C",0,net="OTHER")))
    s.board.zones = [Zone("plane","","V",["B.Cu"],sh.box(-10,-6,10,6))]
    request = {"fixed":["A","B"],"requested":{"C":[0,0,0]}}
    loads = {"V":{"A.1":1.,"B.1":-1.}}
    s.board.rules.netclasses["Default"] = NetClass("Default")
    s.board.rules.via_min = s.board.rules.via_drill_min = 0.
    first = propose(s,request,loads=loads)
    assert all("test_via_escapes" not in p["routing"] for p in first["alternatives"])
    s.board.rules.netclasses["Default"] = NetClass("Default",clearance=.2,via_diameter=.6,via_drill=.3)
    after = propose(s,request,loads=loads)
    sites = after["alternatives"][0]["routing"]["test_via_escapes"]
    assert {p["pin"] for p in sites}=={"A.1","B.1"}
    assert all(p["diameter_mm"]==.6 and p["layer"]=="B.Cu" for p in sites)
    assert all(len(p["clear_directions"])==4 for p in sites)


def test_multiple_loops_do_not_create_a_fictitious_join(tmp_path):
    s = fixture(tmp_path)
    second = [["SENSE","U.4","R.1"],["G","R.2","U.2"]]
    checks = {"loops":{"primary":{"drive":LOOP},"other":{"drive":second}}}
    report = propose(s,dict(fixed=["P","J"],drive=LOOP),checks=checks,loads=LOADS)
    assert report["request"]["drive"]==LOOP+second
    assert report["alternatives"]
    assert all(x["estimates"]["fan_mm2"] is None for x in report["alternatives"])


def test_limit_one_keeps_legal_model_and_skips_challenger_search(tmp_path,monkeypatch):
    from haslam.review.layout_search import Search
    s = Snapshot(pcb(tmp_path,FRAME+pad("A",-4)+pad("B",4)))
    request = {"fixed":["A"],"requested":{"B":[1.,1.,22.5]},"limit":1}
    def unexpected(*args):
        raise AssertionError("unused candidate generation")
    monkeypatch.setattr(Search,"construct",unexpected)
    monkeypatch.setattr(Search,"refine",unexpected)
    row, = propose(s,request)["alternatives"]
    assert row["kind"]=="exact" and row["place"]==request["requested"]


def test_preserved_sensitive_net_is_not_a_pose_lock_on_a_blank_board(tmp_path):
    s = Snapshot(pcb(tmp_path,FRAME+pad("A",-4)+pad("B",4)))
    req = {"fixed":["A"],"requested":{"B":[1.,1.,90]},"limit":1}
    row, = propose(s,req,checks={"preserve_nets":["V"]})["alternatives"]
    assert row["place"]==req["requested"]
    assert row["estimates"]["sensitive_span_mm"]==pytest.approx(6.)

def test_opposite_side_pad_shadows_test_via_without_locking_route(tmp_path):
    from haslam.board.model import NetClass, Zone
    s = Snapshot(pcb(tmp_path,FRAME+pad("A",-6)+pad("B",6)+pad("C",0,net="AUX")+
                     pad("X",-5.,layer="B.Cu",net="OTHER")))
    s.board.zones = [Zone("plane","","V",["B.Cu"],sh.box(-10,-6,10,6))]
    s.board.rules.netclasses["Default"] = NetClass("Default",clearance=.2,via_diameter=.6,via_drill=.3)
    args = {"fixed":["A","B","X"],"requested":{"C":[0,0,0]},"limit":1}
    row, = propose(s,args,loads={"V":{"A.1":1.,"B.1":-1.}})["alternatives"]
    a = next(x for x in row["routing"]["test_via_escapes"] if x["pin"]=="A.1")
    assert "right" not in a["clear_directions"]
    assert "left" in a["clear_directions"]
    assert not s.board.vias


def test_atomic_repair_is_first_and_is_not_marked_as_an_exact_solution(tmp_path):
    s = Snapshot(pcb(tmp_path,FRAME+pad("A",-4)+pad("B",4,net="OTHER")))
    r = propose(s,{"requested":{"A":[0,0,0],"B":[0,0,0]}})
    assert r["conflicts"]
    first = r["alternatives"][0]
    assert first["kind"]=="joint" and first["correction"]["max_mm"]>0
    state = {f.ref:first["place"].get(f.ref,[f.x,f.y,f.rot]) for f in s.board.footprints}
    assert not _Scene(s.board,sorted(state),set(),set()).check(s,state)

def test_aligned_turn_preserves_relative_spacing_side_and_orientation(tmp_path):
    import math
    from haslam.board.transform import rotate
    s = Snapshot(pcb(tmp_path,FRAME+pad("A",-8)+pad("B",4)+pad("C",7,net="AUX")))
    request = {"fixed":["A"],"requested":{"B":[4,0,0],"C":[7,2,90]},"seed":19}
    r = propose(s,request,loads={"V":{"A.1":2.,"B.1":-2.}})
    rows = r["alternatives"]
    assert rows[0]["kind"]=="exact" and rows[0]["place"]=={"C":[7,2,90]}
    candidate, = [row for row in rows if row["kind"]=="aligned" or "aligned" in row.get("also",[])]
    actual = {**request["requested"], **candidate["place"]}
    assert "A" not in actual
    bx,by,ba = actual["B"]
    cx,cy,ca = actual["C"]
    assert math.dist((-8,0),(bx,by))<12
    assert (cx-bx,cy-by)==pytest.approx(rotate(3,2,ba),abs=2e-6)
    assert (ca-ba)%360==90
    assert any(row["kind"]=="guided" or "guided" in row.get("also",[]) for row in rows)
    assert len(rows)==len({r["id"] for r in rows})
    assert propose(s,dict(request,limit=1),loads={"V":{"A.1":2.,"B.1":-2.}})["alternatives"][0]["id"]==rows[0]["id"]
