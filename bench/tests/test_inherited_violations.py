# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Score 16 through prepare and the scorer: violations the task input already has are inherited, not the method's.
Needs KiCad 10. (Net-less shorts are unit-tested on KiCad's wording from real boards: KiCad 10.0.7 reports this
fixture's text on net-less copper as a clearance violation, not a short.)"""
import json
from pathlib import Path

import pytest

from haslambench import prepare, score, tools
from haslambench.boardfiles import board_path

FIXTURE = Path(__file__).parent / "fixtures" / "two_pads.kicad_pcb"


def _have(fn):
    try:
        fn()
        return True
    except tools.ToolError:
        return False


pytestmark = pytest.mark.skipif(not (_have(tools.kicad_cli) and _have(tools.kicad_python)), reason="KiCad 10 not installed")

# a connector whose two pads of different nets overlap (an import defect: the part shorts in the human layout and in
# every task input), and a board text on copper touching a net-less copper line (a layer marker; KiCad 10.0.7
# reports it as `clearance` between two board items: rigid, so inherited in every task kind)
DEFECTS = '''\t(footprint "test:J"
\t\t(layer "F.Cu")
\t\t(uuid "77777777-7777-7777-7777-777777777771")
\t\t(at 126 105)
\t\t(property "Reference" "J1" (at 0 -2 0) (layer "F.Fab") (uuid "77777777-7777-7777-7777-777777777772") (effects (font (size 1 1) (thickness 0.15))))
\t\t(property "Value" "J" (at 0 2 0) (layer "F.Fab") (uuid "77777777-7777-7777-7777-777777777773") (effects (font (size 1 1) (thickness 0.15))))
\t\t(fp_rect (start -1.5 -1.5) (end 1.5 1.5) (stroke (width 0.05) (type solid)) (fill no) (layer "F.CrtYd") (uuid "77777777-7777-7777-7777-777777777774"))
\t\t(pad "1" smd rect (at -0.2 0) (size 0.8 1) (layers "F.Cu") (net 1 "N1") (uuid "77777777-7777-7777-7777-777777777775"))
\t\t(pad "2" smd rect (at 0.2 0) (size 0.8 1) (layers "F.Cu") (net 2 "N2") (uuid "77777777-7777-7777-7777-777777777776"))
\t)
\t(gr_line (start 103 108) (end 106 108) (stroke (width 0.3) (type solid)) (layer "F.Cu") (uuid "88888888-8888-8888-8888-888888888881"))
\t(gr_text "L1" (at 104.5 108) (layer "F.Cu") (uuid "88888888-8888-8888-8888-888888888882") (effects (font (size 1 1) (thickness 0.15))))
'''
# a new short of the method's: an N1 track onto R1's N2 pad
NEW_SHORT = '\t(segment (start 109.2 105) (end 110.8 105) (width 0.25) (layer "F.Cu") (net 1) (uuid "99999999-9999-9999-9999-999999999991"))\n'


def _insert(text, extra):
    end = text.rstrip().rfind(")")
    return text[:end] + extra + text[end:]


def prep(tmp_path, pro=None):
    src = tmp_path / "src" / "b.kicad_pcb"
    src.parent.mkdir(parents=True)
    src.write_text(_insert(FIXTURE.read_text(), DEFECTS))
    fetched = {"kicad_pcb": str(src), "pcb_sha256": "x"}
    if pro is not None:
        (src.parent / "b.kicad_pro").write_text(json.dumps(pro))
        fetched["kicad_pro"] = str(src.parent / "b.kicad_pro")
    entry = dict(id="b", repo="https://example.invalid/r", pcb_path="b.kicad_pcb")
    rec = prepare.prepare_board(entry, fetched, tmp_path / "tasks", kinds=("route", "place"))
    return tmp_path / "tasks" / "b", rec


def output(tmp_path, tdir, name, extra=""):
    d = tmp_path / name
    d.mkdir()
    board_path(d).write_text(_insert(board_path(tdir / "reference").read_text(), extra))
    return board_path(d)


def _shorts(report):
    return [v for v in report["violations"] if v["type"] == "shorting_items"]


def test_the_inputs_short_is_inherited(tmp_path):
    tdir, rec = prep(tmp_path)
    inp = json.loads((tdir / "route" / "input" / "drc.json").read_text())
    assert len(_shorts(inp)) == 1
    human = score.score_route_task(tdir, output(tmp_path, tdir, "human"), tmp_path / "s-human", rec, allow_copy=True)
    assert human["valid"]
    assert human["errors_by_type_inherited"] == {"shorting_items": 1, "clearance": 1} and human["netless_shorts"] == 0
    assert "shorting_items" not in human["errors_by_type"] and "clearance" not in human["errors_by_type"]
    bad = score.score_route_task(tdir, output(tmp_path, tdir, "bad", NEW_SHORT), tmp_path / "s-bad", rec, allow_copy=True)
    assert bad["errors_by_type"].get("shorting_items", 0) >= 1 and not bad["clean"]       # the method's own short
    assert bad["errors_by_type_inherited"] == human["errors_by_type_inherited"]
    assert bad["errors"] > human["errors"]


def test_a_part_inherits_its_own_short_wherever_it_is_placed(tmp_path):
    tdir, rec = prep(tmp_path)
    placed = tmp_path / "placed"   # the human placement, without its copper (a place output may add none)
    placed.mkdir()
    tools.run_ops("strip-routing", board_path(tdir / "reference"), board_path(placed))
    s, _ = score.score_place_task(tdir, board_path(placed), tmp_path / "s-place", rec, allow_copy=True)
    assert s["valid"], s["integrity"]
    # the connector's own short (inside one footprint) and the board's text on the copper line (board items only)
    assert s["placement_errors_inherited"] == {"shorting_items": 1, "clearance": 1}
    assert s["placement_errors"] == {} and s["netless_shorts"] == 0
    assert s["placement_errors_beyond_human"] == {}


def test_a_strict_drc_inherits_from_the_input_under_the_same_profile(tmp_path):
    pro = {"board": {"design_settings": {"rule_severities": {"shorting_items": "ignore"}}}}
    tdir, rec = prep(tmp_path, pro)
    inp = json.loads((tdir / "route" / "input" / "drc.json").read_text())
    assert not _shorts(inp)                                         # the project hides the short from its own DRC
    s = score.score_route_task(tdir, output(tmp_path, tdir, "human"), tmp_path / "s-human", rec, allow_copy=True)
    assert s["strict_promoted"] == ["shorting_items"]
    assert "shorting_items" not in s["errors_by_type_strict"]       # inherited under the strict profile too
    assert (tdir / "route" / "input" / "drc-strict.json").exists()  # measured once per task input
    bad = score.score_route_task(tdir, output(tmp_path, tdir, "bad", NEW_SHORT), tmp_path / "s-bad", rec, allow_copy=True)
    assert bad["errors_by_type_strict"].get("shorting_items", 0) >= 1 and not bad["clean_strict"]


def test_the_input_record_keeps_what_later_judgments_need(tmp_path):
    tdir, rec = prep(tmp_path)
    r = score.input_drc_record(board_path(tdir / "route" / "input"), tmp_path / "rec")
    assert r["score_version"] == score.SCORE_VERSION and r["strict_report"] is None and "J1" in r["refs"]
    assert r["report"] == json.loads((tdir / "route" / "input" / "drc.json").read_text())
    assert r["blocking"] == {}          # the connector's short has item uuids: inherited, it blocks no method
