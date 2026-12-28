# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.intent.facts: the commander's facts beside a board, applied to its brief."""
import copy
import json
from types import SimpleNamespace

import pytest

from haslam.excite.beliefs import board_facts, intent_value
from haslam.intent import facts as F


def _brief():
    return {
        "nets": {"VIN": {"role": "rail", "volts": None}, "VOUT": {"role": "signal", "volts": None},
                 "SW": {"role": "switch_node"}},
        "parts": {"u-1": {"ref": "U1"}, "u-2": {"ref": "L1"}},
        "structures": [{"id": "cell:buck:U1", "kind": "commutation_cell", "class": "buck", "rail": "VIN",
                        "controller": "u-1", "vin": None, "vout": None,
                        "excite": {"V": None, "I": 1.2, "f_sw_Hz": 2e6, "basis": []}}],
    }


FACTS = {"nets": {"VIN": {"V_V": 12.0, "range_V": [9, 16], "why": "bench supply"},
                  "VOUT": {"V_V": 3.3, "source": "U1", "from": "VIN", "kind": "switching", "eta": [0.85, 0.92]}},
         "parts": {"U1": {"f_sw_Hz": 5e5, "v_sw_max_V": 30, "why": "DS"}},
         "cells": {"cell:buck:U1": {"I_A": [0.01, 0.4, 1.0], "vout": "VOUT", "why": "load"}}}


def test_apply_sets_volts_cells_and_records_what_it_replaced():
    b = F.apply(_brief(), FACTS, origin="test")
    assert b["nets"]["VIN"]["volts"] == 12.0 and b["nets"]["VIN"]["volts_belief"]["interval"] == [9.0, 16.0]
    assert b["nets"]["VOUT"]["role"] == "rail" and b["nets"]["VOUT"]["source"]["ref"] == "U1"
    s = b["structures"][0]
    ex = s["excite"]
    assert ex["f_sw_Hz"] == 5e5 and ex["I"] == 0.4 and ex["V_abs"] == 30
    assert ex["V"] == 12.0                     # a buck switches its input rail, whose volts the facts gave
    assert s["vout"] == "VOUT"
    was = {r["what"]: r["was"] for r in b["facts"]["applied"]}
    assert was["cell:buck:U1.excite.f_sw_Hz"] == 2e6 and was["cell:buck:U1.excite.I"] == 1.2
    assert b["facts"]["unmatched"] == []


def test_cell_facts_win_over_part_facts():
    f = copy.deepcopy(FACTS)
    f["cells"]["cell:buck:U1"]["f_sw_Hz"] = 7e5
    assert F.apply(_brief(), f)["structures"][0]["excite"]["f_sw_Hz"] == 7e5


def test_unmatched_names_come_back():
    f = {"nets": {"NOPE": {"V_V": 1.0}}, "parts": {"U9": {"f_sw_Hz": 1e6}},
         "cells": {"cell:boost:U1": {"I_A": 1.0}}}
    un = F.apply(_brief(), f)["facts"]["unmatched"]
    assert any("NOPE" in u for u in un) and any("U9" in u for u in un)
    assert any("cell:boost:U1" in u and "cell:buck:U1" in u for u in un)    # names the board's real cells


@pytest.mark.parametrize("bad, msg", [
    ({"nets": {"A": {"V_V": [1, 2]}}}, "range_V"),
    ({"nets": {"A": {"volts": 1}}}, "unknown keys"),
    ({"cells": {"c": {"I_A": [3, 1, 2]}}}, "lo <= typ <= hi"),
    ({"weather": {}}, "unknown section"),
    ({"parts": {"L1": {"DCR_ohm": "30 mOhm"}}}, "DCR_ohm: a value is a number"),
    ({"parts": {"L1": {"DCR_ohm": True}}}, "DCR_ohm: a value is a number"),
    ({"parts": {"L1": {"DCR_ohm": 0}}}, "above 0 ohm"),
    ({"parts": {"L1": {"DCR_ohm": [-0.1, 0.2]}}}, "above 0 ohm"),
])
def test_check_facts_names_the_fix(bad, msg):
    with pytest.raises(F.FactsError, match=msg):
        F.check_facts(bad)


