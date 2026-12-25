# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.excite.dc plan() inference and current scaling: the cases of the math audit's not-checked list
(docs/research/math-audit-2612.md; tools/research/math-audit-2612/nc_dc_*.py reproduce each)."""
from types import SimpleNamespace as NS

import pytest

from haslam.excite import dc as DC
from haslam.excite.beliefs import Param

GND = dict(role="ground")
CONN = [("1", "VIN", "passive", ""), ("2", "GND", "passive", "")]


def build(pads, kind, nets, structures=(), cellI=None, facts=None, eta=0.9, elems=()):
    """(plan, ledger) of pads {ref: [(number, net, pintype, pinfunction)]}, kind {ref: (kind, subtype)}, the brief's
    nets and commutation cells, through the real dc.plan(); cellI {cell id: (typ, lo, hi)} is a cell's ledger I_A."""
    fps = [NS(ref=r, uuid=f"u{r}", attrs=[], value="X", lib_id="", fields={},
              pads=[NS(number=n, net=net, pintype=pt, pinfunction=fn, drill=0.0) for n, net, pt, fn in pp])
           for r, pp in pads.items()]
    parts = {f"u{r}": dict(ref=r, kind=k, subtype=s) for r, (k, s) in kind.items()}
    sts = [dict(kind="commutation_cell", switches={}, loop=[], caps=[], **s) for s in structures]
    srcs = [NS(name=f"cell:{s['id']}", kind="cell", meta={"cell": s["id"], "eta": eta}) for s in sts]
    P = {f"cell:{s['id']}": {"I": Param(f"cell:{s['id']}", "I_A", *(cellI or {}).get(s["id"], (1.0, 0.1, 2.0)), "A",
                                        "prior", "test")} for s in sts}
    bd = NS(grounds={n for n, d in nets.items() if d.get("role") == "ground"}, circuit=NS(elems=list(elems)))
    return DC.plan(NS(footprints=fps), dict(parts=parts, nets=nets, structures=sts), bd, P, srcs, facts or {}), P


def corner(pl, P, D=None):
    cv = {(p.subject, p.name): p.typ for p in pl.params}
    for c, ps in P.items():
        cv[c] = {"I_A": ps["I"].typ, "D": (D or {}).get(c, 0.5)}
    return cv


def injections(pl, cv):
    lost = []
    inj = DC.injections(pl, cv, lost)
    assert not DC.imbalance(pl, inj, lost)
    return inj


def test_a_load_behind_a_feed_that_passes_nothing_upstream_is_not_counted_on_its_input_rail():
    """A "linear" feed between rails of opposite signs delivers at its own pads (flow_external). Its 0.2 A load
    was still summed onto +12V, whose 1 A connector then scaled both loads by 1 / 1.1."""
    pads = {"J1": [("1", "+12V", "passive", ""), ("2", "GND", "passive", "")],
            "U1": [("1", "+12V", "power_in", "VIN"), ("2", "-5V", "power_out", "VOUT"), ("3", "GND", "power_in", "GND")],
            "U2": [("1", "+12V", "power_in", "VDD"), ("2", "GND", "power_in", "GND")],
            "U3": [("1", "-5V", "power_in", "VEE"), ("2", "GND", "power_in", "GND")]}
    kind = {"J1": ("connector", "power"), "U1": ("ic", "regulator_linear"), "U2": ("ic", "mcu"), "U3": ("ic", "opamp")}
    nets = {"+12V": dict(role="rail", volts=12.0, source={"part": "uJ1"}),
            "-5V": dict(role="rail", volts=-5.0, source={"part": "uU1"}), "GND": GND}
    pl, P = build(pads, kind, nets, facts={"parts": {"U2": {"I_A": 0.9}, "U3": {"I_A": 0.2}}})
    assert pl.feeds["-5V"].get("flow_external") and pl.feeds["+12V"]["rating"] == 1.0
    cv = corner(pl, P)
    assert DC.load_currents(pl, cv) == pytest.approx([0.9, 0.2])
    assert injections(pl, cv)["J1.1"] == pytest.approx(0.9)


