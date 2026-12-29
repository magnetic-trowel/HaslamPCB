# SPDX-License-Identifier: GPL-3.0-or-later
"""Role constraints are hard only when declared. The same polygons recheck every pose."""
import pytest

from haslam.review.dc import Snapshot
from haslam.review.intent import placement_checker, screen_placement
from haslam.review.layout_search import propose
from test_review_dc import pad, pcb
from test_review_r10layout import FRAME, fixture


def angle(value, side="F", confidence="declared"):
    return dict(angle_deg=value, side=side, confidence=confidence, source="mounting diagram")


def region(ref="J", kind="antenna", side="F", confidence="declared", ring=None):
    return dict(kind=kind, ref=ref, side=side, confidence=confidence,
                ring=ring or [[-2,-1],[2,-1],[2,1],[-2,1]], source="enclosure drawing")


def setup(tmp_path):
    return Snapshot(pcb(tmp_path, FRAME+pad("J",-8)+pad("Y",8)+pad("A",0)))


def test_specific_orientation_during_construction_and_joint_correction(tmp_path):
    s = fixture(tmp_path)
    controls = dict(orientation={"C":angle(22.5), "R":angle(-90)})
    for requested in ({},{"C":[-4,0,0],"U":[0,0,0],"R":[4,0,0],"X":[0,4,0]}):
        plan = propose(s,dict(fixed=["J","P"], requested=requested, seed=405),intent=controls)
        assert plan["alternatives"]
        for row in plan["alternatives"]:
            assert row["place"]["C"][2]==pytest.approx(22.5)
            assert row["place"]["R"][2]==pytest.approx(270)
        screen_placement(s,controls,plan)
        assert "intent_rejections" not in plan


def test_side_change_and_frozen_mismatch_fail_closed(tmp_path):
    s = setup(tmp_path)
    for spec in ({"A":angle(0,"B")},{"J":angle(90)}):
        plan = propose(s,dict(fixed=["J","Y"]),intent=dict(orientation=spec))
        assert plan["intent_blocked"] and not plan["alternatives"] and plan["conflicts"]


def test_declared_access_changes_fit_without_touching_fixed_parts(tmp_path):
    s = setup(tmp_path)
    controls = dict(access=[region()])
    request = dict(fixed=["J","Y"],requested={"A":[0,0,0]},limit=1)
    plan = propose(s,request,intent=controls)
    row, = plan["alternatives"]
    assert row["kind"]=="joint" and row["place"].keys()=={"A"}
    assert not placement_checker(s,controls)("A",tuple(row["place"]["A"]))
    assert row["correction"]["angle_changes"]==0
    assert row["correction"]["rms_mm"]>0
    assert not plan.get("intent_blocked")


def test_inference_opposite_face_and_concave_pockets_preserve_the_sketch(tmp_path):
    s = setup(tmp_path)
    args = dict(fixed=["J","Y"],requested={"A":[0,0,0]},limit=1)
    original = propose(s,args)
    assert original["alternatives"][0]["kind"]=="exact"
    hinted = dict(orientation={"J":angle(90,confidence="inferred")},
                  access=[region(confidence="inferred")])
    assert propose(s,args,intent=hinted)==original
    pocket = [[-2,-2],[2,-2],[2,-1],[-1,-1],[-1,1],[2,1],[2,2],[-2,2]]
    for area in (region(side="B"),region(ring=pocket)):
        plan = propose(s,args,intent=dict(access=[area]))
        assert plan["alternatives"][0]["id"]==original["alternatives"][0]["id"]


def test_unchanged_anchor_access_is_checked_too(tmp_path):
    s = setup(tmp_path)
    controls = dict(access=[region(ring=[[7,-1],[9,-1],[9,1],[7,1]])])
    plan = propose(s,dict(fixed=["J","Y"]),intent=controls)
    assert plan["intent_blocked"] and not plan["alternatives"]
    assert any(c["blocker"]=="Y.1" for c in plan["conflicts"])


def test_owner_can_use_declared_region(tmp_path):
    s = setup(tmp_path)
    request = dict(fixed=["J","Y"],requested={"A":[0,0,0]})
    controls = dict(access=[region(ref="A")])
    plan = propose(s,request,intent=controls)
    assert plan["alternatives"][0]["kind"]=="exact"


def test_only_declared_plug_replaces_the_guessed_edge(tmp_path):
    jack = pad("J",-6).replace('"Terminal"','"Connector"')
    s = Snapshot(pcb(tmp_path,FRAME+jack+pad("A",0)))
    request = dict(fixed=["J"],requested={"A":[-8,0,0]},limit=1)
    guessed = propose(s,request)
    assert guessed["alternatives"][0]["kind"]!="exact"
    plug = region(kind="plug",ring=[[-5,-1],[-3,-1],[-3,1],[-5,1]])
    defined = propose(s,request,intent=dict(access=[plug]))
    assert defined["alternatives"][0]["kind"]=="exact"
    hinted = propose(s,request,intent=dict(access=[dict(plug,confidence="inferred")]))
    assert hinted==guessed


def test_product_planning_enforces_intent_before_the_candidate_limit(tmp_path):
    from haslam.review.sketch import planning
    s = setup(tmp_path)
    spec = dict(fixed=["J","Y"], requested={"A":[0,0,0]}, limit=1)
    controls = dict(orientation={"A":angle(45)},access=[region()])
    result = planning(s,spec,solve=True,loads={},checks={},intent=controls)
    row, = result["placement"]["alternatives"]
    assert row["kind"]=="joint" and row["place"]["A"][2]==45
    assert result["inputs"]["intent"]==controls
    assert not placement_checker(s,controls)("A",tuple(row["place"]["A"]))
