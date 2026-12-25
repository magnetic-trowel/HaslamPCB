# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Spacing of widened power copper from what it couples (haslam.route.power_gap)."""
import math
from types import SimpleNamespace as NS

import pytest

from haslam.em.pnr import strip_L_per_mm
from haslam.route import power_copper as PC, power_gap as PG

ER = 4.5


def soft(**kw):
    a = dict(volts={"+5V": (4.75, 5.25), "+3V3": (3.135, 3.465)}, budgets={"SIG": 0.99, "+5V": 0.2375, "+3V3": 0.157},
             near={}, ground={"GND"}, switch={"SW"}, victims={"CLK", "FB"},
             roles={"CLK": "clock", "FB": "analog", "SIG": "signal"}, keep=set(), swings={"SW": (12.0, 5e-9)},
             rail_mm={"+5V": 40.0, "+3V3": 40.0}, switch_mm={"SW": 10.0}, width=1.0, er=ER)
    a.update(kw)
    return PG.SoftGaps(**a)


@pytest.mark.parametrize("w,h", [(0.2, 0.2), (1.0, 0.2), (1.0, 1.5)])
def test_far_strips_uncouple_and_the_strip_alone_is_the_microstrip(w, h):
    near, far = PG.pair(w, w, h, ER, 0.1), PG.pair(w, w, h, ER, 24.0)
    assert 0 < far[0] < near[0] / 20 and 0 < far[2] < near[2] / 20
    # the capacitance of a strip alone: the microstrip formula the evaluator uses, both within the formula's accuracy
    from haslam.em.cprice import strip_C_per_mm
    assert far[1] == pytest.approx(strip_C_per_mm(w, h, ER, True), rel=0.05)


def test_pickup_falls_with_the_gap():
    v = [PG.pair(1.0, 0.3, 0.2, ER, g) for g in PG.GRID]
    assert all(a[0] > b[0] and a[2] > b[2] for a, b in zip(v, v[1:]))


def test_a_steady_rail_beside_a_logic_signal_needs_no_gap_of_its_own():
    """A 5 V rail inside its 5 % tolerance moves 0.26 V; no share of that reaches a 3.3 V input's 0.99 V margin."""
    assert soft().gap("+5V", "SIG", 0.2, 0.2) == 0.0


def used(s, net, w, h, g, budget, n=1):
    cm, cg, kl = PG.pair(1.0, w, h, ER, g)
    return n * PG.SIDES * 0.05 * s.volts[net][1] * (cm / (cm + cg) + kl) / budget


def test_the_signal_budget_is_shared_by_the_rails_near_it():
    one, three = soft(volts={"HV": (20.0, 20.0)}), soft(volts={"HV": (20.0, 20.0)}, near={"SIG": 3})
    a, b = one.gap("HV", "SIG", 0.2, 0.2), three.gap("HV", "SIG", 0.2, 0.2)
    assert 0 < a < b
    assert used(one, "HV", 0.2, 0.2, a, 0.99) <= 1 and used(three, "HV", 0.2, 0.2, b, 0.99, n=3) <= 1


def test_the_rail_budget_is_shared_by_the_switch_nodes_near_it():
    """What the switch nodes put on a rail adds up to no more than its budget, on both sides of each."""
    n, h = 4, 0.2
    s = soft(near={"+5V": n}, swings={"SW": (5.25, 5e-10)}, switch_mm={"SW": 20.0}, rail_mm={"+5V": 100.0})
    g = s.gap("+5V", "SW", 0.5, h)
    assert g > soft(swings={"SW": (5.25, 5e-10)}, switch_mm={"SW": 20.0}, rail_mm={"+5V": 100.0}).gap("+5V", "SW", 0.5, h)
    L = strip_L_per_mm(1.0, h, t=1e-6) * 100.0
    total = n * PG.SIDES * L * PG.pair(1.0, 0.5, h, ER, g)[0] * 20.0 * 5.25 / 5e-10 ** 2
    assert total <= 0.2375


def test_a_budget_no_gap_meets_keeps_the_set_gap():
    """The estimate is an upper bound: it can show that a closer gap is safe, never that a wider one is needed."""
    assert soft(swings={"SW": (400.0, 1e-9)}).gap("+3V3", "SW", 0.5, 1.5) is None
    assert soft(budgets={"+5V": 1e-3}, swings={"SW": (12.0, 3e-10)}).gap("+5V", "SW", 0.5, 0.2) is None        # a reference's 1 mV


