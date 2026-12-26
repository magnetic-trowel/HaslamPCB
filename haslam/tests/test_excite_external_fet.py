# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A converter whose switches are parts of their own takes each switch's values from that part's record, not from the
controller's (haslam.excite.params.external_fets)."""
from types import SimpleNamespace as NS

import pytest

from haslam.excite import dc as DC
from haslam.excite import evaluate as EV
from haslam.excite import heat as H
from haslam.excite import params as PA
from haslam.excite.beliefs import Ledger, Param, lookup
from haslam.parts import board, commutation

HI, LO = "AO3400A", "AON7410"


def _ledger(high=HI, low=LO, ctrl="NOSUCHIC", cls="buck", intent=None, integrated=False, inside=None, twins=False, more=None):
    """more: {pad: (net, pin name)} beside the inductor's; inside: the one switch the controller holds; twins: Q3 beside Q2."""
    part = lambda ref, kind, value, sub=None: dict(ref=ref, kind=kind, subtype=sub, value=value, lib_id="")      # noqa: E731
    parts = {"u": part("U1", "ic", ctrl, "regulator_switching"), "h": part("Q1", "transistor", high), "l": part("Q2", "transistor", low),
             "i": part("L1", "inductor", "10uH 5A"), **({"l2": part("Q3", "transistor", low)} if twins else {})}
    pads = dict({"L1.1": ("SW", ""), "L1.2": ("VOUT", "")}, **(more or {}), **(TWIN if twins else {}))
    vin, vout = ("VOUT", "VIN") if cls == "boost" else ("VIN", "VOUT")
    st = {"id": "c", "kind": "commutation_cell", "class": cls, "controller": "u", "inductor": "i", "sw": "SW", "vin": "VIN", "vout": "VOUT",
          "rail": vin, "excite": dict(f_sw_Hz=3e5, I=3.0), "loop": [], "switches": dict(high="u", low="u") if integrated else dict(dict(high="h", low="l"), **({inside: "u"} if inside else {}))}
    volts = {"VIN": 12.0, "VOUT": 5.0} if cls == "buck" else {"VIN": 5.0, "VOUT": 12.0}
    brief = dict(parts=parts, structures=[st], nets={n: dict(volts=v) for n, v in volts.items()})
    s = NS(name="cell:c", kind="cell", meta=dict(cell="c", cls=cls, bus=vin, sw="SW"))
    bd = NS(part_kind={}, inductors={}, _sides={}, net_of={t: v[0] for t, v in pads.items()},
            pin_fn={t: v[1] for t, v in pads.items()}, pads_of={n: [t for t, v in pads.items() if v[0] == n] for n, _ in pads.values()}, grounds={"GND"}, cell_refs={}, _drill={})
    P, _ = EV.ledger_for(bd, brief, [s], intent or {})
    return P["cell:c"], s, brief, st


@pytest.mark.parametrize("cls, main, sync", [("buck", ("Q1", HI), ("Q2", LO)), ("boost", ("Q2", LO), ("Q1", HI))])
def test_each_switch_takes_its_own_records_values(cls, main, sync):
    P, *_ = _ledger(cls=cls)
    for name, (ref, text) in (("R_on", main), ("R_on_sync", sync)):
        assert (P[name].typ, P[name].lo, P[name].hi) == lookup(text)["r_on_ohm"][:3]
        assert P[name].source == "part_table" and P[name].basis.startswith(f"{ref}: ") and text in P[name].basis
    c = P["C_sw"]
    assert (c.typ, c.lo, c.hi) == pytest.approx([a + b for a, b in zip(lookup(HI)["c_sw_F"][:3], lookup(LO)["c_sw_F"][:3])])
    assert c.source == "part_table" and "Q1 C_oss" in c.basis and "Q2 C_oss" in c.basis


def test_a_stated_on_resistance_wins_and_an_unknown_part_stays_a_prior():
    P, *_ = _ledger(high="NOSUCHFET", intent={"parts": {"Q2": {"R_on_ohm": 0.05}}})
    assert "R_on" not in P and P["R_on_sync"].typ == 0.05 and P["R_on_sync"].source == "intent"
    assert P["C_sw"].source == "prior" and "Q1 C_oss 30-1000 pF (no record of it)" in P["C_sw"].basis


