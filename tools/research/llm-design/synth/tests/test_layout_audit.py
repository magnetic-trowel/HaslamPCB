# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit current inputs even when the archived layout passed older checks."""
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

def test_warning_preserves_layout(tmp_path, monkeypatch):
    _check_width_replay(tmp_path, monkeypatch, [])


def test_new_failure_overrides_archived_pass(tmp_path, monkeypatch):
    _check_width_replay(tmp_path, monkeypatch, ["SW"])


def _check_width_replay(tmp_path, monkeypatch, failed):
    path = Path(__file__).parents[1] / "scripts/layout_audit.py"
    spec = importlib.util.spec_from_file_location("layout_audit", path)
    audit = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(audit)
    root = tmp_path / "out"
    root.mkdir()
    netlist = root / "netlist.json"
    netlist.write_text("{}")
    intent = root / "demo.haslam_intent.json"
    intent.write_text("{}")
    (tmp_path / "width_injections.json").write_text("{}")
    (root / "width_injections.json").write_text('{"SW":{"U.1":2,"L.1":-2}}')
    board = tmp_path / "run/demo.kicad_pcb"
    evidence = board.parent / "eval"
    evidence.mkdir(parents=True)
    for suffix in (".kicad_pcb", ".kicad_pro", ".kicad_dru"):
        board.with_suffix(suffix).write_text("original")
    (evidence / "modules.json").write_text("{}")
    (evidence / "width.json").write_text('{"fail":[]}')

    def run(cmd, **kwargs):
        if "drc" in cmd:
            Path(cmd[cmd.index("-o")+1]).write_text('{"violations":[],"unconnected_items":[]}')
        return SimpleNamespace(returncode=0)

    def replay(copy, nl, **kwargs):
        assert Path(copy) != board and Path(copy).read_text() == "original"
        assert Path(nl) == netlist and Path(kwargs["intent"]) == intent
        assert kwargs["injections"] == {"SW":{"U.1":2,"L.1":-2}}
        return dict(fail=failed, warn=["GND"], unresolved_inputs=[], plan_error=None, heat_law="ipc2221")

    monkeypatch.setattr(audit.subprocess, "run", run)
    monkeypatch.setattr(audit, "retained", lambda *args: [])
    monkeypatch.setitem(sys.modules, "haslam.physics.width_check", SimpleNamespace(check=replay))
    result = audit.audit(board, netlist, ["python"])
    assert result["ok"] == (not failed)
    assert result["width"]["warn"] == ["GND"]
    assert json.loads((evidence / "width.json").read_text()) == {"fail":[]}