def test_missing_facts_keep_the_set_gap():
    assert soft(swings={}).gap("+5V", "SW", 0.5, 0.2) is None          # no edge known
    assert soft(volts={}).gap("+5V", "SIG", 0.2, 0.2) is None          # no rail voltage known
    assert soft(volts={}).gap("+5V", "SW", 0.5, 0.2) is None
    assert soft().gap("+5V", "NEW", 0.5, 0.2) is None                  # not known to be a logic signal
    assert soft(budgets={"+5V": None}).gap("+5V", "SW", 0.5, 0.2) is None


def test_what_is_not_modelled_keeps_the_set_gap():
    """Copper beside a clock changes its impedance, beside a crystal or RF node its tuning; a sensitive node's pickup
    from a rail rests on an unstated ripple."""
    s = soft(keep={"XTAL"})
    assert s.gap("+5V", "CLK", 0.2, 0.2) is None and s.gap("GND", "CLK", 0.2, 0.2) is None
    assert s.gap("+5V", "FB", 0.2, 0.2) is None
    assert s.gap("GND", "XTAL", 0.2, 0.2) is None


def test_ground_copper_has_no_swing():
    s = soft()
    assert s.gap("GND", "SIG", 0.2, 0.2) == 0.0 and s.gap("GND", "FB", 0.2, 0.2) == 0.0
    assert s.gap("GND", "SW", 0.5, 0.2) == 0.0


def test_the_pass_uses_the_smaller_of_the_two_gaps():
    pc = PC.PowerCopper.__new__(PC.PowerCopper)
    pc.o = dict(PC.DEFAULTS)
    pc.antenna_fps, pc.power, pc.ground, pc.switch, pc.victims = {"ANT"}, {"+5V", "HV"}, {"GND"}, {"SW"}, {"CLK"}
    pc.h = {"F.Cu": 0.2}
    pc.sp = NS(need=lambda it, net, kind, layer: 0.15)
    pc.soft = soft(volts={"+5V": (5.0, 5.0), "HV": (60.0, 60.0)})
    sw = NS(net="SW", kind="track", width=0.5, fp=None)
    assert pc._extra(sw, "F.Cu", "F.Cu") == PC.DEFAULTS["victim_gap_max"]       # no net given: the set gap
    assert pc._extra(sw, "F.Cu", "F.Cu", "GND") is None                         # the board's clearance is all
    sig = NS(net="SIG", kind="track", width=0.1, fp=None)
    assert pc._extra(sig, "F.Cu", "F.Cu", "+5V") is None
    assert pc._extra(sig, "F.Cu", "F.Cu", "HV") == pc._extra(sig, "F.Cu", "F.Cu") == 0.3
    clk = NS(net="CLK", kind="track", width=0.2, fp=None)
    assert pc._extra(clk, "F.Cu", "F.Cu", "+5V") == PC.victim_gap(0.2)
    assert pc._extra(NS(net="SW", kind="pad", width=0, fp="ANT"), "F.Cu", "F.Cu", "+5V") == PC.DEFAULTS["antenna_gap"]
    pc.soft = None
    assert pc._extra(sig, "F.Cu", "F.Cu", "+5V") == 0.3


def circuit(pins, rails, subs=None):
    """The evaluator's Board of named IC pins {"U1.1": (net, pin name)}."""
    from haslam.excite.circuit import Circuit
    from haslam.excite.models import Board
    bd = Board(Circuit("GND"), "GND", {"GND"}, dict(rails), {}, {}, {})
    for tok, (net, fn) in pins.items():
        ref = tok.split(".")[0]
        bd.pads_of.setdefault(net, []).append(tok)
        bd.net_of[tok], bd.pin_fn[tok] = net, fn
        bd.part_kind[ref] = ("ic", (subs or {}).get(ref, "mcu"), "")
        bd.ic_nodes.setdefault(ref, {"g": "g"})
        if net in rails:
            bd.ic_nodes[ref][net] = net
    return bd


@pytest.mark.parametrize("fn,want", [("SDA", 0.3 * 3.135), ("AREF", None), ("VREF+", None), ("GPIO26_ADC0", None), ("PA0", None),
                                     ("", None), ("XOUT", None), ("PG", None)])
def test_the_logic_budget_goes_only_to_nets_known_to_be_logic(fn, want):
    from haslam.excite.receivers import logic_margin
    bd = circuit({"U1.1": ("N", fn), "U1.2": ("+3V3", "VDD")}, {"+3V3": 3.3})
    got = logic_margin(bd, {}, "N", {"+3V3": (3.135, 3.465)})
    assert got == (None if want is None else pytest.approx(want))
    assert logic_margin(bd, {}, "N", {}) is None                       # its supply is not known


