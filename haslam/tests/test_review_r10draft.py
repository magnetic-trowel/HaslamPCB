# SPDX-License-Identifier: GPL-3.0-or-later
"""Live blank-to-copper transactions, no native application in the loop."""
from hashlib import sha256
import json

import pytest

from haslam.review import draft, drawing
from haslam.review.__main__ import main
from haslam.review.dc import Snapshot
from test_review_r10drawing import blank, TRACE, STOP


def recipe():
    return dict(layout=dict(fixed=["J1"],requested={"J2":[16,4,0]}),
                paths=dict(traces=[TRACE,["N","F.Cu",.3,"J1.2","J2.2"]]))


def test_live_copy_has_actual_endpoints_and_full_connectivity(tmp_path,capsys):
    start = blank(tmp_path)
    original = start.read_bytes()
    spec = tmp_path/"spec.json"
    spec.write_text(json.dumps(recipe()))
    out = tmp_path/"out"
    def call(*args):
        assert main([str(start),"--draft",str(spec),*args])==0
        return json.loads(capsys.readouterr().out)
    report = call()
    assert report["ready"] and not report["staged"]
    assert report["place"]=={"J2":[16,4,0]}
    assert report["variant"]=="exact" and report["changes"]==[]
    receipt = call("--stage",str(out))
    board = Snapshot(out/"board.kicad_pcb")
    assert board.saved.board_sha256==report["board_sha256"]==receipt["board_sha256"]
    assert receipt["parent_sha256"]==sha256(original).hexdigest()
    assert receipt["staged"] and receipt["refilled"] is False
    assert call("--next")["ready"]
    assert board.connectivity["split_nets"]==board.connectivity["possible_shorts"]==[]
    assert max(t.end[0] for t in board.board.tracks)==16
    from haslam.review import realization
    assert receipt["routes"]==realization.require(board.board,draft.compact(receipt)["routes"])
    with pytest.raises(ValueError,match="saved route differs"):
        realization.require(Snapshot(start).board,receipt["routes"])
    assert start.read_bytes()==original
    with pytest.raises(SystemExit):
        call("--stage",str(out))


def test_explicit_priorities_and_open_witness(tmp_path):
    d = recipe()
    start = blank(tmp_path)
    blocked = tmp_path/"out"
    def submit():
        return draft.compose(start,d,loads={},checks={},destination=blocked)
    d["paths"]["traces"].pop()
    issue = submit()
    assert issue["ready"] is False and not blocked.exists()
    assert issue["connectivity"]["split_without_plane"]==["N"]
    assert draft.compact(issue)["split"]=={"net":"N","terminals":[["J1.2"],["J2.2"]]}
    d = recipe()
    d["variant"]="made-up"
    assert not submit()["ready"] and not blocked.exists()
    del d["variant"]
    d["layout"]["requested"]["J1"]=[0,0,0]
    with pytest.raises(ValueError,match="movable"):
        submit()
    d = recipe()
    d["layout"]["requested"]["J2"]=[2,4,0]
    result = submit()
    assert not result["ready"] and not blocked.exists()
    assert "conflicts" in result


def test_path_and_sensitivity_permissions(tmp_path):
    start = blank(tmp_path,STOP)
    d = recipe()
    d["layout"]["fixed"].append("K1")
    d["paths"]["traces"][1] = ["N","F.Cu",.3,"J1.2",[3,9],[15,9],"J2.2"]
    result = draft.compose(start,d,loads={},checks={})
    assert not result["ready"] and result["initial"]["conflict_count"]
    d["paths"]["steer"]=["P"]
    with pytest.raises(ValueError,match="route_sensitive"):
        draft.compose(start,d,loads={},checks=dict(preserve_nets=["P"]))
    result = draft.compose(start,d,loads={},checks={})
    assert result["ready"] and result["changes"]
    assert result["variant"]!="exact"


def test_cannot_replace_project_during_drawing(tmp_path,monkeypatch):
    start = blank(tmp_path)
    f = start.with_suffix(".kicad_pro")
    old = drawing._compose
    def race(*args):
        data = old(*args)
        f.write_text("{}")
        return data
    monkeypatch.setattr(drawing,"_compose",race)
    dest = tmp_path/"staged"
    with pytest.raises(ValueError,match="source changed"):
        draft.compose(start,recipe(),loads={},checks={},destination=dest)
    assert not dest.exists()


def test_cannot_bridge_two_top_pads_with_a_back_plane_alone(tmp_path):
    start = blank(tmp_path)
    d = recipe()
    d["paths"]["traces"].pop()
    d["paths"]["pours"] = [["N","B.Cu",[[1,1],[19,1],[19,11],[1,11]]]]
    dest = tmp_path/"out"
    r = draft.compose(start,d,loads={},checks={},destination=dest)
    assert not r["ready"] and not dest.exists()
    assert draft.compact(r)["connectivity"]["plane_access"]["unreachable"][0]["net"]=="N"
    d["paths"]["pours"][0][1] = "F.Cu"
    r = draft.compose(start,d,loads={},checks={},destination=dest)
    assert r["ready"] and r["refilled"] is False
    assert r["connectivity"]["pending_plane_nets"]==["N"]
