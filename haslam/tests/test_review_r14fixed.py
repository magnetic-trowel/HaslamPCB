# SPDX-License-Identifier: GPL-3.0-or-later
"""Closed outlines are neither free space nor a solid bounding box."""
import json

from haslam.review import draft, drawing, sketch
from haslam.review.dc import Snapshot
from haslam.review.layout_search import propose
from test_review_r10drawing import TRACE, blank


def rectangle(layer="F.Cu"):
    return ('(gr_rect (start 8 2)(end 12 8)(stroke(width .2)(type default))'
            f'(fill no)(layer "{layer}"))')


def test_art_inventory_fixed_and_moving_contact_agree(tmp_path):
    s=Snapshot(blank(tmp_path,rectangle()))
    region,=sketch.brief(s)["fixed_copper"]["regions"]
    assert region["layer"]=="F.Cu" and region["holes_mm"]==[[8.1,2.1,11.9,7.9]]
    assert region["area_mm2"]<5
    spec=dict(fixed=["J1"],requested={"J2":[12,4,0]})
    assert "route_trials" in propose(s,spec)["reason"]
    report=propose(s,dict(spec,route_trials=True))
    row=report["conflicts"][0]
    assert row["blocker"]==region["key"]
    assert row["feature"]=="pad" and row["actual_mm"]==0 and len(row["nearest_mm"])==2
    inside=dict(spec,route_trials=True,requested={"J2":[10,4,0]})
    permitted=propose(s,inside)
    assert not permitted["conflicts"] and permitted["alternatives"][0]["kind"]=="exact"
    assert json.loads(json.dumps(report,allow_nan=False))==report
    fixed=Snapshot(blank(tmp_path,rectangle().replace("8 2","2 2")))
    invalid=propose(fixed,dict(spec,route_trials=True))
    assert not invalid["alternatives"]
    assert invalid["conflicts"][0]["blocker"]==region["key"]


def test_art_obstructs_traces_on_its_face_and_through_vias(tmp_path):
    for layer in ("F.Cu","B.Cu"):
        s=Snapshot(blank(tmp_path,rectangle(layer)))
        report=drawing.plan(s,dict(traces=[TRACE]),checks={},intent=None)
        assert bool(report["options"])==(layer=="B.Cu")
        blocked=drawing.plan(s,dict(vias=[["P",[8,4],.8,.35]]),checks={},intent=None)
        assert not blocked["options"]
        inside=drawing.plan(s,dict(vias=[["P",[10,4],.8,.35]]),checks={},intent=None)
        assert inside["options"]


def test_offline_draft_preserves_back_art_and_refuses_front_crossing(tmp_path):
    spec=dict(layout=dict(fixed=["J1"],requested={"J2":[18,4,0]}),
              paths=dict(traces=[TRACE,["N","F.Cu",.35,"J1.2","J2.2"]]))
    front=blank(tmp_path,rectangle())
    rejected=draft.compose(front,spec,loads={},checks={},destination=tmp_path/"rejected")
    assert not rejected["staged"] and not (tmp_path/"rejected").exists()
    source=blank(tmp_path,rectangle("B.Cu"))
    original=source.read_bytes()
    dst=tmp_path/"accepted"
    result=draft.compose(source,spec,loads={},checks={},destination=dst)
    assert result["staged"] and draft.compact(result)["fixed_copper"]["regions"]
    after=Snapshot(dst/"board.kicad_pcb")
    assert len(after.board.tracks)==2 and after.saved.artwork==Snapshot(source).saved.artwork
    assert source.read_bytes()==original
