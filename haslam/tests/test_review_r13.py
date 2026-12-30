# SPDX-License-Identifier: GPL-3.0-or-later
import json

import pytest
from shapely import LineString, box
from haslam.review.exit_capacity import conflicts, plan
from haslam.review.layout_search import propose
from test_review_r10layout import fixture, CHECKS, LOADS


def test_channel():
    a = LineString([(0,0),(5,0)])
    b = LineString([(0,.4),(5,.4)])
    g = [a,b,box(2,-1,3,-.2)]
    hits = conflicts(g,["X","Y","Z"],[1,1,1],[.2,.1,0],[.15,.2,.3],2)
    assert sorted((i,j) for i,j,d in hits)==[(0,1),(0,2)]
    assert sorted(d for i,j,d in hits)==pytest.approx([.1,.3])
    assert not conflicts(g,["X","X","Z"],[1,1,2],[.2,.1,0],[.15,.2,.3],2)


def test_real(tmp_path):
    s = fixture(tmp_path)
    req = dict(fixed=["P","J"],seed=201)
    original = propose(s,req,loads=LOADS,checks=CHECKS)["alternatives"][0]["place"]
    req.update(requested=original,exit_capacity=True,limit=3)
    a = propose(s,req,loads=LOADS,checks=CHECKS,competition=True)
    assert a["alternatives"][0]["place"]==original
    assert a["exit_plan"]["control"]==a["alternatives"][0]["id"]
    assert a["exit_plan"]["suggested"] in a["exit_plan"]["alternatives"]
    assert a["exit_plan"]["independent"]
    assert all(r["routing"]["exit_capacity"]["projected_edges"] for r in a["alternatives"])
    assert json.loads(json.dumps(a,allow_nan=False))==a
    with pytest.raises(ValueError,match="exit_capacity"):
        propose(s,dict(req,exit_capacity=1))

def test_opposing_gains_and_frozen_input(tmp_path):
    from haslam.review.dc import Snapshot
    from haslam.review.pair import alternatives
    from test_review_r12_pair import example, LOADS, SOURCES
    old,new = example(tmp_path)
    spec = dict(boards=dict(before=old.name,after=new.name), baseline="before", loads=LOADS,
                proposals=dict(before=dict(role="original",board_sha256=Snapshot(old).saved.board_sha256),
                               after=dict(role="model",board_sha256=Snapshot(new).saved.board_sha256)))
    path = tmp_path/"menu.json"
    path.write_text(json.dumps(spec))
    result = alternatives(path,SOURCES,refine=True)
    assert result["offers"]["original"]=="before"
    row = result["offers"]["changes"]["after"]
    assert row["retained"] and "probe_W" in row["lower"]
    assert dict(source="V",axis="victim_pF/S") in row["higher"]
    assert result["recommended"] is None
    old.write_text(old.read_text()+"\n")
    with pytest.raises(ValueError,match="changed since registration"):
        alternatives(path,SOURCES)


def test_proposal_coverage():
    from haslam.review.portfolio import evaluate
    with pytest.raises(ValueError,match="proposals"):
        evaluate(dict(boards={"x":"a","y":"b"},baseline="x",proposals={}))


def test_route_plan_restricts_tried_and_rejected(monkeypatch):
    from haslam.review import intent
    def option(name,value):
        return dict(id=name,kind="joint",place={"U":[value,0,0]},
                    estimates=dict(loaded_exit_mm=0,sensitive_exit_mm=0,
                                   transitions=0,exit_conflict_mm=value))
    rows = [option("a",0),option("b",2)]
    assert plan(rows,tried=["a"])["suggested"]=="b"
    assert plan(rows,tried=["a"])["route_order"]==["b"]
    assert plan(rows[::-1])["route_order"]==["b","a"]
    assert plan(rows,tried=["a","b"])["suggested"] is None
    monkeypatch.setattr(intent,"placement_checker",lambda *args:
                        lambda n,p: [{"ref":n}] if p[0]==0 else [])
    report = dict(request={},alternatives=rows,frontier=rows,exit_plan=plan(rows))
    intent.screen_placement(None,{},report)
    assert report["exit_plan"]["suggested"]=="b"


def test_offers_never_claim_authored_edits_are_independent():
    from haslam.review.trial_order import independent_offers
    rows = [dict(id=k,kind=k,origin=origin,estimated_total_uW=value)
            for k,origin,value in [("supplied","author",.01),("combined","derived",.05),
                                   ("wide","automatic",2.),("via","automatic",1.),
                                   ("switch-held","automatic",3.)]]
    assert independent_offers(rows[:2])=={}
    assert independent_offers(rows)==dict(first="wide",forecast="via",compact="switch-held")

def test_foreign_artwork_blocks_only_its_actual_face(tmp_path):
    from haslam.review.dc import Snapshot
    from test_review_dc import pad,pcb
    from test_review_r10layout import FRAME
    for face in ("F","B"):
        art = f'(gr_rect (start -8.3 -.5)(end -7.7 .5)(stroke(width .1)(type default))(fill no)(layer "{face}.Cu"))'
        snap = Snapshot(pcb(tmp_path, FRAME+pad("J",-8)+pad("P",0)+art, face))
        assert snap.saved.artwork
        obj = propose(snap,dict(fixed=["J"],exit_capacity=True))
        if face=="F":
            assert not obj["alternatives"] and "artwork conflicts" in obj["reason"]
        else:
            assert obj["alternatives"]

def test_missing_fixed_drawing_blocks_ordinary_and_blank_portfolios(tmp_path):
    from haslam.review.dc import Snapshot
    from haslam.review.portfolio import evaluate
    from haslam.review.trade import preserved
    from test_review_dc import pad,pcb,track
    art = '(gr_rect (start 2 4)(end 5 7)(stroke(width .1)(type default))(fill no)(layer "B.Cu"))'
    pins = pad("J",0)+pad("P",8)
    plain = pcb(tmp_path,pins+track(0,8),"plain")
    kept = pcb(tmp_path,pins+track(0,8)+art,"retained")
    blank = pcb(tmp_path,pins+art,"blank")
    assert preserved(Snapshot(blank),[])==preserved(Snapshot(kept),[])
    named = pcb(tmp_path,pins+art.replace('(gr_rect','(gr_rect (net "V")'),"owned")
    assert Snapshot(named).board.copper
    assert preserved(Snapshot(blank),[])!=preserved(Snapshot(named),[])
    args = dict(boards=dict(original=str(kept),lost=str(plain)),loads={"V":{"J.1":1,"P.1":-1}})
    for extra in [dict(baseline="original"),dict(blank=str(blank))]:
        result = evaluate(dict(**args,**extra))
        assert set(result["unresolved"])=={"lost"}
        assert "lost" not in result["frontier"]
        if "baseline" in extra:
            assert "fixed_copper_drawing" in result["records"]["lost"]["protected_changes"]["other"]
