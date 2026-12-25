# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Task spec 13: a task's design rules are the design's own. `kicad-cli pcb import` writes no project, so an imported
board ran under KiCad's defaults, which its designer never set; the source's rules, or recorded changes, are in every
task folder now, and `--rules original` still gives the task as imported."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from haslambench import cli, prepare, tools

FIXTURE = Path(__file__).parent / "fixtures" / "given_copper.kicad_pcb"
EAGLE = """<?xml version="1.0"?><eagle><drawing><board><designrules name="shop">
<param name="mdWireWire" value="6mil"/><param name="msWidth" value="5mil"/><param name="mdCopperDimension" value="{edge}"/>
<param name="msDrill" value="0.35mm"/></designrules></board></drawing></eagle>"""
RECORDED = {"changes": [
    {"rule": "clearance", "value": 0.15, "basis": "source", "reason": "the source states 6 mil"},
    {"rule": "track_width", "value": 0.13, "basis": "human_copper", "reason": "no file states it"}], "note": "why"}


def _have(fn):
    try:
        return bool(fn())
    except Exception:  # noqa: BLE001 - not installed
        return False


kicad = pytest.mark.skipif(not _have(tools.kicad_python), reason="KiCad 10 not installed")


def _pro(d, clearance=0.2):
    p = d / "board.kicad_pro"
    p.write_text(json.dumps({"board": {"design_settings": {"rules": {
        "min_clearance": 0.0, "min_track_width": 0.2, "min_copper_edge_clearance": 0.5, "min_through_hole_diameter": 0.3}}},
        "net_settings": {"classes": [{"name": "Default", "clearance": clearance, "track_width": 0.2}]}}))
    (d / "board.kicad_pcb").write_text('(kicad_pcb\n\t(layers\n\t\t(0 "F.Cu" signal)\n\t\t(2 "B.Cu" signal)\n\t)\n)\n')
    return p


def _rules(pro):
    d = json.loads(Path(pro).read_text())
    c, r = d["net_settings"]["classes"][0], d["board"]["design_settings"]["rules"]
    return c["clearance"], c["track_width"], r["min_track_width"], r["min_copper_edge_clearance"], r["min_through_hole_diameter"]


def _source(d, edge="10mil"):
    p = d / "source.brd"
    p.write_text(EAGLE.format(edge=edge))
    return str(p)


def test_an_imported_board_gets_the_finer_rules_its_source_states(tmp_path):
    pro = _pro(tmp_path)
    rec = prepare.correct_rules(tmp_path, dict(source_pcb=_source(tmp_path)))
    # the class width is not stated by the source: KiCad's stays; the source's larger drill is reported, not applied
    assert _rules(pro) == (0.1524, 0.2, 0.127, 0.254, 0.3)
    assert rec["origin"] == "source" and {c["basis"] for c in rec["changes"]} == {"source"}
    assert rec["changes"][0]["edits"] == [["Default.clearance", 0.2, 0.1524]] and rec["stricter"] == {"via_drill": (0.35, 0.3)}


def test_a_source_that_states_nothing_finer_leaves_the_project_untouched(tmp_path):
    pro = _pro(tmp_path, clearance=0.1)
    d = json.loads(pro.read_text())
    d["board"]["design_settings"]["rules"]["min_track_width"] = 0.1
    pro.write_text(json.dumps(d))
    before = pro.read_bytes()
    rec = prepare.correct_rules(tmp_path, dict(source_pcb=_source(tmp_path, edge="0")))
    assert pro.read_bytes() == before and rec["changes"] == [] and set(rec["stricter"]) == {"clearance", "track_width", "via_drill"}
    assert prepare.correct_rules(tmp_path, {}) is None
    (tmp_path / "source.brd").write_bytes(b"\x02\x09binary")
    assert prepare.correct_rules(tmp_path, dict(source_pcb=str(tmp_path / "source.brd"))) is None and pro.read_bytes() == before


