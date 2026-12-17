# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.stage.ledger: a commutation cell's operating facts with source and interval (PST1, PST18)."""
import copy
import os
from pathlib import Path

import pytest

from haslam.intent import facts as F
from haslam.intent.facts import CELL_VALUE_KEYS
from haslam.stage import ledger as LG

CID = "cell:buck:U1"


def _brief(vout_volts=None):
    return {
        "nets": {"VIN": {"role": "rail", "volts": None},
                 "VOUT": {"role": "rail", "volts": vout_volts,
                          "volts_belief": {"interval": [vout_volts, vout_volts], "relative_to": "net name"}
                          if vout_volts else {}},
                 "SW": {"role": "switch_node"}, "FB": {"role": "signal"}},
        "parts": {"u-1": {"ref": "U1", "value": "ZQX4242", "lib_id": "Package_SO:SOIC-8"},
                  "r-1": {"ref": "R1", "value": "45.3k"}, "r-2": {"ref": "R2", "value": "10k"}},
        "structures": [
            {"id": CID, "kind": "commutation_cell", "class": "buck", "rail": "VIN", "vout": "VOUT", "vin": "VIN",
             "controller": "u-1", "gnd": "GND", "switches": {"high": "u-1", "low": "u-1", "rectifier": None},
             "integrated_switches": True, "excite": {"V": None, "I": 1.0, "f_sw_Hz": None, "basis": []}},
            {"id": "victim:feedback:U1:4", "kind": "victim", "class": "feedback", "ic": "u-1", "nets": ["FB"],
             "divider": {"top": "r-1", "bottom": "r-2", "sense_net": "VOUT", "ratio": 5.53}},
        ],
    }


def _ds(**over):
    v = {"V_in_max_V": {"max": 20, "unit": "V", "conditions": "input voltage 4.5 to 20 V", "page": 3, "verified": True},
         "V_out_V": {"min": 0.594, "typ": 0.6, "max": 0.606, "unit": "V", "conditions": "adjustable; FB regulation voltage",
                     "page": 3, "verified": True},
         "f_sw_Hz": {"min": 4.5e5, "typ": 5e5, "max": 5.5e5, "unit": "Hz", "conditions": "fixed", "page": 3,
                     "verified": True},
         "V_sw_max_V": {"max": 22, "unit": "V", "conditions": "SW -1 to 22 V", "page": 5, "verified": True},
         "I_out_max_A": {"max": 3, "unit": "A", "conditions": "continuous", "page": 1, "verified": True},
         "eta": {"typ": 0.9, "unit": "", "conditions": "12 V to 3.3 V at 1 A", "page": 6, "verified": True},
         "R_on_high_ohm": {"typ": 0.05, "unit": "ohm", "conditions": "", "page": 3, "verified": True},
         "package": {"typ": "SOIC-8", "unit": "", "conditions": "", "page": 1}}
    v.update(over)
    return {"schema": "kae.part-facts/1", "identified": True, "part": "ZQX4242", "match": "(?i)^ZQX4242",
            "kind": "switching_regulator", "datasheet": {"url": "https://example.invalid/zqx.pdf"}, "values": v}


def _keys_ok(led):
    for k in CELL_VALUE_KEYS:
        r = led[k]
        assert r["source"] in LG.SOURCES, (k, r)
        lo, hi = r["interval"]
        assert lo <= r["value"] <= hi, (k, r)


def test_priors_only_when_nothing_is_known():
    led = LG.stage_facts(_brief(), CID, {"datasheets": [], "use": ("class prior",)})
    _keys_ok(led)
    assert all(led[k]["source"] == "class prior" for k in CELL_VALUE_KEYS)
    assert led["V_in_V"]["interval"] == LG.PRIORS["V_in_V"][::2]
    assert led["f_sw_Hz"]["interval"] == LG.PRIORS["f_sw_Hz"][::2]
    assert LG.to_intent_cells(led) == {}          # priors are not passed to the evaluator


