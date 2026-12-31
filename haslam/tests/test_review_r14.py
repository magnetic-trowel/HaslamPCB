# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent geometric checks on trial paths and the placement control."""
import json
from itertools import combinations
from types import SimpleNamespace as NS

import pytest
import shapely as sh

from haslam.review import trial_paths
from haslam.review.layout_search import propose
from haslam.review.exit_capacity import plan
from test_review_r10layout import fixture, LOADS, CHECKS


def scene(objects):
    rules = NS(clearance=.15, track_min=.2, netclasses={}, edge_clearance=.2)
    return NS(board=NS(outline=[sh.box(-5,-5,5,5)],nets={},rules=rules),edge=.2,
              width=.2,contacts=lambda _:iter((None,*r) for r in objects))


def pin(net,num,x,y,side="F.Cu"):
    return side,net,net+"."+str(num),sh.box(x-.25,y-.25,x+.25,y+.25),.15


def sample(contacts, planes=(), intent=None):
    s = scene(contacts)
    metrics, summary, paths, pins = trial_paths.route(s,{}, {},set(),planes,intent)
    for p in paths:
        wire = sh.LineString(p.points)
        assert s.board.outline[0].covers(wire.buffer(p.width/2+s.edge))
        for l,n,_,g,gap in contacts:
            if l in (p.face,"*") and n!=p.net:
                assert g.distance(wire)>=p.width/2+gap-1e-9
    for a,b in combinations(paths,2):
        if a.net!=b.net and a.face==b.face:
            assert sh.LineString(a.points).distance(sh.LineString(b.points))>=(
                (a.width+b.width)/2+max(a.gap,b.gap)-1e-9)
    return metrics,summary,paths


def test_crossing_requires_detour_or_separate_layers():
    pair = [pin("A",1,-3,0),pin("A",2,3,0)]
    cross = [pin("B",1,0,-3),pin("B",2,0,3)]
    _,brief,wires = sample(pair+cross)
    assert brief["joined"]==1 and brief["escape_only"]==2
    _,brief,_ = sample(pair+[("B.Cu",*r[1:]) for r in cross])
    assert brief["joined"]==2
    _,brief,_ = sample(pair+cross,["B"])
    assert brief["branches"]==1 and brief["plane_nets"]==["B"]


def test_exclusions_and_actual_foreign_clearance():
    pair = [pin("A",1,-3,0),pin("A",2,3,0)]
    for side in ("F.Cu","B.Cu","*"):
        obstacle = (side,"","drill",sh.box(-.1,.25,.1,.3),.3)
        _,brief,_ = sample(pair+[obstacle])
        assert brief["joined"]==int(side=="B.Cu")
    block = dict(access=[dict(kind="antenna",side="F",confidence="declared",
                             ref="U",ring=[(-1,-1),(1,-1),(1,1),(-1,1)])])
    assert not sample(pair,intent=block)[1]["joined"]


def test_through_pad_is_one_exit_and_trapped_pad_is_not_a_drc_failure():
    pair = [pin("A",1,0,0),pin("A",2,3,0)]
    wall = ("F.Cu",None,None,sh.box(-1,-1,1,1).difference(sh.box(-.32,-.32,.32,.32)),0.)
    info,brief,paths = sample(pair+[wall])
    assert info["unescaped_pads"]==1 and brief["blockers"][0]["pins"]==["A.1"]
    info,brief,paths = sample(pair+[wall,pin("A",1,0,0,"B.Cu")])
    assert not info["unescaped_pads"] and brief["pads"]==2
    assert any(p.face=="B.Cu" for p in paths)


def test_exact_control_survives_alternatives_and_replay(tmp_path):
    s = fixture(tmp_path)
    before = s.board.to_dict()
    spec = dict(fixed=["P","J"],seed=201)
    chosen = propose(s,spec,loads=LOADS,checks=CHECKS)["alternatives"][0]
    spec.update(route_trials=True,limit=5,requested=chosen["place"])
    report = propose(s,spec,loads=LOADS,checks=CHECKS)
    rows = report["alternatives"]
    assert report["exit_plan"]["route_order"][0]==chosen["id"]
    assert report["exit_plan"]["author"]==chosen["id"]
    assert rows[0]["place"]==chosen["place"]
    assert len(rows)>1 and all(r["trial_paths"] for r in rows)
    assert all("drive_fan_mm2" in r["estimates"] for r in rows)
    assert chosen["id"] not in plan(rows,[chosen["id"]])["route_order"]
    assert len(set(report["exit_plan"]["route_order"]))==len(rows)
    assert json.loads(json.dumps(report,allow_nan=False))==report
    assert s.board.to_dict()==before
    with pytest.raises(ValueError,match="route_trials"):
        propose(s,dict(spec,route_trials=1))
