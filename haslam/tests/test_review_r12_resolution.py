# SPDX-License-Identifier: GPL-3.0-or-later
"""A compact repair explanation must not grant permission to edit a held board."""
from types import SimpleNamespace
import json

import pytest
import shapely as sh

from haslam.review.__main__ import main
from haslam.review.dc import Snapshot, pitch_plan
from haslam.review.readback import connection_context, refinement_context
from test_review_dc import pcb, track
from test_review_r12_tie import tie
from test_review_r12probe import BOARD


def test_extra_fill_and_member_pad_remain_different(tmp_path):
    snap=Snapshot(pcb(tmp_path,tie()+track(-2,0,net="A")))
    c=snap.connectivity
    row=connection_context(c)["tie"]
    assert row["ref"]=="JP" and row["pads"]==["1","2"]
    assert row["external"]["net"]=="A"
    assert row["external"]["outside_member_pad_mm2"]>0
    assert any("tie_ref" not in r for r in c["possible_shorts"])
    assert row["hold"]=="joined_conductor_analysis_required"


def test_multiple_real_islands_keep_identity():
    c=dict(split_nets=["DATA","P"],conditional_nets=["P"],
           terminal_groups={"DATA":[["C.1","Z.1"],["Y.2"]],"P":[["A.1"],["C.2","Y.1"]]})
    a,b=connection_context(c)["splits"]
    assert a["separate"]==["Y.2"] and not a["conditional"]
    assert b["separate"]==["A.1"] and b["conditional"]


def test_report_explains_each_resolution_hold():
    problems=[dict(id="a",kind="loaded",net="P",refinement={"same_mesh":True,"nodes":100}),
              dict(id="b",kind="heat",request="board",refinement={"denser":False}),
              dict(id="c",kind="sense",request="tip",refinement={"sign_reversal":True})]
    issues=refinement_context(problems)
    assert issues["repeated_grid"]["observations"][0]["name"]=="P"
    assert issues["no_confirmed_refinement"]["observations"][0]["name"]=="board"
    assert issues["polarity"]["observations"][0]["name"]=="tip"


def test_common_grid_planning_counts_copper_layers_and_honors_geometry():
    def board(x,y,layers):
        return SimpleNamespace(board=SimpleNamespace(outline=[sh.box(-3,-5,x-3,y-5)]),
                               z=list(range(layers)))
    small=board(3,4,2)
    big=board(70,110,4)
    assert pitch_plan(small)["first_mm"]==.125
    a=pitch_plan(small,big,heat=True)
    b=pitch_plan(big,small,heat=True)
    assert a["first_mm"]==b["first_mm"]
    assert b["first_mm"]==2*b["second_mm"]
    assert b["second_mm"]==pytest.approx(b["geometry"][0]["thermal_mm"])
    assert b["first_mm"]>pitch_plan(big)["first_mm"]
    big.board.outline=[]
    with pytest.raises(ValueError,match="outline"):
        pitch_plan(big)


def test_auto_requires_refinement_and_preserves_numeric_pitch(tmp_path,capsys):
    path=tmp_path/"hot.kicad_pcb"
    path.write_text(BOARD)
    with pytest.raises(SystemExit):
        main([str(path),"--pitch","auto"])
    capsys.readouterr()
    for pitch in ("auto","0.31"):
        assert main([str(path),"--pitch",pitch,"--refine"])==0
        row=json.loads(capsys.readouterr().out)
        assert ("pitch_plan" in row)==(pitch=="auto")
