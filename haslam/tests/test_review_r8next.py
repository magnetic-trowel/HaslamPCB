# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The first step for a human or an agent is small and actionable."""
import json
from pathlib import Path

import pytest

from haslam.review.actions import compact, next_step
from test_review_dc import pad, pcb
from test_review_r8assist import command, fixture, ID


def test_small_current_keeps_resistance_and_units(tmp_path,capsys):
    args=fixture(tmp_path)
    r=command(capsys,args+["--assist","--refine"])
    saved=tmp_path/"full.json"
    saved.write_text(json.dumps(r))
    card=command(capsys,["--report",str(saved),"--next"])
    assert "variants" not in card and "ring" not in json.dumps(card)
    assert card["board_sha256"]==r["board_sha256"]
    assert card["trial"]["id"]==r["assist"]["variants"][0]["id"]
    assert card["largest_exclusive_stroke"]["uuid"]==ID
    stroke=card["largest_exclusive_stroke"]
    assert stroke["isolated_mohm_per_mm"]==pytest.approx(1e3*1.72e-5/(.2*.035),rel=1.e-4)
    assert 0<stroke["exclusive_pct_of_net"]<=100
    assert card["largest_rail"]["path_mohm"]==pytest.approx(card["total_uW"]*1000,rel=1.e-4)
    assert card["total_uW"]==pytest.approx(r["results"]["V"]["loss_W"]*1e6,rel=1.e-5)
    assert "trial" not in command(capsys,[args[0],"--next"])
    r["zone_layers"]=[dict(status="missing", net="GND")]
    assert "trial" not in next_step(r)
    blocked=dict(r,results={"GND":dict(error="missing fill")},checks={
        "loops":{"bypass":dict(error="GND U1.2 to C1.2 missing fill")}},checks_sha256="demo")
    step=next_step(blocked)
    assert step["blocked_count"]==2
    assert step["blocked_measurements"]==[
        dict(section="results",key="GND",error="missing fill"),
        dict(section="loops",key="bypass",error="GND U1.2 to C1.2 missing fill")]
    r["zone_layers"]=[]
    r["results"]["V"]["refinement"]["error"]="no finer solution"
    blocked=next_step(r)
    assert "trial" not in blocked and "problems" in blocked
    assert blocked["blocked_measurements"]==[
        dict(section="results",key="V",mesh="fine",error="no finer solution")]


def test_connectivity_comes_first(tmp_path,capsys):
    path=pcb(tmp_path,pad("A",0)+pad("B",11))
    step=command(capsys,[str(path),"--next"])
    assert step["witness"]["kind"]=="split"
    assert "trial" not in step


def test_largest_stroke_is_distinct_from_the_first_edit(tmp_path,capsys):
    from haslam.review.assist import _identity
    run=command(capsys,fixture(tmp_path)+["--assist","--refine"])
    rail=run["guide"]["nets"]["V"]
    rail["tracks"][0]["trial"]=dict(unavailable="no centered expansion",centered_limit_mm=.2,
                                    blocker={"kind":"fill","net":"GND"})
    def first(edit):
        row=dict(kind="paired",edit=edit)
        row["id"]=_identity(run,run["assist"]["policy"],row)
        run["assist"]["variants"]=[row]
        return next_step(run)["largest_exclusive_stroke"]
    unchanged=first({"tracks":{"elsewhere":.6}})
    assert unchanged["direct_resize_mm"] is None and "refill" not in unchanged
    grew=first({"tracks":{ID:.4}})
    assert grew["direct_resize_mm"]==.4 and grew["refill"]["net"]=="GND"
    assert grew["policy"]==rail["policy"] and grew["refill"]["fixed_fill_limit_mm"]==.2


def test_next_step_obeys_edit_and_mesh_uncertainty(tmp_path, capsys):
    args = fixture(tmp_path)
    checks = tmp_path / "checks.json"
    checks.write_text('{"compact_nets":[]}')
    run = command(capsys, args + ["--checks", str(checks), "--assist", "--refine"])
    assert "trial" in next_step(run)

    def blocked(kind):
        short = compact(run)
        step = next_step(run)
        assert "trial" not in step and step["problems"] == 1
        assert step["witness"]["kind"] == short["findings"][0]["kind"] == kind
        assert "mesh disagreement" in short["next_experiment"]

    fine = run["results"]["V"]["refinement"]
    fine.update(same_mesh=False, denser=False)
    blocked("loaded")
    fine.update(same_mesh=True, denser=True)
    blocked("loaded")
    fine["same_mesh"] = False
    for edit in (dict(loss_direction="unresolved_overlap"), dict(sign_reversal=["delta_V"])):
        run["checks"] = {"edits": {"0": edit}}
        blocked("edits")


