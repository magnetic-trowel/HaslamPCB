# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""KiCad thermal identity survives a changed pose and reordered DRC rows."""
import json

from haslam.stage import legal


def thermal(pad, *, zone="ground", layer="F.Cu", x=2.0, spokes=1):
    return dict(type="starved_thermal", severity="error",
                description=f"Thermal relief connection to zone incomplete (layer {layer}; "
                            f"zone min spoke count 2; actual {spokes})",
                items=[dict(description=f"Zone [GND] on {layer}", uuid=zone),
                       dict(description=f"Pad 2 [GND] of {pad} on {layer}", uuid=pad, pos=dict(x=x, y=1.0))])


def compare(before, after):
    return legal.compare(dict(violations=after), dict(violations=before))


def test_one_new_thermal_targets_only_affected_pad():
    old = [thermal(f"U{i}") for i in range(1, 8)]
    current = [thermal(f"U{i}", x=3, spokes=0) for i in range(7, 0, -1)]
    for v in current:
        v["items"].reverse()
    verdict = compare(old, [thermal("U201"), *current])
    assert not verdict["ok"] and verdict["new_errors"] == {"starved_thermal": 1}
    assert [v["items"][1]["uuid"] for v in verdict["errors"]] == ["U201"]
    delta = verdict["thermal_delta"]
    assert delta["persistent"] == 7 and not delta["resolved"]
    assert json.loads(json.dumps(delta))["introduced"][0]["items"][1]["pos"] == [2.0, 1.0]


def test_thermal_replacement_is_visible_even_when_type_count_is_flat():
    old = [thermal("U1"), thermal("U2"), thermal("U3")]
    current = [thermal("U1", zone="other"), thermal("U2", layer="B.Cu"), thermal("U4")]
    verdict = compare(old, current)
    assert verdict["ok"] and not verdict["new_errors"]  # existing count-based contract
    delta = verdict["thermal_delta"]
    assert len(delta["introduced"]) == len(delta["resolved"]) == 3
    assert not delta["persistent"]


def test_thermal_duplicates_warnings_and_anonymous_rows():
    old = [thermal("C1"), thermal("C1"), dict(thermal("U1"), severity="warning")]
    verdict = compare(old, [thermal("C1")])
    assert verdict["ok"]
    assert verdict["thermal_delta"]["persistent"] == 1
    assert len(verdict["thermal_delta"]["resolved"]) == 1
    verdict = compare([thermal(None)], [thermal("C1"), thermal("C2")])
    delta = verdict["thermal_delta"]
    assert not verdict["ok"] and not delta["introduced"] and not delta["resolved"]
    assert len(delta["unidentified_before"]) == 1
    assert len(delta["unidentified_after"]) == len(verdict["errors"]) == 2


def test_stage_rejection_preserves_only_new_thermal_targets(tmp_path, monkeypatch):
    from haslam.board import kicad_file
    from haslam.route import drc
    from haslam.stage import integrate

    board = tmp_path / "board.kicad_pcb"
    board.write_text("held")
    monkeypatch.setattr(integrate, "strip_cell", lambda src, dst, *args: dst.write_text("bare"))
    monkeypatch.setattr(integrate, "_with_project", lambda *args: None)
    monkeypatch.setattr(kicad_file, "load", lambda path: None)
    monkeypatch.setattr(integrate, "_cell_struct", lambda *args: {})
    reports = iter([dict(violations=[thermal("U301")]),
                    dict(violations=[thermal("U301"), thermal("D201")])])
    monkeypatch.setattr(drc, "run", lambda *a, **kw: next(reports))
    report = {"held": [{"cell": "cell:buck:U201"}]}
    integrate.legalize(board, [], report, tmp_path / "check", log=lambda _: None)
    assert board.read_text() == "bare" and report["held"] == []
    moved = json.loads(json.dumps(report))["skipped"][0]["legal"]["as_moved"]
    assert moved["thermal_delta"]["persistent"] == 1
    assert moved["thermal_delta"]["introduced"] == moved["conflicts"]
    assert [row["items"][1]["uuid"] for row in moved["conflicts"]] == ["D201"]