def test_sections_other_readers_own_pass_the_check_and_leave_the_brief_alone():
    """The physics set's compiled operating facts carry pins, radios and provenance: the brief's check refused
    them, so every evaluation under those facts raised before the solve."""
    f = dict(copy.deepcopy(FACTS), pins={"U1": {"3": "power_in"}}, radios={"U1": "wifi"}, provenance={"why": {}})
    assert F.check_facts(f) is f
    assert F.apply(_brief(), f) == F.apply(_brief(), FACTS)


def test_sidecar_is_found_and_unwrapped(tmp_path):
    board = tmp_path / "b.kicad_pcb"
    board.write_text("(kicad_pcb)")
    doc = {"schema": "haslam.intent/1", "facts": FACTS}
    (tmp_path / "b.haslam_intent.json").write_text(json.dumps(doc))
    got, path = F.for_board(board)
    assert path == tmp_path / "b.haslam_intent.json" and F.facts_of(got) == FACTS
    assert board_facts(None, board) == FACTS              # the evaluator falls back to the board's own file
    assert board_facts({}, board) == {}                   # an explicit empty intent stays empty
    assert F.for_board(tmp_path / "other.kicad_pcb") == (None, None)


def test_intent_value_reads_lo_typ_hi():
    assert intent_value({"cells": {"c": {"I_A": [0.1, 0.5, 2.0]}}}, "cells", "c", "I_A") == (0.5, 0.1, 2.0)


def test_explicit_intent_facts_reach_the_brief(monkeypatch, tmp_path):
    """evaluate/status/pnr given --intent build the brief with that intent's facts, not only the sidecar's
    (solar-small: an eval with --intent and no sidecar priced U101 at the 0.3-3 MHz prior, not its 1.2 MHz)."""
    import haslam.circuit.brief as B
    import haslam.intent.facts as M
    seen = {}
    monkeypatch.setattr(B, "build", lambda board, **kw: seen.setdefault("facts", kw.get("facts")))
    monkeypatch.setattr("haslam.board.kicad_file.load", lambda p: SimpleNamespace(footprints=[]))
    doc = {"schema": "haslam.intent/1", "facts": {"parts": {"U1": {"f_sw_Hz": 1.2e6}}}}
    p = tmp_path / "i.json"
    p.write_text(__import__("json").dumps(doc))
    M.brief_of({"board": "x.kicad_pcb"}, str(p))
    assert seen["facts"] == {"parts": {"U1": {"f_sw_Hz": 1.2e6}}}
    seen.clear()
    M.brief_of({"board": "x.kicad_pcb"})
    assert seen["facts"] is None                      # no intent: the board's own intent file


def test_a_stated_rail_voltage_beats_the_cells_name_reading():
    """A bus named 12V whose facts say 15 V: the cell (and a power path on it) switches 15 V, recorded with
    what it replaced, even when the facts say nothing else about the cell."""
    b = _brief()
    b["nets"]["VIN"]["volts"] = 12.0
    b["structures"][0]["excite"].update(V=12.0, basis=["V from 'VIN': net name"])
    b["structures"].append({"id": "path:Q1", "kind": "power_path", "rail_in": "VIN", "rail_out": "VOUT",
                            "excite": {"V": 12.0, "I": 1.0, "basis": ["I from Q1"]}})
    F.apply(b, {"nets": {"VIN": {"V_V": 15.0, "why": "bench supply"}}}, origin="test")
    ex, px = b["structures"][0]["excite"], b["structures"][1]["excite"]
    assert ex["V"] == 15.0 and px["V"] == 15.0
    assert not any(x.startswith("V from") for x in ex["basis"]) and "replaces 12 V" in ex["basis"][-1]
    rec = {r["what"]: r for r in b["facts"]["applied"]}
    assert rec["cell:buck:U1.excite.V"]["was"] == 12.0 and rec["cell:buck:U1.excite.V"]["via"] == "nets.VIN"
    assert rec["path:Q1.excite.V"]["was"] == 12.0


