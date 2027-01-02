# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The balanced choice must reprice real edits and preserve prior controls."""
import json
from copy import deepcopy

import pytest

from haslam.review import assist, copper_followup, copper_optimize, copper_overlay, stage
from haslam.review.summary import digest, read_json
from test_review_dc import pad, pcb, track
from test_review_r8assist import EDGE, command


def scene(tmp_path, capsys):
    segments = [(0, 3, .2), (3, 6, .35), (6, 11, .25)]
    wires = "".join(track(a, b, w)[:-1] + f'(uuid "acbd{i:04d}-abcd-1234-abcd-0123456789ab"))'
                    for i, (a, b, w) in enumerate(segments))
    path = pcb(tmp_path, EDGE + pad("A", 0) + pad("B", 11) + wires + pad("R", 2, 2, net="sense"))
    rules = dict(min_track_width=.13, min_clearance=.16, min_copper_edge_clearance=.3)
    path.with_suffix(".kicad_pro").write_text(json.dumps(dict(board=dict(design_settings=dict(rules=rules)))))
    loads = {"V": {"A.1": 1., "B.1": -1.}}
    checks = {"preserve_nets": ["sense"], "compact_nets": []}
    charge = {"sources": [{"net": "V", "victims": ["sense"]}]}
    args = [str(path), "--pitch", ".5", "--assist"]
    for name, value in [("loads", loads), ("checks", checks), ("charge", charge)]:
        doc = tmp_path / (name + ".json")
        doc.write_text(json.dumps(value))
        args.extend(["--" + name, str(doc)])
    return stage.Snapshot(path), loads, checks, charge, command(capsys, args)


def test_single_rail_stage_and_recheck(tmp_path, capsys):
    snapshot, loads, checks, charge, report = scene(tmp_path, capsys)
    item, = [v for v in report["assist"]["variants"] if v["kind"] == "balanced-copper"]
    assert item["allocation_forecast"]["accepted"] and item["estimated_delta_W"]["V"] < 0
    assert item["nets"] == ["V"]
    assert assist.options(report)["copper_choices"]["balanced"]["id"] == item["id"]
    view, _ = copper_overlay.build(snapshot, item["edit"], {"V"})
    changed = view.solve("V", loads["V"], pitch=.5)
    old = report["results"]["V"]
    assert item["estimated_delta_W"]["V"] == pytest.approx(changed["loss_W"] - old["loss_W"])
    assert item["estimated_drop_V"]["V"] == pytest.approx(changed["drop_V"])
    folder = tmp_path / "batch"
    batch = copper_followup.stage_all(snapshot, report, folder)
    assert batch["status"] == "awaiting_saved_children"
    assert {r["role"] for r in batch["trials"]} >= {"balanced", "width", "combined", "quiet"}
    assert batch == copper_followup.stage_all(snapshot, read_json(folder / "report.json"), tmp_path / "repeat")
    reviews = copper_followup.review_all(snapshot.board.path, folder / "batch.json", loads,
                                         checks=checks, sources=charge)
    assert "balanced" in reviews["comparisons"] and reviews["recommended"] is None
    assert "fill" in reviews["holds"]["combined"]
    receipt = read_json(folder / "balanced/receipt.json")
    assert receipt["variant"] == item["id"] and "sense" in receipt["protected_nets"]
    assert digest(receipt["routes"]) != digest(read_json(folder / "width/receipt.json")["routes"])
    changed = deepcopy(report)
    changed["assist"]["variants"][-1]["allocation_forecast"]["profile"] = "another"
    with pytest.raises(ValueError, match="changed trial"):
        assist.options(changed)


def test_preserve_via_feeds_and_land_entries():
    parent = {"geometry": {op: [{"net": "rail"}, {"net": "source"}]
                           for op in ("tracks", "pours", "vias")}}
    widths = {"a": 1., "b": 1.}
    weights = {"a": (.2, 1., 1., True), "b": (.2, 4., .5, False)}
    edits = dict(copper_optimize._requests(parent, widths, weights, {"source"}))
    assert edits["entries"]["tracks"] == {"b": .6}
    assert all(group == [{"net": "rail"}] for group in edits["entries"]["geometry"].values())
    assert edits["traces"] == {"tracks": {"b": .6}}
    assert edits["density"]["tracks"]["a"] == .4
    assert len(parent["geometry"]["vias"]) == 2
