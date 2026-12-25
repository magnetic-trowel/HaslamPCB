# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Custom rules on a part's distance to the board edge (haslam.place.edge_rules). ASKS is what KiCad 10.0.7's DRC does
with each on this board: a part whose courtyard (0.05 mm stroke) is 0.5 mm and whose pad 1.2 mm from the edge."""
import json

import pytest

from haslam.board.kicad_file import load
from haslam.place import edge_rules as ER
from haslam.place.exact import ExactModel
from haslam.place.problem import Problem
from haslam.place.state import State

CY = "A.Layer == 'F.Courtyard'"
EDGE = "B.Layer == 'Edge.Cuts'"


def rule(cond="", mm=1.0, kind="physical_clearance", more=""):
    return f'(rule "r" {more} {f"""(condition "{cond}")""" if cond else ""} (constraint {kind} (min {mm}mm)))'


def write(tmp_path, dru, x=102.0, locked=False, extra=""):
    p = tmp_path / "b.kicad_pcb"
    p.write_text(f'''(kicad_pcb (version 20241229) (generator "t") (general (thickness 1.6)) (paper "A4")
 (layers (0 "F.Cu" signal) (2 "B.Cu" signal) (1 "F.Mask" user) (3 "B.Mask" user) (25 "Edge.Cuts" user)
  (31 "F.CrtYd" user "F.Courtyard") (29 "B.CrtYd" user "B.Courtyard") (35 "F.Fab" user))
 (net 0 "") (net 1 "N1")
 (gr_rect (start 100 100) (end 130 120) (stroke (width 0.05) (type default)) (fill no) (layer "Edge.Cuts"))
 (footprint "x:R" {"(locked yes)" if locked else ""} (layer "F.Cu") (uuid "11111111-1111-1111-1111-111111111111") (at {x} 110)
  (property "Reference" "U1" (at 0 0 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))
  (property "Value" "V" (at 0 0 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))
  (attr smd)
  (fp_rect (start -1.5 -1) (end 1.5 1) (stroke (width 0.05) (type default)) (fill no) (layer "F.CrtYd"))
  (pad "1" smd rect (at 0 0) (size 1.6 0.8) (layers "F.Cu" "F.Mask") (net 1 "N1"))){extra})''')
    p.with_suffix(".kicad_pro").write_text(json.dumps(dict(
        board=dict(design_settings=dict(rules=dict(min_copper_edge_clearance=0.0))))))
    p.with_suffix(".kicad_dru").write_text("(version 1)\n" + dru)
    return p


def problem(*a, **k):
    return Problem.build(load(write(*a, **k)))


def errors(P):
    n = lambda at, o: [int(round((at - o) / P.g))]                  # noqa: E731
    found = ExactModel(P, State(P, n(P.parts[0].x0, P.ox), n(P.parts[0].y0, P.oy))).check()
    return sorted({v["type"] for v in found if "edge" in v["type"]})


PHYS, PAD = ["courtyard_edge_clearance"], ["copper_edge_clearance"]
ASKS = {    # rule -> the errors KiCad reports for it (its names: clearance, copper_edge_clearance)
    "courtyard to edge": (rule(f"{CY} && {EDGE}"), PHYS),
    "items the other way round": (rule("B.Layer == 'F.CrtYd' && A.Layer == 'Edge.Cuts'"), PHYS),
    "the documentation's form": (rule(EDGE, more='(layer "F.Courtyard")'), PHYS),
    "a footprint": (rule(f"A.Type == 'Footprint' && {EDGE}"), PHYS),
    "one part": (rule(f"A.Reference == 'U1' && {CY} && {EDGE}"), PHYS),
    "one library part": (rule(f"A.memberOfFootprint('x:R') && {CY} && {EDGE}"), PHYS),
    "anything to the edge": (rule(EDGE), PHYS),
    "another part": (rule(f"A.Reference == 'U2' && {CY} && {EDGE}"), []),
    "the other side": (rule(f"A.Layer == 'B.Courtyard' && {EDGE}"), []),
    "far enough": (rule(f"{CY} && {EDGE}", 0.45), []),
    "the last rule wins": (rule(f"{CY} && {EDGE}") + rule(f"{CY} && {EDGE}", 0.2), []),
    "a warning": (rule(f"{CY} && {EDGE}", more="(severity warning)"), []),
    "Fab shapes are not tested": (rule(f"A.Layer == 'F.Fab' && {EDGE}"), []),
    "edge_clearance of a courtyard": (rule(f"{CY} || A.Layer == 'B.Courtyard'", kind="edge_clearance"), []),
    "courtyard_clearance to the edge": (rule(EDGE, kind="courtyard_clearance"), []),
    "copper by net": (rule("A.NetName == 'N1'", 1.5, "edge_clearance"), PAD),
    "copper by layer": (rule("A.Layer == 'F.Cu'", 1.5, "edge_clearance"), PAD),
    "copper by type and part": (rule("A.Type == 'Pad' && A.Reference == 'U1'", 1.5, "edge_clearance"), PAD),
    "copper of another net": (rule("A.NetName == 'N2'", 1.5, "edge_clearance"), []),
}


@pytest.mark.parametrize("name", ASKS)
def test_the_exact_check_asks_what_kicad_asks(tmp_path, name):
    dru, want = ASKS[name]
    assert errors(problem(tmp_path, dru)) == want


def test_the_grid_keeps_the_courtyard_that_far(tmp_path):
    """The annealer's inside rectangle of the part: 1 mm between the strokes, plus half of each stroke."""
    free, held = problem(tmp_path, ""), problem(tmp_path, rule(f"{CY} && {EDGE}"))
    a, b = free.parts[0].rots[0].board, held.parts[0].rots[0].board
    assert a[0] - b[0] == pytest.approx(1.05) and b[2] - a[2] == pytest.approx(1.05)


