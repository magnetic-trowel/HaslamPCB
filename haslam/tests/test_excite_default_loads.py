# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A converter stage's operating load where the facts state none (haslam.excite.loads): fraction(role) x the weakest
rating of its current-carrying parts; the inductor's rating estimated from its self-heating; the role from the
circuit; the DC band's loads set to it; and what the design LLM is told."""
import math
from types import SimpleNamespace as NS

import pytest

from haslam.excite import dc as DC
from haslam.excite import loads as LD


def _bd(inductors=None, sides=None, net_of=None, cell_refs=None, drill=None):
    return NS(inductors=inductors or {}, _sides=sides or {}, net_of=net_of or {}, cell_refs=cell_refs or {},
              _drill=drill or {})


def test_an_inductor_rating_written_on_it_wins():
    d = LD.inductor_rating("L1", "10uH 2.5A", _bd())
    assert d["source"] == "board" and d["I"] == d["lo"] == d["hi"] == 2.5


def test_the_inductor_rating_estimate_is_its_40_K_self_heating_current():
    """I = sqrt(40 K / (R_th DCR)), R_th = 176 K/W x a^-0.577 (the series tables' fit). Bourns SRP7028A-1R8M (1.8 uH,
    7 mm, DCR 14 mOhm typ) is rated 8.5 A for a 40 K rise: inside the estimate's interval from its table DCR and from
    the DCR prior (K L / a^2). A drum-core part runs hotter than the size fit says: Bourns SRN6045-101M (100 uH, 6 mm,
    0.494 ohm, rated 0.7 A) reads 1.14 A (its series' R_th is twice the fit's), still a quarter of a 3 A controller's
    rating."""
    rth = 176.0 * 7.0 ** -0.577
    d = LD.inductor_rating("L1", "1.8uH", _bd({"L1": dict(DCR=0.014, source="intent")}, {"L1": (7.0, "test")}))
    assert d["I"] == pytest.approx(math.sqrt(40.0 / (rth * 0.014)), rel=1e-3)
    assert d["lo"] < 8.5 < d["hi"] and d["lo"] == pytest.approx(0.67 * d["I"]) and d["hi"] == pytest.approx(1.65 * d["I"])
    from haslam.excite.models import inductor_dcr
    d = LD.inductor_rating("L1", "1.8uH", _bd({"L1": dict(inductor_dcr(1.8e-6, "1.8uH", 7.0))}, {"L1": (7.0, "t")}))
    assert d["source"] == "prior" and d["lo"] < 8.5 < d["hi"] and d["hi"] / d["lo"] == pytest.approx(2.1 / 0.57)
    d = LD.inductor_rating("L1", "100uH", _bd({"L1": dict(DCR=0.494, source="intent")}, {"L1": (6.0, "test")}))
    assert d["I"] == pytest.approx(1.14, rel=0.01)
    assert LD.inductor_rating("L1", "100uH", _bd()) is None          # no DCR, no rating written: nothing to say


def _stage(ctrl="TPS5430DDA", ind="100uH", conn=None, top="buck", vin=24.0, vout=3.3, inductor=None):
    """A buck U1 + L1 from VIN to VOUT, with connector J2 (subtype `conn`) on VOUT when given."""
    parts = {"uU1": dict(ref="U1", kind="ic", subtype="regulator_switching", value=ctrl, lib_id=""),
             "uL1": dict(ref="L1", kind="inductor", value=ind, lib_id="")}
    net_of = {"U1.1": "VIN", "U1.2": "SW", "L1.1": "SW", "L1.2": "VOUT", "U2.1": "VOUT", "U2.2": "GND"}
    if conn:
        parts["uJ2"] = dict(ref="J2", kind="connector", subtype=conn, value="Conn", lib_id="Connector:BarrelJack")
        net_of.update({"J2.1": "VOUT", "J2.2": "GND"})
    st = dict(id="c1", **{"class": "boost" if top == "boost" else "buck"}, controller="uU1", inductor="uL1",
              vout="VOUT", switches={})
    bd = _bd(inductor or {"L1": dict(DCR=0.494, source="intent")}, {"L1": (6.0, "test")}, net_of,
             {"c1": {"U1", "L1"}})
    return st, dict(parts=parts), bd