@pytest.mark.parametrize("vi,vo", [(12.0, 5.0), (12.0, None), (None, 5.0), (None, None)])
def test_a_switching_regulator_on_a_rail_of_unknown_voltage_is_not_priced_as_a_1_V_rail(vi, vo):
    """P_in eta = P_out. With one voltage unknown the ratio is unknown: the input takes 1 / eta of the output, as
    with both unknown. Read as 1 V, 12 V -> unknown drew 0.098 A per ampere and unknown -> 5 V 5.9 A."""
    pads = {"J1": CONN, "U1": [("1", "VIN", "power_in", "VIN"), ("2", "VO", "power_out", "VOUT"), ("3", "GND", "power_in", "GND")],
            "U2": [("1", "VO", "power_in", "VDD"), ("2", "GND", "power_in", "GND")]}
    kind = {"J1": ("connector", "power"), "U1": ("ic", "regulator_switching"), "U2": ("ic", "mcu")}
    nets = {"VIN": dict(role="rail", volts=vi, source={"part": "uJ1"}),
            "VO": dict(role="rail", volts=vo, source={"part": "uU1"}), "GND": GND}
    pl, P = build(pads, kind, nets, facts={"parts": {"U2": {"I_A": 0.1}}})
    assert pl.feeds["VO"]["kind"] == "switching"
    cv = corner(pl, P)
    want = (vo / vi if vo and vi else 1.0) / DC.ETA[1]
    assert injections(pl, cv)["J1.1"] / 0.1 == pytest.approx(want)
    assert DC._ratio(pl, "VO", cv) == pytest.approx(want)


def two_phase(I1, I2, load, vin2="VIN", facts=None, series=None, source=None, ctrl2="U3"):
    """Two bucks (U1 and L1, U3 and L2) making 1V0, the second from vin2, into one stated load; I1, I2 their ledger I_A.
    series: (kind, subtype) of a part X1 between VIN and vin2, source: vin2's source part in the brief; ctrl2 "U1": both
    phases of one controller."""
    sw = lambda vin, net: [("1", vin, "power_in", "VIN"), ("2", net, "power_out", "SW"), ("3", "GND", "power_in", "GND")]
    pads = {"J1": CONN, "J2": [("1", "VBAT", "passive", ""), ("2", "GND", "passive", "")], "U1": sw("VIN", "SWA"), "U3": sw(vin2, "SWB"),
            "L1": [("1", "SWA", "passive", ""), ("2", "1V0", "passive", "")],
            "L2": [("1", "SWB", "passive", ""), ("2", "1V0", "passive", "")],
            "U2": [("1", "1V0", "power_in", "VDD"), ("2", "GND", "power_in", "GND")]}
    kind = {"J1": ("connector", "power"), "J2": ("connector", "power"), "U1": ("ic", "regulator_switching"),
            "U3": ("ic", "regulator_switching"), "L1": ("inductor", None), "L2": ("inductor", None), "U2": ("ic", "fpga")}
    nets = {"VIN": dict(role="rail", volts=12.0, source={"part": "uJ1"}), "VBAT": dict(role="rail", volts=12.0, source={"part": "uJ2"}),
            "1V0": dict(role="rail", volts=1.0), "GND": GND, "SWA": {}, "SWB": {}}
    if series:
        pads["X1"], kind["X1"] = [("1", "VIN", "passive", ""), ("2", vin2, "passive", "")], series
        nets.setdefault(vin2, dict(role="rail", volts=12.0, **({"source": {"part": source}} if source else {})))
    if ctrl2 == "U1":
        pads["U1"] = pads["U1"] + [("4", "SWB", "power_out", "SW2")]
        del pads["U3"], kind["U3"]
    cells = [dict(id="c1", **{"class": "buck"}, controller="uU1", inductor="uL1", vin="VIN", vout="1V0", sw="SWA"),
             dict(id="c2", **{"class": "buck"}, controller=f"u{ctrl2}", inductor="uL2", vin=vin2, vout="1V0", sw="SWB")]
    pl, P = build(pads, kind, nets, cells, cellI={"c1": I1, "c2": I2},
                  facts={"nets": {"VIN": {"V_V": 12.0}}, "parts": {"U2": {"I_A": load}}, **(facts or {})},
                  elems=[NS(name=f"{r}:L", kind="L", pa=f"{r}.1", pb=f"{r}.2") for r in ("L1", "L2")] +
                        ([NS(name="X1:R", kind="R", pa="X1.1", pb="X1.2", z=lambda f: 0.01)] if series else []))
    return pl, P, corner(pl, P, D={"cell:c1": 1 / 12, "cell:c2": 1 / 12})


