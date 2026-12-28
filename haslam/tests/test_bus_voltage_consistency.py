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
from haslam.excite import harm as HA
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


def _controller(bus, vin, link="0R", value="LM25143RHAR", vcc="VCC", names=("VIN", "VCC"), more=(), extra=()):
    """A buck controller with its two transistors outside; its VIN pin on net `vin`, behind resistor `link` from the bus.
    value: a part the library has no record of; names: its input and regulator pins' names; more: further pins (name, net); extra: further parts."""
    parts = [
        fp("J1", "Conn_01x02", "Connector_Generic:Conn_01x02", [("1", bus, "", "passive"), ("2", "GND", "", "passive")]),
        IC("U2", value, "Package_DFN_QFN:VQFN-20", [
            ("1", names[0], vin, "power_in"), ("2", "GND", "GND", "power_in"), ("3", "SW", "SW", "output"), ("4", "HO", "HG", "output"),
            ("5", "LO", "LG", "output"), ("6", "FB", "FB", "input"), ("7", names[1], vcc, "power_out"),
            *((str(8 + i), f, n, "input") for i, (f, n) in enumerate(more))]),
        Q("Q1", "CSD18540Q5B", "HG", bus, "SW"), Q("Q2", "CSD18510Q5B", "LG", "SW", "GND"),
        C("C1", "10u", bus, "GND"), C("C2", "10u", bus, "GND"), C("C3", "100n", vin, "GND"), C("C4", "2u2", vcc, "GND"),
        L("L1", "2u2", "SW", "+5V"), C("C5", "22u", "+5V", "GND"), C("C6", "22u", "+5V", "GND"),
        R("R1", "52k3", "+5V", "FB"), R("R2", "10k", "FB", "GND")]
    return board(parts + list(extra) + ([R("R3", link, bus, vin)] if vin != bus else []))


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
    # a resistor that is left off the board ties nothing
    for value in ("0R DNP", "0R/DNP", "0R NM", "0 (not fitted)", "NA(0R/R0402)"):
        assert B.build(_controller("+24V", "5V_VIN", link=value))["nets"]["5V_VIN"]["volts"] == 5.0, value


def _bus_and_input(**volts):
    br = B.build(_controller("+24V", "5V_VIN"), facts={"nets": {n: {"V_V": v} for n, v in volts.items()}})
    cell = next(s for s in br["structures"] if s.get("kind") == "commutation_cell")
    return br["nets"]["+24V"]["volts"], br["nets"]["5V_VIN"]["volts"], cell["excite"]["V"], br["facts"]["unmatched"]


def test_volts_stated_on_either_side_of_a_0_ohm_resistor_hold_for_both():
    assert _bus_and_input(**{"5V_VIN": 23.0}) == (23.0, 23.0, 23.0, [])
    assert _bus_and_input(**{"+24V": 26.0}) == (26.0, 26.0, 26.0, [])
    bus, vin, cell, said = _bus_and_input(**{"5V_VIN": 23.0, "+24V": 26.0})
    assert (bus, vin, cell) == (26.0, 23.0, 26.0)
    assert len(said) == 1 and "23 V" in said[0] and "26 V" in said[0] and "0-ohm" in said[0]
    assert _bus_and_input(**{"5V_VIN": 24.0, "+24V": 24.0})[3] == []


def _room(V, va, below=None):
    return O.input_room(V, dict(abs=va, below=below), 0.05)


def test_an_input_pins_room_ends_below_ground_too():
    """The noise has both signs. A 100 V part on a 5 V bus stands 80 V upwards, and 5.3 V downwards."""
    assert _room(5.0, 100.0) == (pytest.approx(5.3), "below")                       # the usual -0.3 V, assumed
    assert _room(5.0, 100.0, below=0.5) == (pytest.approx(5.5), "below")            # the record's
    assert _room(12.0, 16.0) == (pytest.approx(1.6), "above")
    assert _room(42.0, 45.0)[0] == pytest.approx(2.1)                               # above the derated line: the plain 5 %


