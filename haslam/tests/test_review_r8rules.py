# SPDX-License-Identifier: GPL-3.0-or-later
"""Damaged project or custom rules must never grant permission to edit."""
import json

import pytest

from haslam.review.__main__ import main
from haslam.review.dc import Snapshot
from haslam.review.rule_inputs import RuleInputError
from haslam.review.session import Session
from haslam.review.stage import stage
from test_review_r8stage import inputs

PRO = ".kicad_pro"
DRU = ".kicad_dru"
RULE = '(version 1)\n(rule "cap" (constraint track_width (max 0.25mm)))'


def test_project_and_rule_rejections(tmp_path, capsys):
    path, prior, report = inputs(tmp_path)
    loads = tmp_path / "loads.json"
    loads.write_text('{"V":{"A.1":1,"B.1":-1}}')
    cache = Session()
    cache.snapshot(path)
    trial = report["assist"]["variants"][0]["id"]
    for suffix, contents in (
        (PRO, b'{"board":'),
        (PRO, b'{"board":{}, "board":{}}'),
        (PRO, b'null'),
        (PRO, b'{"board":{"design_settings":{"rules":{"min_track_width":true}}}}'),
        (PRO, b'{"board":{"design_settings":{"rules":{"min_track_width":1e400}}}}'),
        (PRO, b'{"net_settings":{"classes":[{"track_width":"nan"}]}}'),
        (PRO, b'{"board":[] }'),
        (PRO, b'{"title":"\xff"}'),
        (DRU, RULE[:-1].encode()),
        (DRU, b'(version 1)\n# \xff\n'),
    ):
        p=path.with_suffix(suffix)
        original=p.read_bytes()
        p.write_bytes(contents)
        with pytest.raises(RuleInputError):
            cache.snapshot(path)
        with pytest.raises(RuleInputError):
            stage(prior, report, trial, tmp_path/"unsafe")
        assert not (tmp_path/"unsafe").exists()
        assert main([str(path),"--assist","--loads",str(loads)])==1
        response=capsys.readouterr()
        block=json.loads(response.out)
        if contents==RULE[:-1].encode():
            assert "line 2" in block["reason"] and not response.err
        assert block["schema"]=="haslam.review.blocked/1" and block["file_type"]==suffix
        assert "trial" not in block and "assist" not in block
        saved=tmp_path/"blocked.json"
        saved.write_text(json.dumps(block))
        assert main(["--report",str(saved),"--next"])==1
        assert json.loads(capsys.readouterr().out)==block
        p.write_bytes(original)
    assert cache.snapshot(path).saved.inputs==prior.saved.inputs


def test_accepted_custom_or_missing_is_different_from_unreadable(tmp_path):
    path, _, _ = inputs(tmp_path)
    path.with_suffix(DRU).write_text(RULE)
    project=path.with_suffix(PRO)
    project.write_text('{"board":{"design_settings":{"rules":{"min_track_width":0.17}}}}',
                       encoding="utf-8-sig")
    s=Snapshot(path)
    assert s.board.rules.custom and s.board.rules.track_min==.17
    unmanaged=tmp_path/"unmanaged.kicad_pcb"
    unmanaged.write_bytes(path.read_bytes())
    assert not Snapshot(unmanaged).board.rules.custom


def test_invalid_rules_on_one_choice_block_comparison_and_stage(tmp_path,capsys):
    path, _, report = inputs(tmp_path)
    saved=tmp_path/"run.json"
    saved.write_text(json.dumps(report))
    child=tmp_path/"child.kicad_pcb"
    child.write_bytes(path.read_bytes())
    child.with_suffix(DRU).write_text(RULE[:-1])
    table=tmp_path/"compare.json"
    table.write_text(json.dumps(dict(baseline="parent",boards={"parent":path.name,"candidate":child.name},
                                     loads={"V":{"A.1":1,"B.1":-1}},pitch_mm=.5)))
    assert main(["--portfolio",str(table),"--next"])==1
    summary=json.loads(capsys.readouterr().out)
    assert summary["file_type"]==DRU and "recommended" not in summary
    path.with_suffix(PRO).write_text('{"board":')
    dest=tmp_path/"unsafe"
    assert main([str(path),"--report",str(saved),"--variant",report["assist"]["variants"][0]["id"],
                 "--stage",str(dest)])==1
    assert json.loads(capsys.readouterr().out)["file_type"]==PRO
    assert not dest.exists()