def test_a_rail_fed_by_two_cells_is_capped_at_both_cells_range():
    """A two-phase buck, 2 A top each, 3 A stated: the first cell's range alone capped the rail at 2 A."""
    pl, P, cv = two_phase((1.5, 0.3, 2.0), (1.5, 0.3, 2.0), 3.0)
    assert DC._cell_cap(pl, "1V0", cv) == 4.0 and any("fed by 2 parallel cells" in n for n in pl.notes)
    assert DC.load_currents(pl, cv)[0] == pytest.approx(3.0)
    assert injections(pl, cv)["J1.1"] == pytest.approx(3.0 / (12 * 0.9))
    pl, P, cv = two_phase((1.5, 0.3, 2.0), (1.5, 0.3, 2.0), 6.0)
    assert DC.load_currents(pl, cv)[0] == pytest.approx(4.0)


@pytest.mark.parametrize("I1,I2,load,want", [
    ((1.5, 0.3, 2.0), (1.5, 0.3, 2.0), 3.0, (1.5, 1.5)),        # identical phases: equal currents
    ((2.0, 0.5, 4.0), (1.0, 0.2, 2.0), 3.0, (2.0, 1.0)),        # each by its own operating current
    ((2.0, 0.5, 2.0), (1.0, 0.2, 4.0), 4.5, (2.0, 2.5))])       # the first at its top: the rest through the second
def test_parallel_cells_share_their_rails_current(I1, I2, load, want):
    """All of a two-phase buck's current went through its first phase (3.0 / 0 A for 1.5 / 1.5)."""
    pl, P, cv = two_phase(I1, I2, load)
    inj = injections(pl, cv)
    assert (inj["U1.2"], inj["U3.2"]) == pytest.approx(want)
    assert inj["J1.1"] == pytest.approx(load / (12 * 0.9))      # the input delivers both


def test_cells_on_different_inputs_are_alternatives_not_phases():
    """One rail made from USB or from the battery: one converter runs at a time, and a split between them would be the
    current of no state of the board."""
    pl, P, cv = two_phase((1.5, 0.3, 2.0), (1.5, 0.3, 2.0), 1.5, vin2="VBAT")
    inj = injections(pl, cv)
    assert inj["U1.2"] == pytest.approx(1.5) and "U3.2" not in inj
    assert any("one source supplies at a time" in n for n in pl.notes)


@pytest.mark.parametrize("series,source", [(("ferrite", None), None), (("fuse", None), "uX1"), (("resistor", "shunt"), None),
                                           (("resistor", None), "uX1"), (("ic", "load_switch"), "uX1")])
def test_phases_behind_their_own_series_part_from_one_input_are_parallel(series, source):
    """The second phase's input is behind its own bead, fuse, shunt or load switch from the first one's: the two were called
    alternative sources and the 3 A load was cut to the first phase's 2 A."""
    pl, P, cv = two_phase((1.5, 0.3, 2.0), (1.5, 0.3, 2.0), 3.0, vin2="VIN_B", series=series, source=source)
    inj = injections(pl, cv)
    assert DC.load_currents(pl, cv)[0] == pytest.approx(3.0) and not any("one source supplies" in n for n in pl.notes)
    assert (inj["U1.2"], inj["U3.2"]) == pytest.approx((1.5, 1.5))


def test_a_resistor_between_two_inputs_does_not_make_them_one():
    pl, P, cv = two_phase((1.5, 0.3, 2.0), (1.5, 0.3, 2.0), 1.5, vin2="VBAT", series=("resistor", None))
    assert any("one source supplies at a time" in n for n in pl.notes)


def test_phases_of_one_controller_keep_their_own_efficiencies():
    pl, P, cv = two_phase((1.5, 0.3, 2.0), (1.5, 0.3, 2.0), 3.0, ctrl2="U1",
                          facts={"cells": {"c1": {"eta": 0.8}, "c2": {"eta": 0.5}}})
    assert injections(pl, cv)["J1.1"] == pytest.approx(1.5 / (12 * 0.8) + 1.5 / (12 * 0.5))


def test_parallel_cells_with_their_own_stated_efficiencies_each_draw_their_own_input():
    pl, P, cv = two_phase((1.5, 0.3, 2.0), (1.5, 0.3, 2.0), 3.0, facts={"cells": {"c1": {"eta": 0.8}, "c2": {"eta": 0.5}}})
    want = 1.5 / (12 * 0.8), 1.5 / (12 * 0.5)
    inj = injections(pl, cv)
    assert (-inj["U1.1"], -inj["U3.1"]) == pytest.approx(want) and inj["J1.1"] == pytest.approx(sum(want))
    from haslam.excite import heat as HT
    assert HT.rail_demand(pl, "VIN", lambda ld: 3.0) == pytest.approx(sum(want))


