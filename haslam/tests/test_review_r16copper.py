# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A saved routed parent owns every copy. Only re-read copper is compared."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from haslam.review import copper_followup, stage
from haslam.review.__main__ import main
from haslam.review.summary import digest, read_json
from test_review_r8assist import command
from test_review_r9branch import scene as transitions
from test_review_r14joint import scene


def test_stage_all_direct_replayed_separate_and_rechecked(tmp_path, capsys):
    parent, _, loads, checks, probes, args = scene(tmp_path, capsys)
    source = Path(args[0])
    original = source.read_bytes()
    root, replay = tmp_path / "batch", tmp_path / "replay"
    charge = ["--charge", str(tmp_path / "charge.json")]
    plan = command(capsys, args + charge + ["--stage", str(root)])
    assert plan == read_json(root / "batch.json")
    assert plan["status"] == "awaiting_saved_children" and plan["recommended"] is None
    assert plan == command(capsys, [args[0], "--report", str(root / "report.json"),
                                    "--variant", "all", "--stage", str(replay)])
    assert {r["role"] for r in plan["trials"]} == {"width", "combined", "quiet"}
    routes = set()
    for trial in plan["trials"]:
        receipt = read_json(root / trial["receipt"])
        assert digest(receipt) == trial["receipt_sha256"]
        assert receipt["parent_sha256"] == parent.saved.board_sha256
        assert receipt["variant"] == trial["id"] and receipt["charge_request"] == probes
        assert (root / trial["board"]).read_bytes() == (replay / trial["board"]).read_bytes()
        routes.add(digest(receipt["routes"]))
    assert len(routes) == 3
    # The width controls contain no zones. The staged pours are still dry.
    assert main([args[0], "--report", str(root / "batch.json"), "--tradeoffs",
                 *args[1:5], *charge, "--refine"]) == 1
    out = json.loads(capsys.readouterr().out)
    assert "fill" in out["holds"]["combined"]
    assert set(out["comparisons"]) == {"width", "quiet"} and out["recommended"] is None
    assert set(out["lower_loss_and_drop"]) == {"width", "quiet"}
    for role, decision in out["comparisons"].items():
        actual = stage.Snapshot(root / role / "board.kicad_pcb")
        result = out["results"][role]
        assert result["followup"]["saved_child_sha256"] == actual.saved.board_sha256
        assert result["staged"]["inputs_matched"] == ["charge", "checks", "loads"]
        assert "dc_uW" in decision["lower"] and "victim_pF/sense" in decision["charge"]["V"]
        samples = [actual.solve("V", loads["V"], pitch=h)["loss_W"] * 1.e6 for h in (.5, .25, .125)]
        interval = result["measurements"]["dc_uW"][1]
        assert (interval if isinstance(interval, list) else [interval, interval]) == pytest.approx(
            [min(samples), max(samples)], rel=1.e-4)
    assert source.read_bytes() == original


def test_stage_all_drills_have_protected_parent(tmp_path, capsys):
    snapshot, _, _ = transitions(tmp_path)
    root = tmp_path / "batch"
    (tmp_path / "loads.json").write_text(json.dumps({"V": {"A.1": 1., "B.1": -1.}}))
    (tmp_path / "checks.json").write_text(json.dumps({"compact_nets": [], "preserve_nets": ["Z"]}))
    manifest = command(capsys, [str(snapshot.board.path), "--pitch", ".5", "--assist",
                               "--loads", str(tmp_path / "loads.json"), "--checks", str(tmp_path / "checks.json"),
                               "--stage", str(root)])
    trial = next(t for t in manifest["trials"] if t["counts"].get("vias"))
    receipt = read_json(root / trial["receipt"])
    assert "Z" in receipt["protected_nets"]
    assert (len(stage.Snapshot(root / trial["board"]).board.vias)
            == len(snapshot.board.vias) + trial["counts"]["vias"])


def test_verified_siblings_survive_failed_native_or_changed_files(tmp_path, capsys):
    parent, report, loads, checks, _, args = scene(tmp_path, capsys)
    root = tmp_path / "batch"
    copper_followup.stage_all(parent, report, root)
    manifest = root / "batch.json"
    source = Path(args[0])

    def review():
        return copper_followup.review_all(source, manifest, loads, checks=checks)

    failed = dict(violations=[], unconnected_items=[dict(severity="error")],
                  included_severities=["error", "warning"])
    (root / "combined/drc.json").write_text(json.dumps(failed))
    result = review()
    assert result["holds"] == {"combined": {"native": ["native_opens"]}}
    assert set(result["comparisons"]) == {"width"}
    assert not result["native_reports"]["combined"]["verified"]
    child = root / "width/board.kicad_pcb"
    child.write_bytes(source.read_bytes())
    invalid = review()
    assert "width" in invalid["holds"] and not invalid["comparisons"]
    receipt = root / "width/receipt.json"
    receipt.write_text("{}")
    assert "receipt" in review()["holds"]["width"]["reason"]
    source.write_bytes(source.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="unchanged routed parent"):
        review()


def test_batch_cannot_redirect_or_drop_a_trial(tmp_path, capsys):
    parent, report, loads, checks, _, args = scene(tmp_path, capsys)
    root = tmp_path / "batch"
    bad = deepcopy(report)
    bad["assist"]["followup"]["trials"][0]["role"] = "../escape"
    with pytest.raises(ValueError, match="follow-up"):
        copper_followup.stage_all(parent, bad, root)
    bad = deepcopy(report)
    bad["assist"]["followup"]["pitch_mm"] *= 2
    with pytest.raises(ValueError, match="pitch"):
        copper_followup.stage_all(parent, bad, root)
    assert not root.exists() and not (tmp_path / "escape").exists()
    batch = copper_followup.stage_all(parent, report, root)
    with pytest.raises(ValueError, match="empty"):
        copper_followup.stage_all(parent, report, root)
    assert read_json(root / "batch.json") == batch
    for edit in ("drop", "redirect", "repeat"):
        bad = deepcopy(batch)
        if edit == "drop":
            bad["trials"].pop()
        elif edit == "repeat":
            bad["trials"].append(bad["trials"][0])
        else:
            bad["trials"][0]["board"] = "../test.kicad_pcb"
        (root / "batch.json").write_text(json.dumps(bad))
        with pytest.raises(ValueError, match="trial"):
            copper_followup.review_all(args[0], root / "batch.json", loads, checks=checks)