def test_an_integrated_switch_takes_the_controllers_values_only():
    assert "r_on_ohm" in lookup("TPS54331")
    P, _, brief, st = _ledger(ctrl="TPS54331", integrated=True)
    assert PA.external_fets(st, brief) == {} and "R_on_sync" not in P
    assert P["R_on"].typ == lookup("TPS54331")["r_on_ohm"][0]


def test_the_controllers_class_rating_does_not_bound_an_external_switchs_current():
    """An unrated controller's class prior is that of converters with the switch inside; here the FETs and L1 carry it."""
    _, s, *_ = _ledger()
    rated = [r["what"] for r in s.meta["default_load"]["ratings"]]
    assert not any("controller" in w for w in rated) and any("switch Q1" in w for w in rated)
    _, s, *_ = _ledger(integrated=True)
    assert any("class prior" in r["what"] for r in s.meta["default_load"]["ratings"])


def _cell(**kw):
    return dict(dict(id="c", cls="buck", src="cell:c", vin="VIN", vout="VOUT", sw="SW", ctrl="U1", rect=None, high="Q1", low="Q2", ind="L1",
                     parts=set()), **kw)


def test_each_switch_conducts_through_its_own_resistance():
    P, *_ = _ledger()
    bd = NS(part_kind={}, circuit=NS(elems=[]), net_of={})
    for one in (False, True):
        c = _cell(one_fet=one)
        pl = NS(feeds={"VOUT": dict(kind="cell", cell=c, ref="U1")}, loads=[], self_loads=[], volts={"VIN": 12.0, "VOUT": 5.0})
        ps = {(p.subject, p.name): p.typ for p in H.params(bd, pl, {"cell:c": P}, {})}
        r1, r2 = P["R_on"].typ, P["R_on"].typ if one else P["R_on_sync"].typ
        assert ps["heat:Q1", "R_on_ohm"] == r1 and (("heat:Q2", "R_on_ohm") in ps) == (not one) and ("heat:U1", "R_on_ohm") not in ps
        w = H.part_heat(bd, pl, {"cell:c": dict(I_A=2.0, D=0.4, V_V=12.0, t_i_s=0.0, C_sw_F=0.0, f_sw_Hz=3e5)}, ps, {})
        assert w == pytest.approx({"Q1": 4 * r1 * 0.4, "Q2": 4 * r2 * 0.6})


def test_an_external_switch_commutates_by_its_own_gate_charge():
    t = _ledger()[0]["t_i"]
    want = commutation.commutate(board.record(HI, ("mosfet",)), None, _ledger()[0]["I"].typ).off
    assert (t.typ, t.lo, t.hi, t.source) == (want.typ, want.lo, want.hi, "prior") and "parts.Q1.t_i_s" in t.basis
    t = _ledger(ctrl="LM5146")[0]["t_i"]                        # the driver is recorded, the way to the gate is not seen
    assert t.source == "prior" and "driven by LM5146" in t.basis and "no gate resistor is counted" in t.basis
    for names in (True, False):                                 # footprints with and without pin names
        pads = GATES if names else {{"U1.1": "U1.18", "U1.2": "U1.13", "U1.3": "U1.20", "U1.4": "U1.12"}.get(k, k): (net, "")       # LM5146's numbers
                                    for k, (net, _) in GATES.items()}
        t = _ledger(ctrl="LM5146", more=pads)[0]["t_i"]
        assert t.source == "physics" and "driven by LM5146" in t.basis and "no resistor in the gate's path" in t.basis
    assert _ledger(intent={"parts": {"Q1": {"t_i_s": 7e-9}}})[0]["t_i"].typ == 7e-9
    assert _ledger(intent={"parts": {"Q1": {"t_i_s": 7e-9}}, "cells": {"c": {"t_i_s": 8e-9}}})[0]["t_i"].typ == 8e-9
    assert (_ledger(integrated=True)[0]["t_i"].lo, _ledger(integrated=True)[0]["t_i"].hi) == PA.T_I["integrated"]
    assert _ledger(high="EPC2045")[0]["t_i"].hi == PA.T_I["gan"][1]