def test_the_load_is_capped_by_the_weakest_rating_not_the_controllers():
    """TPS5430 (datasheet I_out max 3 A, the part table) with a 0.7 A inductor: R = 0.7 A, not 3 A; on-board role 0.1."""
    st, brief, bd = _stage(ind="100uH 0.7A")
    d = LD.stage_default("c1", st, brief, bd, {}, "TPS5430DDA", "buck", 24.0, 3.3)
    assert d["R"] == pytest.approx(0.7) and d["role"] == "onboard" and d["fraction"] == 0.1
    assert d["I_out"] == pytest.approx((0.07, 0.07 / 3, 0.21))
    assert [r["what"] for r in d["ratings"]] == ["inductor L1 0.7 A", "controller U1 3 A"]
    assert d["source"] == "prior"


def test_a_power_connector_on_the_output_makes_a_power_stage_capped_by_it_too():
    st, brief, bd = _stage(conn="power")
    d = LD.stage_default("c1", st, brief, bd, {}, "TPS5430DDA", "buck", 24.0, 3.3)
    est = math.sqrt(40.0 / (176.0 * 6.0 ** -0.577 * 0.494))
    assert d["role"] == "power" and d["connectors"] == ["J2"] and d["R"] == pytest.approx(est, rel=1e-3)
    assert d["I_out"][0] == pytest.approx(0.6 * est, rel=1e-3) and d["I_out"][2] == pytest.approx(est, rel=1e-3)
    assert any(r["what"] == "connector J2 5 A" for r in d["ratings"])       # BarrelJack class rating


def test_a_signal_header_supply_pin_is_no_power_output():
    st, brief, bd = _stage(conn="debug")
    role, conns, why = LD.role_of(st, brief, bd, "c1")
    assert role == "onboard" and conns == [] and "J2" in why


def test_a_boost_inductor_rating_counts_as_the_output_current_it_allows():
    """A 3.7 -> 5 V boost: the inductor carries I_out / (1 - D), D = 1 - 3.7 x 0.9 / 5 (class efficiency 0.9), so a 2 A
    inductor allows 1.33 A out (an MT3608 controller: its table rating 2 A, above it)."""
    st, brief, bd = _stage(ctrl="MT3608", ind="4.7uH 2A", top="boost")
    d = LD.stage_default("c1", st, brief, bd, {}, "MT3608", "boost", 3.7, 5.0)
    assert d["R"] == pytest.approx(2.0 * 3.7 * 0.9 / 5.0)


def test_a_stated_rail_current_is_the_stages_load():
    st, brief, bd = _stage()
    d = LD.stage_default("c1", st, brief, bd, {"nets": {"VOUT": {"I_A": [0.2, 0.4]}}}, "TPS5430", "buck", 24.0, 3.3)
    assert d["source"] == "intent" and d["I_out"][1:] == pytest.approx((0.2, 0.4))


def _plan_with_default(role="onboard", facts=None):
    """test_excite_dc's 12 V -> 3V3 buck board (MCU U2, sensor U3, header J2 on 3V3) with the cell's default load."""
    from test_excite_dc import _cell_board_plan
    dflt = dict(cell="c1", rail="3V3", role=role, role_basis="test", connectors=["J2"] if role == "power" else [],
                fraction=0.1, R=1.0, R_basis="controller U1 1 A", ratings=[dict(A=1.0, what="controller U1 1 A")],
                I_out=(0.1, 0.1 / 3, 0.3), source="prior", basis="0.1 x min(controller U1 1 A); test",
                field="nets.3V3.I_A", also="parts.<ref>.I_A_by_rail.3V3", ask="assumed 0.1 A ... nets.3V3.I_A")
    orig = DC.plan

    def plan(board, brief, bd, P, srcs, intent=None):
        for s in srcs:
            s.meta["default_load"] = dflt
        return orig(board, brief, bd, P, srcs, intent)
    DC.plan = plan
    try:
        return _cell_board_plan(facts)
    finally:
        DC.plan = orig