def test_each_parallel_cell_is_heated_at_its_own_share():
    """Each phase's inductor current for the heat band is its share of the rail's demand, not all of it at both."""
    from haslam.excite import heat as HT
    pl, P, cv = two_phase((1.5, 0.3, 2.0), (1.5, 0.3, 2.0), 3.0)
    split = DC.cell_split(pl, "1V0", 3.0, cv)
    out = {f["cell"]["src"]: (f["cell"], a) for f, a in split}
    srcs = [NS(name=n, kind="cell") for n in out]
    cps = {n: [{(n, "I_A"): 1.0, (n, "D"): 1 / 12}] for n in out}
    cvs, _ = HT.cell_points(pl, srcs, cps, [{}], out, [{}], P=P)
    assert [cvs[0][n]["I_A"] for n in out] == pytest.approx([1.5, 1.5])
    bd = NS(part_kind={"U2": ("ic", "fpga")}, circuit=NS(elems=[]))
    heat = HT.part_heat(bd, pl, {**cv, **cvs[0]}, {}, {})
    assert heat["U1"] == pytest.approx(heat["U3"]) and heat["U1"] > 0


def test_a_parts_stated_current_is_not_shared_with_a_rail_it_only_senses():
    """An MCU with VDD on 3V3 and a VBUS-detect input on 5V is no load on 5V, yet 5V took half its stated 0.1 A:
    the 3V3 load carried 0.05 A and the rest was in no load."""
    pads = {"J1": [("1", "5V", "passive", ""), ("2", "GND", "passive", "")],
            "U1": [("1", "5V", "power_in", "VIN"), ("2", "3V3", "power_out", "VOUT"), ("3", "GND", "power_in", "GND")],
            "U2": [("1", "3V3", "power_in", "VDD"), ("2", "GND", "power_in", "VSS"), ("3", "5V", "input", "PA9")]}
    kind = {"J1": ("connector", "power"), "U1": ("ic", "regulator_linear"), "U2": ("ic", "mcu")}
    nets = {"5V": dict(role="rail", volts=5.0, source={"part": "uJ1"}),
            "3V3": dict(role="rail", volts=3.3, source={"part": "uU1"}), "GND": GND}
    pl, P = build(pads, kind, nets, facts={"parts": {"U2": {"I_A": 0.1}}})
    inj = injections(pl, corner(pl, P))
    assert [(l["rail"], l["part_share"]) for l in pl.loads if l["ref"] == "U2"] == [("3V3", 1.0)]
    assert -inj["U2.1"] == pytest.approx(0.1) and inj["J1.1"] == pytest.approx(0.1)
    # a part with supply pins on two rails still shares by pads
    pads["U2"] = [("1", "3V3", "power_in", "VDD"), ("2", "GND", "power_in", "VSS"), ("3", "5V", "power_in", "VDDA")]
    pl, P = build(pads, kind, nets, facts={"parts": {"U2": {"I_A": 0.1}}})
    assert sorted((l["rail"], l["part_share"]) for l in pl.loads if l["ref"] == "U2") == [("3V3", 0.5), ("5V", 0.5)]


@pytest.mark.parametrize("vin,vout", [(12.0, 5.0), (5.0, 5.0), (3.6, 5.0)])
def test_an_integrated_4_switch_buck_boost_is_one_cell_with_its_inductor_current(vin, vout):
    """haslam.circuit emits the two legs with `rail` only (no vin, no vout): they never merged into the buckboost
    cell, the output fell back to a generic switching feed, and SW1 / SW2 carried no DC. The inductor current
    max(I_out, I_in) leaves at SW1 and returns at SW2, and P_in = P_out / eta at the cell's eta."""
    pads = {"J1": CONN, "J2": [("1", "VOUT", "passive", ""), ("2", "GND", "passive", "")],
            "U1": [("1", "VIN", "power_in", "VIN"), ("2", "SW1", "passive", "L1"), ("3", "SW2", "passive", "L2"),
                   ("4", "VOUT", "power_out", "VOUT"), ("5", "GND", "power_in", "PGND")],
            "L1": [("1", "SW1", "passive", ""), ("2", "SW2", "passive", "")]}
    kind = {"J1": ("connector", "power"), "J2": ("connector", "power"), "U1": ("ic", "regulator_switching"),
            "L1": ("inductor", None)}
    nets = {"VIN": dict(role="rail", volts=vin, source={"part": "uJ1"}),
            "VOUT": dict(role="rail", volts=vout, source={"part": "uU1"}), "GND": GND, "SW1": {}, "SW2": {}}
    legs = [dict(id="buck:U1", **{"class": "buck"}, topology="buck_boost_4switch", controller="uU1", inductor="uL1",
                 rail="VIN", sw="SW1"),
            dict(id="boost:U1", **{"class": "boost"}, topology="buck_boost_4switch", controller="uU1", inductor="uL1",
                 rail="VOUT", sw="SW2")]
    pl, P = build(pads, kind, nets, legs, cellI={"buck:U1": (2.0, 0.2, 4.0), "boost:U1": (2.0, 0.2, 4.0)},
                  facts={"nets": {"VIN": {"source": "J1", "V_V": vin}, "VOUT": {"V_V": vout}},
                         "parts": {"J2": {"I_A": [1.0, 1.0]}}},
                  elems=[NS(name="L1:L", kind="L", pa="L1.1", pb="L1.2")])
    f = pl.feeds["VOUT"]
    assert f["kind"] == "cell" and f["cell"]["cls"] == "buckboost" and (f["cell"]["vin"], f["cell"]["vout"]) == ("VIN", "VOUT")
    inj = injections(pl, corner(pl, P))
    io = -inj["J2.1"]
    IL = io * max(1.0, vout / (0.9 * vin))
    assert inj["U1.2"] == pytest.approx(IL) and inj["U1.3"] == pytest.approx(-IL)
    assert inj["J1.1"] * vin == pytest.approx(io * vout / 0.9)