def test_the_overshoot_limit_is_the_lowest_rating_of_the_parts_that_see_the_node():
    v = lambda **kw: _ledger(**kw)[0].get("V_max")      # noqa: E731
    assert lookup(HI)["v_ds_max_V"][0] == lookup(LO)["v_ds_max_V"][0] == 30.0
    assert v().typ == 30.0 and v().source == "part_table"                                   # the controller has no record
    ctrl = lookup("TPS54331")["v_sw_max_V"][1]
    assert v(ctrl="TPS54331", integrated=True).typ == ctrl
    hv, low = "CSD18540Q5B", lookup("CSD18540Q5B")["v_ds_max_V"][0]
    assert low > ctrl
    assert v(ctrl="TPS54331", high=hv, low=hv).typ == low                                   # its pin does not see the node
    on_node = v(ctrl="TPS54331", high=hv, low=hv, more={"U1.8": ("SW", "PH")})
    assert on_node.typ == ctrl and f"Q1 {low:g} V" in on_node.basis
    said = v(intent={"parts": {"Q2": {"v_sw_max_V": 20.0}}})
    assert said.typ == 20.0 and said.source == "intent" and "Q1 30 V" in said.basis
    assert v(intent={"cells": {"c": {"v_sw_max_V": 25.0}}, "parts": {"Q2": {"v_sw_max_V": 20.0}}}).typ == 25.0
    assert "no rating known of Q2" in v(low="NOSUCHFET").basis
    assert v(high="NOSUCHFET", low="NOSUCHFET") is None


def _assumed(lo=3.3, hi=60.0, high=HI, low=LO, pads=None, more=None):
    """The ledger's bus of a stage whose input the brief assumes (haslam.circuit.resolve), and the question about it."""
    P, s, brief, st = _ledger(high=high, low=low)
    brief["nets"]["VIN"] = dict(volts=12.0, volts_assumed=dict(interval=[lo, hi], basis="its parts' bounds", fact="nets.VIN.V_V"))
    brief["parts"].update(more or {})
    pads = pads or {}
    bd = NS(net_of={t: v[0] for t, v in pads.items()}, pin_fn={t: v[1] for t, v in pads.items()},
            pads_of={n: [t for t, v in pads.items() if v[0] == n] for n, _ in pads.values()},
            grounds={"GND"}, part_kind={}, inductors={}, _sides={}, cell_refs={}, _drill={})
    P = EV.ledger_for(bd, brief, [s], {})[0]
    return P["cell:c"]["V"], PA.assumed_bus_questions(P, brief, bd)


def test_an_assumed_bus_takes_its_range_from_the_board_and_the_rating_only_as_a_limit():
    V, q = _assumed()
    assert (V.typ, V.lo, V.hi) == (12.0, 3.3, 30.0) and "at most the switches' rating 30 V" in V.basis and "state nets.VIN.V_V" in V.basis
    V, _ = _assumed(hi=16.0)                                                        # a capacitor's rating is tighter
    assert (V.lo, V.hi) == (3.3, 16.0) and "rating" not in V.basis
    V, _ = _assumed(high="CSD18540Q5B", low="CSD18540Q5B")                          # a higher rating widens it, the board's bounds stay
    assert V.hi == 60.0
    ldo = dict(r=dict(ref="U5", kind="ic", value="TPS56339", lib_id=""))
    V, _ = _assumed(pads={"U5.3": ("VIN", "VIN")}, more=ldo)
    assert (V.lo, V.hi) == (4.5, 24.0) and "U5 (TPS56339DDCR) runs from 4.5 to 24 V" in V.basis
    assert _assumed(pads={"U5.1": ("VIN", "EN")}, more=ldo)[0].hi == 30.0            # not its supply pin


def test_an_assumed_bus_is_the_first_question():
    from haslam.intent import advise, objective
    V, q = _assumed()
    row = q["c", "V_V"]
    ledger = Ledger()
    for name, unit in (("I_A", "A"), ("V_V", "V")):
        ledger.add(Param("c", name, 1.0, 1.0, 2.0, unit, "prior", ""))
    assert [x.get("kind") for x in EV._questions(ledger, None, q)] == ["assumed_bus", None]
    assert row["field"] == "nets.VIN.V_V" and row["band_V"] == [3.3, 30.0] and "13.5 V at 12 V" in row["ask"] and "Q1 and Q2" in row["ask"]
    load = dict(kind="assumed_load", cell="c", rail="VOUT", ask="?", field="nets.VOUT.I_A", also="x", assumed_A=1.0, basis="b")
    qs = objective._questions(dict(questions=[load, row]), {}, [], [])
    assert [x["kind"] for x in qs] == ["assumed_bus", "assumed_load"]
    e = advise._assumed_bus_advice(dict(questions=[load, row]))
    assert len(e) == 1 and e[0]["decide"]["needs"][0]["field"] == "nets.VIN.V_V"
    stated = _ledger()
    assert PA.assumed_bus_questions({"cell:c": stated[0]}, stated[2], None) == {}


