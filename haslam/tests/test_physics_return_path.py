# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.physics.return_path on synthetic 4-layer boards: the three defects, edge-rate scaling, the fix distance."""
from types import SimpleNamespace as NS

import pytest
from shapely.geometry import box

from haslam.board.model import Stackup, Track, Via
from haslam.physics import return_path as R

CU = ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]
PLANE = box(0, 0, 40, 30)


def board(tracks, vias=(), fills=None):
    st = Stackup(copper=CU, cu_thickness=[0.035] * 4, gaps=[0.2, 1.0, 0.2], er=[4.3] * 3)
    b = NS(stackup=st, copper={}, tracks=list(tracks), vias=list(vias), footprints=[], zones=[], path="")
    return b, fills if fills is not None else {"GND": {"In1.Cu": [PLANE], "In2.Cu": [PLANE]}}


BRIEF = {"nets": {"GND": {"role": "ground"}, "SIG": {"role": "signal", "edge": {"t_r_ns": 0.5, "assumed": False,
                                                                               "source": "test"}},
                  "SLOW": {"role": "signal", "edge": {"t_r_ns": 100.0, "assumed": False, "source": "test"}},
                  "NONE": {"role": "signal"}}}


def tr(net, layer, a, b, uid="t"):
    return Track(uuid=uid, net=net, layer=layer, width=0.2, start=a, end=b)


def test_clean_board_has_no_findings_and_counts_unjudged_nets():
    b, f = board([tr("SIG", "F.Cu", (5, 15), (35, 15)), tr("NONE", "F.Cu", (5, 10), (35, 10))])
    r = R.analyze(b, BRIEF, f)
    assert r["findings"] == []
    assert r["summary"]["unjudged_nets"] == ["NONE"] and r["summary"]["judged_nets"] == 2


def test_slot_under_a_fast_net_is_a_warning_and_under_a_slow_net_nothing():
    slot = PLANE.difference(box(19, 2, 21, 28))
    fills = {"GND": {"In1.Cu": [slot], "In2.Cu": [slot]}}
    b, f = board([tr("SIG", "F.Cu", (5, 15), (35, 15)), tr("SLOW", "F.Cu", (5, 20), (35, 20))], fills=fills)
    r = R.analyze(b, BRIEF, f)
    nets = {x["net"]: x for x in r["findings"]}
    assert set(nets) == {"SIG"} and nets["SIG"]["kind"] == "void" and nets["SIG"]["severity"] == "warn"
    hz = R.hazards(r)
    assert [h["code"] for h in hz] == ["return_path_void"] and hz[0]["severity"] == "warn"


def test_void_with_copper_on_a_farther_layer_is_a_hop():
    hole = PLANE.difference(box(19, 2, 21, 28))
    b, f = board([tr("SIG", "F.Cu", (5, 15), (35, 15))], fills={"GND": {"In1.Cu": [hole], "In2.Cu": [PLANE]}})
    kinds = {x["kind"] for x in R.analyze(b, BRIEF, f)["findings"]}
    assert kinds <= {"hop"}


def test_layer_change_without_return_via_and_its_fix_distance():
    v = Via(uuid="v1", net="SIG", x=20, y=15, size=0.6, drill=0.3, layers=CU)
    tracks = [tr("SIG", "F.Cu", (5, 15), (20, 15)), tr("SIG", "B.Cu", (20, 15), (35, 15))]
    b, f = board(tracks, [v])
    r = R.analyze(b, BRIEF, f)
    (x,) = [x for x in r["findings"] if x["kind"] == "return_via"]
    assert x["via"] == "v1" and x["ref_net"] == "GND" and x["ref_layers"] == ["In1.Cu", "In2.Cu"]
    d = x["return_within_mm"]
    assert 0.3 <= d <= 10.0
    # a ground via at that distance brings the step under the info floor
    g = Via(uuid="g", net="GND", x=20 + d * 0.95, y=15, size=0.6, drill=0.3, layers=CU)
    b2, f2 = board(tracks, [v, g])
    assert not [x for x in R.analyze(b2, BRIEF, f2)["findings"] if x["kind"] == "return_via"]


def test_layer_change_between_reference_nets():
    v = Via(uuid="v1", net="SIG", x=20, y=15, size=0.6, drill=0.3, layers=CU)
    brief = {"nets": dict(BRIEF["nets"], VCC={"role": "rail"})}
    fills = {"GND": {"In1.Cu": [PLANE]}, "VCC": {"In2.Cu": [PLANE]}}
    b, f = board([tr("SIG", "F.Cu", (5, 15), (20, 15)), tr("SIG", "B.Cu", (20, 15), (35, 15))], [v], fills)
    (x,) = R.analyze(b, brief, f)["findings"]
    assert x["kind"] == "ref_change" and x["ref_nets"] == ["GND", "VCC"]


