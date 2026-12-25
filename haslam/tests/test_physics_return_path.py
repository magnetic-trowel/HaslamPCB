# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.physics.return_path on synthetic 4-layer boards: the three defects, edge-rate scaling, the fix distance."""
import json
from types import SimpleNamespace as NS

import math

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
    json.dumps(r)                        # goes into the run's report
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


@pytest.mark.parametrize("t_mm, t_r_ns", [(0.1, 100.0), (0.08, 100.0), (1e-6, 5.0), (0.0, 5.0)])
def test_return_within_of_a_slow_edge_or_a_thin_dielectric_is_the_clamp(t_mm, t_r_ns):
    # exp() of the unclamped distance overflows a float there, which lost the board's whole return-path check
    assert R.return_within_mm(t_mm, 0.15, t_r_ns) == R.RETURN_MM[1]


def test_return_within_keeps_its_clamps_and_the_values_between():
    for t_mm in (0.1, 0.2, 1.0):
        for t_r_ns in (0.01, 0.3, 0.5, 1.0, 3.0):
            d = 0.15 * math.exp(math.pi * R.DV_INFO * R.Z0 * t_r_ns * 1e-9 / (R.MU0 * t_mm * 1e-3))
            assert R.return_within_mm(t_mm, 0.15, t_r_ns) == round(min(R.RETURN_MM[1], max(R.RETURN_MM[0], d)), 2)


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


def test_slots_agree_with_the_field_solver():
    """Added loop inductance (nH) of a 0.2 mm trace over cut planes, haslam.em at the inductive limit (2026-12-25)."""
    def nh(h, across, along, d=None):
        d = d or (across / 2, across / 2)
        return 1e9 * R._parallel(R.lprime(0.2, h) * along * 1e-3 + R.slot_l(*d, 4.3), R.aperture_l(sum(d), along, h))
    for h, across, along, solver in ((0.1, 3, 0.6, 0.651), (0.1, 12, 0.6, 1.934), (0.1, 12, 2.0, 3.310),
                                     (0.2, 3, 0.6, 0.523), (0.2, 12, 0.6, 1.773), (0.2, 0.9, 0.9, 0.138),
                                     (1.5, 3, 0.6, 0.099), (1.5, 6, 0.6, 0.341)):
        assert 0.6 < nh(h, across, along) / solver < 1.7, (h, across, along)
    # a second plane t behind the slot (12 x 0.6 mm, trace 0.2 mm above), planes joined far away
    for t, solver in ((1.0, 1.364), (0.2, 0.570)):
        assert R.backed_slot_l(R.slot_l(6, 6, 4.3), 6, 6, t) * 1e9 == pytest.approx(solver, rel=0.1)


def test_the_inner_face_of_a_slot_open_at_the_board_edge():
    """Squares of the plane-pair face, from sheet solves of the slit: closed end d from the crossing, edge s."""
    for t, d, s, squares in ((1.0, 3, 6, 1.93), (1.0, 6, 6, 2.55), (1.0, 3, 15, 1.88), (0.4, 6, 15, 3.04)):
        l_slot = 1.0                     # H: so large that the inner face carries everything
        got = R.backed_slot_l(l_slot, d, R.RAY_MM, t, mouth_mm=s) / (R.MU0 * t * 1e-3)
        assert got == pytest.approx(squares, rel=0.12)


def test_a_net_ending_at_its_own_pin_in_a_merged_antipad_row_crosses_nothing(monkeypatch):
    from haslam.route import critical_recheck
    monkeypatch.setattr(critical_recheck, "pad_poly", lambda f, p: box(19.5, 14.5, 20.5, 15.5))
    row = PLANE.difference(box(19, 10, 21, 20))
    pin = NS(net="SIG", kind="thru_hole", layers=CU, x=20, y=15)
    fills = {"GND": {"In1.Cu": [row]}}
    into = tr("SIG", "F.Cu", (5, 15), (20, 15), "a")

    def worst(*tracks, pads=(pin,)):
        b, f = board([into, *tracks], fills=fills)
        b.footprints = [NS(pads=list(pads), x=20, y=15)]
        fs = [x for x in R.analyze(b, BRIEF, f)["findings"] if x["kind"] == "void"]
        return {x["crosses"] for x in fs}, max((x["l_x_nH"] for x in fs), default=0.0)
    assert worst()[1] < 0.5 and worst()[0] <= {False}
    for more in (dict(tracks=[tr("SIG", "F.Cu", (20, 15), (35, 15), "b")]),      # through the pin and on
                 dict(tracks=[tr("SIG", "B.Cu", (20, 15), (35, 15), "b")]),      # on by the other side
                 dict(tracks=[], pads=())):                                      # no pin there: a part or a via takes it on
        kinds, nh = worst(*more["tracks"], pads=more.get("pads", (pin,)))
        assert True in kinds and nh > 1.0, more


def test_a_trace_high_over_its_plane_agrees_with_the_sheet_solver():
    """(h, w, slot length, width) mm -> nH, an independent sheet PEEC extrapolated to zero pitch (2026-12-25)."""
    for h, w, a, g, solver in ((0.2, 0.4, 5, 0.4, 0.691), (0.5, 0.5, 2, 0.4, 0.145), (0.5, 0.5, 10, 1.2, 1.632),
                               (1.5, 0.4, 2, 0.4, 0.034), (1.5, 0.4, 5, 1.2, 0.335), (1.5, 0.4, 16, 2.0, 2.171)):
        nh = 1e9 * R._parallel(R.lprime(w, h) * g * 1e-3 + R.slot_l(a / 2, a / 2, 4.5), R.aperture_l(a, g, h))
        assert 0.7 < nh / solver < 1.45, (h, a, g)


def test_a_crossing_near_the_voids_end_is_marked_an_upper_estimate():
    """Nearer than 2 h to the void's end the solver gives less (h 1.5: 0.315 nH, estimate 0.784): the finding says so."""
    cut = {y: {"GND": {"In1.Cu": [PLANE.difference(box(19, y, 21, 25))]}} for y in (5, 14.9)}
    got = {}
    for y, fills in cut.items():
        b, f = board([tr("SIG", "F.Cu", (5, 15), (35, 15), "a")], fills=fills)
        got[y] = {x["upper_estimate"] for x in R.analyze(b, BRIEF, f)["findings"] if x["kind"] == "void"}
    assert got == {5: {False}, 14.9: {True}}