def test_a_hazard_that_rests_on_an_assumed_bus_is_a_warning():
    from haslam.excite import harm
    vals = [dict(V_V=24.0, V_max_V=30.0)]
    assert harm.overshoot_hazard("c", ["Q1"], vals, [10.0])["severity"] == "block"
    h = harm.overshoot_hazard("c", ["Q1"], vals, [10.0], bus_known=False)
    assert h["severity"] == "warn" and "assumed" in h["message"] and h["fix"].startswith("state the bus voltage")
    assert PA.bus_known(_ledger()[0]) and not PA.bus_known({"V": _assumed()[0]})


def test_the_unmodelled_current_limit_is_said_and_asked_for():
    asks = lambda **kw: _ledger(**kw)[1].meta["default_load"]["ask"]      # noqa: E731
    said = asks()
    assert "Current limit not modelled" in said and "U1's sense voltage over the shunt" in said and "nets.VOUT.I_A" in said.split("not modelled")[1]
    assert "inductor L1 5 A" in said.split("not modelled")[1]
    assert "not modelled" not in asks(integrated=True) and "not modelled" not in asks(ctrl="TPS54331")


GATES = {"Q1.1": ("G1", "G"), "Q1.2": ("VIN", "D"), "Q1.3": ("SW", "S"), "Q2.1": ("G2", "G"), "Q2.2": ("SW", "D"), "Q2.3": ("GND", "S"),
         "U1.1": ("G1", "HO"), "U1.2": ("G2", "LO"), "U1.3": ("VIN", "VIN"), "U1.4": ("GND", "GND")}
TWIN = {"Q3.1": ("G2", "G"), "Q3.2": ("SW", "D"), "Q3.3": ("GND", "S")}


def _plan(**kw):
    """The ledger and the DC plan's cell of a wired stage, and heat's parameters."""
    intent = kw.get("intent")
    P, s, brief, st = _ledger(more={**GATES, **kw.pop("more", {})}, **kw)
    brief["nets"] = dict({n: dict(d, role="rail") for n, d in brief["nets"].items()}, GND=dict(role="ground"))
    pads = dict(GATES, **{"L1.1": ("SW", ""), "L1.2": ("VOUT", "")}, **(kw.get("twins") and TWIN or {}))
    fps = [NS(ref=p["ref"], uuid=u, attrs=[], value=p["value"], lib_id="", fields={}, pads=[
        NS(number=t.split(".")[1], net=net, pintype="", pinfunction=fn, drill=0.0) for t, (net, fn) in pads.items() if t.split(".")[0] == p["ref"]])
        for u, p in brief["parts"].items()]
    bd = NS(part_kind={}, grounds={"GND"}, circuit=NS(elems=[]), net_of={t: v[0] for t, v in pads.items()}, pin_fn={t: v[1] for t, v in pads.items()})
    pl = DC.plan(NS(footprints=fps), brief, bd, {"cell:c": P}, [s], intent)
    cell = next(f["cell"] for f in pl.feeds.values() if f["kind"] == "cell")
    ps = H.params(bd, pl, {"cell:c": P}, intent or {})
    assert len({(p.subject, p.name) for p in ps}) == len(ps)            # each parameter once
    return P, cell, bd, pl, {(p.subject, p.name): p for p in ps}


def _watts(bd, pl, ps, D=0.4):
    return H.part_heat(bd, pl, {"cell:c": dict(I_A=2.0, D=D, V_V=12.0, t_i_s=0.0, C_sw_F=0.0, f_sw_Hz=3e5)}, {k: p.typ for k, p in ps.items()}, {})


def test_a_fact_on_one_of_two_equal_fets_is_that_ones():
    P, cell, bd, pl, ps = _plan(low=HI)
    assert cell["one_fet"] and ps["heat:Q1", "R_on_ohm"].typ == lookup(HI)["r_on_ohm"][0]
    for ref, other in (("Q1", "Q2"), ("Q2", "Q1")):
        P, cell, bd, pl, ps = _plan(low=HI, intent={"parts": {ref: {"R_on_ohm": 0.08}}})
        assert not cell["one_fet"]
        assert (ps[f"heat:{ref}", "R_on_ohm"].typ, ps[f"heat:{other}", "R_on_ohm"].typ) == (0.08, lookup(HI)["r_on_ohm"][0])
        w = _watts(bd, pl, ps)
        assert w[ref] == pytest.approx(4 * 0.08 * (0.4 if ref == "Q1" else 0.6))


