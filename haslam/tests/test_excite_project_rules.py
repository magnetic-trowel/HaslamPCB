# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The evaluator refills a board's zones under the board's own design rules (haslam.excite.evaluate.project_rules):
its project beside it, a given one, or the harness's task folder; KiCad's defaults only when there is none, and said."""
from pathlib import Path

import pytest

from haslam.excite import evaluate as EV


def _touch(p, text="{}"):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    return p


def test_the_boards_own_project_is_used_as_it_is(tmp_path):
    b = _touch(tmp_path / "x.kicad_pcb", "(kicad_pcb)")
    _touch(tmp_path / "x.kicad_pro")
    r = EV.project_rules(b)
    assert r["source"] == "board" and r["files"] == [] and r["note"] is None


def test_an_output_beside_its_task_folder_takes_the_tasks_project(tmp_path):
    """pst-m3's run folder: out.kicad_pcb beside <board>/in/board.kicad_pro (what the harness scores it with)."""
    b = _touch(tmp_path / "out.kicad_pcb", "(kicad_pcb)")
    pro = _touch(tmp_path / "canhat" / "in" / "board.kicad_pro")
    dru = _touch(tmp_path / "canhat" / "in" / "board.kicad_dru", "(version 1)")
    r = EV.project_rules(b)
    assert r["source"] == "task" and r["files"] == [pro, dru] and "task folder" in r["note"]
    (tmp_path / "w").mkdir()
    out = Path(EV.with_rules(b, r["files"], tmp_path / "w"))
    assert out.read_text() == "(kicad_pcb)" and out.with_suffix(".kicad_pro").exists() and out.with_suffix(".kicad_dru").exists()


def test_a_given_project_wins_and_a_missing_one_is_said(tmp_path):
    b = _touch(tmp_path / "out.kicad_pcb", "(kicad_pcb)")
    pro = _touch(tmp_path / "proj" / "board.kicad_pro")
    assert EV.project_rules(b, tmp_path / "proj")["files"] == [pro]
    assert EV.project_rules(b, pro)["source"] == "given"
    with pytest.raises(ValueError):
        EV.project_rules(b, tmp_path / "nothing")
    r = EV.project_rules(_touch(tmp_path / "alone" / "out.kicad_pcb", "(kicad_pcb)"))
    assert r["source"] == "defaults" and r["files"] == [] and "KiCad's defaults" in r["note"]


def test_two_task_folders_are_ambiguous(tmp_path):
    b = _touch(tmp_path / "out.kicad_pcb", "(kicad_pcb)")
    _touch(tmp_path / "a" / "in" / "board.kicad_pro")
    _touch(tmp_path / "b" / "in" / "board.kicad_pro")
    r = EV.project_rules(b)
    assert r["source"] == "defaults" and "ambiguous" in r["note"]