def test_datasheet_and_divider_fill_the_cell():
    led = LG.stage_facts(_brief(), CID, {"datasheets": [_ds()]})
    _keys_ok(led)
    assert led["datasheet_part"] == "ZQX4242"
    vo = led["V_out_V"]                           # FB divider x the datasheet's V_ref
    assert vo["source"] == "schematic inference" and vo["value"] == pytest.approx(0.6 * 5.53)
    assert vo["interval"][0] < 3.318 < vo["interval"][1] and vo["interval"][1] / vo["interval"][0] < 1.1
    vi = led["V_in_V"]                            # the controller's input range, above V_out
    assert vi["source"] == "datasheet" and vi["interval"] == [4.5, 20.0]
    assert led["V_V"]["interval"] == vi["interval"]          # a buck's switch node swings its input
    assert led["f_sw_Hz"]["source"] == "datasheet" and led["f_sw_Hz"]["value"] == 5e5
    assert led["v_sw_max_V"]["value"] == 22 and led["v_sw_max_V"]["source"] == "datasheet"
    assert led["I_out_A"]["source"] == "datasheet" and led["I_out_A"]["interval"] == pytest.approx([0.45, 3.0])
    assert led["eta"]["source"] == "datasheet"
    sw = led["I_switch_A"]                        # a buck's switch carries I_out: the datasheet's rating, derived
    assert sw["source"] == "datasheet" and sw.get("derived") and led["I_A"]["value"] == sw["value"]
    assert led["t_i_s"]["source"] == "class prior"
    dev = led["device"]
    assert dev["V_ref_V"]["value"] == 0.6 and dev["R_on_ohm"]["value"] == 0.05
    assert dev["C_oss_F"]["interval"] == pytest.approx([4 / 0.05 * 1e-12, 15 / 0.05 * 1e-12])
    assert dev["L_pkg_H"]["interval"] == [1e-9, 5e-9]           # SOIC-8: the leaded class


def test_intent_wins_and_rail_names_beat_a_conflicting_divider():
    intent = {"cells": {CID: {"V_in_V": [11, 12, 13], "f_sw_Hz": 1e6}}, "parts": {"U1": {"v_sw_max_V": 30}}}
    led = LG.stage_facts(_brief(vout_volts=5.0), CID, {"datasheets": [_ds()], "intent": intent})
    assert led["V_in_V"]["source"] == "intent" and led["V_in_V"]["value"] == 12
    assert led["f_sw_Hz"]["source"] == "intent" and led["v_sw_max_V"]["value"] == 30
    assert led["V_out_V"]["value"] == 5.0 and led["V_out_V"]["source"] == "schematic inference"
    assert any("rail kept" in n for n in led["notes"])          # 0.6 V x 5.53 = 3.3 V disagrees with '5 V'


def test_unverified_values_and_ablation_are_respected():
    ds = _ds(V_sw_max_V={"max": 22, "unit": "V", "conditions": "", "page": 5})
    led = LG.stage_facts(_brief(), CID, {"datasheets": [ds]})
    assert "lowest switch rating" not in led["v_sw_max_V"]["basis"]
    # no SW rating: the operating V_in max bounds it from below (datasheet), not the class rule
    assert led["v_sw_max_V"]["source"] == "datasheet" and led["v_sw_max_V"]["value"] == 20
    led = LG.stage_facts(_brief(), CID, {"datasheets": [_ds()], "use": ("intent", "part table", "schematic inference")})
    assert led["datasheet_part"] is None and led["V_in_V"]["source"] == "class prior"


def test_input_range_from_conditions_and_conflicts():
    ds = _ds(V_in_max_V={"max": 5.5, "unit": "V", "conditions": "supply voltage 1.8 to 5.5 V; abs max 7 V",
                         "page": 4, "verified": True})
    led = LG.stage_facts(_brief(), CID, {"datasheets": [ds]})
    assert led["V_in_V"]["interval"][1] == 5.5 and led["V_in_V"]["source"] == "datasheet"
    # V_out 3.3 V needs V_in above 3.4 V: the bound is the tighter of the two
    assert led["V_in_V"]["interval"][0] > 3.4
    assert LG.cond_min("supply voltage 1.8 to 5.5 V", 5.5) == 1.8 and LG.cond_min("abs max 7 V", 5.5) is None
    assert LG.cond_vref("feedback voltage 495/500/505 mV (PS/SYNC = VIN)") == pytest.approx((0.5, 0.495, 0.505))
    assert LG.cond_vref("VFB = 800 mV")[0] == pytest.approx(0.8)
    assert LG.cond_vref("adjustable output 1.2 to 5.5 V") is None