def test_a_negative_swing_past_the_pins_rating_is_priced():
    """LM5146 (100 V) on a 5 V bus: a 40 V peak was within the limit, though half of its edges take the pin to -35 V."""
    b = _controller("+5V", "+5V", value="LM5146RGYR")
    _, o, _ = _supply(b, "+5V")
    assert o.bound == pytest.approx(5.3) and "-0.3 V (Texas Instruments LM5146" in o.basis
    assert "undervoltage lockout is not judged" in o.basis
    val = dict(I_A=10.0, t_i_s=5e-9, f_sw_Hz=5e5)                                   # 20 nH: 40 V
    u, d = HA.pair_u("supply", o.bound, 0.0, 20e-9, val, O.rx_at(o))
    assert d["volts"] == pytest.approx(40.0) and u == pytest.approx(40 / 5.3)


def _rated(b, net):
    br = B.build(b)
    bd = M.build(b, br)
    srcs = S.add_all(bd, br)
    P, led = ledger_for(bd, br, srcs, None)
    o = next(o for o in O.rate_victims(O.observers(bd, br, srcs), P, led, bd, br, srcs) if o.name == f"supply:U2:{net}")
    return br, o, P, led.get(o.name, "rx_budget_V"), srcs


def test_the_room_follows_the_bus_voltage_of_the_corner():
    """A bus of unknown voltage: a corner's noise and its room are at one voltage. An aggressor on another bus gets a sample of it."""
    br, o, P, p, srcs = _rated(_controller("VIN_RAW", "VIN_RAW", value="LM5146RGYR"), "VIN_RAW")
    lo, hi = br["nets"]["VIN_RAW"]["volts_assumed"]["interval"]
    assert p.lo == pytest.approx(min(_room(v, 100.0, 0.3)[0] for v in (lo, hi)))
    assert p.hi == pytest.approx((0.85 * 100 + 0.3) / 2)                            # where the ways up and down are equal
    cell = next(s for s in srcs if s.kind == "cell")
    v = P[cell.name]["V"]
    assert not any(k[0] == "rx" and k[1] == o.name for k in P[cell.name] if isinstance(k, tuple))
    for volts in (lo, 20.0, hi):
        assert O.rx_at(o, cell.name, {(v.subject, v.name): volts}) == (pytest.approx(_room(volts, 100.0, 0.3)[0]), None)
    for s in srcs:
        if s.kind != "cell":
            q = P[s.name][("rx", o.name, "rx_bus_V")]
            assert (q.lo, q.hi) == (lo, hi) and O.rx_at(o, s.name, {(q.subject, q.name): lo})[0] == pytest.approx(_room(lo, 100.0, 0.3)[0])


def test_the_range_of_an_assumed_rating_covers_its_steps():
    """The next standard rating rises in steps with the bus, so the ends of the bus's range miss the least and the largest room."""
    br, _, _, p, _ = _rated(_controller("VIN_RAW", "VIN_RAW"), "VIN_RAW")
    lo, hi = br["nets"]["VIN_RAW"]["volts_assumed"]["interval"]
    fine = [_room(lo + (hi - lo) * k / 20000, None)[0] for k in range(20001)]
    assert p.lo == pytest.approx(min(fine), rel=2e-3) and p.hi == pytest.approx(max(fine), rel=2e-3)


def test_a_controllers_input_pin_is_held_to_its_rating_not_to_a_logic_margin():
    """Its logic runs on its own regulator's output (VCC, with its own capacitor), which keeps the logic margin."""
    b = _controller("+24V", "+24V")
    _, o, led = _supply(b, "+24V")
    assert o.bound == pytest.approx(0.85 * 30 - 24)                 # assumed: the standard rating from 1.25 x 24 V, and asked
    assert [p.source for p in led.params.values() if p.subject == o.name] == ["prior"]
    assert "parts.U2.pins.VIN.margin_V (the peak deviation the pin stands in both directions" in led.get(o.name, "rx_budget_V").basis
    _, o, _ = _supply(b, "+24V", {"parts": {"U2": {"pins": {"VIN": {"margin_V": 14.0}}}}})
    assert (o.bound, o.src_class) == (14.0, "intent")


