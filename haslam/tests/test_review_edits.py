# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import json

import pytest

from haslam.review.dc import Snapshot
from haslam.review.edits import analyze
from test_review_dc import pad, pcb, track


LOADS = {"A.1": 1., "B.1": -1.}
OFFSET = dict(kind="offset", net="V", injection_A=LOADS, width_mm=.6)
VIA = dict(kind="parallel_via", net="V", injection_A=LOADS, spacing_mm=1.)


def test_offset_clear_side_and_replay(tmp_path):
    parts = pad("A", 0)+pad("B", 11)+track(0, 11, .3)+track(2, 9, .2, .42, net="other")
    path = pcb(tmp_path, parts)
    source = path.read_bytes()
    snapshot = Snapshot(path)
    before = snapshot.solve("V", LOADS)
    trial, repeat = analyze(snapshot, [OFFSET, OFFSET])["trials"]
    assert trial == repeat
    assert trial["skipped"] == {"foreign_copper_or_clearance": 1}
    g = trial["geometry"]
    assert g["add_start_mm"] == (0, -.225)
    assert trial["loss_direction"] == "lower_on_both_meshes"
    for pitch, row in ((.125, trial), (.0625, trial["refined"])):
        replay = Snapshot(pcb(tmp_path, parts+track(0, 11, .45, -.225), "edited"))
        assert replay.solve("V", LOADS, pitch=pitch)["loss_W"] == pytest.approx(row["loss_W"])
    assert snapshot.solve("V", LOADS) == before
    assert len(snapshot.board.tracks) == 2
    assert path.read_bytes() == source


def via(x):
    return f'(via (at {x} 0)(size .6)(drill .3)(layers "F.Cu" "B.Cu")(net "V"))'


def test_parallel_via_and_replay(tmp_path):
    parts = pad("A", 0)+pad("B", 11, layer="B.Cu")+track(0, 8, 1)+track(3, 11, 1, layer="B.Cu")+via(5)
    path = pcb(tmp_path, parts)
    snapshot = Snapshot(path)
    source = path.read_bytes()
    thermal = dict(VIA, film={"F.Cu": 500, "B.Cu": 500})
    good, close = analyze(snapshot, [thermal, dict(VIA, spacing_mm=.5)])["trials"]
    assert good["geometry"]["add_xy_mm"] == [6., 0.]
    assert 0 < good["added_via_sections"][0][3] < 1
    assert good["delta_W"] < 0
    replay = Snapshot(pcb(tmp_path, parts+via(6), "edited"))
    solved = replay.solve("V", LOADS, pitch=.0625, film=thermal["film"])
    for k in ("loss_W", "rise_K", "drop_V"):
        assert good["refined"][k] == pytest.approx(solved[k])
    assert "existing_via" in close["skipped"]
    assert "delta_W" not in close
    assert len(snapshot.board.vias) == 1
    assert path.read_bytes() == source


def test_ineligible_edits_and_invalid_requests(tmp_path):
    parts = pad("A", 0)+pad("B", 11, layer="B.Cu")+track(0, 5, .3)+track(5, 11, .3, layer="B.Cu")
    locked = parts.replace("(segment", "(segment (locked yes)")
    snapshot = Snapshot(pcb(tmp_path, locked+via(5)))
    report = analyze(snapshot, [VIA, OFFSET, dict(VIA, wrong=True), dict(OFFSET, width_mm=False)])
    json.dumps(report, allow_nan=False)
    via_trial, offset, typo, invalid = report["trials"]
    assert via_trial["unavailable"] == "locked" and "geometry" not in via_trial
    free = Snapshot(pcb(tmp_path, parts+via(5), "free"))
    assert "missing_outer_contacts" in analyze(free, [VIA])["trials"][0]["skipped"]
    assert "unavailable" in offset and "delta_W" not in offset
    assert "error" in typo and "error" in invalid
    disconnected = Snapshot(pcb(tmp_path, parts, "broken"))
    assert "error" in analyze(disconnected, [VIA])["trials"][0]