def test_an_onboard_stages_loads_are_scaled_to_its_default_load():
    pl = _plan_with_default()
    ps = {(p.subject, p.name): p for p in pl.params}
    xs = {ld["ref"]: ps[ld["key"]] for ld in pl.loads}
    assert sum(p.typ for p in xs.values()) == pytest.approx(0.1)
    assert xs["U2"].typ > xs["U3"].typ                    # their relative priors stay theirs (MCU over sensor)
    assert not pl.exports_assumed                         # J2's 1 % export is part of the stage's load now
    assert [a["cell"] for a in pl.assumed_loads] == ["c1"]


def test_a_power_stages_connector_carries_its_load():
    pl = _plan_with_default("power")
    ps = {(p.subject, p.name): p for p in pl.params}
    j2 = next(ld for ld in pl.loads if ld["ref"] == "J2")
    assert ps[j2["key"]].typ == pytest.approx(0.1) and ps[j2["key"]].hi == pytest.approx(0.3)
    assert "assumed stage load through J2" in ps[j2["key"]].basis


def test_stated_loads_keep_the_stage_at_its_loads():
    pl = _plan_with_default(facts={"parts": {"U2": {"I_A": 0.05}}})
    assert pl.assumed_loads == [] and any("no default load assumed" in n for n in pl.notes)


def test_the_design_llm_is_told_the_assumed_load_its_basis_and_the_fact_to_state():
    """The evaluator's questions carry the assumed load (kind assumed_load), haslam.intent status lists it first, and
    advise has an entry whose fact is nets.<rail>.I_A."""
    from haslam.excite.beliefs import Ledger, Param
    from haslam.excite.evaluate import _questions
    from haslam.intent import advise as AD
    from haslam.intent import objective as OB
    pl = _plan_with_default()
    L = Ledger()
    L.add(Param("c1", "I_A", 0.1, 0.03, 0.3, "A", "prior", "assumed load"))
    qs = _questions(L, pl)
    q = next(x for x in qs if x.get("kind") == "assumed_load")
    assert q["assumed_A"] == pytest.approx(0.1) and q["field"] == "nets.3V3.I_A" and "0.1 x min(" in q["basis"]
    st = OB._questions(dict(questions=qs), {}, [], [])
    assert st[0]["id"] == "Q-load-c1" and st[0]["field"] == "nets.3V3.I_A" and "nets.3V3.I_A" in st[0]["ask"]
    adv = AD._assumed_load_advice(dict(questions=qs))
    assert adv[0]["decide"]["needs"][0]["field"] == "nets.3V3.I_A" and adv[0]["key"] == "facts.load:c1"


def test_a_processors_class_current_is_its_whole_part_split_over_its_rails():
    assert DC.compute_class("ic", None, 441) == "processor" and DC.compute_class("ic", "mcu", 48) == "mcu"
    assert DC.compute_class("ic", "fpga", 256) == "processor" and DC.compute_class("ic", None, 48) is None
    assert DC.compute_class("module", "mcu", 48) is None
    lo, typ, hi = DC.COMPUTE_A["processor"]
    assert lo < typ < hi < 2.0                             # not 1 A on each of its rails


def test_an_mcu_without_a_datasheet_current_draws_the_class_value_once():
    """test_excite_dc's LDO board: the MCU U2 on 3V3 draws COMPUTE_A['mcu'] (the library's MCUs), not a pin-count
    transient class current."""
    from test_excite_dc import _board_plan
    pl = _board_plan({"nets": {"VIN": {"V_V": 5.0}}})
    ps = {(p.subject, p.name): p for p in pl.params}
    u2 = ps[next(ld for ld in pl.loads if ld["ref"] == "U2")["key"]]
    assert (u2.lo, u2.typ, u2.hi) == pytest.approx(DC.COMPUTE_A["mcu"]) and u2.basis.startswith("mcu supply current")


