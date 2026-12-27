# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The match patterns of the board records (haslam.parts.board): a model writes them from datasheets (tools/research/physics/
build_part_table.py), and every board's parts are looked up in them, so each must name one part family and match
in bounded time (haslam.parts.library.match_problem). Checked over the committed records, whatever wrote it."""
import importlib.util
import json
from pathlib import Path

import pytest

from haslam.excite.beliefs import best_match, lookup, match_problem, parts_table
from haslam.parts import board, library

ROOT = Path(__file__).resolve().parents[2]


def test_passive_identity_needs_an_unambiguous_order_code():
    assert not board.passive_path("LPS3015")
    assert not board.passive_path("LPS3015-102MRC CL10A475KO8NNNC")
    facts = lookup("1uH LPS3015-102MRC")
    assert facts["L_H"][0] == pytest.approx(1e-6)
    assert facts["DCR_max_ohm"][0] == pytest.approx(.075)
    assert "DCR_ohm" not in facts
    assert lookup("CL10A226MQ8NRNC")["C_F"][0] == pytest.approx(22e-6)


def test_passive_records_reach_host_circuit_and_respect_overrides():
    from types import SimpleNamespace as NS
    from haslam.excite import models
    from haslam.excite.circuit import Circuit
    bd = NS(circuit=Circuit("GND"), rails={"BAT": 3.15}, grounds={"GND"}, assumptions=[], inductors={})
    pins = [NS(net="BAT", number="1"), NS(net="GND", number="2")]

    def add(ref, kind, value, mpn, fields=None):
        part = NS(value=value, lib_id="", fields=fields, text=lambda: f"{value} {mpn}")
        models._part(bd, ref, part, pins, kind, "", "", {}, False)
        return bd.circuit.elems[-1].par

    cap = add("C1", "capacitor", "CL10A475KO8NNNC", "")
    assert cap["C_nominal"] == pytest.approx(4.7e-6)
    assert cap["C"] == pytest.approx(3.35685e-6)
    assert cap["ESL"] == pytest.approx(.552e-9, abs=1e-15)
    other = add("C2", "capacitor", "100nF", "CL10A475KO8NNNC")
    assert other["C_nominal"] == pytest.approx(100e-9)
    add("L1", "inductor", "LPS3015-102MRC", "")
    assert bd.inductors["L1"]["L"] == pytest.approx(1e-6)
    assert bd.inductors["L1"]["DCR"] == pytest.approx(.075)
    add("L2", "inductor", "LPS3015-102MRC", "", {"facts.parts.DCR_ohm": .06})
    assert bd.inductors["L2"]["DCR"] == pytest.approx(.06)
    add("C3", "capacitor", "UNKNOWN", "")
    add("L3", "inductor", "UNKNOWN", "")
    from haslam.excite.evaluate import passive_evidence
    facts = passive_evidence(bd)
    assert facts["C1"]["nominal_source"] == "part_table" and facts["C1"]["bias_curve"]
    assert facts["C2"]["nominal_source"] == "board" and not facts["C2"]["bias_curve"]
    assert facts["L2"]["DCR_source"] == "intent"
    assert {ref for ref, row in facts.items() if row["nominal_source"] == "fallback"} == {"L3", "C3"}


def test_part_table_matches_are_narrow_and_bounded():
    bad = {e["match"]: match_problem(e["match"]) for e in parts_table() if match_problem(e["match"])}
    assert not bad, bad


@pytest.mark.parametrize("pat", [".*", "(?i).*", "(?i)^.?", "(?i)^TPS", "(?i)^(TPS62130|.?)", "(?i)^TPS62130|x",
                                 "(?x)#TPS62130", "(?i)^(a|a)+TPS62130", "(?i)^a?a?a?a?a?TPS62130",
                                 "(?i)^TPS62130[", "(?i)^" + "TPS62130" * 6])
def test_broad_or_unbounded_matches_are_refused(pat):
    assert match_problem(pat)


@pytest.mark.parametrize("pat", ["MT3608", "(?i)^MC3[24]PF1510", "(?i)^LTC3525(E?SC6)?-5", "(?i)^LT1944(EMS|#|$)",
                                 "(?i)^MCP1640[BCD]?(?![0-9])", "(?i)TPSM5D1806", "(?i)^XL1509-3\\.3\\b"])
def test_part_family_matches_pass(pat):
    assert match_problem(pat) is None


def test_every_board_record_is_valid_and_reaches_the_evaluator():
    recs = board.records()
    assert not {p.name: library.check(r, p) for p, r in recs.items() if library.check(r, p)}
    assert [r["match"] for r in recs.values() if not board.facts(r)] == []
    assert len(parts_table()) == len(recs)


def test_facts_of_a_record():
    ds = dict(cond="", src="ds", loc="p. 1")
    rec = {"class": "controller", "params": {"clock_kHz": dict(ds, min=500, typ=570, max=640), "switch_high_side_mohm": dict(ds, typ=90),
                                             "iout_max_A": dict(ds, max=3)}}
    assert board.facts(rec) == {"f_sw_Hz": [5e5, 5.7e5, 6.4e5], "r_on_ohm": 0.09, "I_out_max_A": 3}
    assert board.facts({"class": "mcu", "params": {"supply_A": dict(ds, typ=0.03), "supply_max_A": dict(ds, max=0.05)}}) == \
        {"I_supply_A": [0.01, 0.03, 0.05]}
    # a driver's "maximum" can be its load's current
    assert board.facts({"class": "module", "params": {"supply_A": dict(ds, typ=0.03), "supply_max_A": dict(ds, max=5)}}) == \
        {"I_supply_A": [0.01, 0.03, 0.09]}


    # a switch current limit is no output current, and an absolute maximum is its upper value
    rec = {"class": "controller", "params": {"current_limit_A": dict(ds, min=1.5, typ=1.8), "sw_abs_max_V": dict(ds, min=-0.3, max=30),
                                             "switch_low_side_mohm": dict(ds, typ=80, max=150)}}
    assert board.facts(rec) == {"I_sw_max_A": 1.5, "v_sw_max_V": 30, "r_on_ohm": [0.08, 0.08, 0.15]}
    assert "I_sw_max_A" not in board.facts(dict(rec, summary="synchronous buck controller for external MOSFETs"))
    # a clock set on the board: its range, and nothing when only the value at the data sheet's test resistor is known
    at = dict(ds, min=450, typ=500, max=550, cond="RT 200 kohm")
    assert board.facts({"class": "controller", "params": {"clock_kHz": at}}) == {}
    assert board.facts({"class": "controller", "params": {"clock_kHz": at, "clock_range_kHz": dict(ds, min=100, max=2500)}}) == {"f_sw_Hz": [1e5, 2.5e6]}
    clock = lambda by, **p: board.facts({"class": "controller", "params": {"clock_kHz": dict(ds, typ=500), **p}, "equations": {"clock_setting": {"set_by": by}}})
    assert clock("fixed") == {"f_sw_Hz": 5e5} and clock("resistor") == {} == clock("pin")
    assert clock("pin", clock_range_kHz=dict(ds, min=400, max=1200)) == {"f_sw_Hz": [4e5, 1.2e6]}
    # a boost switches its low side; a buck its high side
    both = {"switch_high_side_mohm": dict(ds, typ=68), "switch_low_side_mohm": dict(ds, typ=47)}
    on = lambda s: board.facts({"class": "controller", "params": both, "summary": s})["r_on_ohm"]
    assert on("5 V synchronous step-up (boost) converter") == 0.047 and on("5 V synchronous step-down converter") == 0.068


def test_a_full_part_number_gets_its_own_record_and_a_family_its_range():
    f = lambda t: lookup(t)["f_sw_Hz"]
    assert f("LMR51430XDDCR Package_TO_SOT_SMD:SOT-23-6")[:3] == (5e5, 4.5e5, 5.6e5)
    assert f("LMR51430YFDDCR")[:3] == (1.1e6, 9.5e5, 1.25e6)
    assert f("LMR51430")[1:3] == (4.5e5, 1.25e6)
    assert f("LMR16006X")[1:3] == (5.95e5, 8.05e5) and f("LMR16006Y")[1:3] == (1.785e6, 2.415e6)
    assert f("LMR16006")[1:3] == (5.95e5, 2.415e6)
    many = f("LMR33620")
    assert many[1:3] == (3.4e5, 2.4e6) and many[3].startswith("AMBIGUOUS (variant)") and "LMR33620CDDAR" in many[3]
    assert lookup("TPS62130RGTT")["r_on_ohm"][:3] == (0.09, 0.09, 0.17)       # the small reel of TPS62130RGTR
    assert lookup("TPS6213") == {}                                            # stops inside a number
    assert lookup("AP3015")["I_sw_max_A"][0] == 0.3                           # not the AP3015A's 75 mA


def test_corrected_records():
    mt = lookup("MT3608 SOT-23-6")
    assert mt["v_sw_max_V"][0] == 30 and mt["r_on_ohm"][:3] == (0.08, 0.08, 0.15) and "I_out_max_A" not in mt
    assert lookup("MT3608L") == {}                                            # another data sheet
    sy = lookup("SY8089")
    assert sy["f_sw_Hz"][1:3] == (1e6, 1.8e6) and "AMBIGUOUS (variant)" in sy["f_sw_Hz"][3]
    assert lookup("SY8089AAAC(SOT23-5)")["f_sw_Hz"][0] == 1e6
    assert lookup("TPS63802DLAR")["f_sw_Hz"][1:3] == (1.4e6, 2.1e6)
    assert lookup("SY7080")["I_sw_max_A"][0] == 1.5


def test_board_and_full_records_agree_or_say_why():
    from haslam.parts.__main__ import compare
    assert compare() == []


def _build():
    spec = importlib.util.spec_from_file_location("build_part_table", ROOT / "tools/research/physics/build_part_table.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _facts(match, part="TPS62130"):
    return {"identified": True, "kind": "switching_regulator", "part": part, "query": part, "match": match,
            "manufacturer": "TI", "datasheet": {"url": "https://example.com/a.pdf", "revision": "A", "pdf": "pdf/a.pdf"},
            "values": {"f_sw_Hz": {"typ": 2.5e6, "verified": True, "page": 5}}}


def test_build_part_table_refuses_a_broad_match_and_keeps_a_part_family(tmp_path, capsys):
    b = _build()
    for pat in (".*", "(?i).*", "(?i)^TPS|x", "(?i)^.?", "(("):     # refused: the values stay on the part number
        assert b.record(_facts(pat), "2026-01-01")["match"] == "TPS62130"
        assert "refused" in capsys.readouterr().err
    assert b.record(_facts(".*", part="TPS"), "2026-01-01") is None             # a part number too short to name one part
    assert b.record(_facts("(?i)^TPS62130(?!\\d)"), "2026-01-01")["match"] == "(?i)^TPS62130(?!\\d)"
    assert b.record(_facts("(?i)^TPS62130$"), "2026-01-01")["match"] == "(?i)^TPS62130\\b"
    # a whole run: a hostile facts file's numbers reach only its own part, the hand-written entry stays
    (tmp_path / "facts").mkdir()
    (tmp_path / "facts" / "bad.json").write_text(json.dumps(_facts(".*", "EVIL1")))
    (tmp_path / "facts" / "ok.json").write_text(json.dumps(_facts("(?i)^TPS62130")))
    out = tmp_path / "board"
    out.mkdir()
    hand = {k: v for k, v in b.record(_facts("MT3608", "MT3608"), "2026-01-01").items() if k != "library"}
    (out / "mt3608.json").write_text(json.dumps(hand))
    b.main([str(tmp_path), "--out", str(out)])
    parts = board.table(out)
    assert [e["match"] for e in parts] == ["MT3608", "EVIL1", "(?i)^TPS62130"]
    assert [best_match(parts, lambda e: e["match"], n, n)["match"] for n in ("MT3608", "TPS62130RGT")] == \
        ["MT3608", "(?i)^TPS62130"]
    assert best_match(parts, lambda e: e["match"], "LM2596S-5.0", "LM2596S-5.0") is None


def test_add_only_leaves_existing_values(tmp_path):
    b = _build()
    out, facts = tmp_path / "board", tmp_path / "facts"
    facts.mkdir()
    f = _facts("(?i)^TPS62130")
    (facts / "a.json").write_text(json.dumps(f))
    b.main([str(tmp_path), "--out", str(out)])
    f["values"] = {"f_sw_Hz": {"typ": 1e6, "verified": True, "page": 5}, "I_out_max_A": {"typ": 3, "verified": True, "page": 1}}
    (facts / "a.json").write_text(json.dumps(f))
    b.main([str(tmp_path), "--out", str(out), "--add-only", "f_sw_Hz,I_out_max_A"])
    board.table.cache_clear()
    assert board.table(out)[0]["data"] == {"f_sw_Hz": 2.5e6, "I_out_max_A": 3}


def test_equally_long_names_are_taken_in_the_order_of_the_text():
    """Two whole part numbers of one length: the first counts, whatever the hash seed (110 corpus texts name two)."""
    assert board.full('1N4148 Diode_SMD:D_SOD-123 B5819W')[2]=='1N4148'
    assert board.full('B5819W Diode_SMD:D_SOD-123 1N4148')[2]=='B5819W'
