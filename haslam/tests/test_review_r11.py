# SPDX-License-Identifier: GPL-3.0-or-later
"""R11 retains proposals and refuses to turn a solver disagreement into a win."""
import copy
import json
import math

import pytest
import shapely as sh

from haslam.review import choices, concepts, referee, sketch, trade
from haslam.review.layout_evidence import sheet
from haslam.review.path_search import _path_window
from test_review_r10layout_pickup import CHECKS, SPEC, pair

cases = pytest.mark.parametrize


def test_competing_drawings_keep_original_and_untried_exact(tmp_path):
    s = pair(tmp_path)
    parent = s.saved.board_sha256
    req = dict(SPEC,concepts={"other":{"J2":[11,4,0]},"same":SPEC["requested"]},
               priorities=["pickup","loss"])
    loads = {"P":{"J1.1":.2,"J2.1":-.2}}
    checks = dict(CHECKS,sense={"tap":dict(net="P",positive="J1.1",negative="J2.1")})
    def call(spec):
        return sketch.planning(s,spec,loads=loads,checks=checks,solve=True)
    report = call(req)
    a = report["placement"]
    exact = next(r for r in a["alternatives"] if "original" in r["concepts"])
    assert "same" in exact["concepts"] and exact["place"]==SPEC["requested"]
    assert any(r["place"]==req["concepts"]["other"] for r in a["alternatives"])
    assert all(len(r["routing"]["coupling"]["control"]["scenarios"])==4 for r in a["alternatives"])
    assert exact["estimates"]["reference_A/tap"]>0
    assert exact["estimates"]["tree_peak_A_per_mm"]>0
    assert 1<=len(sketch.compact(report)["shortlist"])<=3
    assert len({r["id"] for r in a["alternatives"]})==len(a["alternatives"])
    assert s.saved.board_sha256==parent and json.loads(json.dumps(report,allow_nan=False))
    first = sketch.compact(report)["id"]
    repeat = call(dict(req,tried=[first]))
    assert sketch.compact(repeat)["id"]!=first
    assert sketch.compact(repeat,first)["place"]==sketch.compact(report,first)["place"]
    assert len(sketch.compact(repeat,"all")["alternatives"])==len(a["alternatives"])
    receipt = sketch.stage_layout(s,report,first,tmp_path/"published")
    assert receipt["parent_sha256"]==parent
    report["inputs"]["spec"]["concepts"]["other"]["J2"][0]+=1
    with pytest.raises(ValueError,match="changed placement request"):
        sketch.compact(report)


@cases("bad",[None, [], ["loop","loop"], ["ghost"], "routing", [False]])
def test_unknown_priorities_rejected(bad):
    with pytest.raises(ValueError):
        concepts.priorities(bad)


def test_symmetric_sheet_reciprocal_and_no_abs_before_sum():
    points = dict(a=(0,0,.1), b=(10,0,.1), p=(2,2,.1), q=(8,2,.1), m=(5,1,.1), n=(5,5,.1))
    amps = dict(a=1,b=-1)
    v = sheet(points,amps,"p","q")
    assert v==pytest.approx(math.log(68/8)/math.tau)
    assert sheet(points,dict(p=1,q=-1),"a","b")==pytest.approx(v)
    assert sheet(points,amps,"q","p")==pytest.approx(-v)
    assert sheet(points,amps,"m","n")==pytest.approx(0)


def test_local_window_covers_every_shorter_two_leg_path():
    a,b = (-3,2),(4,-1)
    for x in range(-6,8):
        for y in range(-9,6):
            d = math.dist(a,(x,y))+math.dist(b,(x,y))
            assert _path_window(a,b,d,.001).covers(sh.Point(x,y))


def trial(i,power,noise,via,hot=3):
    return dict(board_sha256=str(i)*64,signature="same",samples={"probe_W":power,
        "mutual_nH/m":noise,"via_count":[via],"board_rise_K":[hot,hot+.2]},
        issues=[],missing=[],signed={})


def test_physical_menu_distinct_intervals_and_no_verified_recommendation():
    records = dict(x=trial(1,[1,1.1],[7,7.1],5), y=trial(2,[2,2.1],[1,1.1],8),
                   z=trial(3,[3,3.1],[5,5.1],1), near=trial(4,[1.01,1.2],[6,8],6),
                   dominated=trial(5,[4,5],[8,9],8,hot=5))
    original = copy.deepcopy(records)
    r = choices.choose(records,"x",["pickup","fabrication"])
    assert r["recommended"]=="y" and r["dominated_by"]["dominated"]
    assert "near" in r["frontier"] and "z" in r["frontier"]
    out = trade.decision(r)
    assert out["nominee"]=="y" and out["recommended"] is None
    assert len(out["choices"])==3 and out["retained"]==4
    assert choices.choose(records,"x",["loss"])["recommended"]=="x"
    assert choices.choose(records,"x",["sensing"])["recommended"] is None
    assert records==original