parametrize = pytest.mark.parametrize


@parametrize("problem", ["same_mesh", "denser", "reversal"])
def test_before_checks_the_parent_mesh_and_delta_direction(tmp_path, capsys, monkeypatch, problem):
    from haslam.review import __main__ as cli
    args = fixture(tmp_path)
    original = Path(args[0])
    before = tmp_path / "before.kicad_pcb"
    before.write_text(original.read_text().replace("(width 0.2)", "(width 0.4)"))
    inspect = cli.inspect

    def measured(snapshot, *args, **kwargs):
        report = inspect(snapshot, *args, **kwargs)
        if Path(snapshot.board.path) == before:
            fine = report["results"]["V"]["refinement"]
            if problem == "reversal":
                fine["loss_W"] *= 4
            else:
                fine[problem] = problem == "same_mesh"
        return report

    monkeypatch.setattr(cli, "inspect", measured)
    run = command(capsys, args + ["--assist", "--refine", "--before", str(before)])
    change = run["change"]["results"]["V"]
    if problem == "reversal":
        assert change["sign_reversal"] == ["loss_W"]
    else:
        assert change["unresolved"] and "refined" not in change
        assert set(change["unresolved_refinement"]) == {"before"}
    step = next_step(run)
    assert "trial" not in step and step["witness"]["change"] == change


def test_previous_loop_mesh_is_not_hidden_by_a_refined_candidate(tmp_path, capsys):
    args = fixture(tmp_path)
    run = command(capsys, args + ["--assist", "--refine"])
    run["checks_sha256"] = "fixture"
    run["checks"] = {"loops": {"input": dict(mutual_nH=2., refinement=dict(mutual_nH=2.1))}}
    prior = dict(mutual_nH=3., refinement=dict(mutual_nH=3., unrefined_legs=[["drive", "V"]]))
    run["change"] = dict(before_sha256="parent", previous_checks={"loops": {"input": prior}})
    step = next_step(run)
    assert "trial" not in step and step["witness"]["kind"] == "loops"
    reason = step["witness"]["change"]["unresolved_refinement"]["before"]
    assert reason["unrefined_legs"] == [["drive", "V"]]
    prior["refinement"] = dict(mutual_nH=1.8)
    change = next_step(run)["witness"]["change"]
    assert change["sign_reversal"] == ["mutual_nH"]


def test_small_trial_table_marks_compact_nodes_and_whole_board_drop(tmp_path,capsys):
    from haslam.review.assist import _identity
    run=command(capsys,fixture(tmp_path)+["--assist","--refine"])
    assist=run["assist"]
    policy=assist["policy"]
    policy.update(compact_nets=["SW"],compact_declared=True)
    run["guide"]["policy"]=policy
    first=dict(kind="paired",edit={"geometry":{"pours":[{"net":"SW","layer":"F.Cu",
               "ring":[[0,0],[1,0],[0,1]]}]}},nets=["V"],
               estimated_delta_W={"V":-1.e-9},estimated_drop_V={"V":12.e-6},
               estimated_compact_added_mm2={"SW":.25})
    backup=dict(kind="joint",edit={"tracks":{ID:.45}})
    assist["variants"]=[first,backup]
    for row in assist["variants"]:
        row["id"]=_identity(run,policy,row)
    trial=next_step(run)["trial"]
    assert trial["without_compact_additions"]["id"]==backup["id"]
    assert trial["compact_additions"]==["SW"] and trial["estimated_worst_mV"]==.012
    assert trial["estimated_compact_added_mm2"]=={"SW":.25}
    saved=tmp_path/"saved.json"
    saved.write_text(json.dumps(run))
    view=command(capsys,["--report",str(saved),"--variant","all"])
    a,b=view["trials"]
    assert a["estimated_total_uW"]==pytest.approx((run["results"]["V"]["loss_W"]-1.e-9)*1e6,rel=1.e-5)
    assert "estimated_total_uW" not in b and "ring" not in json.dumps(view)


def test_roundoff_cannot_decide_which_strokes_to_grow(tmp_path,capsys):
    import math
    from haslam.review.dc import Snapshot
    from haslam.review.refine import grow
    args=fixture(tmp_path)
    board=Snapshot(Path(args[0]))
    r=command(capsys,args+["--guide","traces"])
    rail=r["results"]["V"]
    cell=rail["attribution"]["F.Cu"]["tracks"][0]
    for watts in (1.e-27,1.e-10,4.5):
        rail["loss_W"]=watts
        cell["exclusive_loss_W"]=math.ulp(watts)/8
        assert not grow(board,r)["alternative"]
        cell["exclusive_loss_W"]=watts/1000
        assert grow(board,r)["alternative"]["tracks"][ID]>.2
