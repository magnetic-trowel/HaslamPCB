# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A lookup of the route plan that fails says so in the report (settings.notice), and the output board is replaced
whole: a run stopped in the middle of the write leaves the board that was there."""
import os

import pytest

import critical_fixtures as F
from haslam import settings
from haslam.route import bridge, finish, repair
from haslam.route import constraints as CN


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.setattr(settings, "_NOTICES", {})


def _boom(*a, **k):
    raise ValueError("broken netlist")


CU = ["F.Cu", "B.Cu"]


@pytest.mark.parametrize("target,call,empty", [
    ("haslam.excite.dc.planned_injections", lambda b: CN.current_widths(b, dict(width_current_margin=1.0), CU), {}),
    ("haslam.board.kicad_file.load", lambda b: CN.current_widths(b, dict(width_current_margin=1.0), CU), {}),
    ("haslam.circuit.brief.build", lambda b: CN.drop_targets(b, dict(width_drop=1), CU), ({}, {}, [])),
    ("haslam.circuit.brief.build", lambda b: CN.role_nets(b, dict(width_role_floor=1.0)), {})])
def test_a_failed_lookup_keeps_the_class_widths_and_says_so(tmp_path, monkeypatch, target, call, empty):
    board = F.write_board(tmp_path)
    monkeypatch.setattr(target, _boom)
    assert call(board) == empty
    (n,) = settings.notices()
    assert n["code"] == "current_widths_unknown" and n["severity"] == "warn" and "broken netlist" in n["message"]


def test_a_working_lookup_says_nothing(tmp_path):
    board = F.write_board(tmp_path)
    CN.current_widths(board, dict(width_current_margin=1.0), CU)
    CN.drop_targets(board, dict(width_drop=1), CU)
    CN.role_nets(board, dict(width_role_floor=1.0))
    assert settings.notices() == []


def test_finish_replaces_the_board_whole(tmp_path, monkeypatch):
    out = tmp_path / "out.kicad_pcb"
    out.write_text("the routed board")

    def run(_inp, dst, **_k):
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text("the finished board")
        return dict(kept=True)
    monkeypatch.setattr(finish, "run", run)
    real = os.replace

    def killed(src, dst):           # stopped after the copy, before the rename
        raise KeyboardInterrupt
    monkeypatch.setattr(os, "replace", killed)
    with pytest.raises(KeyboardInterrupt):
        bridge.finish_hook(out, out, tmp_path / "wd", (), 10, log=lambda *_: None)
    assert out.read_text() == "the routed board"
    monkeypatch.setattr(os, "replace", real)
    bridge.finish_hook(out, out, tmp_path / "wd", (), 10, log=lambda *_: None)
    assert out.read_text() == "the finished board"


def test_no_stage_copies_onto_the_output_in_place():
    import inspect
    for m in (bridge, repair):
        assert "copy2(cand, output_path)" not in inspect.getsource(m)
        assert ", output_path)" not in "".join(l for l in inspect.getsource(m).splitlines() if "shutil.copy" in l)


def test_a_failed_diagnosis_is_a_hazard(tmp_path, monkeypatch):
    monkeypatch.setattr(bridge.drc, "stage_board", _boom)
    rep = bridge.diagnose(tmp_path / "b", tmp_path / "b", tmp_path / "b", {}, None, {}, {}, tmp_path, None,
                          log=lambda *_: None)
    assert rep["hazards"][0]["code"] == "diagnosis_failed" and "broken netlist" in rep["hazards"][0]["message"]
