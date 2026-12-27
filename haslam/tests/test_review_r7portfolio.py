# SPDX-License-Identifier: GPL-3.0-or-later
import copy
import hashlib
import json
import sqlite3

import pytest

from haslam.review.__main__ import inspect, main
from haslam.review.archive import Archive
from haslam.review.portfolio import replay
from test_review_dc import pcb, pad, track


def test_parent_and_rollback(tmp_path):
    src = tmp_path/"base.kicad_pcb"
    src.write_bytes(b"first")
    src.with_suffix(".kicad_pro").write_bytes(b"rules")
    arc = Archive(tmp_path/"journal.db", {"load":"a"})
    arc.save("base", src, evidence=dict(board_sha256=hashlib.sha256(src.read_bytes()).hexdigest(), violations=[]))
    branch = tmp_path/"b"/"branch.kicad_pcb"
    arc.checkout("base", branch)
    branch.write_bytes(b"second")
    report = {"board_sha256":hashlib.sha256(branch.read_bytes()).hexdigest(),
              "violations":[{"net":"return", "at":[1,2]}]}
    changed = arc.save("changed", branch, parent="base", evidence=report)
    assert changed["added"] == report["violations"]
    arc.failed("changed", {}, "new clearance violation")
    with pytest.raises(sqlite3.IntegrityError):
        arc.save("changed", src, parent="base")
    with pytest.raises(ValueError):
        arc.save("forged", src, parent="base", evidence=report)
    branch.with_suffix(".kicad_pro").write_bytes(b"different")
    with pytest.raises(ValueError):
        arc.save("rules", branch, parent="changed")
    arc.close()
    with pytest.raises(ValueError):
        Archive(tmp_path/"journal.db", {"load":"b"})
    arc = Archive(tmp_path/"journal.db", {"load":"a"})
    for key, value in [("base",b"first"), ("changed",b"second")]:
        out = tmp_path/key/"out.kicad_pcb"
        arc.checkout(key,out)
        assert out.read_bytes()==value and out.with_suffix(".kicad_pro").read_bytes()==b"rules"
        with pytest.raises(FileExistsError):
            arc.checkout(key,out)
    arc.close()


def test_conservative_replay(tmp_path):
    src = pcb(tmp_path, pad("A",0)+pad("B",10)+track(0,10))
    template = inspect(src, {"V":{"A.1":1,"B.1":-1}}, refine=True)
    axes = [["results","V","loss_W"]]
    def measure(k, h):
        r = copy.deepcopy(template)
        row = r["results"]["V"]
        row.update(loss_W=1 if k=="a" else 3, pitch_mm=h)
        row["refinement"].update(nodes=row["nodes"]+(h>.125), pitch_mm=h/2,
                                 loss_W=5 if h==.125 and k=="a" else row["loss_W"])
        return r
    result = replay(["a","b"], measure, axes)
    assert len(result["history"])==2
    assert next(iter(result["choices"].values()))["retained"]==["a","b"]
    assert next(iter(result["ranking"]["groups"].values()))["a"]["ranges"]==[[1,5]]
    for field in ("board_sha256", "preserved_sha256"):
        def changed(k,h):
            return {**measure(k,h), field:str(h)}
        with pytest.raises(ValueError, match="changed geometry"):
            replay(["a","b"],changed,axes)
    def missing(k,h):
        r = measure(k,h)
        if k=="a" and h==.125:
            del r["results"]["V"]["refinement"]
        return r
    assert "a" in replay(["a","b"], missing, axes)["ranking"]["unresolved"]


def test_portfolio_cli(tmp_path,capsys):
    src = pcb(tmp_path,pad("A",0)+pad("B",11)+track(0,11))
    data = dict(boards={"left":src.name,"right":src.name}, loads={"V":{"A.1":1,"B.1":-1}},
                axes=[["results","V","loss_W"]])
    path = tmp_path/"portfolio.json"
    path.write_text(json.dumps(data))
    assert main(["--portfolio",str(path)])==0
    info = json.loads(capsys.readouterr().out)
    assert next(iter(info["choices"].values()))["retained"]==["left","right"]


def test_checkout_interrupted_and_unknown_baseline(tmp_path, monkeypatch):
    from pathlib import Path
    arc = Archive(tmp_path/"board.db", {})
    src = tmp_path/"src.kicad_pcb"
    src.write_bytes(b"first")
    src.with_suffix(".kicad_pro").write_bytes(b"rules")
    arc.save("base", src)
    target = tmp_path/"copy.kicad_pcb"
    original = Path.open

    def fail_board(path, mode="r", *args, **kwargs):
        if path == target and mode == "xb":
            assert target.with_suffix(".kicad_pro").exists()
            raise OSError("interrupted")
        return original(path, mode, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "open", fail_board)
        with pytest.raises(OSError, match="interrupted"):
            arc.checkout("base", target)
    assert not target.exists() and not target.with_suffix(".kicad_pro").exists()
    arc.checkout("base", target)
    assert arc.matches("base", target)
    target.write_bytes(b"second")
    assert not arc.matches("base", target)
    evidence = dict(board_sha256=hashlib.sha256(target.read_bytes()).hexdigest(), violations=["fault"])
    result = arc.save("second", target, parent="base", evidence=evidence)
    assert result["added"] is None and result["cleared"] is None
    assert arc.matches("second", target)
    target.with_suffix(".kicad_dru").write_bytes(b"extra")
    assert not arc.matches("second", target)
    arc.close()