def test_controller_and_external_fet_never_take_each_others_resistance():
    at = {}
    for outside in ("low", "high"):
        P, cell, bd, pl, ps = _plan(ctrl="TPS54331", inside="high" if outside == "low" else "low")
        fet = "Q2" if outside == "low" else "Q1"
        at[outside] = ps["heat:U1", "R_on_ohm"]
        assert ps[f"heat:{fet}", "R_on_ohm"].typ == lookup(LO if outside == "low" else HI)["r_on_ohm"][0]
    assert at["low"].typ == lookup("TPS54331")["r_on_ohm"][0]           # its main switch: its own record
    assert at["high"].source == "prior" and at["high"].typ == H.R_ON[1]     # its synchronous switch: not known, and not the FET's


def test_equal_fets_side_by_side_share_the_current():
    one, two = _plan(), _plan(twins=True)
    r = lookup(LO)["r_on_ohm"][0]
    assert one[0]["R_on_sync"].typ == r and two[0]["R_on_sync"].typ == pytest.approx(r / 2) and "Q2 and Q3" in two[0]["R_on_sync"].basis
    assert two[0]["C_sw"].typ - one[0]["C_sw"].typ == pytest.approx(lookup(LO)["c_sw_F"][0])
    a, b = _watts(*one[2:]), _watts(*two[2:])
    assert b["Q2"] == b["Q3"] == pytest.approx(a["Q2"] / 4) and b["Q1"] == pytest.approx(a["Q1"])
    ids = [r["A"] for r in _ledger(twins=True, more=GATES)[1].meta["default_load"]["ratings"] if "Q2 and Q3" in r["what"]]
    assert ids == [pytest.approx(2 * lookup(LO)["I_d_max_A"][0])]


GATE_LO = {"Q1.1": ("GL", "G"), "Q1.2": ("GND", "S"), "Q1.3": ("SW", "D"), "U1.1": ("LO", "LO"), "U1.2": ("GND", "GND"), "U1.3": ("SW", "SW"),
           "U9.1": ("GND", "VSS")}
GATE_HI = {"Q1.1": ("GH", "G"), "Q1.2": ("SW", "S"), "Q1.3": ("VIN", "D"), "U1.1": ("HO", "HO"), "U1.2": ("GND", "GND"), "U1.3": ("SW", "SW"),
           "U9.1": ("GND", "VSS")}


def _path(elems, pads, channel="N", nets=None):
    """What _drive finds. elems: (kind, a, b, ohm) or, for a diode, (kind, a, b, (pad at a, pad at b))."""
    es = [NS(kind=k, a=a, b=b, z=lambda w, r=r, k=k: complex(r if k == "R" else 1.0),
             **(dict(pa=r[0], pb=r[1]) if isinstance(r, tuple) else dict(pa="X.1", pb="X.2"))) for k, a, b, r in elems]
    pads_of = {n: [t for t, v in pads.items() if v[0] == n] for n, _ in pads.values()}
    bd = NS(net_of={t: v[0] for t, v in pads.items()}, pin_fn={t: v[1] for t, v in pads.items()}, pads_of=pads_of, circuit=NS(elems=es), grounds={"GND"})
    brief = dict(nets=nets or {}, parts={"u": dict(ref="U1", kind="ic", value="LM5146"), "m": dict(ref="U9", kind="ic", value="STM32F4"),
                                         "q": dict(ref="Q1", kind="transistor", value=LO)})
    return PA._drive(bd, brief, dict(sw="SW", vin="VIN", vout="VOUT", gnd="GND"), "Q1", channel)


