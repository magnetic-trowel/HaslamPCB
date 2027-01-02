# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Operating intent, sensitive routes and return evidence at the CLI boundary."""
import json
from pathlib import Path

import pytest

from haslam.review import trade
from haslam.review.__main__ import main
from haslam.review.actions import compact, next_step
from haslam.review.dc import Snapshot
from haslam.review.frontier import compare
from haslam.review.summary import present
from test_review_dc import pad, pcb, track
from test_review_r8assist import EDGE, command, fixture


def test_declared_state_requires_exact_explicit_loads(tmp_path, capsys):
    args = fixture(tmp_path)
    board = Path(args[0])
    back = pad("C", 0, 3, net="G") + pad("D", 11, 3, net="G") + track(0, 11, .5, 3, net="G")
    board.write_text(board.read_text()[:-1] + back + ")")
    loads = {"V": {"A.1": 1, "B.1": -1}, "G": {"C.1": -1, "D.1": 1}}
    state = dict(source="fixture", confidence="declared", loads=loads)
    intent = tmp_path / "intent.json"
    intent.write_text(json.dumps({"scenarios": {
        "run": state, "bench": dict(state, confidence="inferred", duty=.25),
        "idle": dict(state, loads={"V": {"A.1": .1, "B.1": -.1}})}}))
    inventory = [str(board), "--intent", str(intent)]
    report = command(capsys, inventory)
    assert not report["results"] and not compact(report)["inspect"]["matching_scenarios"]
    card = next_step(report)
    assert "--loads" in card["step"] and card["available_scenarios"] == ["bench", "idle", "run"]
    with pytest.raises(SystemExit):
        main(inventory + ["--assist"])
    assert "--loads" in capsys.readouterr().err

    case = Path(args[2])
    for bad in ({}, {"V": loads["V"]}, dict(loads, V={"A.1": 2, "B.1": -2}),
                dict(loads, V={"A.1": True, "B.1": -1})):
        case.write_text(json.dumps(bad))
        with pytest.raises(SystemExit):
            main(args + ["--intent", str(intent), "--assist"])
        assert "complete --intent scenario" in capsys.readouterr().err
    # Integer vs float spelling and object ordering carry no physical meaning.
    case.write_text(json.dumps({"G": loads["G"], "V": {"B.1": -1., "A.1": 1.}}))
    regular = command(capsys, args + ["--assist", "--refine"])
    run = command(capsys, args + ["--assist", "--refine", "--intent", str(intent)])
    # The physical edits are the same. An ID cannot be taken to a different
    # brief, even one with an identical current vector on the same copper.
    def geometry(assist, has_intent):
        # Every follow-up must point to the matching variant in this brief.
        # Compare the linked operation, independent of its scoped ID.
        variants = assist["variants"]
        keys = {v["id"]:i for i,v in enumerate(variants)}
        followup = assist["followup"]
        assert followup["trials"]
        assert (" --intent INTENT" in followup["recheck"]) == has_intent
        assert all(t["kind"] == variants[keys[t["id"]]]["kind"] for t in followup["trials"])
        assert (" --intent INTENT" in followup["review_all"]) == has_intent
        normalized = dict(followup,
                          review_all=followup["review_all"].replace(" --intent INTENT",""),
                          recheck=followup["recheck"].replace(" --intent INTENT",""),
                          trials=[dict(t,id=keys[t["id"]]) for t in followup["trials"]])
        return dict(assist,followup=normalized,
                    variants=[{k:v for k,v in r.items() if k!="id"} for r in variants])
    assert geometry(regular["assist"], False) == geometry(run["assist"], True)
    assert {v["id"] for v in regular["assist"]["variants"]}.isdisjoint(
        v["id"] for v in run["assist"]["variants"])
    assert "matching_scenarios" not in next_step(regular)
    saved = tmp_path / "run.json"
    saved.write_text(json.dumps(run))
    card = command(capsys, ["--report", str(saved), "--next"])
    assert card["loads_sha256"] == run["loads_sha256"] and card["scenario_count"] == 3
    assert card["sample"]=="coarse" and card["pitch_mm"]==.3
    assert card["fine"]["pitch_mm"]==.15
    assert card["fine"]["probe_uW"]==pytest.approx(
        sum(r["refinement"]["loss_W"] for r in run["results"].values())*1.e6,rel=1.e-5)
    assert card["matching_scenarios"] == ["bench", "run"] and card["inferred_scenarios"] == ["bench"]
    assert card["matching_scenarios"] == compact(run)["inspect"]["matching_scenarios"]
    assert card["matching_scenarios"] == present(run)["inspect"]["matching_scenarios"]
    del run["inspect"]["matching_scenarios"]
    assert "trial" not in next_step(run)


