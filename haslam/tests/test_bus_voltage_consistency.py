# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""One circuit, one bus voltage: a converter cell's switched voltage and its observers must not depend on how the
board's copper is drawn, and a stated operating point is the voltage the cell is judged at."""
from types import SimpleNamespace

import pytest
from shapely.geometry import box

from circuit_fixtures import IC, C, D, L, Q, R, board, fp
from haslam.board.model import Zone
from haslam.circuit import brief as B
from haslam.excite import evaluate as E
from haslam.excite import models as M
from haslam.excite import observe as O
from haslam.excite import sources as S
from haslam.excite.evaluate import ledger_for

CELL = "cell:buck:U2"
VIN = "Net-(D2-K)"


def _parts():
    """USB VBUS through a Schottky to an unnamed net that feeds a small buck (a weather station's supply)."""
    return [
        fp("J1", "USB_C", "Connector_USB:USB_C_Receptacle", [("A4", "Vusb", "VBUS", "passive"), ("A1", "GND", "GND", "passive")]),
        D("D2", "D_Schottky", VIN, "Vusb", lib="Diode_SMD:D_SMA"),
        IC("U2", "TLV62569", "Package_TO_SOT_SMD:SOT-23-5", [
            ("1", "EN", VIN, "input"), ("2", "GND", "GND", "power_in"), ("3", "SW", "SW", "power_out"),
            ("4", "VIN", VIN, "power_in"), ("5", "FB", "FB", "input")]),
        C("C3", "10u", VIN, "GND", lib="Capacitor_SMD:C_0805_2012Metric"),
        L("L1", "2u2", "SW", "+Vin"), C("C2", "22u", "+Vin", "GND", lib="Capacitor_SMD:C_0805_2012Metric"),
        R("R1", "100k", "+Vin", "FB"), R("R2", "22k", "FB", "GND"),
    ]


def _cell_V(b, intent=None):
    br = B.build(b, facts=intent)
    bd = M.build(b, br)
    srcs = S.add_all(bd, br, intent=intent)
    P, _ = ledger_for(bd, br, srcs, intent)
    s = next(x for x in srcs if x.kind == "cell")
    return br, P[s.name]["V"]


def test_a_nets_role_and_voltage_do_not_follow_its_copper_style():
    """The buck's input net drawn with tracks was a signal with no voltage (bus prior 12 V [3.3, 48]); the same net
    with a pour was a rail at its source's voltage less the diode: one cell, two overshoot bounds."""
    tracks = board(_parts())
    pour = board(_parts())
    pour.zones = [Zone(uuid="z1", name="", net=VIN, layers=["F.Cu"], outline=box(0, 0, 5, 5))]
    (br_t, v_t), (br_p, v_p) = _cell_V(tracks), _cell_V(pour)
    for br in (br_t, br_p):
        assert br["nets"][VIN]["role"] == "rail"
        assert br["nets"][VIN]["source"]["upstream"] == "Vusb"            # the circuit says where it comes from
    assert br_t["nets"][VIN]["volts"] == br_p["nets"][VIN]["volts"] == pytest.approx(4.6)
    assert (v_t.typ, v_t.lo, v_t.hi, v_t.source) == (v_p.typ, v_p.lo, v_p.hi, v_p.source)
    assert v_t.source == "board" and v_t.hi < 6.0
    # and a pour alone makes no rail: a two-pad net between passives stays what its circuit says
    odd = board(_parts() + [R("R9", "1k", "X1", "X2"), C("C9", "1n", "X1", "GND")])
    odd.zones = [Zone(uuid="z2", name="", net="X1", layers=["F.Cu"], outline=box(0, 0, 5, 5))]
    assert B.build(odd)["nets"]["X1"]["role"] != "rail"


