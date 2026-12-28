# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""An explicit physical constraint must survive projection, staging and refill."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from haslam.review import access_guard, assist
from haslam.review.__main__ import main
from haslam.review.dc import Snapshot
from haslam.review.portfolio import load
from haslam.review.stage import access_conflicts, stage
from haslam.review.summary import digest
from test_review_r8assist import fixture, ID
from test_review_r8stage import bind


def request(**updates):
    item = dict(kind="antenna", ref="A", side="F", source="module layout",
                ring=[[2,.13],[9,.13],[9,1],[2,1]], confidence="declared")
    item.update(updates)
    return {"access":[item]}


def report(tmp_path, capsys, intent, *, width=.7, automatic=False, rc=0):
    args = fixture(tmp_path)
    req, edit = tmp_path/"intent.json", tmp_path/"edit.json"
    req.write_text(json.dumps(intent))
    edit.write_text(json.dumps(dict(width={"V":width})))
    args.extend(["--intent",str(req),"--refine","--edit",str(edit)])
    if automatic:
        args.append("--assist")
    assert main(args)==rc
    return Snapshot(args[0]), json.loads(capsys.readouterr().out)


def test_access_constrains_projected_and_automatic_copper_before_staging(tmp_path,capsys):
    constraints = request()
    s,r = report(tmp_path,capsys,constraints,automatic=True)
    assert not r["inspect"]["preflight"]["conflicts"]
    assert access_guard.bound_intent(r)==constraints
    a = r["assist"]
    proposal = a["variants"][0]
    assert proposal["kind"]=="projected"
    assert .2 < proposal["edit"]["tracks"][ID] < .26
    assert a["projection"]["changes"][0]["by"]["kind"]=="keepout"
    assert r["guide"]["nets"]["V"]["tracks"][0]["trial"]["width_mm"]==proposal["edit"]["tracks"][ID]
    assert not s.board.keepouts
    assert access_guard.constrained(s,{}) is s
    constrained = access_guard.constrained(s,access_guard.regions(constraints))
    assert len(constrained.board.keepouts)==1 and not s.board.keepouts
    receipt = stage(s,r,proposal["id"],tmp_path/"feasible")
    trial = Snapshot(tmp_path/"feasible"/receipt["board"])
    assert not trial.board.keepouts
    access_guard.require(trial,constraints)
    applied = trial.solve("V",r["results"]["V"]["injection_A"],pitch=.15)
    assert applied["loss_W"] < r["results"]["V"]["refinement"]["loss_W"]
    for trial in a["variants"]:
        assert not access_conflicts(s, trial["edit"], access_guard.regions(constraints))
    edits = [
        dict(width={"V":.7}), dict(tracks={ID[:8]:.4}),
        dict(geometry=dict(tracks=[dict(net="V",layer="F.Cu",start=[1,0],end=[6,.5],width=.4)])),
        dict(geometry=dict(vias=[dict(net="V",at=[4,0],size=.6,drill=.3,layers=["F.Cu","B.Cu"])])),
        dict(geometry=dict(pours=[dict(net="V",layer="F.Cu",ring=[[1,0],[8,0],[8,.5],[1,.5]])])),
    ]
    # A coherent trial ID only verifies the handoff. Always check the geometry again.
    for edit in edits:
        with pytest.raises(ValueError,match="declared antenna A"):
            stage(s,r,bind(r,edit),tmp_path/"forbidden")
    assert not (tmp_path/"forbidden").exists()


def test_fixed_pour_cannot_override_a_declared_region(tmp_path,capsys):
    args = fixture(tmp_path)
    req, edit = tmp_path/"intent.json", tmp_path/"edit.json"
    req.write_text(json.dumps(request()))
    pour = dict(net="V",layer="F.Cu",ring=[[1,0],[8,0],[8,.5],[1,.5]])
    edit.write_text(json.dumps(dict(geometry=dict(pours=[pour]))))
    assert main(args+["--intent",str(req),"--edit",str(edit),"--assist"])==0
    a = json.loads(capsys.readouterr().out)["assist"]
    assert "declared antenna A" in a["skipped"]["projected"]
    assert any("declared antenna A" in issue for issue in a["warnings"])
    assert all(t["kind"]!="projected" for t in a["variants"])


