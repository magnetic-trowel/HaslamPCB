# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The part table's match patterns (parts.json): a model writes them from datasheets (tools/research/physics/
build_part_table.py), and every board's parts are looked up in them, so each must name one part family and match
in bounded time (haslam.excite.beliefs.match_problem). Checked over the committed table, whatever wrote it."""
import importlib.util
import json
from pathlib import Path

import pytest

from haslam.excite.beliefs import best_match, match_problem, parts_table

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


def _build():
    spec = importlib.util.spec_from_file_location("build_part_table", ROOT / "tools/research/physics/build_part_table.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _facts(match, part="TPS62130"):
    return {"identified": True, "kind": "switching_regulator", "part": part, "query": part, "match": match,
            "values": {"f_sw_Hz": {"typ": 2.5e6, "verified": True, "page": 5}}}


def test_build_part_table_refuses_a_broad_match_and_keeps_a_part_family(tmp_path, capsys):
    b = _build()
    for pat in (".*", "(?i).*", "(?i)^TPS|x", "(?i)^.?", "(("):     # refused: the values stay on the part number
        assert b.entry(_facts(pat))["match"] == "TPS62130"
        assert "refused" in capsys.readouterr().err
    assert b.entry(_facts(".*", part="TPS")) is None             # a part number too short to name one part
    assert b.entry(_facts("(?i)^TPS62130(?!\\d)"))["match"] == "(?i)^TPS62130(?!\\d)"
    assert b.entry(_facts("(?i)^TPS62130$"))["match"] == "(?i)^TPS62130\\b"
    # a whole run: a hostile facts file's numbers reach only its own part, the hand-written entry stays
    (tmp_path / "facts").mkdir()
    (tmp_path / "facts" / "bad.json").write_text(json.dumps(_facts(".*", "EVIL1")))
    (tmp_path / "facts" / "ok.json").write_text(json.dumps(_facts("(?i)^TPS62130")))
    table = tmp_path / "parts.json"
    table.write_text(json.dumps({"parts": [{"match": "MT3608", "data": {}}]}))
    b.main([str(tmp_path), "--table", str(table)])
    parts = json.loads(table.read_text())["parts"]
    assert [e["match"] for e in parts] == ["MT3608", "EVIL1", "(?i)^TPS62130"]
    assert [best_match(parts, lambda e: e["match"], n, n)["match"] for n in ("MT3608", "TPS62130RGT")] == \
        ["MT3608", "(?i)^TPS62130"]
    assert best_match(parts, lambda e: e["match"], "LM2596S-5.0", "LM2596S-5.0") is None
