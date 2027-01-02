# SPDX-License-Identifier: GPL-3.0-or-later
"""The reservation witness is side-aware and advisory, with no router dependency."""
import json

import pytest
import shapely as sh

from haslam.board.model import NetClass, Zone
from haslam.review.dc import Snapshot
from haslam.review.layout_links import propose
from test_review_dc import pad, pcb, track


FRAME = '(gr_rect (start -10 -6)(end 10 6)(stroke(width .05)(type default))(fill no)(layer "Edge.Cuts"))'


def sample(tmp_path,others="",*,ends=None):
    pair = ends if ends is not None else pad("A",-4)+pad("B",4)
    view = Snapshot(pcb(tmp_path,FRAME+pair+others))
    rules = view.board.rules
    rules.track_min = .125
    rules.clearance = .15
    rules.netclasses["Default"] = NetClass("Default",clearance=.15,track_width=.2)
    return view


def test_single_escape_is_a_replayable_recommendation_without_writing(tmp_path):
    s = sample(tmp_path)
    board = s.board.to_dict()
    report = propose(s)
    assert report["board_sha256"]==s.saved.board_sha256
    assert report["reservations"]==[
        dict(net="V",terminals=["A.1","B.1"],layer="F.Cu",width_mm=.2,
             points_mm=[[-4.,0.],[4.,0.]])]
    assert report==json.loads(json.dumps(propose(s),allow_nan=False))
    assert board==s.board.to_dict() and not s.board.tracks
    assert not propose(s,exclude_nets=["V"],opens=["V"])["reservations"]


def test_staged_trial_paths_bind_exact_endpoints_and_preserve_shape(tmp_path):
    from haslam.review.reservations import plan
    s=sample(tmp_path)
    path=dict(net="V",pins=["A.1","B.1"],face="F.Cu",width_mm=.2,xy_mm=[[-4,0],[0,1],[4,0]])
    def lanes(*rows):
        return plan(s,dict(trial_paths=list(rows)),checks={},intent=None)
    report=lanes(path,path,dict(path,pins=["A.1"]))
    row,=report["reservations"]
    assert row["points_mm"]==path["xy_mm"]
    assert report["skipped"]==dict(already_linked=1,escape_or_repeated_pin=1)
    assert not lanes(dict(path,xy_mm=[[-3,0],[4,0]]))["reservations"]
    assert not lanes(dict(path,face="B.Cu"))["reservations"]
    assert not lanes(dict(path,width_mm=.1))["reservations"]
    assert not lanes()["reservations"]
    with pytest.raises(ValueError):
        lanes(dict(path,width_mm=float("nan")))
    assert not propose(s,trial_paths=[path],exclude_nets=["V"])["reservations"]


def test_feedback_prioritizes_a_clear_gap_even_if_the_pair_is_not_local(tmp_path):
    s = sample(tmp_path,pad("C",0,2,net="OTHER"))
    assert propose(s)["skipped"]=={"not_neighbors":1}
    assert propose(s,opens=["V"])["reservations"]
    with pytest.raises(ValueError,match="opens"):
        propose(s,opens=["bad"])
    with pytest.raises(ValueError,match="exclude_nets"):
        propose(s,exclude_nets="V")


def test_an_opposite_side_pad_does_not_deter_a_front_route(tmp_path):
    s = sample(tmp_path,pad("C",0,layer="B.Cu",net="OTHER"))
    assert propose(s)["reservations"][0]["layer"]=="F.Cu"


def test_no_reservations_conflict_and_feedback_can_break_a_tie(tmp_path):
    s = sample(tmp_path,pad("X",0,-4,net="X")+pad("Y",0,4,net="X"))
    first, = propose(s)["reservations"]
    second, = propose(s,opens=["X"])["reservations"]
    assert first["net"]=="V" and second["net"]=="X"


def test_do_not_route_through_declared_antenna_or_a_slot(tmp_path):
    s = sample(tmp_path)
    access = {"ref":"A","kind":"antenna","confidence":"declared","side":"F",
              "ring":[[-1,-2],[1,-2],[1,2],[-1,2]]}
    assert not propose(s,intent={"access":[access]})["reservations"]
    s.board.outline = [sh.box(-10,-6,10,6).difference(sh.box(-1,-3,1,3))]
    assert not propose(s,opens=["V"])["reservations"]


def test_a_clear_dogleg_preserves_endpoints_and_misses_a_blocker(tmp_path):
    s = sample(tmp_path,pad("C",0,0,net="OTHER"),ends=pad("A",-4,-1)+pad("B",4,1))
    route, = propose(s,opens=["V"])["reservations"]
    a,m,b = route["points_mm"]
    assert a==[-4,-1] and b==[4,1]
    assert sh.LineString([a,m,b]).distance(sh.box(-.5,-.5,.5,.5))>=.25


def test_routed_or_multiterminal_inputs_cannot_chase_existing_copper(tmp_path):
    s = sample(tmp_path,track(-4,4))
    assert "unrouted" in propose(s,opens=["V"])["reason"]
    assert not propose(sample(tmp_path,pad("C",0,2)))["reservations"]
    s = sample(tmp_path)
    s.board.zones = [Zone("z","","V",["B.Cu"],sh.box(-10,-6,10,6))]
    assert not propose(s,opens=["V"])["reservations"]


def test_no_via_is_invented_and_no_unsupported_width_is_guessed(tmp_path):
    s = sample(tmp_path,ends=pad("A",-4)+pad("B",4,layer="B.Cu"))
    assert not propose(s)["reservations"]
    s = sample(tmp_path)
    s.board.rules.netclasses.clear()
    assert not propose(s)["reservations"]
    assert propose(s)["skipped"]=={"unresolved_rules":1}


def test_feedback_can_deflect_outside_an_intervening_pad(tmp_path):
    s = sample(tmp_path,pad("C",0,0,net="OTHER"))
    assert not propose(s)["reservations"]
    row, = propose(s,opens=["V"])["reservations"]
    points = row["points_mm"]
    assert row["width_mm"]==.2 and len(points)==4
    blocker = s.pads["OTHER"][0][1]
    assert sh.LineString(points).distance(blocker)>=.15+.2/2
    assert not s.board.tracks


def test_deflection_does_not_cross_a_declared_exclusion(tmp_path):
    s = sample(tmp_path,pad("C",0,0,net="OTHER"))
    intent = dict(access=[dict(ref="C",kind="antenna",side="F",confidence="declared",
                               source="enclosure",ring=[[-1,-6],[1,-6],[1,6],[-1,6]])])
    assert not propose(s,opens=["V"],intent=intent)["reservations"]
