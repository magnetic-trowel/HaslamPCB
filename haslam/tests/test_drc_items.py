# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.drc_items: one reading of a DRC report for haslam, the restart judge and (by equality) haslambench."""
import importlib.util
import json
from pathlib import Path

import pytest

from haslam import drc_items as DI

ROOT = Path(__file__).resolve().parents[2]


def test_constants_equal_the_benchmarks():
    """haslambench keeps its own copies (the scorer stays independent of haslam): they must not drift."""
    tools = pytest.importorskip("haslambench.tools")
    score = pytest.importorskip("haslambench.score")
    assert DI.ENV_DEPENDENT == tools.ENV_DEPENDENT_CHECKS
    assert DI.DRC_UNCONNECTED_CAP == score.DRC_UNCONNECTED_CAP
    assert DI.PLACEMENT_TYPES == score.PLACEMENT_ERROR_TYPES
    assert set(DI.PLACER_TYPES) - set(DI.PLACEMENT_TYPES) == {"solder_mask_bridge"}


def test_the_restart_judge_loads_the_same_rules():
    spec = importlib.util.spec_from_file_location("restart_drc_items", ROOT / "tools" / "haslamres" / "restart.py")
    restart = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(restart)
    assert restart.DRC_UNCONNECTED_CAP == DI.DRC_UNCONNECTED_CAP and restart.UNCONNECTED_PY == DI.UNCONNECTED_PY
    from haslam.route import drc
    assert drc.ENV_DEPENDENT is DI.ENV_DEPENDENT and drc.UNCONNECTED_PY is DI.UNCONNECTED_PY


def test_cold_layout_cannot_hide_errors_or_overlaps(monkeypatch):
    spec = importlib.util.spec_from_file_location("restart_cold", ROOT / "tools" / "haslamres" / "restart.py")
    restart = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(restart)
    cold = dict(types={"clearance": 499}, overlaps=[("C1", "R1")])
    final = dict(types={"clearance": 16}, overlaps=[], unconnected=0)
    monkeypatch.setattr(restart, "drc", lambda *_: final)
    monkeypatch.setattr(restart, "outside", lambda _: 0)
    monkeypatch.setattr(restart, "burnt", lambda *_: 0)
    def rank(absolute):
        b = restart.input_allowance(cold, absolute)
        return restart.judge(None, None, b.get("types", {}), 1, True, b.get("overlaps", ()))
    assert rank(False) == (0, 0, 0, 0, 0)
    assert rank(True) == (0, 1, 0, 16, 0)
    final["overlaps"] = cold["overlaps"]
    assert rank(True) == (1, 1, 0, 16, 1)
    monkeypatch.setattr(restart, "burnt", lambda *_: 2)
    assert rank(True) == (1, 1, 2, 16, 1)          # a burnt connection is an open one here too


def test_errors_by_type_drops_other_severities_and_library_checks():
    rep = dict(violations=[dict(type="clearance", severity="error"), dict(type="clearance", severity="error"),
                           dict(type="silk_overlap", severity="warning"),
                           dict(type="lib_footprint_mismatch", severity="error")],
               unconnected_items=[dict(type="unconnected_items", severity="error")])
    assert DI.errors_by_type(rep) == {"clearance": 2}
    assert len(DI.errors(rep, ignore=())) == 3
    assert DI.errors(rep, types=("silk_overlap",)) == []
    assert DI.errors_by_type({}) == {}


def test_unconnected_ignored(tmp_path):
    b = tmp_path / "board.kicad_pcb"
    assert not DI.unconnected_ignored(b)
    for sev, want in (("ignore", True), ("warning", False)):
        b.with_suffix(".kicad_pro").write_text(json.dumps(
            {"board": {"design_settings": {"rule_severities": {"unconnected_items": sev}}}}))
        assert DI.unconnected_ignored(b) is want
    kb = pytest.importorskip("haslambench.boardfiles")
    assert kb.unconnected_ignored(b) is False


