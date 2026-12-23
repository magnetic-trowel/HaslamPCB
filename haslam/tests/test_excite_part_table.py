# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The match patterns of the board records (haslam.parts.board): a model writes them from datasheets (tools/research/physics/
build_part_table.py), and every board's parts are looked up in them, so each must name one part family and match
in bounded time (haslam.parts.library.match_problem). Checked over the committed records, whatever wrote it."""
import importlib.util
import json
from pathlib import Path

import pytest

from haslam.excite.beliefs import best_match, match_problem, parts_table
from haslam.parts import board, library

ROOT = Path(__file__).resolve().parents[2]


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
    assert board.facts(rec) == {"f_sw_Hz": [5e5, 6.4e5], "r_on_ohm": 0.09, "I_out_max_A": 3}
    assert board.facts({"class": "mcu", "params": {"supply_A": dict(ds, typ=0.03), "supply_max_A": dict(ds, max=0.05)}}) == \
        {"I_supply_A": [0.01, 0.03, 0.05]}
    # a driver's "maximum" can be its load's current
    assert board.facts({"class": "module", "params": {"supply_A": dict(ds, typ=0.03), "supply_max_A": dict(ds, max=5)}}) == \
        {"I_supply_A": [0.01, 0.03, 0.09]}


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