@pytest.mark.parametrize("turn", [1, -1])
def test_a_pull_down_is_no_gate_resistor(turn):
    """A resistor from the gate to the MOSFET's source, a ground or a power net holds the gate; it is not in the driver's way."""
    assert _path([("R", "LO", "GL", 10.0), ("R", "GL", "GND", 1e4)][::turn], GATE_LO) == ("LM5146 ", (10.0, 10.0), None)
    assert _path([("R", "GH", "SW", 1e4), ("R", "HO", "GH", 4.7)][::turn], GATE_HI) == ("LM5146 ", (4.7, 4.7), None)
    assert _path([("R", "GL", "GND", 1e4)], GATE_LO) == (None, None, None)
    assert _path([("R", "GL", "N", 1e4)], {**GATE_LO, "U1.4": ("N", "ILIM"), "U9.2": ("N", "VDD")}) == (None, None, None)      # no output pin


@pytest.mark.parametrize("channel", "NP")
def test_a_diode_shorts_the_gate_resistor_in_its_own_direction(channel):
    R = ("R", "LO", "GL", 10.0)
    off, on = ((10.0, 0.0), (0.0, 10.0)) if channel == "N" else ((0.0, 10.0), (10.0, 0.0))
    named = {**GATE_LO, "D1.1": ("LO", "K"), "D1.2": ("GL", "A")}
    for pads in (named, GATE_LO):                                       # the anode by its pad's name, else pad 2
        assert _path([R, ("D", "GL", "LO", ("D1.2", "D1.1"))], pads, channel)[1] == off
        assert _path([R, ("D", "LO", "GL", ("D1.1", "D1.2"))], pads, channel)[1] == off
    assert _path([R, ("D", "GL", "LO", ("D1.1", "D1.2"))], GATE_LO, channel)[1] == on
    own = _path([R, ("R", "N", "GL", 2.0), ("D", "N", "LO", ("D1.2", "D1.1"))], GATE_LO, channel)[1]      # 2 ohm and a diode beside 10 ohm
    assert own == pytest.approx((10.0, 10 * 2 / 12) if channel == "N" else (10 * 2 / 12, 10.0))
    assert _path([R, ("D", "GL", "LO", ("D1.3", "D1.4"))], GATE_LO, channel)[1] == (10.0, 10.0)           # which way it points is not known


def test_split_outputs_take_one_direction_each_and_the_drivers_supply_is_the_boards():
    split = {**GATE_LO, "U1.1": ("LOH", "LOH"), "U1.5": ("LOL", "LOL"), "U1.6": ("+5V", "VDD")}
    got = _path([("R", "LOH", "GL", 10.0), ("R", "LOL", "GL", 2.0)], split, nets={"+5V": dict(volts=5.0)})
    assert got == ("LM5146 ", (10.0, 2.0), 5.0)
    assert _path([("R", "LOH", "GL", 10.0)], split, nets={"+5V": dict(volts=5.0, volts_assumed={})} | {"+5V": dict(volts=5.0, volts_assumed={"x": 1})})[2] is None


def test_a_driver_without_pin_names_swings_to_its_highest_stated_rail():
    pads = {**GATE_LO, "U1.1": ("LO", ""), "U1.6": ("+3V3", ""), "U1.7": ("+1V8", "")}
    bd = NS(net_of={t: v[0] for t, v in pads.items()}, pin_fn={}, pads_of={"LO": ["U1.1"], "GL": ["Q1.1"]}, grounds={"GND"},
            circuit=NS(elems=[NS(kind="R", a="LO", b="GL", z=lambda w: 10.0 + 0j)]))
    for sub, volts in (("mcu", 3.3), ("regulator_switching", None)):            # a converter's controller makes its own gate supply
        brief = dict(nets={"+3V3": dict(volts=3.3), "+1V8": dict(volts=1.8)}, parts={
            "u": dict(ref="U1", kind="ic", subtype=sub, value="NOSUCHIC"), "q": dict(ref="Q1", kind="transistor", value=LO)})
        assert PA._drive(bd, brief, dict(sw="SW", vin="VIN", vout="VOUT", gnd="GND"), "Q1") == ("NOSUCHIC ", (10.0, 10.0), volts)


def test_a_driver_whose_packages_agree_is_known():
    """LM5106 has a record for each of two packages, with one output."""
    assert board.record("LM5106 PSONL10", PA.DRIVERS) is None
    assert board.record("LM5106 PSONL10", PA.DRIVERS, commutation.outputs)["mpn"].startswith("LM5106")
    t = _ledger(ctrl="LM5106", more=GATES)[0]["t_i"]
    assert t.source == "physics" and "driven by LM5106" in t.basis


