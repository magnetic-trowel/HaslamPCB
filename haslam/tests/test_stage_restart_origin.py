# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import json

from haslam.stage import dispatch


def test_restart_prefers_assembly_clear_board_before_physics(tmp_path, monkeypatch):
    import importlib.util
    from pathlib import Path
    from haslam.board import kicad_file
    from haslam.stage import mechanics
    path = Path(__file__).resolve().parents[2] / "tools/haslamres/restart.py"
    spec = importlib.util.spec_from_file_location("restart_assembly", path)
    restart = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(restart)
    monkeypatch.setattr(restart, "drc", lambda *args: dict(types={}, unconnected=0))
    monkeypatch.setattr(kicad_file, "load", lambda path: path.name)
    monkeypatch.setattr(mechanics, "anchor_parts", lambda original: original)
    monkeypatch.setattr(mechanics, "inspect", lambda b, a: dict(clear=b == "clear" and a == "input"))
    def rank(name, assembly=True):
        return restart.judge(tmp_path / name, tmp_path / "input", {}, 60, assembly=assembly)
    assert rank("clear") < rank("overlap")
    assert rank("clear") == rank("overlap", False)


def test_interrupted_restart_preserves_only_bound_incumbent(tmp_path, monkeypatch):
    import importlib.util
    from pathlib import Path
    from haslam.joint.stages import _checkpoint_stage
    path = Path(__file__).resolve().parents[2] / "tools/haslamres/restart.py"
    spec = importlib.util.spec_from_file_location("restart_checkpoint", path)
    restart = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(restart)
    attempt = tmp_path / "a0"
    attempt.mkdir()
    board = attempt / "board.kicad_pcb"
    board.write_bytes(b"held")
    monkeypatch.setenv("HASLAM_STAGE_CHECKPOINT", str(board))
    stage = dict(summary=dict(chosen={"A": dict(module="held.json")}))
    _checkpoint_stage(attempt / "ordinary.kicad_pcb", stage)
    assert not restart._checkpoint(attempt)
    _checkpoint_stage(board, stage)
    record = restart._checkpoint(attempt)
    snapshot = attempt / record["snapshot"]
    assert snapshot.read_bytes() == board.read_bytes()
    assert list(attempt.glob("*.kicad_pcb")) == [board]
    (attempt / "log").write_text("stopped before final report")
    restart.carry_report(attempt, tmp_path)
    from hashlib import sha256
    assert dispatch.restart_stage(tmp_path) == dict(stage, checkpoint_sha256=sha256(b"held").hexdigest())
    origin = dict(out=board, k=0)
    restart.origin_report(dict(k=1, resumed_from=0), [origin], tmp_path)
    assert json.loads((tmp_path / "report-origin.json").read_text())["stage"] == stage
    fallback = dict(default_flow=dict(delivered="default flow"))
    (attempt / "log").write_text(json.dumps(dict(stage=fallback)))
    assert restart._attempt_report(attempt)["stage"] == fallback
    board.write_bytes(b"changed")
    assert snapshot.read_bytes() == b"held"
    assert not restart._checkpoint(attempt)


def test_restart_keeps_only_the_selected_parent(tmp_path):
    first=tmp_path/"policy1"/"restarts"
    first.mkdir(parents=True)
    second=tmp_path/"policy2"
    second.mkdir()
    choice={"summary":{"chosen":{"cell":{"module":"a.json"}}}}
    (first/"report.json").write_text(json.dumps({"stage":choice}))
    summary=tmp_path/"summary.json"
    summary.write_text(json.dumps(dict(kept=2,second="alt")))
    (tmp_path/"report.json").write_text(json.dumps({"stage":choice}))
    assert not dispatch.restart_stage(tmp_path)
    summary.write_text(json.dumps(dict(kept=2,second="open-alt")))
    assert "hold_error" in dispatch.restart_stage(tmp_path)
    start=second/"best_in.kicad_pcb"
    start.write_bytes(b"board")
    (first.parent/"out.kicad_pcb").write_bytes(b"board")
    assert dispatch.restart_stage(tmp_path)==dict(choice,resume_parent_sha256=dispatch.digest(start))
    (second/"report.json").write_text(json.dumps({"stage":{"thermal_access":{"corridors":4}}}))
    assert dispatch.restart_stage(tmp_path)["thermal_access"]=={"corridors":4}
    start.write_bytes(b"other")
    assert "hold_error" in dispatch.restart_stage(tmp_path)


def test_direct_fallback_has_priority_over_origin(tmp_path):
    (tmp_path/"report-origin.json").write_text(json.dumps({"stage":{"summary":{"held":1}}}))
    assert dispatch.restart_stage(tmp_path)["summary"]["held"]==1
    fallback={"default_flow":{"delivered":"default flow"}}
    (tmp_path/"report.json").write_text(json.dumps({"stage":fallback}))
    assert dispatch.restart_stage(tmp_path)==fallback