# item descriptions as KiCad 10 writes them (shapes from the corpus' DRC reports)
ITEMS = [
    ("Pad 2 [GND] of C3 on F.Cu", "pad", ["GND"], "C3"),
    ("PTH pad 6 [GND] of J11", "pad", ["GND"], "J11"),
    ("NPTH pad of H1", "pad", [], "H1"),
    ("Pad 1 [<no net>] of S4 on L1", "pad", [], "S4"),
    ("Pad 1 [GND] of D2 on Top Layer", "pad", ["GND"], "D2"),          # a layer name with a space
    ("Pad 1 [D[0]] of R47 on TOP", "pad", ["D[0]"], "R47"),            # a net name with brackets
    ("Via [sdram_dq[3]] on F.Cu - B.Cu", "via", ["sdram_dq[3]"], None),
    ("Footprint U1", "footprint", [], "U1"),
    ("Footprint ADS4 (0x4B)", "footprint", [], "ADS4"),
    ("Footprint text of U$3 (${REV})", "footprint", [], "U$3"),
    ("Reference field of D1", "other", [], "D1"),
    ("Value field of Q1 (CMUT3904)", "other", [], "Q1"),
    ("Pad [<no net>] of On - Off on F.Cu", "pad", [], "On - Off"),       # a reference with spaces
    ("PCB text '[OSHW] UID:' on F.Silkscreen", "other", [], None),
    ("Polygon [<no net>] of G*** on B.Cu", "other", [], "G***"),
    ("Track [A/B] on F.Cu, length 1.2 mm", "track", ["A/B"], None),
    ("Zone [GND] on L1 [Top], priority 0", "zone", ["GND"], None),     # a layer name with brackets
    ("Via [GND] on L1 [TOP] - L4 [BOT]", "via", ["GND"], None),
    ("Pad 1 [VCC] of U1 on L1 [TOP]", "pad", ["VCC"], "U1"),
    ("Pad 1 [<no net>] of U1 on L1 [TOP]", "pad", [], "U1"),
    ("Via [NetC140]_2] on Top Layer - Bottom Layer", "via", ["NetC140]_2"], None),
    ("Segment on Edge.Cuts", "other", [], None),
    ("Pad 1 [<no net>] of  on F.Cu", "pad", [], None),                 # a part without a reference
    ("Footprint  ", "footprint", [], None),
    ("PCB text 'out of 3' on F.Silkscreen", "other", [], None),
]


def test_items_kind_nets_and_owner():
    for desc, kind, nets, ref in ITEMS:
        assert (DI.item_kind(desc), DI.item_nets(desc), DI.item_ref(desc)) == (kind, nets, ref), desc


def test_open_nets_and_board_names():
    rep = dict(unconnected_items=[dict(items=[dict(description="Pad 1 [A/B] of U1 on F.Cu"),
                                              dict(description="Track [A/B] on F.Cu, length 1 mm")]),
                                  dict(items=[dict(description="Pad 2 [D[0]] of U2 on F.Cu")])])
    assert DI.open_nets(rep) == ["A/B", "D[0]"]
    assert DI.board_nets(DI.open_nets(rep), ["A{slash}B", "D[0]", "C"]) == ["A{slash}B", "D[0]"]
    assert DI.board_nets(["X"], ["A{slash}B"]) == ["X"]


def test_own_errors_equal_the_benchmarks():
    """Which errors are the input's: one answer in haslam and in the scorer, over every kind of pair of items."""
    tools = pytest.importorskip("haslambench.tools")
    score = pytest.importorskip("haslambench.score")
    assert DI.TYPE_CAPS == score.DRC_TYPE_CAPS and DI.ITEMLESS_INPUT == tools.ITEMLESS_INPUT_TYPES
    texts = ["Pad 1 [A] of J1 on F.Cu", "Pad 2 [B] of J1 on F.Cu", "Pad 1 [A] of U2 on F.Cu", "Footprint H1", "Footprint H2",
             "Segment on Edge.Cuts", "Track [A] on F.Cu, length 1 mm", "Pad 1 of  on F.Cu", "Pad 1 [A] of REF** on F.Cu",
             "Footprint text of J1 (${REV})", "PCB text 'x' on F.Cu"]
    refs = {"J1": [False], "U2": [False], "H1": [True], "H2": [True], "REF**": [True, False]}
    vs = [dict(type=t, severity=sev, description=desc, items=[dict(uuid=f"u{i}", description=texts[i]),
                                                            dict(uuid=f"u{j}", description=texts[j])])
          for i in range(len(texts)) for j in range(i, len(texts))
          for t, sev, desc in (("clearance", "error", ""), ("items_not_allowed", "error", "(keepout area of J1)"),
                               ("items_not_allowed", "error", "(rule area x)"), ("silk_overlap", "warning", ""),
                               ("shorting_items", "error", "x (nets <no net> and <no net>)"))]
    vs += [dict(type="unresolved_variable", severity="error", description="v"), dict(type="other", severity="error", description="v"),
           dict(type="invalid_outline", severity="error", description="(no edges found)", items=[dict(uuid="e", description="Segment on Edge.Cuts")]),
           dict(type="clearance", severity="error", items=[dict(description="Segment on Edge.Cuts")])]
    capped = [dict(type="solder_mask_bridge", severity="error", description="", items=[dict(uuid=f"m{i}", description=texts[0])]) for i in range(199)]
    for rep, base in ((vs, vs), (vs, vs[::2]), (vs, []), (vs + vs[:9], vs), (vs + capped, vs + capped), (vs + capped[1:], vs + capped)):
        rep, base = dict(violations=rep), dict(violations=base)
        want = tools.split_drc(rep, base, lambda v: tools.rigid_violation(v, refs), unsure=score._report_capped(rep))["own"]
        got = DI.own_errors(rep, base, refs)
        assert got == [v for v in want if v["severity"] == "error"]
    assert 0 < len(DI.own_errors(dict(violations=vs), dict(violations=vs), refs)) < len(DI.errors(dict(violations=vs)))