def test_a_controller_without_a_rating_takes_the_librarys_class_prior_as_an_interval():
    """No table knows the controller: its rating is the datasheet library's boost converters' I_out max (median 0.75 A,
    10-90 % 0.2-1.3 A, 19 parts; CLASS_A), so the inductor alone (2 A, 1.33 A out of a 3.7 -> 5 V boost) does not set
    the load. The band carries the interval: 0.1 x 0.2 / 3 .. min(3 x 0.1 x 1.3, 1.3), and the question says the
    controller's rating is a class prior. In a SOT-23-6 the prior is the small-package one (0.65 A, 15 parts)."""
    st, brief, bd = _stage(ctrl="X", ind="4.7uH 2A", top="boost")
    d = LD.stage_default("c1", st, brief, bd, {}, "X", "boost", 3.7, 5.0)
    assert d["R"] == pytest.approx(0.75) and d["R_basis"].startswith("controller U1 0.75 A (class prior 0.2-1.3)")
    assert d["I_out"] == pytest.approx((0.075, 0.1 * 0.2 / 3, 0.39))
    assert d["unrated_controller"] and "U1's rating is not known: a class prior 0.75 A" in d["ask"]
    brief["parts"]["uU1"]["lib_id"] = "Package_TO_SOT_SMD:SOT-23-6"
    assert LD.stage_default("c1", st, brief, bd, {}, "X", "boost", 3.7, 5.0)["R"] == pytest.approx(0.65)
    assert LD.package_pins("Package_DFN_QFN:QFN-16-1EP_3x3mm") == ">6" and LD.package_pins("Inductor") is None


def test_a_cell_around_a_load_switch_is_no_stage():
    st, brief, bd = _stage()
    brief["parts"]["uU1"]["subtype"] = "load_switch"
    assert LD.stage_default("c1", st, brief, bd, {}, "TPS22918", "buck", 5.0, 5.0) is None


def test_parallel_stages_divide_the_rails_stated_current_and_its_connector():
    """nets.<rail>.I_A is the rail's whole current: each of two phases was given all of it. They divide it by their own
    parts' ratings (here the inductors': 2 A and 1 A), and a connector's rating with it; a cell from another input does not."""
    parts = {"uJ2": dict(ref="J2", kind="connector", subtype="power", value="Conn", lib_id="Connector:BarrelJack")}
    net_of, sts = {"J2.1": "VOUT", "J2.2": "GND"}, []
    for i, A in ((1, 2), (2, 1)):
        parts[f"uU{i}"] = dict(ref=f"U{i}", kind="ic", subtype="regulator_switching", value="TPS5430DDA", lib_id="")
        parts[f"uL{i}"] = dict(ref=f"L{i}", kind="inductor", value=f"100uH {A}A", lib_id="")
        sts.append(dict(id=f"c{i}", kind="commutation_cell", **{"class": "buck"}, controller=f"uU{i}", inductor=f"uL{i}",
                        vin="VIN", vout="VOUT", sw=f"SW{i}", switches={}))
    brief, bd = dict(parts=parts, structures=sts), _bd(net_of=net_of)
    get = lambda facts: [LD.stage_default(st["id"], st, brief, bd, facts, "TPS5430DDA", "buck", 24.0, 3.3) for st in sts]
    a, b = get({"nets": {"VOUT": {"I_A": 1.5}}})
    assert (a["I_out"][0], b["I_out"][0]) == pytest.approx((1.0, 0.5)) and a["source"] == "intent" and "2 parallel" in a["basis"]
    for i in (1, 2):
        parts[f"uL{i}"]["value"] = "100uH 20A"
    a, b = get({})                                          # the 5 A connector carries both phases, 2.5 A each
    assert [r["A"] for d in (a, b) for r in d["ratings"] if "connector" in r["what"]] == [2.5, 2.5]
    sts[1]["vin"] = "VBAT"
    a, b = get({"nets": {"VOUT": {"I_A": 1.5}}})
    assert a["I_out"][0] == b["I_out"][0] == 1.5
    parts["uF1"] = dict(ref="F1", kind="fuse", value="5A", lib_id="")           # the second phase's own fuse from VIN
    net_of.update({"F1.1": "VIN", "F1.2": "VBAT"})
    assert get({"nets": {"VOUT": {"I_A": 1.5}}})[0]["I_out"][0] == pytest.approx(0.75)