def test_to_intent_cells_is_a_valid_facts_entry_the_brief_accepts():
    led = LG.stage_facts(_brief(), CID, {"datasheets": [_ds()]})
    entry = LG.to_intent_cells(led)
    assert {"V_in_V", "V_out_V", "I_out_A", "f_sw_Hz", "v_sw_max_V", "eta"} <= set(entry)
    assert "t_i_s" not in entry and "I_A" not in entry          # a prior; the current is the evaluator's to derive
    facts = {"cells": {CID: entry}}
    F.check_facts(facts)
    b = F.apply(copy.deepcopy(_brief()), facts, origin="ledger")
    assert b["facts"]["unmatched"] == []
    ex = b["structures"][0]["excite"]
    assert ex["f_sw_Hz"] == 5e5 and ex["V_abs"] == 22 and ex["I"] == pytest.approx(led["I_switch_A"]["value"])


BOARD = Path(os.path.expanduser("~/haslam-boards/boards/aravind7s-adp2384-evl-adp2384/board.kicad_pcb"))
LIB = Path(os.path.expanduser(LG.DEFAULT_LIBRARY)) / "facts" / "adp2384.json"


@pytest.mark.skipif(not (BOARD.exists() and LIB.exists()), reason="corpus board or datasheet library not on this host")
def test_corpus_board_adp2384():
    led = LG.stage_facts(str(BOARD), CID)
    _keys_ok(led)
    assert led["datasheet_part"] == "ADP2384"
    assert led["V_out_V"]["value"] == pytest.approx(3.3, rel=0.03)
    assert led["v_sw_max_V"]["value"] == 22 and led["V_in_V"]["interval"][1] == 20


def test_thermal_facts_read_the_bottom_case_resistance_and_psi_from_the_table_row():
    """Datasheets put theta_JC top and bottom (and psi_JB beside theta_JB) in one row; the library keeps one as the value
    and the other in its conditions. theta_JA is never read (the JEDEC board's own path)."""
    from haslam.stage.ledger import jc_bottom, psi_jb
    rec = lambda typ, cond: (typ, typ, typ, "cite", cond)
    assert jc_bottom(rec(26.2, "RthetaJC(top), RJE; RthetaJC(bot) 16.1 C/W (page 5)")) == 16.1
    assert jc_bottom(rec(48.5, "Junction-to-case (top); bottom is 7.9 C/W")) == 7.9
    assert jc_bottom(rec(29.8, "RGE 24 pin, RthetaJCtop; RthetaJCbot 2.2")) == 2.2
    assert jc_bottom(rec(1.4, "junction-to-case (bottom); 18.7 C/W junction-to-case (top)")) == 1.4
    assert jc_bottom(rec(39, "TSOT26")) is None
    assert psi_jb(rec(13, "RthetaJB, RJE (psiJB 12.4, page 5)")) == 12.4
    assert psi_jb(rec(19.0, "RthetaJB, RTE 16-pin WQFN (psiJB is 19)")) == 19.0
    assert psi_jb(rec(7.5, "RthetaJB, RGZ (VQFN) 48 pin, JEDEC board")) is None


def test_stage_ripple_uses_switch_swing_and_keeps_input_for_duty(monkeypatch):
    from types import SimpleNamespace
    import pytest
    from haslam.stage import cells, ledger
    b = SimpleNamespace(footprints=[SimpleNamespace(uuid="l", value="10uH")])
    def facts(board, cell, src):
        return {k: {"value": v} for k, v in dict(V_in_V=5, V_out_V=12, V_V=12,
                                                  f_sw_Hz=500000, I_out_A=2).items()}
    monkeypatch.setattr(ledger, "stage_facts", facts)
    op = cells._operating_point(b, {"class": "boost", "inductor": "l"})
    assert op["D"] == pytest.approx(7 / 12)
    assert op["V"] == 12
    assert op["dI"] == pytest.approx(5 * (7 / 12) / (10e-6 * 500000))


def test_open_or_unknown_loop_not_a_zero_cost_candidate():
    from haslam.stage.cells import loop_quote
    assert loop_quote(dict(state="open", L_nH=1, R_mohm=1), 1, 1e6) is None
    assert loop_quote(dict(state="ok", L_nH=1), 1, 1e6) is None
    assert loop_quote(dict(state="ok", L_nH=1, R_mohm=1), 1, 1e6) > 0


def test_inconsistent_boost_voltages_do_not_get_a_ripple(monkeypatch):
    from types import SimpleNamespace
    from haslam.stage import cells, ledger
    b = SimpleNamespace(footprints=[SimpleNamespace(uuid="l", value="10uH")])
    monkeypatch.setattr(ledger, "stage_facts", lambda *_: {"V_in_V": {"value": 12}, "V_out_V": {"value": 5}})
    op = cells._operating_point(b, {"class": "boost", "inductor": "l"})
    assert op["dI"] is None and op["ripple_basis"] == "outside boost region"