def test_an_analog_pin_on_a_logic_net_decides():
    from haslam.excite.receivers import logic_margin
    v = {"+3V3": (3.3, 3.3)}
    port = circuit({"U1.1": ("N", "SDA"), "U2.1": ("N", "PA0"), "U1.2": ("+3V3", "VDD")}, {"+3V3": 3.3})
    adc = circuit({"U1.1": ("N", "SDA"), "U2.1": ("N", "AIN0"), "U1.2": ("+3V3", "VDD")}, {"+3V3": 3.3}, {"U2": "adc_dac"})
    assert logic_margin(port, {}, "N", v) == pytest.approx(0.99) and logic_margin(adc, {}, "N", v) is None


@pytest.mark.parametrize("net,pins,want", [
    ("+3V3", {"U1.1": ("+3V3", "VDD")}, 0.05 * 3.3), ("+3V3", {"U1.1": ("+3V3", "VDD"), "U1.2": ("+3V3", "VDDA")}, 0.033),
    ("+3.3VA", {"U1.1": ("+3.3VA", "VDD")}, 0.033), ("VREF+", {"U1.1": ("VREF+", "VREF+")}, 1e-3),
    ("+3V3", {"U1.1": ("+3V3", "")}, None), ("+3V3", {}, None)])
def test_a_rail_has_the_budget_of_what_it_feeds(net, pins, want):
    from haslam.excite.observe import rail_budget
    got = rail_budget(circuit(pins, {net: 3.3}), net, 3.3)
    assert got == (None if want is None else pytest.approx(want))


def test_only_a_stated_or_part_bounded_voltage_is_known():
    b = dict(volts_belief=dict(interval=[4.75, 5.25]))
    nets = {"+5V": dict(role="rail", volts=5.0, **b), "GUESS": dict(role="rail", volts=14.1, volts_assumed=dict(interval=[0.8, 250])),
            "HV": dict(role="rail", volts=14.1, volts_assumed=dict(interval=[0.8, 250], by_parts=True)),
            "-12V": dict(role="rail", volts=-12.0), "N": dict(role="signal", volts=1.0)}
    assert PG.known_volts(dict(nets=nets)) == {"+5V": (4.75, 5.25), "HV": (0.8, 250.0), "-12V": (12.0, 12.0)}


def test_the_brief_says_which_assumed_voltages_the_parts_bound():
    from haslam.circuit.resolve import resolve
    nets = {"A": dict(role="rail", volts=None, volts_belief=dict(interval=[0.8, 25.0])), "B": dict(role="rail", volts=None),
            "+5V": dict(role="rail", volts=5.0)}
    resolve(dict(nets=nets, structures=[], parts={}))
    assert nets["A"]["volts_assumed"].get("by_parts") and "by_parts" not in nets["B"]["volts_assumed"]


def test_the_edge_is_the_evaluators_and_every_leg_of_a_bridge_switches(monkeypatch):
    from haslam.excite import evaluate, models, sources
    P = {"cell:a": {"V": NS(lo=4.75, hi=5.25), "t_v": NS(lo=2e-9, hi=9e-9)}}
    monkeypatch.setattr(models, "build", lambda *a: None)
    monkeypatch.setattr(sources, "add_all", lambda *a, **k: [NS(name="cell:a", kind="cell", meta=dict(sw="OUT1"))])
    monkeypatch.setattr(evaluate, "ledger_for", lambda *a: (P, None))
    brief = dict(structures=[dict(kind="commutation_cell", sw="OUT1", sw_nets=["OUT1", "OUT2"])])
    assert PG._swings(None, brief, {}) == {"OUT1": (5.25, 2e-9), "OUT2": (5.25, 2e-9)}


def test_neighbours_are_counted_within_reach():
    from shapely.geometry import LineString

    def trk(net, y, layer="F.Cu"):
        return NS(kind="track", net=net, r=0.1, geom=LineString([(0, y), (10, y)]))
    items = {"F.Cu": [trk("SIG", 0), trk("+5V", 1), trk("+3V3", -1), trk("FAR", 30), trk("GND", 0.5)], "B.Cu": [trk("SW", 0)]}
    pc = NS(sp=NS(cu=["F.Cu", "B.Cu"], items=items), adj={"F.Cu": ["B.Cu"], "B.Cu": ["F.Cu"]}, power={"+5V", "+3V3", "FAR"},
            ground={"GND"}, switch={"SW"})
    assert PG._near(pc, 2.0) == {"SIG": 2, "+5V": 1, "+3V3": 1}