def test_recorded_changes_win_over_the_source_and_keep_their_basis(tmp_path):
    pro = _pro(tmp_path)
    facts = tmp_path / "design-rules.json"
    facts.write_text(json.dumps(RECORDED))
    fetched = dict(source_pcb=_source(tmp_path), design_rules=str(facts))
    before = pro.read_bytes()
    assert prepare.correct_rules(tmp_path, dict(fetched, rules="original")) is None and pro.read_bytes() == before
    rec = prepare.correct_rules(tmp_path, fetched)
    assert _rules(pro) == (0.15, 0.13, 0.13, 0.5, 0.3)
    assert rec["origin"] == "recorded" and [c["basis"] for c in rec["changes"]] == ["source", "human_copper"]
    pro.write_bytes(before)
    facts.write_text(json.dumps(dict(rules="original")))      # haslamres's folder for the task as imported
    assert prepare.correct_rules(tmp_path, fetched) is None and pro.read_bytes() == before


def test_both_ways_to_prepare_find_the_source_and_the_recorded_facts(tmp_path, monkeypatch):
    b = tmp_path / "src" / "b1"
    b.mkdir(parents=True)
    _pro(b)
    _source(b)
    (_, fetched), = cli._local_boards(tmp_path / "src", "board.kicad_pcb", ["b1"])
    assert fetched["source_pcb"] == str(b / "source.brd") and "design_rules" not in fetched
    facts = tmp_path / "store" / "boards" / "b1"
    facts.mkdir(parents=True)
    (facts / "design-rules.json").write_text(json.dumps(RECORDED))
    monkeypatch.setenv("HASLAM_RESULTS", str(tmp_path / "store"))
    seen = {}
    monkeypatch.setattr(cli, "_entries", lambda a: [dict(id="b1")])
    monkeypatch.setattr(cli.fetch, "fetch", lambda e, cache: dict(kicad_pcb="x", source_pcb="s.brd"))
    monkeypatch.setattr(cli.prepare, "prepare_board", lambda e, f, *a, **k: seen.update(f) or dict(
        split="A", qualified=True, reference=dict(stats=dict(pads=1), drc=dict(unconnected=0, errors=0))))
    a = SimpleNamespace(workdir=tmp_path, kinds="route", fixed_overrides=None, keep_locked=False, force=False, jobs=1,
                        board_facts=None, rules="design")
    assert cli.cmd_prepare(a) == 0
    assert seen["design_rules"] == str(facts / "design-rules.json") and seen["source_pcb"] == "s.brd" and seen["rules"] == "design"


@kicad
def test_every_folder_of_the_task_has_the_designs_rules_and_nothing_else_differs(tmp_path):
    b = tmp_path / "src" / "b1"
    b.mkdir(parents=True)
    (b / "board.kicad_pcb").write_text(FIXTURE.read_text())
    _source(b)
    (entry, fetched), = cli._local_boards(tmp_path / "src", "board.kicad_pcb", ["b1"])

    def files(t):
        return {str(p.relative_to(t)): p.read_bytes() for p in sorted(t.rglob("board.kicad_*")) if p.suffix != ".kicad_prl"}
    kinds = ("route", "place-fixed")
    rec = prepare.prepare_board(entry, dict(fetched, rules="original"), tmp_path / "tasks", kinds=kinds)
    task = tmp_path / "tasks" / "b1"
    old = files(task)
    assert rec["rules"] == "original" and "design_rules" not in rec
    rec = prepare.prepare_board(entry, fetched, tmp_path / "tasks", kinds=kinds)      # the other rules: prepared again
    new = files(task)
    assert rec["task_spec"] == prepare.TASK_SPEC and rec["design_rules"]["original_drc"].keys() == {"unconnected", "errors"}
    assert sorted(old) == sorted(new) and {k for k in new if old[k] != new[k]} == {k for k in new if k.endswith(".kicad_pro")}
    # KiCad writes the file again where it saves a board, so the rules are compared, not the bytes
    rules = {_rules(task / k) for k in new if k.endswith(".kicad_pro")}
    assert len(rules) == 1 and next(iter(rules))[0] == 0.1524 and next(iter(rules))[2:4] == (0.127, 0.254)
