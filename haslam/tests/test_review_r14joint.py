# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Probe-bound copper alternatives must be distinct, replayable and optional."""
from copy import deepcopy
import json

import pytest

from haslam.review import assist, copper_overlay, pair, realization, stage
from haslam.review.summary import digest
from test_review_dc import pad, pcb, track
from test_review_r8assist import EDGE, command


def scene(tmp_path, capsys):
    copper = "".join(track(a, b, .2)[:-1] + f'(uuid "abcd{i:04d}-abcd-1234-bcde-0123456789ab"))'
                     for i, (a, b) in enumerate(((0, 5), (5, 11))))
    body = EDGE + pad("A", 0) + pad("B", 11) + copper + pad("S", 2, 2, net="sense")
    path = pcb(tmp_path, body)
    rules = dict(min_track_width=.13, min_clearance=.16, min_copper_edge_clearance=.3)
    path.with_suffix(".kicad_pro").write_text(json.dumps(dict(board=dict(design_settings=dict(rules=rules)))))
    loads = {"V": {"A.1": 1., "B.1": -1.}}
    checks = {"preserve_nets": ["sense"], "compact_nets": []}
    probes = {"sources": [{"net": "V", "victims": ["sense"]}]}
    for k, v in (("checks", checks), ("loads", loads), ("charge", probes)):
        (tmp_path / (k + ".json")).write_text(json.dumps(v))
    args = [str(path), "--loads", str(tmp_path / "loads.json"), "--checks", str(tmp_path / "checks.json"),
            "--assist", "--pitch", ".5"]
    report = command(capsys, args)
    return stage.Snapshot(path), report, loads, checks, probes, args


def test_envelopes_retain_controls_and_reprice_each_edit(tmp_path, capsys):
    s, r, loads, checks, probes, args = scene(tmp_path, capsys)
    baseline = assist.options(r)["independent_offers"]
    expected = {k: assist.expand(r, v)["trial"]["edit"] for k, v in baseline.items()}
    r = command(capsys, args + ["--charge", str(tmp_path / "charge.json")])
    assert r["assist"]["policy"]["charge_sha256"] == digest(probes)
    screen = tmp_path / "screen.json"
    screen.write_text(json.dumps(r))
    offered = assist.options(r)["independent_offers"]
    assert {"joint", "quiet"} <= offered.keys(), r["assist"]["skipped"]
    small = assist.preview(r, limit=1)
    assert not small["alternatives"]
    choices = small["copper_choices"]["coupling"]
    assert choices["available"]
    assert {k: v["id"] for k, v in choices["profiles"].items()} == {
        k: offered[k] for k in ("joint", "quiet")}
    for k, copper in expected.items():
        assert assist.expand(r, offered[k])["trial"]["edit"] == copper
    area = {}
    for name in ("quiet", "joint"):
        q = assist.expand(r, offered[name])["trial"]
        receiver, = q["coupling_forecast"]["receivers"]
        assert receiver["victim"] == "sense"
        area[name] = receiver["added_mm2"]
        view, _ = copper_overlay.build(s, q["edit"], {"V"})
        delta = view.solve("V", loads["V"], pitch=.5)["loss_W"] - r["results"]["V"]["loss_W"]
        assert delta == pytest.approx(q["estimated_delta_W"]["V"])
        receipt = command(capsys, [args[0], "--report", str(screen), "--variant", offered[name],
                                   "--stage", str(tmp_path / name)])
        assert receipt["context"]["required"]["charge"] == digest(probes)
        assert receipt["charge_request"] == probes
        actual = stage.Snapshot(tmp_path / name / "board.kicad_pcb").board
        params = dict(loads=loads, checks=checks, intent=None, film=None)
        verified = realization.verify(actual, receipt, **params)
        assert verified["staged_charge_sha256"] == digest(probes)
        assert not verified["charge_request_matched"] and "charge" not in verified["inputs_matched"]
        assert realization.verify(actual, receipt, **params, charge=probes)["charge_request_matched"]
        wrong = {"sources": [{"net": "V"}]}
        with pytest.raises(ValueError, match="--charge"):
            realization.verify(actual, receipt, **params, charge=wrong)
        with pytest.raises(ValueError, match="--charge"):
            pair.review(tmp_path / name / "board.kicad_pcb", tmp_path / "test.kicad_pcb",
                        loads, checks=checks, sources=wrong, receipt=receipt)
        altered = dict(receipt, charge_request=wrong)
        with pytest.raises(ValueError, match="changed staged charge"):
            realization.verify(actual, altered, **params)
        manifest = dict(boards={"input": "test.kicad_pcb", "child": name+"/board.kicad_pcb"},
                        baseline="input", routes={"child": receipt}, loads=loads, checks=checks, pitch_mm=.5)
        file = tmp_path / "portfolio.json"
        file.write_text(json.dumps(manifest))
        with pytest.raises(ValueError, match="--charge"):
            pair.alternatives(file, wrong)
    assert 0 < area["quiet"] < area["joint"]
    for change in ("charge", "policy", "checks"):
        altered = deepcopy(r)
        if change == "charge":
            altered["assist"]["charge_request"]["sources"][0]["victims"] = []
        elif change == "policy":
            del altered["assist"]["policy"]["charge_sha256"]
        else:
            altered["checks_sha256"] = digest({})
        with pytest.raises(ValueError):
            assist.options(altered)
        with pytest.raises(ValueError):
            stage.stage(s, altered, offered["joint"], tmp_path / change)


def test_no_inferred_victim_or_unspecified_roles(tmp_path, capsys):
    s, r, loads, checks, probes, args = scene(tmp_path, capsys)
    policy = assist.intent(s, loads, checks)
    with pytest.raises(ValueError, match="unknown charge"):
        assist.build(s, r, loads, policy, pitch=.5, charge={"sources": [{"net": "missing"}]})
    bare = dict(r, checks_sha256=digest({}))
    with pytest.raises(ValueError, match="checks"):
        assist.build(s, bare, loads, assist.intent(s, loads, {}), pitch=.5, charge=probes)
    r["assist"] = assist.build(s, r, loads, policy, pitch=.5, charge={"sources": [{"net": "V"}]})
    assert "joint" not in assist.options(r)["independent_offers"]
    assert not assist.options(r)["copper_choices"]["coupling"]["available"]
    assert "victim" in r["assist"]["skipped"]["exposure-width"]