def test_the_switching_loss_holds_both_edges_and_the_voltages_transition():
    P = _ledger(ctrl="LM5146", more=GATES)[0]
    fet, drv = board.record(HI, ("mosfet",)), board.record("LM5146", PA.DRIVERS)
    want = commutation.commutate(fet, drv, P["I"].typ, (0.0, 0.0))
    assert P["t_ov"].typ == want.overlap.typ == pytest.approx(P["t_i"].typ + P["t_on"].typ + want.voltage.typ, rel=0.02) and P["t_ov"].source == "physics"
    v = {p.name: p.typ for p in P.values()}
    assert H.switching_loss(12.0, 2.0, v) == pytest.approx(v["f_sw_Hz"] * (12.0 * 2.0 * want.overlap.typ / 2 + v["C_sw_F"] * 144.0))
    said = _ledger(ctrl="LM5146", more=GATES, intent={"parts": {"Q1": {"t_i_s": 7e-9}}})[0]
    assert "t_on" not in said and said["t_ov"].typ == pytest.approx(2 * 7e-9 + want.voltage.typ)
    inside = _ledger(ctrl="TPS54331", integrated=True)[0]                                   # no gate charge known: as before
    v = {p.name: p.typ for p in inside.values()}
    assert "t_ov" not in inside and H.switching_loss(12.0, 2.0, v) == pytest.approx(v["f_sw_Hz"] * (24.0 * v["t_i_s"] + v["C_sw_F"] * 144.0))


def test_the_faster_edge_rings_the_loop_and_the_bus_limits_the_slope_of_a_turn_on():
    from haslam.excite import harm
    val = dict(t_i_s=4e-9, t_on_s=1e-9, I_A=2.0, V_V=12.0)
    assert harm.ring_edge(val, 3e-9) == 1e-9                                                    # 6 V over 3 nH
    t = harm.ring_edge(val, 9e-9)
    assert 9e-9 * 2.0 / t == pytest.approx(12.0)                                                # 18 V cannot drive its current; no bound on the ring
    assert harm.ring_edge(dict(val, V_V=-12.0), 9e-9) == t
    assert harm.ring_edge(dict(val, t_i_s=0.5e-9), 9e-9) == 0.5e-9                              # a turn-off's slope has no such bound
    assert harm.ring_edge({k: v for k, v in val.items() if k != "t_on_s"}, 9e-9) == 4e-9        # a switch inside its converter


def test_a_bus_without_headroom_is_a_statement_about_the_parts():
    from haslam.excite import harm
    high, over, fine = dict(V_V=27.0, V_max_V=30.0), dict(V_V=31.0, V_max_V=30.0), dict(V_V=12.0, V_max_V=30.0)
    assert harm.supply_hazard("c", ["Q1"], [fine]) is None and harm.supply_hazard("c", ["Q1"], [dict(V_V=40.0)]) is None      # no rating known
    h = harm.supply_hazard("c", ["Q1"], [fine, high], holds_to=18.0)
    assert (h["code"], h["severity"]) == ("bus_over_rating", "warn") and "whatever the layout" in h["message"] and "up to a bus of 18 V" in h["message"]
    assert harm.supply_hazard("c", ["Q1"], [high, over])["severity"] == "block"
    h = harm.supply_hazard("c", ["Q1"], [over], bus_known=False)
    assert h["severity"] == "warn" and "assumed" in h["message"] and h["fix"].startswith("state the bus voltage")
    ring = lambda val, v, known=True: harm.overshoot_hazard("c", ["Q1"], [val], [v], bus_known=known)      # noqa: E731
    assert ring(high, 2.0) is None and ring(over, 2.0) is None and ring(high, 5.0, False) is None          # nothing the layout could mend
    assert ring(high, 5.0)["severity"] == "block" and ring(fine, 15.0)["code"] == "overshoot_over_derating"


def test_the_highest_bus_a_layout_allows_needs_no_bus_voltage():
    from haslam.excite import harm
    Le, Zf = 2e-9, 0.02j
    val = dict(V_V=12.0, V_max_V=30.0, I_A=5.0, t_i_s=5e-9, D=0.5)
    v = harm.bus_limit(Zf, Le, val)
    assert v == harm.bus_limit(Zf, Le, dict(val, V_V=48.0)) and 0 < v < 25.5
    assert v + harm.peak(Zf, Le, 5.0, 0.5, harm.ring_edge(dict(val, V_V=v), Le), None)[0] == pytest.approx(25.5, rel=1e-6)
    assert harm.bus_limit(Zf, Le, dict(val, I_A=10.0)) < v and harm.bus_limit(Zf, Le, dict(val, V_max_V=None)) is None


