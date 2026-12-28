# SPDX-License-Identifier: GPL-3.0-or-later
import json

import pytest

from haslam.review.session import Session
from haslam.review.__main__ import main
from haslam.review.summary import present
from haslam.physics.incremental import quadratures
from test_review_dc import pcb, pad, track


def test_session_content_and_factor(tmp_path):
    s = Session()
    parts = pad("A", 0)+pad("B", 11)+pad("C", 6)
    path = pcb(tmp_path, parts+track(0, 11))
    a = s.snapshot(path)
    assert a is s.snapshot(path)
    with quadratures() as state:
        a.solve("V", {"A.1": 1, "B.1": -1}, pitch=.119)
        b = a.solve("V", {"A.1": 1, "B.1": -.6, "C.1": -.4}, pitch=.119)
        assert state["hits"] == 1
        pcb(tmp_path, parts+track(0, 11, .3))
        c = s.snapshot(path)
        assert c is not a
        assert c.solve("V", b["injection_A"], pitch=.119)["loss_W"] > b["loss_W"]
        path.with_suffix(".kicad_pro").write_text("{}")
        assert s.snapshot(path) is not c
        assert s.snapshot(path, previous=a.saved) is not s.snapshot(path)


def test_batch_replay_and_section_evidence(tmp_path, capsys):
    parts = pad("A", 0)+pad("B", 11)+track(0, 11)
    path = pcb(tmp_path, parts+track(-1, 12, 1., layer="B.Cu", net="G"))
    before = pcb(tmp_path, parts+track(-1, 6, 1., layer="B.Cu", net="G"), "before")
    initial = path.read_bytes()
    checks = tmp_path/"checks.json"
    checks.write_text(json.dumps(dict(
        returns={"V": dict(reference="G", layers={"F.Cu": "B.Cu"})},
        edits=[dict(kind="offset", net="V", width_mm=.8, injection_A={"A.1": 1, "B.1": -1})])))
    args = [str(path), "--checks", str(checks), "--before", str(before)]
    batch = tmp_path/"batch.json"
    batch.write_text(json.dumps([args, args+["--summary"]]))
    assert main(["--batch", str(batch)]) == 0
    report, summary = map(json.loads, capsys.readouterr().out.splitlines())
    assert path.read_bytes() == initial
    assert summary == present(report)
    line = next(f for f in summary["findings"] if f["kind"] == "returns")
    assert line["change"]["uncovered_mm"] == pytest.approx(-4.5)
    result = present(report, evidence=line["id"])["evidence"]["value"]
    assert result["microstrip"][0]["ideal_ohm"] > 0
    assert report["checks"]["edits"]["0"]["delta_W"] < 0
    assert not main(args)
    assert report == json.loads(capsys.readouterr().out)
    batch.write_text(json.dumps([["--batch", str(batch)]]))
    with pytest.raises(SystemExit):
        main(["--batch", str(batch)])


def test_explicit_footprints_and_preserved_geometry(tmp_path, capsys):
    path = pcb(tmp_path, pad("A",0)+pad("B",11)+track(0,11))
    loads = tmp_path/"loads.json"
    loads.write_text('{"V":{"A.1":1,"B.1":-1}}')
    checks = tmp_path/"checks.json"
    request = dict(parts={"A":dict(lib_id="Terminal", pads={"1":"V"}),
                          "B":dict(lib_id="Wrong", pads={"1":"other"})},
                   preserve_nets=["V"], edits=[dict(net="V",kind="offset",width_mm=.8)])
    checks.write_text(json.dumps(request))
    args = [str(path),"--loads",str(loads),"--probe-width-mm",".7","--checks",str(checks)]
    assert main(args) == 1
    report = json.loads(capsys.readouterr().out)
    assert "error" in report["checks"]["parts"]["B"]
    assert report["checks"]["edits"]["0"]["unavailable"] == "preserve_nets"
    assert report["results"]["V"]["width_probe"]["trials"][0]["unavailable"] == "preserve_nets"
    assert present(report)["findings"][0]["request"] == "B"
    del request["parts"]["B"]
    checks.write_text(json.dumps(request))
    assert main(args) == 0


def test_duplicate_reference(tmp_path):
    from haslam.review.checks import analyze
    path = pcb(tmp_path,pad("A",0)+pad("A",11))
    row = analyze(Session().snapshot(path), {"parts":{"A":{"lib_id":"Terminal"}}}, .125, False)
    assert row["parts"]["A"]["count"] == 2


def test_bound_refill_record(tmp_path, capsys):
    points = "(pts (xy -1 -1)(xy 12 -1)(xy 12 1)(xy -1 1))"
    parts = (pad("A",0)+pad("B",11)+f'(zone (net "V")(layer "F.Cu")(polygon {points})'
             f'(filled_polygon {points}))')
    old = pcb(tmp_path, parts, "old")
    path = pcb(tmp_path, parts+track(0,11))
    args = [str(path),"--before",str(old)]
    main(args)
    baseline = json.loads(capsys.readouterr().out)
    assert baseline["connectivity"]["refill_required"] == ["V"]
    record = tmp_path/"record.json"
    record.write_text(json.dumps(dict(board_sha256=baseline["board_sha256"],
                                      fill_inputs_sha256=baseline["fill_inputs_sha256"],
                                      producer="fixture", refilled=True)))
    args += ["--refill-record",str(record)]
    main(args)
    checked = json.loads(capsys.readouterr().out)
    assert not checked["connectivity"]["refill_required"]
    assert checked["connectivity"]["conditional_nets"] == ["V"]
    path.with_suffix(".kicad_pro").write_text("{}")
    with pytest.raises(SystemExit):
        main(args)
