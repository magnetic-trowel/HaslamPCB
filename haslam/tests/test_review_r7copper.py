# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import json
from pathlib import Path
import runpy
import sys
from types import SimpleNamespace

import pytest

from haslam.review.dc import Snapshot
from haslam.review.__main__ import main
from haslam.review.edits import propose
from test_review_dc import pad, pcb, track
from test_review_edits import LOADS, via


def proposals(snapshot, loads=None, **kwargs):
    result = propose(snapshot, loads or {"V": LOADS}, pitch=.25, **kwargs)
    json.dumps(result, allow_nan=False)
    return {r["request"]["kind"]: r for r in result["trials"] if r["request"]["net"] == "V"}


def test_additive_topologies_replay(tmp_path):
    parts = pad("A", 0)+pad("B", 8)+track(0, 8, .4)
    path = pcb(tmp_path, parts)
    source = path.read_bytes()
    snapshot = Snapshot(path)
    film = {"F.Cu": 500., "B.Cu": 500.}
    rows = proposals(snapshot, film=film)
    for kind in ("offset", "pour", "layer_bypass", "side_bypass"):
        row = rows[kind]
        assert row["loss_direction"] == "lower_on_both_meshes", row
        assert row["refined"]["delta_K"] < 0
        assert row["geometry"]["pending"]
    g = rows["layer_bypass"]["geometry"]
    first, last = [v["at"][0] for v in g["vias"]]
    replay = Snapshot(pcb(tmp_path, parts+via(first)+via(last)+track(first, last, .4, layer="B.Cu"), "trial"))
    measured = replay.solve("V", LOADS, pitch=.125, film=film)
    for key in ("loss_W", "drop_V", "rise_K"):
        assert rows["layer_bypass"]["refined"][key] == pytest.approx(measured[key])
    assert not snapshot.fills and not snapshot.board.vias and path.read_bytes() == source


def test_corner_and_protected_net(tmp_path):
    parts = pad("A", 0)+pad("B", 4, 4)+track(0, 4)+track(4, 4).replace("(end 4 0)", "(end 4 4)")
    snapshot = Snapshot(pcb(tmp_path, parts))
    row = proposals(snapshot)["chord"]
    assert row["delta_W"] < 0
    assert row["geometry"]["tracks"][0]["end"] == (4, 4)
    fixed = propose(snapshot, {"V": LOADS}, fixed={"V"})
    assert fixed["trials"][0]["unavailable"] == "preserve_nets"
    locked = Snapshot(pcb(tmp_path, parts.replace("(segment", "(segment (locked yes)"), "locked"))
    assert all("unavailable" in r for r in proposals(locked).values())


def test_parallel_array(tmp_path):
    parts = pad("A", 0)+pad("B", 9, layer="B.Cu")+track(0, 7, 1)+track(2, 9, 1, layer="B.Cu")+via(5)
    rows = proposals(Snapshot(pcb(tmp_path, parts)))
    for kind, count in (("parallel_via", 1), ("via_array", 2)):
        row = rows[kind]
        assert len(row["added_via_sections"]) == len(row["geometry"]["vias"]) == count
        assert row["refined"]["delta_W"] < 0


def test_plane_cut_is_priced_and_protection_blocks_it(tmp_path):
    parts = pad("A", 0)+pad("B", 8)+track(0, 8, .4)
    parts += pad("P", 0, layer="B.Cu", net="G")+pad("Q", 8, layer="B.Cu", net="G")
    parts += """(zone (net "G")(layer "B.Cu")
      (filled_polygon (layer "B.Cu")(pts (xy -1 -2)(xy 9 -2)(xy 9 2)(xy -1 2))))"""
    snapshot = Snapshot(pcb(tmp_path, parts))
    loads = {"V": LOADS, "G": {"P.1": 2., "Q.1": -2.}}
    row = proposals(snapshot, loads)["layer_bypass"]
    cost = row["collateral"]["G"]
    assert cost["cuts"]["B.Cu"]["area_mm2"] > 0
    assert cost["delta_W"] > 0 and cost["refined"]["delta_V"] > 0
    protected = proposals(snapshot, loads, fixed={"G"})["layer_bypass"]
    assert "foreign_copper_or_clearance" in protected["skipped"]
    assert "geometry" not in protected