def test_the_bus_question_comes_before_the_cables_when_it_matters_more():
    from haslam.intent import objective
    row = _assumed()[1]["c", "V_V"]
    cable = [dict(id="cable_cm.v", label="J1", scope=dict(connectors=["J1", "J2"]), u=[2.0, 3.0], values=[1.0], reference=None)]
    kinds = lambda q: [x.get("kind") for x in objective._questions(dict(questions=[q]), {}, cable, [])]        # noqa: E731
    assert "swing" not in row
    first = [kinds(dict(row, **s))[0] for s in ({}, dict(swing=1.0), dict(swing=9.0), dict(swing=None))]
    assert first[0] == first[1] != "assumed_bus" and first[2] == first[3] == "assumed_bus"


@pytest.mark.parametrize("cls, names, supply", [
    ("charger", ["VDD", "VBAT", "VSS"], {"VDD"}), ("controller", ["VBAT", "SW", "GND"], {"VBAT"}), ("controller", ["VIN", "VCC (LDO out)"], {"VIN"}),
    ("controller", ["VCC", "SW", "GND"], {"VCC"}), ("gate_driver", ["IN", "VDD"], {"VDD"}), ("gate_driver", ["VCCI", "VDDA", "VDDB"], {"VDDA", "VDDB"}),
    ("gate_driver", ["GVDD", "IN", "BST"], {"GVDD"}), ("controller", ["SW", "IN (>= 1 uF ceramic to AGND)"], {"IN (>= 1 uF ceramic to AGND)"}),
    ("controller", ["GND", "exposed pad = VIN (not ground)"], {"exposed pad = VIN (not ground)"}),
    ("gate_driver", ["VCC1", "VCC2"], {"VCC2"}), ("gate_driver", ["VCC", "VDD"], {"VCC"})])
def test_a_parts_input_range_belongs_to_its_input_pin_only(cls, names, supply):
    assert {n for n in names if PA.supply_pin(n, names, cls)} == supply


def test_neither_a_chargers_battery_nor_a_converters_own_supply_bounds_the_bus():
    chg = dict(r=dict(ref="U5", kind="ic", value="MCP73831T-2ACI/OT", lib_id=""))
    assert board.record("MCP73831T-2ACI/OT ", ("charger",))
    assert _assumed(pads={"U5.3": ("VIN", "VBAT")}, more=chg)[0].hi == 30.0 and _assumed(pads={"U5.4": ("VIN", "VDD")}, more=chg)[0].hi == 6.0
    ctrl = dict(r=dict(ref="U5", kind="ic", value="LM5122MH", lib_id=""))
    assert board.record("LM5122MH ", ("controller",))
    assert _assumed(pads={"U5.9": ("VIN", "VCC")}, more=ctrl)[0].hi == 30.0


@pytest.mark.parametrize("mpn, pads, want", [
    ("IR2104STRPBF", {"U5.1": "VDD", "U5.2": "IN"}, (10.0, 20.0)), ("TPS54331DR", {"U5.2": "VCC"}, (3.5, 28.0)), ("MCP1825S-1202E/DB", {"U5.1": "VDD"}, (3.3, 6.0)),
    ("LM2104DR", {"U5.1": ""}, (9.0, 18.0)), ("MIC2876-AYMT-TR", {"U5.3": ""}, (3.3, 5.5)), ("AOZ1284PI", {"U5.9": ""}, (3.3, 36.0)),
    ("TPS54620RGYR", {"U5.4": "PVIN"}, (3.3, 17.0)), ("TPS54620RGYR", {"U5.6": "VIN"}, (4.5, 17.0)), ("TPS54620RGYR", {"U5.4": "PVIN", "U5.6": "VIN"}, (4.5, 17.0))])
def test_a_supply_pin_is_found_whatever_the_board_calls_it(mpn, pads, want):
    V, _ = _assumed(high="CSD18540Q5B", low="CSD18540Q5B", pads={t: ("VIN", n) for t, n in pads.items()}, more=dict(r=dict(ref="U5", kind="ic", value=mpn, lib_id="")))
    assert (V.lo, V.hi) == want
