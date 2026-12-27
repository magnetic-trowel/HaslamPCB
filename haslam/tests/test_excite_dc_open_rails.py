# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""One open rail no longer voids the DC and heat bands of the whole board (haslam.excite.evaluate.open_loads): the
loads cut off their source are left out, the rest is solved, the open rail is reported and the total stays
incomplete."""
from types import SimpleNamespace as NS

import pytest

from haslam.excite import evaluate as EV


def _plan():
    """J1 feeds 3V3 (J1.1, ground J1.2); U1 and U3 load it; LDO U5 takes 3V3 at U5.1 and feeds 1V8 to U6."""
    feeds = {"3V3": dict(kind="external", ref="J1", out=["J1.1"], gnd=["J1.2"]),
             "1V8": dict(kind="linear", ref="U5", rin="3V3", out=["U5.2"], inp=["U5.1"], gnd=[])}
    loads = [dict(ref="U1", rail="3V3", sup=["U1.1"], gnd=["U1.2"]), dict(ref="U3", rail="3V3", sup=["U3.8"], gnd=["U3.1"]),
             dict(ref="U6", rail="1V8", sup=["U6.1"], gnd=["U6.2"])]
    net_of = {"J1.1": "3V3", "J1.2": "GND", "U1.1": "3V3", "U1.2": "GND", "U3.8": "3V3", "U3.1": "GND",
              "U5.1": "3V3", "U5.2": "1V8", "U6.1": "1V8", "U6.2": "GND"}
    return NS(feeds=feeds, loads=loads, grounds={"GND"}), net_of


def _isl(*pieces):
    return dict(open_islands=[dict(terms=list(p), current=0.05) for p in pieces])


def test_a_load_cut_off_its_source_is_left_out_and_the_sources_piece_stays():
    """canhat (pst-m3 r0): +3V3 in two pieces, J1 with U1 in one, U3 alone in the other: only U3 is left out."""
    dcp, net_of = _plan()
    out, rails = EV.open_loads(dcp, _isl(["J1.1", "U1.1"], ["U3.8"]), net_of)
    assert [ld["ref"] for ld in out] == ["U3"] and rails == ["3V3"]


def test_a_regulator_cut_off_its_input_takes_its_rails_loads_with_it():
    dcp, net_of = _plan()
    out, _ = EV.open_loads(dcp, _isl(["J1.1", "U1.1", "U3.8"], ["U5.1"]), net_of)
    assert [ld["ref"] for ld in out] == ["U6"]


def test_a_ground_piece_cut_off_the_return_leaves_its_load_out():
    dcp, net_of = _plan()
    out, _ = EV.open_loads(dcp, _isl(["U1.2"], ["J1.2", "U3.1", "U6.2"]), net_of)
    assert [ld["ref"] for ld in out] == ["U1"]


def test_without_a_cut_piece_every_load_of_the_open_rail_is_left_out():
    """Every open piece holds a source pad (the source's own copper unbalanced): the rail's loads, and those of the
    rails it feeds, are left out."""
    dcp, net_of = _plan()
    out, rails = EV.open_loads(dcp, _isl(["J1.1", "U1.1", "U3.8", "U5.1"]), net_of)
    assert {ld["ref"] for ld in out} == {"U1", "U3", "U6"} and rails == ["1V8", "3V3"]


def test_a_board_with_one_unrouted_export_keeps_its_other_rails_dc_band(tmp_path):
    """test_evaluator_ground_truth's 5 V board (J1 in, J2 a stated 1 A export, 0.5 mm rail and 2 mm ground track) plus
    J3, a 0.5 A export on VIN with no track: J3 is left out, J2's drop is still Ohm's law, the open rail is reported
    and the total is incomplete. Before, the whole DC band was void."""
    from test_evaluator_ground_truth import HDR, _R, _board, _evaluate, _fp, _pad, _seg
    nets = ["VIN", "GND"]
    fps = [_fp("J1", "Conn_01x02", HDR, 10, 10, [_pad("1", 0, 0, 1, "VIN", pt="passive"),
                                                 _pad("2", 0, 3, 2, "GND", pt="passive")], 1),
           _fp("J2", "Conn_01x02", HDR, 50, 10, [_pad("1", 0, 0, 1, "VIN", pt="passive"),
                                                 _pad("2", 0, 3, 2, "GND", pt="passive")], 2),
           _fp("J3", "Conn_01x02", HDR, 30, 4, [_pad("1", 0, 0, 1, "VIN", pt="passive"),
                                                _pad("2", 2.54, 0, 2, "GND", pt="passive")], 3)]
    p = _board(tmp_path, nets, fps, [_seg((10, 10), (50, 10), 0.5, 1), _seg((10, 13), (50, 13), 2.0, 2)])
    r = _evaluate(p, {"nets": {"VIN": {"V_V": 5.0, "source": "J1", "kind": "external"}},
                      "parts": {"J2": {"I_A": 1.0}, "J3": {"I_A": 0.5}}, "requirements": {"thermal": {"T_amb_C": 20}}})
    assert not r["total"]["complete"] and "dc" in r["total"]["not_computed"]
    assert r["dc_open_rails"]["VIN"]["loads"] == ["J3@VIN"]
    assert any(n.startswith(EV.DC_OPEN_RAILS + " VIN") for n in r["notes"])
    rows = {h["observer"]: h for h in r["harms"]}
    drop = rows["dc:drop:J2@VIN"]
    f_d = drop.get("copper_temp_factor") or 1.0
    assert drop["dV_mV"] / f_d == pytest.approx(1.0 * (_R(39.0, 0.5) + _R(39.0, 2.0)) * 1e3, rel=0.03)
    assert "dc:drop:J3@VIN" not in rows


def test_a_ground_piece_with_a_source_pad_leaves_its_returning_loads_out():
    """cmnybo chip-lcd-dip: after +3V3's cut-off loads, GND stayed open in pieces that each hold a connector's ground
    pad: the loads returning into them are left out, not the whole band."""
    dcp, net_of = _plan()
    out, _ = EV.open_loads(dcp, _isl(["J1.2", "U3.1", "U1.2"]), net_of)
    assert {ld["ref"] for ld in out} == {"U3", "U1"}


def test_a_sources_pins_in_separate_pieces_each_feed_their_own_loads(tmp_path):
    """cmnybo chip-lcd-dip: a plug-in module's two +3V3 pins each reach one half of the board's +3V3, joined only
    inside the module. J1 brings VIN in on two pins: pin 1 to J2 (a stated 1 A) over a 0.5 mm track, pin 3 to J3
    (0.5 A) over another; one 2 mm ground track. The source split its current equally by pad (0.75 A each) and
    the solve was open; now each pin carries its own piece's load: J2's drop is 1 A through its own track."""
    from test_evaluator_ground_truth import HDR, _R, _board, _evaluate, _fp, _pad, _seg
    nets = ["VIN", "GND"]
    fps = [_fp("J1", "Conn_01x03", HDR, 10, 10, [_pad("1", 0, 0, 1, "VIN", pt="passive"),
                                                 _pad("2", 0, 3, 2, "GND", pt="passive"),
                                                 _pad("3", 0, 6, 1, "VIN", pt="passive")], 1),
           _fp("J2", "Conn_01x02", HDR, 50, 10, [_pad("1", 0, 0, 1, "VIN", pt="passive"),
                                                 _pad("2", 0, 3, 2, "GND", pt="passive")], 2),
           _fp("J3", "Conn_01x02", HDR, 50, 16, [_pad("1", 0, 0, 1, "VIN", pt="passive"),
                                                 _pad("2", 0, -3, 2, "GND", pt="passive")], 3)]
    segs = [_seg((10, 10), (50, 10), 0.5, 1), _seg((10, 13), (50, 13), 2.0, 2), _seg((10, 16), (50, 16), 0.5, 1)]
    p = _board(tmp_path, nets, fps, segs)
    r = _evaluate(p, {"nets": {"VIN": {"V_V": 5.0, "source": "J1", "kind": "external"}},
                      "parts": {"J2": {"I_A": 1.0}, "J3": {"I_A": 0.5}}, "requirements": {"thermal": {"T_amb_C": 20}}})
    assert r["total"]["complete"] and not r["dc_open_rails"]
    assert any("reaches the board in 2 pieces of copper" in n and "J1" in n for n in r["notes"])
    rows = {h["observer"]: h for h in r["harms"]}
    f_d = rows["dc:drop:J3@VIN"].get("copper_temp_factor") or 1.0
    # J3: 0.5 A through its own 0.5 mm track (40 mm) and the shared 2 mm ground track (1.5 A over its last 0 mm: the
    # ground from J1 to the J2/J3 end carries both): its rail drop is the 0.5 A one
    assert rows["dc:drop:J3@VIN"]["dV_mV"] / f_d > 0.5 * _R(39.0, 0.5) * 1e3 * 0.97



def test_a_load_whose_rail_piece_reaches_the_rest_only_through_resistors_is_left_out(tmp_path):
    """The board above with J3 (0.5 A) on a VIN piece of its own, tied to ground by R1 (10 kOhm), and R2 (10 kOhm)
    bleeding VIN to ground at J1: the solve balances (J3's current comes round through R2 and R1) but puts J3's
    supply 10 kV below its source and 2.5 W in each resistor (dj-bauer dac-pcb: a +3.3V piece cut off by a missing
    via, 0.1 A through 12.1 kOhm, -600 V, 33 W in 0603 resistors). A load with no forward voltage across it draws
    nothing: J3 is left out and the board solved again; J2's drop is still Ohm's law."""
    from test_evaluator_ground_truth import HDR, _R, _board, _evaluate, _fp, _pad, _seg
    nets = ["VIN", "GND"]
    R0603 = "Resistor_SMD:R_0603_1608Metric"
    fps = [_fp("J1", "Conn_01x02", HDR, 10, 10, [_pad("1", 0, 0, 1, "VIN", pt="passive"),
                                                 _pad("2", 0, 3, 2, "GND", pt="passive")], 1),
           _fp("J2", "Conn_01x02", HDR, 50, 10, [_pad("1", 0, 0, 1, "VIN", pt="passive"),
                                                 _pad("2", 0, 3, 2, "GND", pt="passive")], 2),
           _fp("J3", "Conn_01x02", HDR, 30, 18, [_pad("1", 0, 0, 1, "VIN", pt="passive"),
                                                 _pad("2", 2.54, 0, 2, "GND", pt="passive")], 3),
           _fp("R1", "10k", R0603, 30, 15.5, [_pad("1", 0, 0, 1, "VIN", w=0.8, h=0.8),
                                              _pad("2", 2.54, 0, 2, "GND", w=0.8, h=0.8)], 4),
           _fp("R2", "10k", R0603, 4, 10, [_pad("1", 0, 0, 1, "VIN", w=0.8, h=0.8),
                                           _pad("2", 0, 3, 2, "GND", w=0.8, h=0.8)], 5)]
    p = _board(tmp_path, nets, fps, [_seg((4, 10), (50, 10), 0.5, 1), _seg((4, 13), (50, 13), 2.0, 2),
                                     _seg((30, 18), (30, 15.5), 0.5, 1), _seg((32.54, 18), (32.54, 13), 0.5, 2)])
    r = _evaluate(p, {"nets": {"VIN": {"V_V": 5.0, "source": "J1", "kind": "external"}},
                      "parts": {"J2": {"I_A": 1.0}, "J3": {"I_A": 0.5}}, "requirements": {"thermal": {"T_amb_C": 20}}})
    # R1 is a real shunt load on the same disconnected piece as J3.
    assert r["dc_open_rails"]["VIN"] == dict(note=EV.UNPOWERED_NOTE, loads=["J3@VIN", "R1@VIN"])
    assert not r["total"]["complete"]
    assert any(n.startswith(EV.DC_OPEN_RAILS + " VIN: " + EV.UNPOWERED_NOTE) for n in r["notes"])
    rows = {h["observer"]: h for h in r["harms"]}
    assert "dc:drop:J3@VIN" not in rows
    drop = rows["dc:drop:J2@VIN"]
    assert drop["dV_mV"] / (drop.get("copper_temp_factor") or 1.0) == pytest.approx(
        1.0 * (_R(39.0, 0.5) + _R(39.0, 2.0)) * 1e3, rel=0.03)


def test_unpowered_loads_reads_the_voltage_across_each_load_within_its_piece():
    """U3's supply sits 600 V below its source (a drop above its rail's 3.3 V): unpowered. U6's supply lies in a piece
    of the network without its source's pads: unpowered. U1, 0.1 V down: powered. On a -3.3 V rail the drop is read
    toward ground."""
    from haslam.excite import dc as DC
    dcp, _ = _plan()
    dcp.volts, dcp.pads = {"3V3": 3.3, "1V8": 1.8}, {}
    pc = {"J1.1": 0, "J1.2": 0, "U1.1": 0, "U1.2": 0, "U3.8": 0, "U3.1": 0, "U5.1": 0, "U5.2": 1, "U6.1": 2, "U6.2": 2}
    info = dict(net=NS(term_node={t: k for k, t in enumerate(pc)}, comp=list(pc.values())))
    V = {"J1.1": 0.0, "J1.2": 0.0, "U1.1": -0.1, "U1.2": 0.0, "U3.8": -600.0, "U3.1": 0.0, "U5.1": 0.0, "U5.2": 0.0,
         "U6.1": 0.0, "U6.2": 0.0}
    assert [ld["ref"] for ld in DC.unpowered_loads(dcp, V, info)] == ["U3", "U6"]
    dcp.volts = {"3V3": -3.3, "1V8": 1.8}
    V.update({"U1.1": 0.1, "U3.8": 600.0})
    assert [ld["ref"] for ld in DC.unpowered_loads(dcp, V, info)] == ["U3", "U6"]


def test_unpowered_loads_reads_a_synchronous_bucks_rail_at_its_inductor():
    """dj-bauer dac-pcb: +3.3V comes from a synchronous buck whose IC has no pad on the rail (the output current
    reaches it through the inductor), so the load's source pads were none and the check passed over the rail while
    0.1 A drove a cut-off piece of it 1.4 kV below the inductor. The inductor's pad on the rail is the source's."""
    from haslam.excite import dc as DC
    dcp, _ = _plan()
    dcp.feeds["3V3"] = dict(kind="cell", cell=dict(rect=None, ctrl="U9", ind="L9", vin="VIN", cls="buck", top="buck"), gnd=[])
    dcp.volts = {"3V3": 3.3, "1V8": 1.8}
    dcp.pads = {"U9": [("1", "VIN", "", ""), ("2", "SW", "", ""), ("3", "GND", "", "")],
                "L9": [("1", "SW", "", ""), ("2", "3V3", "", "")]}
    pc = {"L9.2": 0, "U9.3": 0, "U1.1": 0, "U1.2": 0, "U3.8": 0, "U3.1": 0, "U5.1": 0, "U5.2": 0, "U6.1": 0, "U6.2": 0}
    info = dict(net=NS(term_node={t: k for k, t in enumerate(pc)}, comp=list(pc.values())))
    V = {"L9.2": 0.0, "U9.3": 0.0, "U1.1": -0.1, "U1.2": 0.0, "U3.8": -1399.0, "U3.1": 0.0, "U5.1": 0.0, "U5.2": 0.0,
         "U6.1": 0.0, "U6.2": 0.0}
    assert [ld["ref"] for ld in DC.unpowered_loads(dcp, V, info)] == ["U3"]


def test_a_regulator_whose_input_has_no_forward_voltage_takes_its_rails_loads_with_it():
    """dj-bauer dac-pcb: after the +3.3V loads on the cut piece were left out, LDO and ferrite inputs on that piece
    still drew their rails' current through the divider (66 W). U5's input sits 600 V below 3V3's source: U6, on the
    1V8 rail U5 feeds, is left out; U1 and U3, read at the source, stay."""
    from haslam.excite import dc as DC
    dcp, _ = _plan()
    dcp.volts, dcp.pads = {"3V3": 3.3, "1V8": 1.8}, {}
    pc = {"J1.1": 0, "J1.2": 0, "U1.1": 0, "U1.2": 0, "U3.8": 0, "U3.1": 0, "U5.1": 0, "U5.2": 0, "U6.1": 0, "U6.2": 0}
    info = dict(net=NS(term_node={t: k for k, t in enumerate(pc)}, comp=list(pc.values())))
    V = {t: 0.0 for t in pc}
    V["U5.1"] = -600.0
    assert [ld["ref"] for ld in DC.unpowered_loads(dcp, V, info)] == ["U6"]