def test_binding_and_face_specific_access(tmp_path,capsys):
    s,r = report(tmp_path,capsys,request(kind="fingers",side="B"))
    trial, = r["assist"]["variants"]
    key = trial["id"]
    assert assist.expand(r,key)["intent_sha256"]==digest(r["intent"])
    receipt = stage(s,r,key,tmp_path/"ok")
    assert receipt["intent_sha256"]==digest(r["intent"])
    assert any("--intent" in note for note in receipt["pending"])
    for change in ("missing","changed","different","stripped"):
        bad = deepcopy(r)
        if change in ("missing","stripped"):
            del bad["intent"]
            if change=="stripped":
                del bad["inspect"]
        else:
            bad["intent"]["access"][0]["confidence"]="inferred"
            if change=="different":
                bad["inspect"]["intent_sha256"]=digest(bad["intent"])
        with pytest.raises(ValueError):
            stage(s,bad,key,tmp_path/"forbidden")
    via = dict(net="V",at=[4,0],size=.6,drill=.3,layers=["F.Cu","B.Cu"])
    with pytest.raises(ValueError,match="declared fingers A B.Cu"):
        stage(s,r,bind(r,dict(geometry=dict(vias=[via]))),tmp_path/"forbidden")
    assert not (tmp_path/"forbidden").exists()


def test_inferred_and_body_clearances_do_not_exclude_copper(tmp_path,capsys):
    for intent in (request(confidence="inferred"),request(kind="plug")):
        s,r = report(tmp_path,capsys,intent)
        trial, = r["assist"]["variants"]
        assert trial["edit"]["tracks"][ID]==.7
        out = tmp_path / intent["access"][0]["kind"]
        stage(s,r,trial["id"],out)
        access_guard.require(Snapshot(out/"board.kicad_pcb"),intent)


def test_declared_orientation_conflict_stops_trial(tmp_path,capsys):
    intent = dict(orientation={"A":dict(side="B",angle_deg=0,source="connector",confidence="declared")})
    s,r = report(tmp_path,capsys,intent,rc=1)
    assert r["intent_conflicts"]==["declared orientation A"]
    assert not r["assist"]["variants"]
    with pytest.raises(ValueError,match="declared orientation A"):
        stage(s,r,bind(r,dict(width={"V":.4})),tmp_path/"forbidden")


def test_native_refill_can_enter_a_reserved_area_indirectly(tmp_path,capsys):
    intent = request()
    s,r = report(tmp_path,capsys,intent,width=.24)
    trial, = r["assist"]["variants"]
    stage(s,r,trial["id"],tmp_path/"safe")
    safe = tmp_path/"safe"/"board.kicad_pcb"
    access_guard.require(Snapshot(safe),intent)
    # Imitate an editor placing additional fill on the same net. Recheck
    # the realized metal, independently of proposed widths and zone bounds.
    spill = tmp_path/"refilled.kicad_pcb"
    zone = """(zone (net "V") (layer "F.Cu")
      (polygon (pts (xy 3 0)(xy 7 0)(xy 7 .6)(xy 3 .6)))
      (filled_polygon (layer "F.Cu")(pts (xy 3 0)(xy 7 0)(xy 7 .6)(xy 3 .6))))"""
    spill.write_text(safe.read_text().rstrip()[:-1]+zone+")")
    with pytest.raises(ValueError,match="declared antenna A F.Cu copperpour"):
        access_guard.require(Snapshot(spill),intent)
    original = Path(s.board.path)
    spec = tmp_path/"portfolio.json"
    spec.write_text(json.dumps(dict(baseline="input", boards={"input":original.name,"trial":spill.name},
                                    loads={"V":{"A.1":.001,"B.1":-.001}}, intent=intent,pitch_mm=.3)))
    result = load(spec)
    assert result["recommended"]=="input"
    assert any("declared antenna A" in item for item in result["unresolved"]["trial"])