def test_a_stated_operating_point_is_the_switched_voltage():
    """cells.<id>.V_in_V was used for the cell's current only; its switched voltage came from the board (or a prior)
    beside it. Stated, it is the voltage the cell is judged at, in the ledger and in the brief alike."""
    parts = [p for p in _parts() if p.ref not in ("D2", "J1")]                # nothing on the board gives a voltage
    b = board(parts)
    assert _cell_V(b)[1].source == "prior"
    facts = {"cells": {CELL: {"I_out_A": 1.0, "V_in_V": [4.5, 5.0, 5.5], "V_out_V": 3.3}}}
    br, v = _cell_V(b, facts)
    assert (v.typ, v.lo, v.hi, v.source) == (5.0, 4.5, 5.5, "intent")
    cell = next(s for s in br["structures"] if s.get("id") == CELL)
    assert cell["excite"]["V"] == 5.0 and cell["excite"]["interval"]["V"] == [4.5, 5.5]
    # the cell's own V_V still wins; and the board's reading no longer does over a stated operating point
    assert _cell_V(b, {"cells": {CELL: {"V_V": 4.0, "V_in_V": 5.0}}})[1].typ == 4.0
    assert _cell_V(board(_parts()), facts)[1].typ == 5.0


def test_a_cells_own_input_pin_is_not_its_supply_victim():
    """The supply observer at the controller's own input pin reads the cell's own L di/dt, which its overshoot
    observation already judges: not a second harm of that cell. Other aggressors there, other parts on the rail and
    the cell's overshoot stay."""
    cell = SimpleNamespace(kind="cell", meta=dict(cell=CELL, bus=VIN))
    other = SimpleNamespace(kind="cell", meta=dict(cell="cell:buck:U9", bus="+12V"))
    core = SimpleNamespace(kind="core", meta=dict(net="+3V3"))
    own = SimpleNamespace(kind="supply", meta=dict(ref="U2", rail=VIN))
    parts = {CELL: {"U2"}, "cell:buck:U9": {"U9"}}
    assert E.own_input_pin(own, cell, parts)
    assert not E.own_input_pin(own, other, parts) and not E.own_input_pin(own, core, parts)
    assert not E.own_input_pin(SimpleNamespace(kind="supply", meta=dict(ref="U5", rail=VIN)), cell, parts)
    assert not E.own_input_pin(SimpleNamespace(kind="supply", meta=dict(ref="U2", rail="+Vin")), cell, parts)
    assert not E.own_input_pin(SimpleNamespace(kind="overshoot", meta=dict(source="x")), cell, parts)


def test_external_switch_does_not_hide_its_controllers_supply_response():
    parts = {CELL: {"U2", "Q1"}}
    cell = SimpleNamespace(kind="cell", meta=dict(cell=CELL, bus=VIN), pa="Q1.1", pb="Q1.3")
    observer = SimpleNamespace(kind="supply", meta=dict(ref="U2", rail=VIN))
    assert not E.own_input_pin(observer, cell, parts)
    observer.meta["ref"] = "Q1"
    assert E.own_input_pin(observer, cell, parts)
    cell.pa, cell.pb = None, "U2.4"
    observer.meta["ref"] = "U2"
    assert E.own_input_pin(observer, cell, parts)


def _controller(bus, vin, link="0R", value="LM25145RGYR", vcc="VCC"):
    """A buck controller with its two transistors outside; its VIN pin on net `vin`, behind resistor `link` from the bus."""
    parts = [
        fp("J1", "Conn_01x02", "Connector_Generic:Conn_01x02", [("1", bus, "", "passive"), ("2", "GND", "", "passive")]),
        IC("U2", value, "Package_DFN_QFN:VQFN-20", [
            ("1", "VIN", vin, "power_in"), ("2", "GND", "GND", "power_in"), ("3", "SW", "SW", "output"), ("4", "HO", "HG", "output"),
            ("5", "LO", "LG", "output"), ("6", "FB", "FB", "input"), ("7", "VCC", vcc, "power_out")]),
        Q("Q1", "CSD18540Q5B", "HG", bus, "SW"), Q("Q2", "CSD18510Q5B", "LG", "SW", "GND"),
        C("C1", "10u", bus, "GND"), C("C2", "10u", bus, "GND"), C("C3", "100n", vin, "GND"), C("C4", "2u2", vcc, "GND"),
        L("L1", "2u2", "SW", "+5V"), C("C5", "22u", "+5V", "GND"), C("C6", "22u", "+5V", "GND"),
        R("R1", "52k3", "+5V", "FB"), R("R2", "10k", "FB", "GND")]
    return board(parts + ([R("R3", link, bus, vin)] if vin != bus else []))