def test_axis_order_does_not_hide_failed_refinement(tmp_path):
    from haslam.review.frontier import compare
    path = pcb(tmp_path, pad("A",0)+pad("B",11)+track(0,11))
    template = inspect(path, {"V":{"A.1":1,"B.1":-1}}, refine=True)
    axes = [["results","V","loss_W"],["results","V","drop_V"]]

    def measure(key, pitch):
        result = copy.deepcopy(template)
        row = result["results"]["V"]
        row["pitch_mm"] = pitch
        fine = row["refinement"]
        fine["pitch_mm"] = pitch/2
        if pitch == .125:
            fine["nodes"] = row["nodes"]
            if key == "A":
                del fine["drop_V"]
        return result

    for order in (axes, axes[::-1]):
        result = replay(["A","B"], measure, order)
        assert len(result["history"]) == 2
        assert set(result["ranking"]["unresolved"]) == {"A"}
        assert next(iter(result["choices"].values()))["retained"] == ["B"]
    failed = copy.deepcopy(template)
    failed["results"]["G"] = {"error":"failed"}
    assert "A" in compare({"A":failed, "B":template}, axes)["unresolved"]
    with pytest.raises(ValueError, match="pitch"):
        replay(["A","B"], lambda key, pitch: template, axes, pitch=.25)


def test_design_identity_is_pose_independent(tmp_path):
    from haslam.review.frontier import compare
    from test_review_neutral import fixture
    source = fixture()
    path = tmp_path/"board.json"

    def report(spec):
        path.write_text(json.dumps(spec))
        return inspect(path, {"V":{"J1.1":1,"J2.1":-1}}, refine=True)

    first = report(source)
    moved = copy.deepcopy(source)
    moved["pads"][1]["at"][0] = moved["tracks"][0]["end"][0] = 12
    other = report(moved)
    stack = copy.deepcopy(source)
    stack["dielectrics"][0]["gap_mm"] = .57
    different = report(stack)
    assert first["design_sha256"] == other["design_sha256"] != different["design_sha256"]
    axes = [["results","V","loss_W"]]
    # The neutral fixture locks its track. Moving its endpoint changes protected
    # geometry even though the underlying design is still the same.
    assert first["preserved_sha256"] != other["preserved_sha256"]
    assert len(compare({"one":first, "two":other}, axes)["groups"]) == 2
    for spec in (source, moved, stack):
        spec["tracks"][0]["locked"] = False
    ranks = compare({"one":report(source), "two":report(moved), "three":report(stack)}, axes)
    assert sorted(map(len, ranks["groups"].values())) == [1,2]
    key = first["design_sha256"]
    for value in ("1k","10k"):
        source["components"] = [dict(ref="J1", at=[0,0], angle_deg=0, side="F", value=value)]
        updated = report(source)["design_sha256"]
        assert key != updated
        key = updated


def test_signed_trace(tmp_path):
    from test_review_loops import branch, rect
    from haslam.review.dc import Snapshot
    from haslam.review.loops import analyze
    board = Snapshot(pcb(tmp_path, branch("P",0)+branch("G",3)+branch("S",6)))
    report = inspect(board, {})
    report["checks"] = dict(loops=analyze(board, dict(common=dict(
        drive=rect("P","G"), receiver=rect("S","G"), current_A=-2)), refine=True))
    result = replay(["A","B"], lambda key,h: report, [["loops","common","shared_V"]], attempts=1)
    coarse, fine = result["history"][0]["trace"]["A"]["samples"][0]
    assert coarse["value"] < 0 and fine["value"] < 0
    assert coarse["drive_nodes"]["P"] > 0 and fine["receiver_nodes"]["G"] > 0
    assert fine["pitch_mm"] == .0625


def test_cli_strict_inputs_and_summary(tmp_path, capsys):
    board = pcb(tmp_path, pad("A",0)+pad("B",11)+track(0,11))
    path = tmp_path/"invalid.json"
    path.write_text('{"V":{"A.1":1,"A.1":3,"B.1":-3}}')
    for option in ("--loads", "--checks", "--film", "--plan", "--refill-record", "--intent"):
        with pytest.raises(SystemExit):
            main([str(board), option, str(path)])
        assert "duplicate JSON field" in capsys.readouterr().err
    path.write_text('{"V":{"A.1":1,"B.1":-1}}')
    intent = tmp_path/"intent.json"
    intent.write_text(json.dumps(dict(orientation={"A":dict(
        side="F", angle_deg=90, confidence="declared", source="part drawing")})))
    args = [str(board),"--loads",str(path),"--intent",str(intent),"--summary"]
    with pytest.raises(SystemExit):
        main(args+["--copper-limit","2"])
    with pytest.raises(SystemExit):
        main(args+["--copper","--copper-limit","0"])
    main(args+["--copper","--copper-limit","1"])
    summary = json.loads(capsys.readouterr().out)
    assert summary["inspect"]["conflicts_count"] == 1
    assert summary["copper"]["limit"] == 1 and summary["copper"]["measured"] <= 1
    assert "preflight" in summary["next_experiment"]