def test_bridge_slotted_plane_without_loaded_strokes(tmp_path):
    parts = pad("A", 0)+pad("B", 8)+track(4, 4, .4, -2, net="OTHER").replace("(end 4 -2)", "(end 4 2)")
    parts += """(zone (net "V")(layer "F.Cu")
      (filled_polygon (layer "F.Cu")(pts
        (xy -1 -3)(xy 3.6 -3)(xy 3.6 2.5)(xy 4.4 2.5)(xy 4.4 -3)(xy 9 -3)(xy 9 3)(xy -1 3))))"""
    snapshot = Snapshot(pcb(tmp_path, parts))
    report = propose(snapshot, {"V": LOADS}, targets=["V"], pitch=.25, limit=1)
    assert report["measured"] == 1
    row, = (r for r in report["trials"] if "geometry" in r)
    assert row["request"]["kind"] == "layer_bypass"
    assert row["geometry"]["tracks"][0]["layer"] == "B.Cu"
    assert row["delta_W"] < 0 and row["refined"]["delta_W"] < 0
    assert report["trials"][-1]["unavailable"] == "measurement budget exhausted"
    with pytest.raises(ValueError):
        propose(snapshot, {"V": LOADS}, targets=["unknown"])


def test_cli_reserves_protected_plane_clearance(tmp_path, capsys):
    parts = pad("A", 0)+pad("B", 8)+track(0, 8, .4)
    # Both offsets fit geometrically but cut a zone with a larger local clearance.
    for y in (.75, -1.75):
        pts = f"(pts (xy 1 {y})(xy 7 {y})(xy 7 {y+1})(xy 1 {y+1}))"
        parts += f"""(zone (net "G")(layer "F.Cu")(connect_pads (clearance .3))
            (polygon {pts})(filled_polygon (layer "F.Cu") {pts}))"""
    path = pcb(tmp_path, parts)
    loads, checks = tmp_path/"loads.json", tmp_path/"checks.json"
    loads.write_text(json.dumps({"V": LOADS}))
    checks.write_text(json.dumps({"preserve_nets": ["G"]}))
    args = [str(path), "--loads", str(loads), "--pitch", ".25", "--copper"]
    with pytest.raises(SystemExit):
        main([*args, "--copper-limit", "0"])
    assert main([*args, "--copper-limit", "1"]) == 0
    limited = json.loads(capsys.readouterr().out)["copper"]
    assert limited["measured"] == 1
    assert limited["trials"][-1]["unavailable"] == "measurement budget exhausted"
    row = limited["trials"][0]
    assert row["request"]["kind"] == "offset"
    assert row["collateral"]["G"]["unavailable"] == "no declared load"
    assert main([*args, "--checks", str(checks)]) == 0
    output = json.loads(capsys.readouterr().out)["copper"]
    assert output["preserve_nets"] == ["G"]
    assert "geometry" not in output["trials"][0]
    assert output["trials"][0]["skipped"]["foreign_copper_or_clearance"] == 2


parametrize = pytest.mark.parametrize


@parametrize("options", [
    dict(limit=0), dict(limit=True), dict(limit=1.2), dict(pitch=False),
    dict(pitch=float("inf")), dict(fixed="V"), dict(targets="V"),
])
def test_proposal_invalid_controls(options):
    with pytest.raises(ValueError):
        propose(None, {"V": LOADS}, **options)


def test_native_writer_guards_without_kicad(monkeypatch, tmp_path):
    class Item:
        m_Uuid = SimpleNamespace(AsString=lambda: "12345678-abcd")

        def IsLocked(self):
            return False

        def GetNetname(self):
            return "GND"

    board = SimpleNamespace(GetTracks=lambda: [Item()], Zones=lambda: [],
                            FindNet=lambda n: n in ("GND", "V"),
                            GetStandardLayerName=lambda i: "F.Cu",
                            GetEnabledLayers=lambda: SimpleNamespace(CuStack=lambda: [0]))
    monkeypatch.setitem(sys.modules, "pcbnew", SimpleNamespace(
        LoadBoard=lambda path: board, PCB_VIA=type("Via", (), {})))
    cad = runpy.run_path(str(Path(__file__).resolve().parents[2]/"tools/review/campaign/cad.py"))
    for bad in [dict(tracks={"12345678": .5}), dict(width={"GND": .5}), dict(reset_routes=True),
                dict(geometry=dict(pours=[dict(net="GND", layer="F.Cu", ring=[[1,1],[2,1],[2,2]])])),
                dict(geometry=dict(vias=[dict(net="GND", at=[1,2], size=.6, drill=.3,
                                              layers=["F.Cu","B.Cu"])]))]:
        for policy in (dict(preserve_nets=["GND"]), dict(editable_nets=["V"])):
            with pytest.raises(ValueError, match="protected"):
                cad["edit"](tmp_path/"source", tmp_path/"dest", {**policy, **bad})
    assert not (tmp_path/"dest").exists()
    with pytest.raises(ValueError, match="duplicate"):
        json.loads('{"width": {}, "width": {}}', object_pairs_hook=cad["unique"])
    with pytest.raises(ValueError, match="intersecting"):
        cad["polygon"]([[1,1],[3,3],[1,3],[3,1]])
    board.GetTracks = lambda: [Item(), Item()]
    with pytest.raises(ValueError, match="ambiguous"):
        cad["edit"](tmp_path/"source", tmp_path/"dest", dict(tracks={"12345678": .5}))