def test_a_cells_own_voltage_fact_wins_over_its_rail():
    b = _brief()
    F.apply(b, {"nets": {"VIN": {"V_V": 15.0}}, "cells": {"cell:buck:U1": {"V_V": 9.0}}})
    assert b["structures"][0]["excite"]["V"] == 9.0


def test_an_unstated_rail_keeps_the_cells_reading():
    b = _brief()
    b["nets"]["VIN"]["volts"] = 12.0
    b["structures"][0]["excite"]["V"] = 12.0
    F.apply(b, {"nets": {"VOUT": {"V_V": 3.3}}})
    assert b["structures"][0]["excite"]["V"] == 12.0
    assert not any(r["what"].endswith("excite.V") for r in b["facts"]["applied"])


def _heat_brief():
    b = _brief()
    b["parts"]["u-1"].update(P_W=0.54, P_W_model={"law": "converter", "cell": "cell:buck:U1"})
    b["structures"].append({"id": "heat:U1", "kind": "heat_source", "confidence": 0.6, "part": "u-1", "P_W": 0.54,
                            "P_W_belief": {"value": 0.54, "basis": "conversion loss at 88% efficiency"}})
    return b


def test_converter_heat_is_sized_from_the_applied_facts():
    # stated I, vout volts and efficiency set the loss: (1/eta - 1) x 3.3 V x 0.4 A, eta the geometric mean
    b = F.apply(_heat_brief(), FACTS, origin="test")
    eta = (0.85 * 0.92) ** 0.5
    P = round((1 / eta - 1) * 3.3 * 0.4, 3)
    assert b["parts"]["u-1"]["P_W"] == P
    hs = next(s for s in b["structures"] if s["kind"] == "heat_source")
    assert hs["P_W"] == P and hs["P_W_belief"]["replaces"] == 0.54
    assert "nets.VOUT.eta" in hs["P_W_belief"]["basis"] and "cells.cell:buck:U1" in hs["P_W_belief"]["basis"]
    lo, hi = hs["P_W_belief"]["interval"]
    assert lo == pytest.approx((1 / 0.92 - 1) * 3.3 * 0.01, abs=1e-4) and hi == pytest.approx((1 / 0.85 - 1) * 3.3 * 1.0, abs=1e-4)
    rec = next(r for r in b["facts"]["applied"] if r["what"] == "heat:U1.P_W")
    assert rec["was"] == 0.54 and rec["value"] == P


def test_converter_heat_under_the_threshold_leaves_the_heat_sources_and_a_new_one_joins():
    f = copy.deepcopy(FACTS)
    f["cells"]["cell:buck:U1"]["I_A"] = 0.05                        # 0.02 W: no longer a heat source
    b = F.apply(_heat_brief(), f)
    assert not any(s["kind"] == "heat_source" for s in b["structures"])
    assert b["parts"]["u-1"]["P_W"] == pytest.approx(0.022, abs=1e-3)
    b = _heat_brief()                                               # no estimate at build (V unknown): facts add it
    b["structures"].pop()
    b["parts"]["u-1"]["P_W"] = None
    f["cells"]["cell:buck:U1"]["I_A"] = 2.0
    b = F.apply(b, f)
    hs = [s for s in b["structures"] if s["kind"] == "heat_source"]
    assert len(hs) == 1 and hs[0]["part"] == "u-1" and hs[0]["P_W"] > 0.1


def test_heat_without_a_stated_input_keeps_the_builds_estimate():
    b = F.apply(_heat_brief(), {"parts": {"U1": {"v_sw_max_V": 30}}})
    assert b["parts"]["u-1"]["P_W"] == 0.54
    assert not any(r["what"].startswith("heat:") for r in b["facts"]["applied"])