parametrize = pytest.mark.parametrize


@parametrize("guard", ["preserve_nets", "compact_nets", "trace", "via", "zone"])
def test_legacy_probes_never_edit_reserved_nets(tmp_path, capsys, guard):
    first = track(0, 5, .2)
    extra = ""
    if guard == "trace":
        first = first.replace("(segment", "(segment (locked yes)")
    elif guard == "via":
        extra = '(via (locked yes) (at 5 0)(size .6)(drill .3)(layers "F.Cu" "B.Cu")(net "V"))'
    elif guard == "zone":
        pts = '(pts (xy 4 -.3)(xy 6 -.3)(xy 6 .3)(xy 4 .3))'
        extra = f'(zone (locked yes)(net "V")(layer "F.Cu")(polygon {pts})(filled_polygon {pts}))'
    board = pcb(tmp_path, EDGE + pad("A", 0) + pad("B", 11) + first + track(5, 11, .2) + extra)
    currents = {"A.1": 1, "B.1": -1}
    checks = {"edits": [dict(kind="offset", net="V", injection_A=currents, width_mm=.4)]}
    expected = "locked"
    if guard.endswith("_nets"):
        checks[guard] = ["V"]
        expected = guard
    request, loads = tmp_path / "checks.json", tmp_path / "loads.json"
    request.write_text(json.dumps(checks))
    loads.write_text(json.dumps({"V": currents}))
    report = command(capsys, [str(board), "--loads", str(loads), "--checks", str(request),
                             "--probe-width-mm", ".5", "--copper", "--copper-limit", "1"])
    assert report["copper"]["measured"] == 0
    probes = [report["checks"]["edits"]["0"], *report["copper"]["trials"],
              *report["results"]["V"]["width_probe"]["trials"]]
    assert all(p["unavailable"] == expected and "geometry" not in p and "delta_W" not in p for p in probes)
    if guard == "trace":
        assert probes[-1]["skipped"] == {"locked": 1, "locked_net": 1}
    assert report["results"]["V"]["loss_W"] > 0


def test_unanchored_zero_gap_remains_visible_beside_a_trial(tmp_path, capsys):
    args = fixture(tmp_path)
    board = Path(args[0])
    board.write_text(board.read_text()[:-1] + track(0, 11, 1., layer="B.Cu", net="G") + ")")
    request = tmp_path / "checks.json"
    request.write_text(json.dumps({"returns": {"V": {"reference": "G", "layers": {"F.Cu": "B.Cu"}}}}))
    report = command(capsys, args + ["--assist", "--refine", "--checks", str(request)])
    card = next_step(report)
    assert card["trial"]["id"] and card["return_concern_count"] == 1
    note, = card["return_concerns"]
    assert note["signal"] == "V" and note["reference"] == "G"
    assert note["unverified"] and note["uncovered_mm"] == 0
    assert "no reference pad" in note["warnings"][0]
    saved = tmp_path / "run.json"
    saved.write_text(json.dumps(report))
    full = command(capsys, ["--report", str(saved), "--evidence", note["id"]])
    assert full["evidence"]["value"]["warnings"] == note["warnings"]


def test_return_gaps_are_measured_but_missing_transitions_are_unknown(tmp_path):
    parts = pad("A", 0) + pad("B", 11) + track(0, 11) + pad("J", 0, layer="B.Cu", net="G")
    board = Snapshot(pcb(tmp_path, parts + track(0, 5, .5, layer="B.Cu", net="G")))
    req = {"returns": {"V": {"reference": "G", "layers": {"F.Cu": "B.Cu"}}}}
    report = trade.measure(board, {"V": {"A.1": 1, "B.1": -1}}, req, .3)
    known = trade.record(report)
    assert known["samples"]["uncovered_mm/V"][0] > 0
    assert "unverified" not in known["return_concerns"]["V"]
    for status in ("no_direct_contact", "unmapped_contact"):
        report["checks"]["returns"]["V"].update(uncovered_mm=0., transitions=[{"status": status}])
        unknown = trade.record(report)
        assert "uncovered_mm/V" not in unknown["samples"] and "uncovered_mm/V" in unknown["missing"]
        assert next_step(report)["return_concerns"][0]["transitions"] == {status: 1}
        ranks = compare({"a": report, "b": report}, [["returns", "V", "uncovered_mm"]])
        assert set(ranks["unresolved"]) == {"a", "b"}
        result = trade.rank({"a": unknown, "b": unknown}, "a")
        assert trade.compact(result)["return_concerns"]["a"]["V"]["unverified"]
        del unknown["return_concerns"]
        assert "return_concerns" not in trade.compact(result)
