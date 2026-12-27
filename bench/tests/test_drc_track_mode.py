# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import json

from haslambench import score, tools


def test_legacy_and_current_inherited_reports_stay_separate(tmp_path, monkeypatch):
    board = tmp_path / "board.kicad_pcb"
    old = dict(violations=[{}])
    new = dict(violations=[{}, {}], track_check=tools.TRACK_CHECK)
    saved = tmp_path / "drc.json"
    strict = tmp_path / "drc-strict.json"
    saved.write_text(json.dumps(old))
    strict.write_text(json.dumps(old))
    calls = []
    def measure(*args):
        calls.append(args)
        return new
    monkeypatch.setattr(tools, "run_drc", measure)
    monkeypatch.setattr(score, "_strict_report", measure)
    assert score._report_beside(board, tmp_path, "input") == new
    assert score._strict_input_report(board, tmp_path) == new
    assert json.loads(saved.read_text()) == old
    saved.write_text(json.dumps(new))
    assert score._report_beside(board, tmp_path, "input") == new
    assert score._strict_input_report(board, tmp_path) == new
    assert len(calls) == 2