def test_the_grid_keeps_a_parts_own_copper_clearance(tmp_path):
    """Its 1.6 mm pad with 2 mm all round is wider than its courtyard; the exact check alone held such a rule."""
    P = problem(tmp_path, rule("A.NetName == 'N1'", 2, "edge_clearance"))
    a = P.parts[0].rots[0].board
    assert list(P.edge_pads.values()) == [{0: 2.0}] and a[2] - a[0] == pytest.approx(1.6 + 2 * 2.002)


def test_a_net_classes_rule_is_for_its_own_pads(tmp_path):
    """An SMA jack 0.7 mm from the edge by its ground pins, its signal pin 3.4 mm: a 2 mm rule for the signal's class
    asks nothing of the ground pins (quantum-electronic-devices-ocxo-breakout; KiCad reports nothing)."""
    pad = '(pad "2" smd rect (at 0.6 0) (size 0.4 0.8) (layers "F.Cu" "F.Mask")))'
    p = write(tmp_path, rule("A.NetName == 'N1'", 1.5, "edge_clearance"))
    p.write_text(p.read_text().replace('(at 0 0) (size 1.6 0.8)', '(at 0.6 0) (size 0.4 0.8)').replace(
        '(net 1 "N1"))', '(net 1 "N1"))\n' + pad.replace("(at 0.6 0)", "(at -0.6 0)")[:-1]))
    P = Problem.build(load(p))
    assert P.edge_pads == {P.parts[0].uuid: {0: 1.5}} and errors(P) == []


def test_a_rule_kicad_never_tests_is_named_with_the_form_it_does_test(tmp_path):
    P = problem(tmp_path, rule(f"{CY} || A.Layer == 'B.Courtyard'", kind="edge_clearance").replace('"r"', '"part_to_edge"'))
    (h,) = [h for h in P.severity_hazards() if h["code"] == "edge_rule_matches_nothing"]
    assert h["objects"] == ["part_to_edge"] and "physical_clearance (min 1mm)" in h["fix"]
    fix = h["fix"].split("Write it as ")[1].split("; both")[0]
    assert errors(problem(tmp_path, fix)) == PHYS       # the advice is a rule the placement holds


def test_a_rule_about_an_area_is_named(tmp_path):
    P = problem(tmp_path, rule(f"A.intersectsArea('X') && {CY} && {EDGE}"))
    assert [h["objects"] for h in P.severity_hazards() if h["code"] == "edge_rule_not_held"] == [["r"]]


def test_a_part_that_cannot_keep_it_is_exempt_and_named(tmp_path):
    for k in (dict(locked=True), dict(dru=rule(f"{CY} && {EDGE}", 9.5))):
        P = problem(tmp_path, **dict(dict(dru=rule(f"{CY} && {EDGE}")), **k))
        assert errors(P) == []
        assert [h["objects"] for h in P.severity_hazards() if h["code"] == "edge_rule_not_held"] == [["U1"]]


def test_no_such_rule_changes_nothing(tmp_path):
    P = problem(tmp_path, '(rule "w" (constraint track_width (min 0.2mm)))')
    assert P.edge_rules == [] and P.cy_edge == {} and ER.unheld(P.edge_rules) == []