def _supply(b, net, facts=None):
    br = B.build(b, facts=facts or False)
    bd = M.build(b, br)
    srcs = S.add_all(bd, br, intent=facts)
    P, L_ = ledger_for(bd, br, srcs, facts)
    obs = O.rate_victims(O.observers(bd, br, srcs), P, L_, bd, br, srcs, facts)
    return br, next(o for o in obs if o.name == f"supply:U2:{net}"), L_


def test_a_controllers_input_behind_a_0_ohm_resistor_is_its_bus():
    """A 5 V buck's block names its input net "5V_VIN"; a 0-ohm resistor ties it to the bus. It was a 5 V rail."""
    br = B.build(_controller("+24V", "5V_VIN"))
    assert br["nets"]["5V_VIN"]["volts"] == 24.0 and br["nets"]["5V_VIN"]["volts_assumed"]["source"] == "derived"
    assert B.build(_controller("+24V", "5V_VIN", link="10R"))["nets"]["5V_VIN"]["volts"] == 5.0       # a filter, not a link
    # an assumed bus does not refute a name's voltage that lies in its range
    assert B.build(_controller("VIN_RAW", "9V_VIN"))["nets"]["9V_VIN"]["volts"] == 9.0
    # stated volts stand
    br = B.build(_controller("+24V", "5V_VIN"), facts={"nets": {"5V_VIN": {"V_V": 23.0}}})
    assert br["nets"]["5V_VIN"]["volts"] == 23.0


def test_a_controllers_input_pin_is_held_to_its_rating_not_to_a_logic_margin():
    """Its logic runs on its own regulator's output (VCC, with its own capacitor), which keeps the logic margin."""
    b = _controller("+24V", "+24V")
    _, o, led = _supply(b, "+24V")
    assert o.bound == pytest.approx(0.85 * 30 - 24)                 # assumed: the standard rating from 1.25 x 24 V, and asked
    assert [p.source for p in led.params.values() if p.subject == o.name] == ["prior"]
    assert "parts.U2.pins.VIN.margin_V" in led.get(o.name, "rx_budget_V").basis
    _, o, _ = _supply(b, "+24V", {"parts": {"U2": {"pins": {"VIN": {"margin_V": 14.0}}}}})
    assert (o.bound, o.src_class) == (14.0, "intent")
    # VCC on the input net itself: no regulator between, the logic margin stays
    _, o, _ = _supply(_controller("+24V", "+24V", vcc="+24V"), "+24V")
    assert o.bound == pytest.approx(0.05 * 24)


def test_a_converters_rectified_output_is_a_rail_by_the_circuit():
    """A boost's output on an unnamed net (a solar charger's): a diode from the switch node to a net with capacitors to
    ground. It was a rail only by its pour; the circuit says it without one. A bootstrap diode's net and a buck's
    catch diode make none."""
    boost = [
        fp("J1", "PV", "Connector_Generic:Conn_01x02", [("1", "/PV+", "", ""), ("2", "GND", "", "")]),
        IC("U1", "SPV1040", "Package_SO:TSSOP-8", [("1", "MPP", "MPP", ""), ("2", "GND", "GND", ""), ("3", "LX", "LX", ""),
                                                    ("4", "VOUT", "Net-(C4-Pad1)", ""), ("5", "XSHUT", "/PV+", "")]),
        L("L1", "10uH", "/PV+", "LX"), D("D1", "15MQ040N", "Net-(C4-Pad1)", "LX", lib="Diode_SMD:D_SMA"),
        C("C1", "10uF", "/PV+", "GND"), C("C4", "100nF", "Net-(C4-Pad1)", "GND"), C("C5", "10uF", "Net-(C4-Pad1)", "GND"),
        R("R6", "0R47", "Net-(C4-Pad1)", "OUT"),
    ]
    br = B.build(board(boost))
    n = br["nets"]["Net-(C4-Pad1)"]
    assert n["role"] == "rail" and any("rectified output" in e["fact"] for e in n["evidence"])
    assert B.build(board(_parts()))["nets"].get("SW", {}).get("role") != "rail"       # the buck's switch node itself
