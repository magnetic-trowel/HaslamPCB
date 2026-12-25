# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.feasibility.stated and .mismatch: rules a design never stated, or its source states finer, against the
ordinary mistakes of a human layout."""
import json
import struct
from pathlib import Path

import pytest

from haslam.board.kicad_file import RULE_DEFAULTS
from haslam.feasibility import check as feasibility
from haslam.feasibility import design_rules
from haslam.feasibility import stated as S
from haslam.feasibility.mismatch import check, correction, task_changes
from haslam.feasibility.overrides import apply

from test_feasibility import _pro, write_board

EAGLE = """<?xml version="1.0"?><eagle><drawing><board><designrules name="shop">
<param name="mdWireWire" value="6mil"/><param name="mdWirePad" value="7mil"/><param name="mdSmdSmd" value="0mil"/>
<param name="mdCopperDimension" value="10mil"/><param name="msWidth" value="0.15mm"/><param name="msDrill" value="0.3mm"/>
<param name="rvViaOuter" value="0.25"/><param name="rlMinViaOuter" value="4mil"/><param name="rlMaxViaOuter" value="20mil"/>
</designrules></board></drawing></eagle>"""


def _tracks(gaps, width=0.15):
    """One horizontal track per entry, each `gap` (copper to copper) below the one before."""
    y, out = 10.0, [("N0", (10, 10.0), (40, 10.0), width)]
    for k, g in enumerate(gaps):
        y += g + width
        out.append((f"N{k + 1}", (10, y), (40, y), width))
    return out


def _board(tmp_path, gaps, pro, width=0.15, name="t"):
    d = tmp_path / name
    d.mkdir()
    return write_board(d / "board.kicad_pcb", [("R1", 50, 50, False, [("1", 0, 0, 1, 1, "N0", "rect")])], pro=pro,
                       tracks=_tracks(gaps, width))


def _author(board, tmp_path):
    """The same layout as its author published it: no project file."""
    d = tmp_path / "author"
    d.mkdir()
    p = d / "board.kicad_pcb"
    p.write_text(board.read_text())
    return p


def test_a_default_nobody_stated_and_the_copper_does_not_keep_is_a_mismatch(tmp_path):
    b = _board(tmp_path, [0.127] * 4 + [0.3], _pro())
    rep = check(b, b, author=_author(b, tmp_path))
    x = rep["rules"]["clearance"]
    assert x["verdict"] == "unstated_default" and x["stated_by"] is None and x["human"]["below"] == 4
    # the same copper under a project that states 0.2 mm: a choice to decide on, not a missing rule
    assert check(b, b)["rules"]["clearance"]["verdict"] == "stated_not_used"


def test_a_few_unlike_violations_of_a_stated_rule_are_mistakes(tmp_path):
    b = _board(tmp_path, [0.2] * 6 + [0.11, 0.17], _pro())
    rep = check(b, b)
    assert rep["rules"]["clearance"]["verdict"] == "mistakes" and rep["mismatch"] == []
    b = _board(tmp_path, [0.2] * 6 + [0.15, 0.15, 0.15], _pro(), name="same")
    rep = check(b, b)
    assert rep["rules"]["clearance"]["verdict"] == "stated_exception" and rep["mismatch"] == []
    assert correction(rep, b, "repo", "test") is None


def test_a_rule_whose_check_the_project_does_not_count_is_no_mismatch(tmp_path):
    b = _board(tmp_path, [0.127] * 4, _pro(severities={"clearance": "ignore"}))
    assert check(b, b)["rules"]["clearance"]["verdict"] == "not_counted"
    # a custom rule can do the same where only KiCad's own report shows it
    b, drc = _board(tmp_path, [0.127] * 4, _pro(), name="dru"), tmp_path / "drc.json"
    drc.write_text(json.dumps({"violations": [{"type": "clearance", "severity": "warning"}]}))
    assert check(b, b, human_drc=drc)["rules"]["clearance"]["verdict"] == "not_counted"
    drc.write_text(json.dumps({"violations": [{"type": "clearance", "severity": "error"}]}))
    assert check(b, b, human_drc=drc)["rules"]["clearance"]["verdict"] == "stated_not_used"


def test_the_source_files_rules_correct_the_task_and_the_human_layout_becomes_legal(tmp_path):
    b = _board(tmp_path, [0.1524] * 4, _pro())
    src = tmp_path / "source.brd"
    src.write_text(EAGLE)
    rep = check(b, b, author=_author(b, tmp_path), source=src)
    assert rep["rules"]["clearance"]["verdict"] == "source_looser"
    cs = correction(rep, b, "repo@1234", "test")
    ch = {(c["rule"], c.get("scope")): c for c in cs["changes"]}
    assert ch["clearance", None]["value"] == 0.1524 and "repo@1234" in ch["clearance", None]["reason"]
    assert ch["edge_clearance", None]["value"] == 0.254
    assert all(c["fab_class"] and c["decided_by"] == "test" for c in cs["changes"])
    out = apply(b, cs, tmp_path / "fixed")["board"]
    rules = json.loads((tmp_path / "fixed" / "board.kicad_pro").read_text())["board"]["design_settings"]["rules"]
    assert rules["min_copper_edge_clearance"] == 0.254
    after = check(out, b, author=_author(b, tmp_path / "fixed"), source=src)
    assert after["mismatch"] == [] and after["rules"]["clearance"]["human"]["below"] == 0


def test_a_correction_never_goes_below_what_the_fab_builds(tmp_path):
    b = _board(tmp_path, [0.02] * 4, _pro())
    rep = check(b, b, author=_author(b, tmp_path))
    c = next(c for c in correction(rep, b, "repo", "test")["changes"] if c["rule"] == "clearance")
    assert c["value"] == pytest.approx(0.10) and "finest the fab builds" in c["reason"]


def test_the_class_via_stays_at_the_size_the_design_lays_when_the_minimum_drops(tmp_path):
    b = _board(tmp_path, [0.3] * 3, _pro())
    b.write_text(b.read_text().rstrip().removesuffix(")") + "".join(
        f'\t(via (at 30 {20 + k}) (size 0.55) (drill 0.25) (layers "F.Cu" "B.Cu") (net 1))\n' for k in range(3)) + ")\n")
    src = tmp_path / "x.pro"
    src.write_text("[pcbnew]\nMinViaDiameter=0.45\nMinViaDrill=0.2\n")
    cs = correction(check(b, b, author=_author(b, tmp_path), source=src), b, "repo", "test")
    assert [(c["rule"], c["value"]) for c in cs["changes"]] == [("via", [0.45, 0.2]), ("netclass_via", [0.55, 0.25])]


def test_a_class_width_its_nets_do_not_use_is_reported_and_corrected_only_when_asked(tmp_path):
    pro = _pro(track=0.2)
    pro["board"]["design_settings"]["track_widths"] = [0.0, 0.15]
    b = _board(tmp_path, [0.3] * 4, pro)
    rep = check(b, b)
    assert rep["mismatch"] == [] and [(c["what"], c["kept"], c["predefined"]) for c in rep["class_sizes"]] == \
        [("track_width", 0.15, True)]
    assert correction(rep, b, "repo", "test") is None
    c, = correction(rep, b, "repo", "test", class_sizes=True)["changes"]
    assert (c["rule"], c["value"], c["scope"]) == ("track_width", 0.15, "netclass:Default")


def test_pads_of_one_footprint_are_not_the_layouts_choice(tmp_path):
    pads = [(str(k), k * 0.5, 0, 0.4, 1, f"N{k}", "rect") for k in range(6)]        # 0.1 mm apart
    b = write_board(tmp_path / "board.kicad_pcb", [("U1", 20, 20, False, pads)], pro=_pro())
    assert check(b, b)["rules"]["clearance"]["human"]["below"] == 0


def test_eagle_rules_are_read_with_their_units_and_a_zero_as_off(tmp_path):
    p = tmp_path / "source.brd"
    p.write_text(EAGLE)
    v = S.read_source(p)["values"]
    assert v == dict(clearance=0.1524, track_width=0.15, via_drill=0.3, annular=0.1016, edge_clearance=0.254,
                     via_diameter=0.5032)
    p.write_bytes(b"\x02\x09\x14\x00binary")
    assert S.read_source(p) is None


def test_a_kicad_5_projects_rules_are_read(tmp_path):
    p = tmp_path / "x.pro"
    p.write_text("[pcbnew]\nMinTrackWidth=0.127\nMinViaDiameter=0.419\nMinViaDrill=0.2\n"
                 "[pcbnew/Netclasses/Default]\nName=Default\nClearance=0.15\n[pcbnew/Netclasses/1]\nName=BGA\nClearance=0.127\n")
    r = S.read_source(p)
    assert r["values"]["clearance"] == 0.127 and r["values"]["annular"] == pytest.approx(0.1095)
    assert "hole_to_hole" not in r["values"]          # not stated: absent, not a default


def test_altium_takes_the_enabled_board_wide_rule_of_the_highest_priority(tmp_path, monkeypatch):
    recs = ["|RULEKIND=Clearance|SCOPE1EXPRESSION=InPolygon|SCOPE2EXPRESSION=All|ENABLED=TRUE|PRIORITY=1|GAP=20mil",
            "|RULEKIND=Clearance|SCOPE1EXPRESSION=All|SCOPE2EXPRESSION=All|ENABLED=TRUE|PRIORITY=3|GAP=5mil",
            "|RULEKIND=Clearance|SCOPE1EXPRESSION=All|SCOPE2EXPRESSION=All|ENABLED=FALSE|PRIORITY=2|GAP=1mil"]
    data = b"".join(struct.pack("<HI", 0, len(r) + 1) + r.encode() + b"\0" for r in recs)
    monkeypatch.setattr(design_rules, "cfb_stream", lambda _d, _p: data)
    p = tmp_path / "source.pcbdoc"
    p.write_bytes(b"")
    assert S.read_source(p)["values"] == dict(clearance=0.127)


def test_a_file_that_is_no_compound_file_states_nothing(tmp_path):
    p = tmp_path / "source.pcbdoc"
    p.write_bytes(b"PADS" * 200)
    assert S.read_source(p) is None


def test_a_board_without_an_outline_is_reported_as_defective_input(tmp_path):
    b = _board(tmp_path, [0.3], _pro())
    assert "no_board_outline" not in {f["code"] for f in feasibility(b)["findings"]}
    b.write_text("\n".join(l for l in b.read_text().splitlines() if "gr_rect" not in l) + "\n")
    rep = feasibility(b)
    f = next(f for f in rep["findings"] if f["code"] == "no_board_outline")
    assert f["severity"] == "warn" and f["needs_decision"] and not rep["blocked"]


# ------------------------------------------------------------------ the rules haslambench gives a task
def test_the_benchs_copy_of_the_rules_module_is_haslams():
    bench = Path(__file__).resolve().parents[2] / "bench" / "src" / "haslambench" / "design_rules.py"
    if not bench.exists():
        pytest.skip("no bench/ checkout beside haslam")
    assert bench.read_text() == Path(design_rules.__file__).read_text(), \
        "haslam/src/haslam/feasibility/design_rules.py differs from bench/src/haslambench/design_rules.py: copy it over"


def test_the_rules_modules_defaults_and_fab_floors_are_kicads_and_the_fabs():
    from haslam.route import fab
    prof = fab.profile("jlcpcb")
    for n, f in design_rules.FINEST.items():
        assert f == dict(track=fab.floor(prof, n, "track"), space=fab.floor(prof, n, "space"), via=fab.floor(prof, n, "via"))
    assert design_rules.DEFAULTS == dict({d: RULE_DEFAULTS[k] for d, k in design_rules._PRO_KEYS.items()}, clearance=0.2)


def test_each_change_says_what_it_rests_on(tmp_path):
    pro = _pro()
    pro["board"]["design_settings"]["rules"]["min_track_width"] = 0.2
    b = _board(tmp_path, [0.127] * 4 + [0.3], pro)
    src = tmp_path / "x.brd"
    src.write_text(EAGLE)
    author = _author(b, tmp_path)
    cs = correction(check(b, b, author=author, source=src), b, "x.brd", "t")
    basis = {(c["rule"], c.get("scope")): c["basis"] for c in cs["changes"]}
    assert basis["edge_clearance", None] == "source" and basis["track_width", "board"] == "source"
    assert basis["track_width", None] == "human_copper"      # the class width: what the copper uses
    assert task_changes(cs) == cs
    cs = correction(check(b, b, author=author), b, "x", "t")
    assert {c["basis"] for c in cs["changes"]} == {"human_copper"}
    # the project states 0.2 mm and the copper does not keep it: a choice, not the design's own rule
    cs = correction(check(b, b), b, "x", "t")
    assert cs["changes"][0]["basis"] == "human_copper_over_stated" and task_changes(dict(cs, changes=cs["changes"][:1])) is None


def test_source_changes_only_loosen_and_name_what_is_stricter(tmp_path):
    p = tmp_path / "x.brd"
    p.write_text(EAGLE.replace('"mdCopperDimension" value="10mil"', '"mdCopperDimension" value="2mil"'))
    ch, stricter = design_rules.source_changes(S.read_source(p), {}, 2)
    got = {c["rule"]: c for c in ch}
    assert got["clearance"]["value"] == 0.1524 and got["track_width"]["value"] == 0.15
    assert got["edge_clearance"]["value"] == design_rules.EDGE_FLOOR and "raised from 0.0508" in got["edge_clearance"]["reason"]
    assert {c["basis"] for c in ch} == {"source"} and "via" not in got
    assert set(stricter) == {"via_diameter", "annular"}      # rings of 0.1016 mm, KiCad's default 0.1