def test_linear_regulator_heat_takes_stated_volts_and_current():
    b = {"nets": {"VIN": {"volts": 5.0}, "VOUT": {"volts": 3.3}}, "structures": [],
         "parts": {"u-1": {"ref": "U1", "P_W": 0.255, "P_W_model": {"law": "linear", "vin": "VIN", "vout": "VOUT",
                                                                   "vout_V": 3.3, "I_A": 0.15}}}}
    b0 = copy.deepcopy(b)
    b = F.apply(b, {"nets": {"VIN": {"V_V": 12.0}, "VOUT": {"I_A": 0.1}}})
    assert b["parts"]["u-1"]["P_W"] == pytest.approx(0.87)
    # a part's own I_A is its supply draw (haslam.excite.dc), not its pass current: no change
    b0 = F.apply(b0, {"parts": {"U1": {"I_A": 0.005}}})
    assert b0["parts"]["u-1"]["P_W"] == 0.255
    assert [s["id"] for s in b["structures"] if s["kind"] == "heat_source"] == ["heat:U1"]


def test_a_controllers_own_draw_is_not_its_cells_current():
    # parts.<ref>.I_A is the part's supply draw (haslam.excite.dc); the cell keeps its own current
    b = F.apply(_brief(), {"parts": {"U1": {"I_A": [2.5e-5, 1e-4], "f_sw_Hz": 5e5}}})
    ex = b["structures"][0]["excite"]
    assert ex["I"] == 1.2 and ex["f_sw_Hz"] == 5e5


# ---- the converter operating point (cells.<id>.I_out_A, V_in_V, V_out_V, eta, I_switch_A)

def _boost_brief():
    return {"nets": {"VIN": {"role": "rail", "volts": 3.7}, "VOUT": {"role": "rail", "volts": 5.0}, "SW": {}},
            "parts": {"u-1": {"ref": "U1"}},
            "structures": [{"id": "cell:boost:U1", "kind": "commutation_cell", "class": "boost", "rail": "VOUT",
                            "vin": "VIN", "controller": "u-1", "excite": {"V": 5.0, "I": 4.7, "basis": ["I = 4.7 A guess"]}}]}


def test_the_operating_point_keys_pass_the_check():
    """The keys the facts compiler (intent_from_spec) writes and haslam.physics.converter.from_intent reads."""
    F.check_facts({"cells": {"cell:boost:U1": {"I_out_A": [0.15, 0.5], "V_in_V": 3.7, "V_out_V": 5.0,
                                               "eta": [0.85, 0.92], "I_switch_A": [0.2, 0.75]}}})
    with pytest.raises(F.FactsError, match=r"facts.cells.cell:boost:U1.eta"):
        F.check_facts({"cells": {"cell:boost:U1": {"eta": "high"}}})
    with pytest.raises(F.FactsError, match=r"unknown keys \['I_outA'\].*I_out_A"):
        F.check_facts({"cells": {"cell:boost:U1": {"I_outA": 0.5}}})


def test_the_brief_takes_the_cells_current_from_its_operating_point():
    """P prices the cell at the current E and R derive (I_out V_out / (V_in eta) for a boost), not its class guess."""
    from haslam.physics import converter as CV
    cell = {"I_out_A": [0.15, 0.5], "V_in_V": 3.7, "V_out_V": 5.0, "eta": [0.85, 0.92]}
    b = F.apply(_boost_brief(), {"cells": {"cell:boost:U1": dict(cell)}})
    ex = b["structures"][0]["excite"]
    cc = CV.from_intent(cell, "boost")
    assert ex["I"] == pytest.approx(cc.I[0]) and ex["interval"]["I"] == pytest.approx([cc.I[1], cc.I[2]])
    assert not any(x.startswith("I = 4.7") for x in ex["basis"])
    rec = {r["what"]: r for r in b["facts"]["applied"]}["cell:boost:U1.excite.I"]
    assert rec["was"] == 4.7 and "boost" in rec["basis"]
    # a stated switch current overrides; the rails' volts stand in for unstated V_in_V / V_out_V
    ex = F.apply(_boost_brief(), {"cells": {"cell:boost:U1": {"I_switch_A": [0.2, 0.75]}}})["structures"][0]["excite"]
    assert ex["interval"]["I"] == [0.2, 0.75]
    ex = F.apply(_boost_brief(), {"cells": {"cell:boost:U1": {"I_out_A": 0.5}}})["structures"][0]["excite"]
    assert ex["interval"]["I"][1] == pytest.approx(0.5 * 5.0 / (3.7 * 0.8))
    # a stated I_A is the commutated current and stands
    ex = F.apply(_boost_brief(), {"cells": {"cell:boost:U1": {"I_A": 0.3, "I_out_A": 0.5}}})["structures"][0]["excite"]
    assert ex["I"] == 0.3


