# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A valid source or a selected numerical axis cannot clear a different constraint."""
from copy import deepcopy
import json

import pytest

from haslam.review import actions, intent
from haslam.review.__main__ import main
from haslam.review.dc import Snapshot
from haslam.review.frontier import compare
from haslam.review.stage import stage
from test_review_r8assist import fixture
from test_review_r8stage import bind


def _json(tmp_path, name, data):
    path = tmp_path / name
    path.write_text(json.dumps(data))
    return str(path)


def _placement(tmp_path, capsys, mode, brief, requested, code):
    board = fixture(tmp_path)[0]
    request = dict(requested={"B":requested}, fixed=["A"])
    if mode == "--settle":
        request["limit"] = 1
    args = [board, "--intent", _json(tmp_path, "intent.json", brief),
            mode, _json(tmp_path, "plan.json", request)]
    assert main(args) == code
    report = json.loads(capsys.readouterr().out)
    assert not report["intent_conflicts"]
    return report


parametrize = pytest.mark.parametrize


@parametrize("mode", ["--plan", "--settle"])
def test_declared_orientation_filters_actual_poses(tmp_path, capsys, mode):
    rule = dict(source="drawing", confidence="declared", angle_deg=360, side="F")
    brief = {"orientation":{"B":rule}}
    report = _placement(tmp_path, capsys, mode, brief, [8, 1, 90], 1)
    result = report["placement"]
    assert result["intent_blocked"] and result["conflicts"][0]["kind"] == "orientation"
    assert not result["alternatives"] and not result["frontier"]
    assert list(result["corrections"]) == ["retained"]
    assert result["baseline"]["retained_correction"]["omitted"] == 1
    if mode == "--plan":
        assert result["projection"]["status"] == "rollback"
        assert not result["projection"]["place"] and result["legal"] == 0
    assert "trial" not in actions.next_step(report)
    assert not actions.compact(report)["placement"]["alternatives"]
    ok = _placement(tmp_path, capsys, mode, brief, [8, 1, 0], 0)
    assert ok["placement"]["alternatives"][0]["place"]["B"] == [8, 1, 0]
    rule["confidence"] = "inferred"
    inferred = _placement(tmp_path, capsys, mode, brief, [8, 1, 90], 0)
    assert inferred["placement"]["alternatives"][0]["place"]["B"] == [8, 1, 90]


@parametrize("mode", ["--plan", "--settle"])
@parametrize("kind", ["antenna", "plug"])
def test_moved_parts_respect_access_face_and_owner(tmp_path, capsys, mode, kind):
    access = dict(kind=kind, ref="A", side="F", source="drawing", confidence="declared",
                  ring=[[7, 1], [9, 1], [9, 3], [7, 3]])
    brief = {"access":[access]}
    report = _placement(tmp_path, capsys, mode, brief, [8, 2, 90], 1)
    rejected = report["placement"]["intent_rejections"][0]
    assert rejected["conflicts"][0]["moved"] == "B"
    assert rejected["conflicts"][0]["kind"] == kind
    if kind == "antenna":
        assert any(c["obstacle"] == "pads" for c in rejected["conflicts"])
    assert "trial" not in actions.next_step(report)
    for ref, side, confidence in [("A", "B", "declared"), ("B", "F", "declared"), ("A", "F", "inferred")]:
        access.update(ref=ref, side=side, confidence=confidence)
        ok = _placement(tmp_path, capsys, mode, brief, [8, 2, 90], 0)
        assert ok["placement"]["alternatives"][0]["place"]["B"] == [8, 2, 90]


def test_keep_surviving_compromise_when_dominating_orientation_rejected(tmp_path):
    board = Snapshot(fixture(tmp_path)[0])
    rule = dict(source="drawing", confidence="declared", side="F", angle_deg=0)
    bad = dict(id="bad", place={"B":[8, 1, 90]}, estimates={"cost":1})
    good = dict(id="good", place={"B":[7, 1, 0]}, estimates={"cost":2})
    raw = dict(request={}, alternatives=[bad], frontier=[good, bad], legal=2)
    joint = dict(request={}, alternatives=[bad, good], frontier=[bad], frontier_axes=["cost"])
    for result in (raw, joint):
        intent.screen_placement(board, {"orientation":{"B":rule}}, result)
        assert result["alternatives"] == result["frontier"] == [good]
        assert "intent_blocked" not in result
        assert result["intent_rejections"][0]["id"] == "bad"


def test_unfilled_other_net_is_not_eligible_even_on_explicit_axes(tmp_path, capsys):
    from pathlib import Path
    source, _, loads, *_ = fixture(tmp_path)
    source = Path(source)
    other = tmp_path / "other.kicad_pcb"
    zone = '(zone (net "OTHER")(layer "F.Cu")(polygon(pts(xy 1 1)(xy 9 1)(xy 9 2)(xy 1 2))))'
    other.write_text(source.read_text().rstrip()[:-1] + zone + ")")
    boards = {"input":source.name, "other":other.name}
    axes = [["results", "V", "loss_W"]]
    manifest = dict(boards=boards, loads=json.loads(Path(loads).read_text()), axes=axes, pitch_mm=.5)
    assert main(["--portfolio", _json(tmp_path, "set.json", manifest)]) == 1
    live = json.loads(capsys.readouterr().out)["ranking"]
    assert "absent fill on OTHER F.Cu" in live["unresolved"]["other"]
    assert not live["retryable"] and list(next(iter(live["groups"].values()))) == ["input"]
    reports = {}
    for name, path in boards.items():
        assert main([str(tmp_path / path), "--loads", loads, "--pitch", ".5", "--refine"]) == 0
        reports[name] = json.loads(capsys.readouterr().out)
    assert compare(reports, axes)["unresolved"] == live["unresolved"]
    del reports["other"]["zone_layers"]
    assert "fill coverage" in compare(reports, axes)["unresolved"]["other"]


def test_failed_parts_cannot_produce_or_stage_an_edit(tmp_path, capsys):
    args = fixture(tmp_path)
    source = Snapshot(args[0])
    edit = {"width":{"V":.4}}
    for expected in ("wrong", "V"):
        parts = {"B":{"pads":{"1":expected}}}
        command = args + ["--checks", _json(tmp_path, "checks.json", {"parts":parts}),
                          "--edit", _json(tmp_path, "edit.json", edit)]
        assert main(command) == int(expected != "V")
        report = json.loads(capsys.readouterr().out)
        if expected != "V":
            assert not report["assist"]["variants"]
            assert "B" in report["assist"]["skipped"]["all"]
            with pytest.raises(ValueError, match="part check for B"):
                stage(source, report, bind(report, edit), tmp_path/"failed")
            assert not (tmp_path/"failed").exists()
            continue
        variant = report["assist"]["variants"][0]["id"]
        assert stage(source, report, variant, tmp_path/"allowed")["counts"]["resize"] == 1
        for mutate in ("strip", "different"):
            stale = deepcopy(report)
            if mutate == "strip":
                del stale["checks"]["parts"]
            else:
                stale["checks"]["parts"]["B"]["expected"]["pads"]["1"] = "other"
            with pytest.raises(ValueError, match="part check"):
                stage(source, stale, variant, tmp_path/"failed")
        assert not (tmp_path/"failed").exists()