@pytest.mark.parametrize("vcc, names, more, extra", [
    ("+24V", ("VIN", "VCC"), (), ()),                                              # no regulator between: its logic is on the bus
    ("VCC", ("VIN", "VCC"), (("VM", "+24V"), ("VDRAIN", "+24V")), ()),             # a bridge driver: its supply and drain sense
    ("VCC", ("VIN", "VCC"), (("CSP", "+24V"),), ()),                               # the current sense of an input shunt
    ("+24V", ("VIN", "VCC"), (("VDDA", "VDDA"),), (R("R9", "10R", "+24V", "VDDA"),)),      # VCC on the bus, VDDA behind 10 ohm
    ("VDDA", ("VIN", "VDDA"), (), (R("R9", "10R", "+24V", "VDDA"),)),              # only a filtered supply, no regulator
    ("VCC", ("VIN", "VCC"), (("FREQ", "+24V"),), ()),                              # a strap of unknown tolerance
])
def test_another_pin_on_the_input_net_keeps_its_own_limit(vcc, names, more, extra):
    _, o, _ = _supply(_controller("+24V", "+24V", vcc=vcc, names=names, more=more, extra=extra), "+24V")
    assert o.bound == pytest.approx(0.05 * 24)


def test_a_stated_margin_always_holds():
    """Also where the net keeps the 5 %; and it speaks for its own pin only."""
    b = _controller("+24V", "+24V", vcc="+24V")

    def said(**m):
        return _supply(b, "+24V", {"parts": {"U2": {"pins": {k: {"margin_V": v} for k, v in m.items()}}}})[1]
    assert (said(VIN=5.0, VCC=3.0).bound, said(VIN=5.0, VCC=3.0).src_class) == (3.0, "intent")
    assert (said(VIN=0.4).bound, said(VIN=0.4).src_class) == (0.4, "intent")       # tighter than the 5 %
    o = said(VIN=5.0)
    assert o.bound == pytest.approx(1.2) and "parts.U2.pins.VCC.margin_V" in o.basis
    p = said(VIN=[1.0, 2.0, 3.0], VCC=9.0).meta["rx"].budget
    assert (p.lo, p.typ, p.hi) == (1.0, 2.0, 3.0)


def test_each_input_and_enable_pin_has_a_limit_of_its_own():
    """LM5146 (100 V, -0.3 V) on a 5 V bus with EN, or a second input pin, on the net."""
    def said(more, **m):
        b = _controller("+5V", "+5V", value="LM5146RGYR", more=more)
        return _supply(b, "+5V", {"parts": {"U2": {"pins": {k: {"margin_V": v} for k, v in m.items()}}}} if m else None)[1].bound
    en, two = (("EN", "+5V"),), (("AVIN", "+5V"),)
    assert said(en) == said(en, VIN=26.0) == pytest.approx(5 - 1.5 + 0.04)          # the enable pin's threshold holds
    assert said(en, EN=50.0) == pytest.approx(5.3)                                  # the input pin's rating below ground holds
    assert said(en, EN=50.0, VIN=26.0) == 26.0 and said(en, VIN=2.0) == 2.0
    assert said(two) == said(two, AVIN=26.0) == said(two, VIN=26.0) == pytest.approx(5.3)
    assert said(two, AVIN=26.0, VIN=30.0) == 26.0


def test_a_stated_margin_past_the_way_down_is_kept_and_said():
    b = _controller("+5V", "+5V", value="LM5146RGYR")
    br = B.build(b)
    bd = M.build(b, br)
    srcs = S.add_all(bd, br)
    for margin, notes in ((26.0, 1), (5.0, 0)):
        facts, bd.assumptions = {"parts": {"U2": {"pins": {"VIN": {"margin_V": margin}}}}}, []
        P, led = ledger_for(bd, br, srcs, facts)
        o = next(o for o in O.rate_victims(O.observers(bd, br, srcs), P, led, bd, br, srcs, facts) if o.name == "supply:U2:+5V")
        said = [a for a in bd.assumptions if "margin_V" in a]
        assert o.bound == margin and len(said) == notes
        assert not said or "both directions" in said[0] and "5.3 V" in said[0]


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