def test_deprecated_v_max_v_is_read_as_the_switch_rating_and_said():
    """cells.<id>.V_max_V (branch dc-signed's spelling, in stored facts sets) is cells.<id>.v_sw_max_V: the brief's
    V_abs and the evaluator's switch rating take it, and the brief's record says it was renamed."""
    from haslam.excite.params import switch_rating
    old = {"cells": {"cell:boost:U1": {"V_max_V": 28.0, "I_out_A": 0.5}}}
    F.check_facts(old)
    new = F.facts_of(old)
    assert new["cells"]["cell:boost:U1"] == {"v_sw_max_V": 28.0, "I_out_A": 0.5}
    assert old["cells"]["cell:boost:U1"]["V_max_V"] == 28.0                 # the caller's dict is untouched
    assert "read as cells.cell:boost:U1.v_sw_max_V" in new["provenance"]["deprecated"][0]
    assert F.facts_of(new) == new                                         # idempotent
    b = F.apply(_boost_brief(), old)
    assert b["structures"][0]["excite"]["V_abs"] == 28.0
    assert "deprecated" in b["facts"]["deprecated"][0] and "v_sw_max_V" in b["facts"]["deprecated"][0]
    assert switch_rating(new, "cell:boost:U1", "U1")[0] == 28.0
    doc = {"schema": F.SCHEMA, "facts": old}
    assert F.facts_of(doc)["cells"]["cell:boost:U1"]["v_sw_max_V"] == 28.0


def test_deprecated_spelling_that_disagrees_with_its_replacement_is_refused_naming_it():
    bad = {"cells": {"cell:boost:U1": {"V_max_V": 28.0, "v_sw_max_V": 40.0}}}
    with pytest.raises(F.FactsError, match=r"V_max_V 28.0 \(deprecated spelling of v_sw_max_V\).*keep v_sw_max_V"):
        F.check_facts(bad)
    F.check_facts({"cells": {"cell:boost:U1": {"V_max_V": 28.0, "v_sw_max_V": 28.0}}})   # the same value: fine


def test_cell_eta_and_output_volts_size_the_converter_loss():
    b = _boost_brief()
    b["nets"]["VOUT"]["volts"] = None
    b["parts"]["u-1"]["P_W_model"] = {"law": "converter", "cell": "cell:boost:U1"}
    b["parts"]["u-1"]["P_W"] = 1.0
    b = F.apply(b, {"cells": {"cell:boost:U1": {"I_switch_A": 0.5, "V_out_V": 5.0, "eta": 0.9}}})
    rec = {r["what"]: r for r in b["facts"]["applied"]}["heat:U1.P_W"]
    assert "cells.cell:boost:U1.eta" in rec["via"] and "cells.cell:boost:U1.V_out_V" in rec["via"]
    # I_switch_A is a boost's input current: the loss is (1 - eta) of P_in = V_in x I_sw, not (1/eta - 1) x 5 V x 0.5 A
    vin = b["nets"][b["structures"][0]["vin"]]["volts"]
    assert b["parts"]["u-1"]["P_W"] == pytest.approx(round((1 - 0.9) * vin * 0.5, 3))


