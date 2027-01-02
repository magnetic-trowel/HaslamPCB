# SPDX-License-Identifier: GPL-3.0-or-later
from copy import deepcopy

import pytest

from haslam.review import stage
from haslam.review.dc import Snapshot
from test_review_r10copper_layers import scene, build


def test_opt_in_free_sheet_preserves_ordinary_routes(tmp_path):
    s=scene(tmp_path)
    req=dict(through_stack=list(s.z),allow_through=["V"])
    original=build(s,layer_trials=req)
    report=build(s,layer_trials=dict(req,inner_rails=["V"]))
    assert all(v["kind"]!="inner-supply" for v in original["assist"]["variants"])
    menu=report["assist"]["variants"]
    assert [v["edit"] for v in menu[:-1]]==[v["edit"] for v in original["assist"]["variants"]]
    assert menu[-1]["kind"]=="inner-supply",report["assist"]["skipped"]
    assert menu[-1]["layer"]=="In2.Cu"
    assert any(t["role"]=="plane" for t in report["assist"]["followup"]["trials"])
    receipt=stage.stage(s,report,menu[-1]["id"],tmp_path/"staged")
    assert not receipt["refilled"]
    board=Snapshot(tmp_path/"staged"/"board.kicad_pcb").board
    assert len(board.tracks)==len(s.board.tracks)
    assert any(z.net=="V" and "In2.Cu" in z.layers for z in board.zones)
    changed=deepcopy(report)
    changed["checks"]["layer_trials"]["permissions"]["request"]["inner_rails"]=[]
    with pytest.raises(ValueError):
        stage.stage(s,changed,menu[-1]["id"],tmp_path/"bad")
