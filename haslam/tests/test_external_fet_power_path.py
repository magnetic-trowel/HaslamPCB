# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A buck charger controller with external FETs, from its panel to its battery terminals:

    J1 -> VPV -> Q1 (blocking FET) -> SYSIN -> Q2 / Q3 -> SW -> L1 -> VOUT -> R1 (shunt) -> VBAT -> F1 -> BAT+ -> H1

The cell's input is the high-side FET's drain, not the net of a controller pin; the whole path carries the stated charge
current, through the parts that conduct it; the switches heat by their own on-resistance; layout sizes the path for it."""
import pytest
from circuit_fixtures import C, IC, L, Q, R, board, fp

from haslam.circuit.brief import build
from haslam.excite import dc as DC
from haslam.excite import params as PA
from haslam.route import power_copper as PC

SON = 'Package_SON:VSON-8_5x6mm'
STUD = 'Connector:Stud_M4'
I = 12.0


def _parts():
    u = IC('U1', 'BQ25820', 'Package_DFN_QFN:QFN-36', [
        ('1', 'VAC', 'VPV', 'power_in'), ('2', 'SW1', 'SW', 'passive'), ('3', 'HIDRV1', 'HG', 'output'),
        ('4', 'LODRV1', 'LG', 'output'), ('5', 'BATSRC', 'VBAT', 'power_in'), ('6', 'PGND', 'GND', 'power_in'),
        ('7', 'SRP', 'VOUT', 'input'), ('8', 'SRN', 'VBAT', 'input'), ('9', 'ACDRV', 'AG', 'output')])
    return [u, fp('J1', 'Panel', 'Connector:TerminalBlock', [('1', 'VPV', '', 'passive'), ('2', 'GND', '', 'passive')]),
            C('C1', '1uF', 'VPV', 'GND'), Q('Q1', 'CSD18502Q5B', 'AG', 'SYSIN', 'VPV', lib=SON),
            C('C2', '10uF', 'SYSIN', 'GND'), C('C3', '100nF', 'SYSIN', 'GND'),
            Q('Q2', 'CSD18502Q5B', 'HG', 'SYSIN', 'SW', lib=SON), Q('Q3', 'CSD18502Q5B', 'LG', 'SW', 'GND', lib=SON),
            L('L1', '3.3uH 20A', 'SW', 'VOUT'), C('C4', '22uF', 'VOUT', 'GND'), C('C6', '22uF', 'VOUT', 'GND'),
            R('R1', '5m', 'VOUT', 'VBAT', lib='Resistor_SMD:R_2512'), C('C5', '10uF', 'VBAT', 'GND'),
            fp('F1', '25A', 'Fuse:Fuseholder_Blade', [('1', 'VBAT', '', 'passive'), ('2', 'BAT+', '', 'passive')]),
            fp('H1', 'BAT+', STUD, [('1', 'BAT+', '', 'passive')]), fp('H2', 'BAT-', STUD, [('1', 'GND', '', 'passive')])]


FACTS = {"nets": {"VPV": {"V_V": 18.0}, "SYSIN": {"V_V": 18.0}, "VOUT": {"V_V": 3.6}, "VBAT": {"V_V": 3.6}, "BAT+": {"V_V": 3.6}},
         "parts": {"H1": {"I_A": I}}}


def _cell(brief):
    (c,) = [s for s in brief["structures"] if s["kind"] == "commutation_cell"]
    return c


def test_the_input_is_the_high_side_fets_drain_not_a_controller_pins_net():
    b = build(board(_parts()), facts=False)
    c = _cell(b)
    assert (c["rail"], c["vout"]) == ("SYSIN", "VOUT")
    caps = {b["parts"][u]["ref"] for u in c["caps"]}
    assert {"C2", "C3"} <= caps and "C1" not in caps            # the hot loop closes on the FET's side of Q1
    assert b["nets"]["SYSIN"]["role"] == "rail"
    assert b["nets"]["VBAT"]["source"]["upstream"] == "VOUT"      # behind the shunt: the charger's pin there senses


def test_the_charge_current_flows_from_the_panel_to_the_battery_stud():
    bo = board(_parts())
    inj = DC.planned_injections(bo, FACTS, per_net=True)
    assert inj["H1.1"] == pytest.approx(-I) and inj["H2.1"] == pytest.approx(I)       # back at its mate on ground
    assert inj["L1.1"] == pytest.approx(-I) and inj["L1.2"] == pytest.approx(I)       # SW takes the inductor's current
    assert inj["R1.1"] == pytest.approx(-I) and inj["F1.2"] == pytest.approx(I)       # through the shunt and the fuse
    assert inj["Q2.2"] + inj["Q3.3"] == pytest.approx(I)                              # from the two FETs
    assert not any(t.startswith("U1.") for t in inj)                                  # none of it through the controller
    assert inj["J1.1"] == pytest.approx(-inj["Q1.2"]) and 0.2 * I < inj["J1.1"] < 0.3 * I


def test_a_battery_stud_does_not_turn_the_charging_power_into_heat():
    """Its V I leaves the board (read as the stud's own loss, a 15 A, 3.35 V battery made it a 50 W heater)."""
    from types import SimpleNamespace as NS
    from haslam.excite import heat as H
    hole = 'MountingHole:MountingHole_4.3mm_M4_Pad_Via'
    parts = [p for p in _parts() if p.ref not in ("H1", "H2")] + \
        [fp('H1', 'BAT+', hole, [('1', 'BAT+', '', 'passive')]), fp('H2', 'BAT-', hole, [('1', 'GND', '', 'passive')])]
    pl = DC._nominal_plan(board(parts), FACTS, None)[1]
    (ld,) = [ld for ld in pl.loads if ld["ref"] == "H1"]
    assert ld.get("off_board")
    bd = NS(part_kind={"H1": ("mounting_hole", None)})
    one = NS(loads=[ld], self_loads=[], feeds={}, volts={"BAT+": 3.6}, params=[])
    assert H.part_heat(bd, one, {ld["key"]: I}, {}, {}) == {}


def test_external_fets_heat_by_their_own_on_resistance():
    b = build(board(_parts()), facts=False)
    fets = PA.switch_fets(_cell(b), b)
    assert set(fets) == {"Q2", "Q3"}
    typ, lo, hi, source, *_ = PA.fet_on_resistance(fets["Q2"])
    assert source == "part_table" and 1e-3 < lo <= typ <= hi < 4e-3
    q = dict(ref="Q9", value="unknown part", lib_id=SON, kind="transistor")
    assert PA.fet_on_resistance(q)[3] == "prior" and PA.fet_on_resistance(q)[0] == 10e-3      # its package class
    assert PA.fet_on_resistance(q, {"parts": {"Q9": {"R_on_ohm": 0.004}}})[:4] == (0.004, 0.004, 0.004, "intent")


def test_a_current_stated_for_a_net_sizes_its_copper():
    op = {"nets": {"VOUT": {"I_A": [8, 12, 16]}, "SW": {"I_A": 12}}, "parts": {"U2": {"I_A": 0.1}}}
    assert PC.stated_net_currents(op) == {"VOUT": 16.0, "SW": 12.0}
    cur = PC.net_currents(op, {"U2": {"VOUT", "GND"}}, {"VOUT"}, {"GND"})
    assert cur == {"VOUT": 16.0, "GND": pytest.approx(0.1)}


def test_a_switch_node_is_widened_to_its_planned_current_and_no_further():
    from types import SimpleNamespace as NS
    p = object.__new__(PC.PowerCopper)
    p.o, p.switch = dict(PC.DEFAULTS), {"SW", "BIG", "WIDE"}
    p.current, p.current_src = {"SW": 2.0, "BIG": 15.0, "WIDE": 2.0}, {"SW": "plan"}
    p.board = NS(tracks=[NS(net="SW", width=0.25), NS(net="BIG", width=0.25), NS(net="WIDE", width=2.0)])
    got = p._switch_widths()
    assert set(got) == {"SW", "BIG"}                                     # WIDE already carries it
    assert PC.ipc_width(2.0) <= got["SW"]["to_mm"] <= 1.0 and got["BIG"]["to_mm"] is None      # beyond a track: a pour


def _renamed(old, new):
    """The parts with net `old` called `new`."""
    parts = _parts()
    for p in parts:
        for q in p.pads:
            if q.net == old:
                q.net = new
    return parts


def test_a_net_behind_a_rails_fuse_is_a_rail_whatever_its_name():
    parts = _renamed("BAT+", "PACK")
    b = build(board(parts), facts=False)
    n = b["nets"]["PACK"]
    assert n["role"] == "rail" and n["source"]["upstream"] == "VBAT" and n["volts"] == b["nets"]["VBAT"]["volts"]
    inj = DC.planned_injections(board(parts), {**FACTS, "nets": {k: v for k, v in FACTS["nets"].items() if k != "BAT+"}}, per_net=True)
    assert inj["F1.2"] == pytest.approx(I) and inj["H1.1"] == pytest.approx(-I)


def test_a_fuse_in_a_data_line_makes_no_rail():
    parts = _parts() + [fp('J3', 'Data', 'Connector:Conn_01x02', [('1', 'DAT_X', '', 'passive'), ('2', 'GND', '', 'passive')]),
                        fp('F2', '100mA', 'Fuse:Fuse_0603', [('1', 'DAT_X', '', 'passive'), ('2', 'DAT', '', 'passive')]),
                        IC('U9', 'STM32F030', 'Package_SO:TSSOP-20', [('1', 'PA0', 'DAT', 'bidirectional'), ('2', 'VSS', 'GND', 'power_in')])]
    b = build(board(parts), facts=False)
    assert "rail" not in (b["nets"]["DAT"]["role"], b["nets"]["DAT_X"]["role"])


def test_a_megohm_resistor_written_like_a_milliohm_makes_no_rail():
    parts = _parts() + [R('R5', '3.3m', 'VPV', 'SUM'), R('R6', '12k', 'SUM', 'FB2'),
                        IC('U8', 'LM358', 'Package_SO:SOIC-8', [('3', '+', 'SUM', 'input'), ('6', 'OUT', 'FB2', 'output'),
                                                                ('7', 'V+', 'VPV', 'power_in'), ('4', 'V-', 'GND', 'power_in')])]
    assert build(board(parts), facts=False)["nets"]["SUM"]["role"] != "rail"


def test_a_damping_resistor_makes_no_rail():
    parts = _parts() + [R('R5', '0.1', 'VPV', 'DAMP'), C('C9', '100n', 'DAMP', 'GND')]
    assert build(board(parts), facts=False)["nets"]["DAMP"]["role"] != "rail"


def test_two_shunts_in_series_have_a_rail_between_them():
    parts = _parts() + [R('R5', '0R15', 'VPV', 'ISNS'), R('R6', '0R33', 'ISNS', 'IO'), R('R7', '4R7', 'ISNS', 'SENSE'),
                        IC('U8', 'SN74LVC1G08', 'Package_SO:SOIC-8', [('5', 'VCC', 'IO', 'power_in'), ('3', 'GND', 'GND', 'power_in')])]
    assert build(board(parts), facts=False)["nets"]["ISNS"]["role"] == "rail"


def test_a_shunt_into_a_chips_current_limit_pin_is_a_rail():
    parts = _parts() + [R('R5', '30m', 'VPV', 'CHG_IN'),
                        IC('U8', 'TX4138', 'Package_SO:SOIC-8', [('2', 'ILIM', 'CHG_IN', 'input'), ('4', 'GND', 'GND', 'power_in')])]
    assert build(board(parts), facts=False)["nets"]["CHG_IN"]["role"] == "rail"


def _heat(facts=None):
    """(the cell, its heat parameters at their typical point, {part: W} with 12 A in the inductor) of the charger."""
    from types import SimpleNamespace as NS
    from haslam.excite import heat as H
    pl = DC._nominal_plan(board(_parts()), {**FACTS, "parts": {**FACTS["parts"], **(facts or {})}}, None)[1]
    (f,) = [f for f in pl.feeds.values() if f["kind"] == "cell"]
    val = {(p.subject, p.name): p.typ for p in H.own_draw_params(f["cell"], {"parts": facts or {}})}
    one = NS(loads=[], self_loads=[], feeds={"VOUT": f}, volts=pl.volts, params=[])
    cv = {f["cell"]["src"]: {"I_A": I, "D": 0.2, "V_V": 18.0, "f_sw_Hz": 250e3, "R_on_ohm": 2e-3, "C_sw_F": 1e-9}}
    return f["cell"], val, H.part_heat(NS(part_kind={}), one, cv, val, {})


def test_a_controller_of_external_fets_heats_by_its_own_draw():
    cell, val, w = _heat()
    assert cell["ctrl_V"] == 18.0                                                    # its VAC pin, not the battery's
    Q = val[("heat:Q2", "Q_g_C")] + val[("heat:Q3", "Q_g_C")]
    assert 40e-9 < Q < 120e-9                                                        # two CSD18502Q5B, their record's
    assert w["U1"] == pytest.approx(18.0 * (val[("heat:U1", "I_bias_A")] + 250e3 * Q))
    _, _, stated = _heat({"U1": {"I_A": 0.012}})
    assert stated["U1"] == pytest.approx(18.0 * 0.012)                               # the facts' whole draw, nothing added
    assert stated["Q2"] == pytest.approx(w["Q2"])


def test_gate_charge_follows_the_on_resistance_when_no_record_has_it():
    q = dict(ref="Q9", value="unknown part", lib_id=SON, kind="transistor", subtype="nmos")
    n = PA.fet_gate_charge(q, PA.fet_on_resistance(q))
    p = PA.fet_gate_charge({**q, "subtype": "pmos"}, PA.fet_on_resistance(q))
    assert n[3] == p[3] == "prior" and n[1] < n[0] < n[2] and p[0] > 3 * n[0]        # holes are slower: a larger die


def test_a_light_pad_does_not_ask_the_width_of_its_nets_whole_current():
    """A 3 mm need for 12 A is the shunt's and the fuse's; the charger's sense pin beside them carries none of it."""
    from haslam.physics import distribution as D
    parts = _parts() + [fp('D1', 'SMBJ5.0A', 'Diode_SMD:D_SMB', [('1', 'VBAT', 'K', 'passive'), ('2', 'GND', 'A', 'passive')]),
                        IC('U2', 'STM32F030', 'Package_SO:TSSOP-20', [('1', 'VDD', 'VBAT', 'power_in'), ('2', 'VSS', 'GND', 'power_in')])]
    needs, floors = {"VBAT": 3.0, "SW": 3.0, "VPV": 1.0}, dict.fromkeys(("VBAT", "SW", "VPV"), 0.2)

    def shares(u2):
        return D.pad_shares(board(parts), needs, floors, {**FACTS, "parts": {**FACTS["parts"], "U2": {"I_A": u2}}})
    s = shares(0.3)
    vbat = s["VBAT"]
    assert vbat["U1-5"] == vbat["U1-8"] == 0.0
    assert not {"R1-2", "F1-1"} & set(vbat)                          # the path itself: the whole width
    assert not {"C5-1", "D1-1"} & set(vbat)                          # ripple and surge are not in the DC plan
    whole = min(D.ipc_current_A(3.0, DC.DT_MAX), I + 0.3)
    assert vbat["U2-1"] == pytest.approx(0.3 / whole, rel=0.05)
    assert D.ipc_width_mm(0.3, DC.DT_MAX) <= 3.0 * vbat["U2-1"]      # a share of the width carries its share of the current
    assert sum(vbat.values()) <= 0.2 / 3.0                           # one 0.2 mm track carries all light pads together
    assert "U2-1" not in shares(0.6)["VBAT"]                         # more than such a track's: the whole width
    assert s["SW"]["U1-2"] == 0.0 and "L1-1" not in s["SW"]
    assert not {"Q2-1", "Q2-2", "Q2-3", "Q3-5"} & set(s["SW"])       # pulsed: the plan has their average, not their rms


def test_a_power_part_the_plan_does_not_know_keeps_the_whole_width():
    from haslam.physics import distribution as D
    parts = _parts() + [Q('Q8', 'CSD18502Q5B', 'SPK_G', 'VBAT', 'SPK_SW', lib=SON)]
    s = D.pad_shares(board(parts), {"VBAT": 3.0}, {"VBAT": 0.2}, FACTS)
    assert not any(k.startswith("Q8-") for k in s["VBAT"]) and s["VBAT"]["U1-5"] == 0.0


def test_a_net_the_plan_has_no_current_for_keeps_its_whole_width_everywhere():
    from haslam.physics import distribution as D
    assert "AG" not in D.pad_shares(board(_parts()), {"AG": 1.0}, {"AG": 0.2}, FACTS)