def test_net_edge_time_replaces_the_family_default():
    """nets.<net>.t_r_s: the stated edge replaces the driver-family default in the brief's edge entry."""
    b = _brief()
    b["nets"]["VOUT"]["edge"] = {"t_r_ns": 10.0, "family": "MCU", "assumed": True}
    out = F.apply(b, {"nets": {"VOUT": {"t_r_s": 5e-10, "why": "IBIS"}}}, origin="test")
    e = out["nets"]["VOUT"]["edge"]
    assert e["t_r_ns"] == 0.5 and e["assumed"] is False and "t_r_s" in e["source"] and e["family"] == "MCU"
    assert any(a["what"] == "nets.VOUT.edge.t_r_ns" and a["was"] == 10.0 for a in out["facts"]["applied"])
    with pytest.raises(F.FactsError, match="t_r_s"):
        F.check_facts({"nets": {"A": {"t_r_s": -1}}})


def test_a_boost_converters_heat_is_priced_on_its_output_power():
    """The cell's current is the commutated one: a boost's input current. At 5 V -> 12 V, 1 A in the inductor and
    eta 0.9, P_out = 5 V x 1 A x 0.9 = 4.5 W and the loss 0.5 W; priced as 12 V x 1 A it read 1.33 W."""
    b = {"nets": {"VIN": {"role": "rail", "volts": None}, "VOUT": {"role": "rail", "volts": None}, "SW": {"role": "switch_node"}},
         "parts": {"u-1": {"ref": "U1", "P_W": 1.6, "P_W_model": {"law": "converter", "cell": "cell:boost:U1"}}},
         "structures": [{"id": "cell:boost:U1", "kind": "commutation_cell", "class": "boost", "rail": "VOUT",
                         "controller": "u-1", "vin": "VIN", "vout": "VOUT",
                         "excite": {"V": None, "I": 1.2, "f_sw_Hz": 1e6, "basis": []}},
                        {"id": "heat:U1", "kind": "heat_source", "confidence": 0.6, "part": "u-1", "P_W": 1.6,
                         "P_W_belief": {"value": 1.6, "basis": "conversion loss at 88% efficiency"}}]}
    facts = {"nets": {"VIN": {"V_V": 5.0}, "VOUT": {"V_V": 12.0, "eta": 0.9}},
             "cells": {"cell:boost:U1": {"I_A": 1.0, "why": "load"}}}
    out = F.apply(b, facts, origin="test")
    assert out["parts"]["u-1"]["P_W"] == pytest.approx((1 / 0.9 - 1) * 5.0 * 1.0 * 0.9, abs=1e-3)
    hs = next(s for s in out["structures"] if s["kind"] == "heat_source")
    assert "share of the commutated current" in hs["P_W_belief"]["basis"]


def test_a_stated_part_number_or_winding_reaches_the_circuit(tmp_path):
    """parts.<ref>.DCR_ohm and .mpn, which the assumptions ask for, change what the circuit takes; without them the board is as it was."""
    from hotloop_fixtures import write_dc_board
    from haslam.excite import models
    from haslam.parts import generic as G
    p = write_dc_board(tmp_path)

    def winding(facts):
        ev = {"board": str(p), "named_parts": facts}
        d = models.build(F.board_of(ev)).inductors["L1"]
        return d["DCR"], d["source"]
    assert winding({})[1] == "prior"
    assert winding({"L1": {"DCR_ohm": .041}}) == (pytest.approx(.041), "intent")
    assert winding({"L1": {"DCR_ohm": [.03, .041, .05]}})[0] == pytest.approx(.041)
    rec = next(r for r in G.rows("inductor") if r["inductance_uH"] == 4.7 and r["dcr_mohm"])
    assert winding({"L1": {"mpn": rec["mpn"]}}) == (pytest.approx(rec["dcr_mohm"] * 1e-3), "part_table")
    from haslam.board.kicad_file import load
    b = load(p)
    assert F.name_parts(b, {"parts": {"L1": {"I_A": 1.0}}}) == {}
    assert [f.fields for f in b.footprints] == [f.fields for f in load(p).footprints]