def test_missing_and_incompatible_are_retained_as_such():
    rows = dict(x=trial(1,[1,2],[7,8],6),y=trial(2,[4,5],[9,10],7),z=trial(3,[3,4],[8,9],7))
    rows["y"]["missing"]=["thermal"]
    rows["z"]["signature"]="other"
    result = choices.choose(rows,"x",["loss"])
    assert result["frontier"]==["x","y"] and "z" in result["unresolved"]


def proof():
    files={".kicad_pcb":"a"*64,".kicad_pro":"e"*64}
    inputs={"V":{"J.1":1,"P.1":-1}}
    sample=dict(count=2,low=.01,median=.012,high=.013)
    row=dict(job="b"*64,case="c"*64,chosen=True,submitted_sha256=files[".kicad_pcb"],
             artifact_sha256=referee.stamp(files),strict=True,refilled_clean=True,
             opens=0,errors={},excluded_errors={},issues=[],missing={},
             field_support=dict(grids=[[.5,1],[.25,2]]),
             coverage=dict(loaded_nets=["V"],closed_loops=[],sense=[]),
             axes=dict(dc_W=dict(peec=sample,land=sample),max_drop_V=dict(peec=sample),
                       concentration_A_mm2=dict(peec=sample)))
    receipt = dict(schema="haslam.review.referee/1",case=row["case"],job=row["job"],
                   score_sha256="f"*64,manifest_sha256="d"*64,candidate=row,
                   inputs=referee.stamp([inputs,{}]),files=files)
    return receipt,files,inputs


def test_independent_case_and_project_binding():
    r,f,p=proof()
    assert referee.inspect(r,f,p,{})["status"]=="verified"
    for wrong in [(r,f,p,dict(foo=True)), (r,f,{},{}), (r,{".kicad_pcb":f[".kicad_pcb"]},p,{})]:
        with pytest.raises(ValueError):
            referee.inspect(*wrong)


@cases("patch",[dict(opens=1),dict(errors={"short":1}),dict(excluded_errors={"clearance":1}),
                dict(missing={"thermal":"failed"}),dict(field_support=dict(grids=[[.5,1],[.5,1]])),
                dict(axes={}),dict(refilled_clean=False)])
def test_strict_gate(patch):
    r,f,p=proof()
    r["candidate"].update(patch)
    assert referee.inspect(r,f,p,{})["status"]=="withheld"


def test_newly_locked_route_works_only_for_an_independent_drawing(tmp_path):
    from haslam.review.dc import Snapshot
    from haslam.review.portfolio import load
    from test_review_dc import pad, pcb, track
    from test_review_r10layout import FRAME
    parts = FRAME+pad("P",0)+pad("U",5)
    copper = track(0,5).replace("(segment","(segment (locked yes)")
    blank = pcb(tmp_path,parts,"blank")
    candidate = pcb(tmp_path,parts+copper,"candidate")
    b,s = Snapshot(blank), Snapshot(candidate)
    assert s.board.tracks[0].locked
    assert trade.preserved(s,[])!=trade.preserved(b,[])
    assert trade.preserved(s,[],from_blank=True)==trade.preserved(b,[])
    assert trade.preserved(s,["V"],from_blank=True)!=trade.preserved(b,["V"])
    spec = dict(blank=blank.name,boards=dict(new=candidate.name),pitch_mm=.25,
                priorities=["loss"],loads={"V":{"P.1":1.,"U.1":-1.}})
    manifest = tmp_path/"portfolio.json"
    manifest.write_text(json.dumps(spec))
    result = load(manifest)
    assert result["nominee"]=="new" and result["recommended"] is None
    assert result["records"]["new"]["added_route_locks"]==["V"]
    manifest.write_text(json.dumps(dict(spec,checks={"preserve_nets":["V"]})))
    assert load(manifest)["unresolved"]["new"]


def test_concepts_reject_wrong_input_on_held_package(tmp_path):
    report = sketch.planning(pair(tmp_path),dict(SPEC,concepts={"bad":{"J1":[15,4,0]}}),
                             loads={},checks=CHECKS,solve=True)
    assert not report["placement"]["concept_audit"]["bad"]["ids"]
    assert "bad" in sketch.compact(report)["blocked_concepts"]
    assert all("J1" not in r["place"] for r in report["placement"]["alternatives"])
