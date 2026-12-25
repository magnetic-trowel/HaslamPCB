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
    # at 0.5 ns no via can stand near enough for the info floor (it would need 0.28 mm): the nearest spot is the aim, a
    # via there cuts the step, and what is left is a cost of the layer change, no missing via
    assert d == 0.6 and x["dv"] > 3 * x["dv_nearest"] > 3 * R.DV_INFO
    g = Via(uuid="g", net="GND", x=20 + d, y=15, size=0.6, drill=0.3, layers=CU)
    b2, f2 = board(tracks, [v, g])
    r2 = R.analyze(b2, BRIEF, f2)
    (y,) = [x for x in r2["findings"] if x["kind"] == "return_via"]
    assert y["dv"] == x["dv_nearest"] == round(R.dv_at(x, d), 4)
    assert R.hazards(r)[0]["code"] == "return_via_missing" and not R.hazards(r2)
    # a slower edge has a distance that clears the floor
    slow = {"nets": dict(BRIEF["nets"], SIG={"role": "signal", "edge": {"t_r_ns": 2.0, "assumed": False, "source": "t"}})}
    (x,) = R.analyze(b, slow, f)["findings"]
    g.x = 20 + 0.95 * x["return_within_mm"]
    assert x["return_within_mm"] > 1.0 and not R.analyze(b2, slow, f2)["findings"]


def _pair_board(dx=0.8, skew=0.0, gnd=()):
    legs = [("P", 20.0), ("N", 20.0 + dx)]
    vias = [Via(uuid=f"v{n}", net=n, x=x, y=15, size=0.6, drill=0.3, layers=CU) for n, x in legs]
    tracks = [t for n, x in legs for t in (tr(n, "F.Cu", (x, 5), (x, 15)), tr(n, "B.Cu", (x, 15), (x, 25 + (skew if n == "N" else 0))))]
    vias += [Via(uuid=f"g{i}", net="GND", x=x, y=y, size=0.6, drill=0.3, layers=CU) for i, (x, y) in enumerate(gnd)]
    e = {"role": "high_speed", "edge": {"t_r_ns": 0.1, "assumed": False, "source": "test"}}
    brief = {"nets": {"GND": {"role": "ground"}, "P": e, "N": e}, "diff_pairs": [dict(p="P", n="N", interface="usb3")]}
    return (*board(tracks, vias), brief)


def test_a_pair_is_judged_as_one_signal_by_what_its_legs_do_not_cancel():
    b, f, brief = _pair_board()
    r = R.analyze(b, brief, f)
    (x,) = r["findings"]                                   # one per crossing, not one per leg
    single = R.analyze(b, dict(brief, diff_pairs=[]), f)["findings"]
    assert len(single) == 2 and x["dv"] < 0.25 * single[0]["dv"]
    assert x["pair_net"] in "PN" and x["share"] == pytest.approx(R.PAIR_IMBALANCE)
    assert r["summary"]["pair_changes"] == 1 and "a pair" in R.hazards(r)[0]["message"]
    # legs of different length: the skewed part of the edge is common mode
    b, f, brief = _pair_board(skew=5.0)
    (y,) = R.analyze(b, brief, f)["findings"]
    assert y["skew_ps"] > 20 and y["dv"] > 2 * x["dv"]
    # legs far apart no longer return through each other
    b, f, brief = _pair_board(dx=8.0)
    (z,) = R.analyze(b, brief, f)["findings"]
    assert z["dv"] > 3 * x["dv"]


def test_a_leg_that_changes_layers_alone_is_a_single_ended_change():
    b, f, brief = _pair_board()
    b.tracks = [t for t in b.tracks if t.net == "P"]
    (x,) = R.analyze(b, brief, f)["findings"]
    assert "pair_net" not in x and x["share"] == 1.0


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