def test_a_stated_winding_resistance_reaches_the_circuit(tmp_path):
    """An unknown winding's assumption says "state parts.<ref>.DCR_ohm", and nothing read it: the loss kept the prior.
    It wins over a DCR the board's text gives, and the evaluation's own circuit is rebuilt with it."""
    from hotloop_fixtures import dc_fills, write_dc_board
    from haslam.board.kicad_file import load
    from haslam.excite import evaluate as EV
    from haslam.excite import models
    p = write_dc_board(tmp_path)

    def run(**parts):
        return EV.evaluate(str(p), pitch=0.5, fills=dc_fills(), n_corners=4, log=lambda *a: None, scope="losses", drc=False,
                           cells=False, intent={"nets": {"VIN": {"V_V": 12.0, "source": "J1", "kind": "external"}},
                                                "parts": {"U2": {"I_A": 0.3}, **parts}})
    old, new = run(), run(L1={"DCR_ohm": [.2, .25, .3]})
    assert "state parts.<ref>.DCR_ohm" in " ".join(old["assumptions"]) and "named_parts" not in old
    assert "state parts.<ref>.DCR_ohm" not in " ".join(new["assumptions"])
    was = models.build(F.board_of(old)).inductors["L1"]
    assert was["source"] == "prior"
    assert new["part_power_W"]["L1"] / old["part_power_W"]["L1"] == pytest.approx(.25 / was["DCR"], rel=.03)
    assert new["named_parts"] == {"L1": {"DCR_ohm": [.2, .25, .3]}}
    d = models.build(F.board_of(new)).inductors["L1"]
    assert (d["DCR"], d["lo"], d["hi"], d["source"]) == (.25, .2, .3, "intent")
    b = load(p)
    next(f for f in b.footprints if f.ref == "L1").fields["Comment"] = "DCR 30mOhm"
    assert models.build(b).inductors["L1"]["DCR"] == pytest.approx(.03)
    F.name_parts(b, {"parts": {"L1": {"DCR_ohm": .25}}})
    assert models.build(b).inductors["L1"]["DCR"] == .25
    F.name_parts(b, {})
    assert models.build(b).inductors["L1"]["DCR"] == pytest.approx(.03)          # an answer taken back is gone
    with pytest.raises(F.FactsError, match="above 0 ohm"):
        F.name_parts(b, {"parts": {"L1": {"DCR_ohm": 0.0}}})
    F.name_parts(b, {"parts": {"J1": {"DCR_ohm": .25}}})
    assert any(a.startswith("J1: the stated parts.J1.DCR_ohm is not used") for a in models.build(b).assumptions)


def test_every_circuit_builder_takes_the_stated_winding_resistance(tmp_path, monkeypatch):
    """Each program that builds the circuit from a board and facts, stopped once it has: the winding is the stated one."""
    from hotloop_fixtures import write_dc_board
    from haslam.board.kicad_file import load
    from haslam.em import pnr, strips
    from haslam.excite import cellquote, dc, models, pdn, prior_parts, wideband
    from haslam.stage import adjoint
    p = write_dc_board(tmp_path)
    facts = {"parts": {"L1": {"DCR_ohm": .25}}}
    (tmp_path / (p.stem + F.INTENT_EXT)).write_text(json.dumps({"schema": "haslam.intent/1", "terms": [], "facts": facts}))
    real, seen = models.build, []

    class Built(Exception):
        pass

    def build(board, brief=None, intent=None):
        seen.append(real(board, brief, intent).inductors["L1"]["DCR"])
        raise Built
    monkeypatch.setattr(models, "build", build)
    calls = dict(pnr=lambda: pnr.PhysRouter(str(p), str(tmp_path / "o"), intent=facts, work=tmp_path / "w"),
                 strips=lambda: strips.prepare(str(p), intent=facts), adjoint=lambda: adjoint.window(str(p), intent=facts),
                 cellquote=lambda: cellquote.quote_cells(str(p), intent=facts), dc=lambda: dc._nominal_plan(load(str(p)), facts, None),
                 pdn=lambda: pdn.screen(load(str(p))), prior_parts=lambda: prior_parts.parts_on_priors(str(p), facts),
                 wideband=lambda: wideband.evaluate(str(p), intent=facts, log=lambda *a: None))
    for name, call in calls.items():
        with pytest.raises(Built):
            call()
        assert seen.pop() == .25, name
