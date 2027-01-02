# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Routed placement, stage a separate copper child, then remeasure it."""
import json
from pathlib import Path

import pytest

from haslam.review import assist, pair, stage
from test_review_r8assist import command
from test_review_r9branch import scene as transitions
from test_review_r14joint import scene


def test_routed_parent_siblings_require_physical_remeasurement(tmp_path, capsys):
    snapshot, report, loads, checks, _, args = scene(tmp_path, capsys)
    path = Path(args[0])
    original = path.read_bytes()
    plan = report["assist"]["followup"]
    assert plan == assist.options(report)["followup"] == assist.preview(report, 1)["followup"]
    assert plan["status"] == "awaiting_saved_child" and plan["recommended"] is None
    assert plan["parent_sha256"] == snapshot.saved.board_sha256
    trials = {v["role"]: v for v in plan["trials"]}
    assert trials["width"]["counts"] == {"resize": 2}
    assert trials["combined"]["counts"]["pours"] > 0 and "vias" in plan["unavailable"]
    assert all(v["nets"] == ["V"] for v in trials.values())
    saved = tmp_path / "assist.json"
    saved.write_text(json.dumps(report))
    for role, trial in trials.items():
        child = tmp_path / role
        receipt = command(capsys, [str(path), "--report", str(saved), "--variant", trial["id"],
                                   "--stage", str(child)])
        assert receipt["parent_sha256"] == plan["parent_sha256"]
        staged = child / "board.kicad_pcb"
        if role == "combined":
            held = pair.review(staged, path, loads, checks=checks, pitch=.5, receipt=receipt)
            assert held["followup"]["status"] == "held" and "fill" in held["holds"]
            continue
        receipt_file = child / "receipt.json"
        receipt_file.write_text(json.dumps(receipt))
        measured = command(capsys, [str(staged), "--before", str(path), "--tradeoffs",
                                     "--receipt", str(receipt_file), "--loads", str(tmp_path / "loads.json"),
                                     "--checks", str(tmp_path / "checks.json"), "--pitch", ".5", "--refine"])
        assert measured["followup"]["status"] == measured["status"] == "screen_only"
        assert measured["followup"]["variant"] == trial["id"] and measured["recommended"] is None
        assert measured["followup"]["saved_child_sha256"] == stage.Snapshot(staged).saved.board_sha256
        before, after = measured["measurements"]["dc_uW"]
        assert before > after
        actual = stage.Snapshot(staged).solve("V", loads["V"], pitch=.25)["loss_W"]
        assert after == pytest.approx(actual * 1.e6, rel=1.e-4)
        mismatch = pair.review(staged, staged, loads, checks=checks, pitch=.5, receipt=receipt)
        assert mismatch["status"] == "held" and "followup" in mismatch["holds"]
        with pytest.raises(ValueError, match="route|copper"):
            pair.review(path, path, loads, checks=checks, pitch=.5, receipt=receipt)
    assert path.read_bytes() == original


def test_relocation_needs_new_routes_and_fresh_ids(tmp_path, capsys):
    snapshot, report, _, _, _, args = scene(tmp_path, capsys)
    path = Path(args[0])
    old = report["assist"]["followup"]
    moved = path.read_text().replace("(at 11 0)", "(at 10 0)")
    path.write_text(moved.replace("(end 11 0)", "(end 10 0)"))
    with pytest.raises(ValueError, match="current board"):
        stage.stage(snapshot, report, old["trials"][0]["id"], tmp_path / "stale")
    assert not (tmp_path / "stale").exists()
    fresh = command(capsys, args)
    after = fresh["assist"]["followup"]
    assert after["parent_sha256"] != old["parent_sha256"]
    assert {v["id"] for v in after["trials"]}.isdisjoint(v["id"] for v in old["trials"])
    key = next(v["id"] for v in after["trials"] if v["role"] == "width")
    receipt = stage.stage(stage.Snapshot(path), fresh, key, tmp_path / "updated")
    assert receipt["parent_sha256"] == after["parent_sha256"]
    routed = stage.Snapshot(tmp_path / "updated" / "board.kicad_pcb").board
    assert max(t.end[0] for t in routed.tracks) == 10
    assert next(fp for fp in routed.footprints if fp.ref == "B").x == 10


def test_charge_request_required_again_for_copper_evidence(tmp_path, capsys):
    snapshot, _, loads, checks, probes, args = scene(tmp_path, capsys)
    report = command(capsys, args + ["--charge", str(tmp_path / "charge.json")])
    plan = report["assist"]["followup"]
    assert "--charge SOURCES" in plan["recheck"]
    key = next(r["id"] for r in plan["trials"] if r["role"] == "width")
    receipt = stage.stage(snapshot, report, key, tmp_path / "out")
    files = [tmp_path / "out" / "board.kicad_pcb", args[0], loads]
    dc = pair.review(*files, checks=checks, pitch=.5, receipt=receipt)
    assert dc["status"] == "held" and "--charge" in dc["holds"]["followup"][0]
    full = pair.review(*files, checks=checks, pitch=.5, receipt=receipt, sources=probes)
    assert "charge" in full and "followup" not in full["holds"]
    assert full["staged"]["charge_request_matched"]


def test_new_routed_transitions_keep_existing_drills_and_locks(tmp_path, capsys):
    snapshot, _, _ = transitions(tmp_path)
    parent = Path(snapshot.board.path)
    loads = tmp_path / "loads.json"
    loads.write_text(json.dumps({"V": {"A.1": 1., "B.1": -1.}}))
    checks = tmp_path / "checks.json"
    checks.write_text(json.dumps({"compact_nets": [], "preserve_nets": ["Z"]}))
    args = [str(parent), "--assist", "--pitch", ".5", "--loads", str(loads), "--checks", str(checks)]
    report = command(capsys, args)
    plan = report["assist"]["followup"]
    with_vias = [v for v in plan["trials"] if v["counts"].get("vias")]
    assert with_vias, plan
    via = with_vias[0]
    receipt = stage.stage(snapshot, report, via["id"], tmp_path / "drills")
    assert receipt["counts"]["vias"] == via["counts"]["vias"]
    child = stage.Snapshot(tmp_path / "drills" / "board.kicad_pcb")
    assert len(child.board.vias) == len(snapshot.board.vias) + via["counts"]["vias"]
    assert "Z" in receipt["protected_nets"] and via["nets"] == ["V"]
    checks.write_text(json.dumps({"compact_nets": [], "preserve_nets": ["Z", "V"]}))
    held = command(capsys, args)["assist"]["followup"]
    assert held["status"] == "held" and not held["trials"] and "recheck" not in held