def test_no_reference_copper_is_said_not_passed():
    b, f = board([tr("SIG", "F.Cu", (5, 15), (35, 15))], fills={})
    s = R.analyze(b, BRIEF, f)["summary"]
    assert s["no_reference_copper"] and s["judged_nets"] == 0


def test_return_within_scales_with_edge_rate():
    assert R.return_within_mm(1.0, 0.3, 0.1) < R.return_within_mm(1.0, 0.3, 1.0)
    l = R.plane_pair_l(1.0, R.return_within_mm(1.0, 0.3, 0.5), 0.3)
    assert R.dv(l, 0.5) == pytest.approx(R.DV_INFO, rel=0.02)


def test_interface_edge_is_used_when_the_brief_has_none():
    e, unknown = R.net_edges({"nets": {"D+": {"role": "high_speed", "interface": "usb2", "speed": "hs"}}})
    assert e["D+"]["t_r_ns"] == 0.3 and not unknown


def test_rankscore_rail_is_null_when_a_load_is_not_reached(monkeypatch):
    """The worst of the loads a rail does reach read lower the less of the rail was routed."""
    from haslam.board import kicad_file
    from haslam.circuit import brief
    from haslam.excite import rankscore
    from haslam.route import critical_recheck
    monkeypatch.setattr(kicad_file, "load", lambda p: p)
    monkeypatch.setattr(brief, "build", lambda b: {})
    rails = {"full": {"+5V": {"U1": 12.0, "U2": 80.0}}, "cut": {"+5V": {"U1": 12.0, "U2": None}}}
    monkeypatch.setattr(critical_recheck, "board_physics", lambda b, **k: {"_rails": rails[b]})
    assert rankscore.rail_mohm("full") == 80.0 and rankscore.rail_mohm("cut") is None


def test_rankscore_rail_is_open_where_kicad_lists_the_net_too(monkeypatch, tmp_path):
    """A load without a copper path is an open rail when the DRC report beside the board lists its net as unconnected; without
    a report, or when only other nets are listed, it is a value the copper model could not give."""
    import json
    from haslam.board import kicad_file
    from haslam.circuit import brief
    from haslam.excite import rankscore
    from haslam.route import critical_recheck
    monkeypatch.setattr(kicad_file, "load", lambda p: p)
    monkeypatch.setattr(brief, "build", lambda b: {})
    rails = {"+5V": {"U1": 12.0, "U2": None}, "+3V3": {"U3": 5.0}}
    monkeypatch.setattr(critical_recheck, "board_physics", lambda b, **k: {"_rails": rails})
    board, report = str(tmp_path / "board.kicad_pcb"), tmp_path / "drc.json"

    def listed(*nets):
        report.write_text(json.dumps(dict(violations=[], unconnected_items=[
            dict(items=[dict(description=f"Pad 1 [{n}] of U2 on F.Cu"), dict(description=f"Track [{n}] on F.Cu, length 1 mm")])
            for n in nets])))
        return rankscore.rail_mohm(board)
    assert rankscore.rail_mohm(board) is None                  # no report
    assert listed("+5V") == "open" and listed("GND", "+5V") == "open"
    assert listed() is None and listed("GND", "+3V3") is None  # another net open: says nothing about this load
    rails["+5V"]["U2"] = 80.0
    assert listed("+5V") == 80.0                               # every load reached: the open item is elsewhere on the net
    out = tmp_path / "s.json"
    rails["+5V"]["U2"] = None
    listed("+5V")
    assert rankscore.main([board, "--score-out", str(out), "--parts", "rail"]) == 0 and json.loads(out.read_text())["score"] == ["open"]


def test_rankscore_refplane_part(monkeypatch, tmp_path):
    import json
    from haslam.excite import rankscore
    res = {"clean": dict(summary=dict(score=0.0), findings=[]),
           "slot": dict(summary=dict(score=0.31), findings=[]),
           "nofill": dict(summary=dict(no_reference_copper=True, score=0.0), findings=[])}
    monkeypatch.setattr(R, "analyze", lambda path, **kw: res[path])
    assert [rankscore.refplane(k) for k in ("clean", "slot", "nofill")] == [0.0, 0.31, None]
    out = tmp_path / "s.json"
    assert rankscore.main(["slot", "--score-out", str(out), "--parts", "refplane"]) == 0
    assert json.loads(out.read_text())["score"] == [0.31]