def test_a_4_switch_cell_in_its_boost_region_delivers_its_boost_legs_current():
    """feed_output read the buck leg's ledger I_A only, (0, 0, 0) in the boost region: the feed had no output, so an
    unstated export on its rail kept the 1 % prior's top (0.1 A). Its top is now the boost leg's I_L / k,
    k = V_out / (eta V_in) = 1.543 at 3.6 V -> 5 V: 4 A / 1.543 = 2.59 A."""
    vin, vout = 3.6, 5.0
    pads = {"J1": CONN, "J2": [("1", "VOUT", "passive", ""), ("2", "GND", "passive", "")],
            "U1": [("1", "VIN", "power_in", "VIN"), ("2", "SW1", "passive", "L1"), ("3", "SW2", "passive", "L2"),
                   ("4", "VOUT", "power_out", "VOUT"), ("5", "GND", "power_in", "PGND")],
            "L1": [("1", "SW1", "passive", ""), ("2", "SW2", "passive", "")]}
    kind = {"J1": ("connector", "power"), "J2": ("connector", "power"), "U1": ("ic", "regulator_switching"),
            "L1": ("inductor", None)}
    nets = {"VIN": dict(role="rail", volts=vin, source={"part": "uJ1"}),
            "VOUT": dict(role="rail", volts=vout, source={"part": "uU1"}), "GND": GND, "SW1": {}, "SW2": {}}
    legs = [dict(id="buck:U1", **{"class": "buck"}, topology="buck_boost_4switch", controller="uU1", inductor="uL1",
                 rail="VIN", sw="SW1"),
            dict(id="boost:U1", **{"class": "boost"}, topology="buck_boost_4switch", controller="uU1", inductor="uL1",
                 rail="VOUT", sw="SW2")]
    pl, P = build(pads, kind, nets, legs, cellI={"buck:U1": (0.0, 0.0, 0.0), "boost:U1": (2.0, 0.2, 4.0)},
                  facts={"nets": {"VIN": {"source": "J1", "V_V": vin}, "VOUT": {"V_V": vout}}},
                  elems=[NS(name="L1:L", kind="L", pa="L1.1", pb="L1.2")])
    assert pl.feeds["VOUT"]["cell"]["cls"] == "buckboost"
    ex = next(ex for ex in pl.exports_assumed if ex["ref"] == "J2")
    assert ex["feed_top_A"] == pytest.approx(4.0 / (vout / (0.9 * vin)))
    assert next(p for p in pl.params if p.subject == "dc:J2@VOUT").hi == pytest.approx(ex["feed_top_A"])

def test_a_sepic_cells_input_counts_its_efficiency_once():
    """12 V -> 5 V at eta 0.9: the input is 5 / (12 x 0.9) = 0.463 A per ampere. Its D holds eta already; divided
    by eta again it read 0.514 A."""
    from haslam.physics import converter as CV
    D = CV.duty("sepic", 12.0, 5.0, 0.9)
    assert DC._cell_in({"cls": "sepic", "top": "sepic", "eta": 0.9}, 1.0, D) == pytest.approx(5.0 / (12.0 * 0.9))
