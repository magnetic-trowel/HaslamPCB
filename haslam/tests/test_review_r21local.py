# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Local supply bridges are optional, bounded and reviewed on their own."""
from copy import deepcopy

import pytest
import shapely as sh

from haslam.review import assist, copper_local, stage
from haslam.review.dc import Snapshot
from test_review_r10copper_layers import build, scene


def test_optional_local_bridge_retains_controls_and_stages_separately(tmp_path):
    s = scene(tmp_path)
    req = dict(through_stack=list(s.z),allow_through=["V"])
    prior = build(s,layer_trials=req)
    report = build(s,layer_trials=dict(req,local_rails=["V"]))
    data = report["assist"]
    assert "local" not in assist.options(prior)["copper_choices"]
    assert [v["edit"] for v in data["variants"][:-1]]==[v["edit"] for v in prior["assist"]["variants"]],data["skipped"]
    handle = assist.options(report)["copper_choices"]["local"]
    assert handle["available"] and handle["layer"]=="In2.Cu",handle
    assert handle["added_mm2"]>0 and not handle["plane_displacement_mm2"]
    assert len(handle["landings"])==2
    trial, = [t for t in data["followup"]["trials"] if t["role"]=="local"]
    assert handle["id"]==trial["id"]
    proof = stage.stage(s,report,trial["id"],tmp_path/"copy")
    assert not proof["refilled"]
    board = Snapshot(tmp_path/"copy"/"board.kicad_pcb").board
    assert board.tracks==s.board.tracks
    new, = board.zones
    assert new.layers==["In2.Cu"] and new.net=="V"
    assert new.outline.area<=.25*sh.union_all(board.outline).area
    changed = deepcopy(report)
    changed["checks"]["layer_trials"]["permissions"]["request"]["local_rails"] = []
    with pytest.raises(ValueError,match="permission"):
        stage.stage(s,changed,trial["id"],tmp_path/"bad")
    item = deepcopy(data["variants"][-1])
    item["local_forecast"]["added_mm2"] = 0
    with pytest.raises(ValueError,match="reviewed bridge"):
        copper_local.replay(s,report,dict(policy=data["policy"],trial=item))


def test_local_permissions_fail_closed(tmp_path):
    s = scene(tmp_path)
    for names in ([],["U"],["V","V"]):
        report = build(s,layer_trials=dict(through_stack=list(s.z),allow_through=["V"],local_rails=names))
        handle = assist.options(report)["copper_choices"]["local"]
        assert not handle["available"] and "local supply rails" in handle["reason"]
        assert all(t["role"]!="local" for t in report["assist"]["followup"]["trials"])
