# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Custom rule types the plan used to ignore without a word: physical clearances are held between nets (KiCad tests
them beside the electrical clearance and reports them as clearance / hole_clearance), and what is not held (creepage,
an area's rules, a net's vias) is a hazard (constraints.unheld_rules)."""
import json

import pytest

import critical_fixtures as F
from haslam.board.kicad_file import load
from haslam.route import constraints as CN


def _plan(tmp_path, dru="", sev=None):
    p = F.write_board(tmp_path)
    if dru:
        p.with_suffix(".kicad_dru").write_text("(version 1)\n" + dru)
    if sev:         # the plan's rules read the project's own severities (constraints.rule_board)
        pro = json.loads(p.with_suffix(".kicad_pro").read_text())
        pro["board"]["design_settings"].setdefault("rule_severities", {}).update(sev)
        p.with_suffix(".kicad_pro").write_text(json.dumps(pro))
    info = F.synth_info(load(p))
    return info, CN.plan(info, p, dict(severities=sev or {}))


def _codes(plan):
    return {h["code"].removeprefix("rule_not_held_"): h for h in plan.unheld_rules}


def _ww(plan, a, b, layer="F.Cu"):
    x, y = plan.net_class[a], plan.net_class[b]
    return (plan.matrix.get((x, y, layer)) or plan.matrix[(y, x, layer)])


def test_a_board_without_such_rules_says_nothing(tmp_path):
    _, plan = _plan(tmp_path)
    assert plan.unheld_rules == []


def test_physical_clearance_is_held_between_nets(tmp_path):
    _, plain = _plan(tmp_path / "a")
    _, plan = _plan(tmp_path / "b", '(rule body (constraint physical_clearance (min 0.7mm)))')
    assert _ww(plain, "VIN", "GND")[0] < 0.7 <= _ww(plan, "VIN", "GND")[0]
    assert _codes(plan)["physical"]["severity"] == "info"           # copper of one net is KiCad's DRC's to check
    # a clearance rule never lowers it: KiCad tests both
    _, both = _plan(tmp_path / "c", '(rule body (constraint physical_clearance (min 0.7mm)))\n'
                                    '(rule near (constraint clearance (min 0.1mm)))')
    assert _ww(both, "VIN", "GND")[0] >= 0.7


def test_physical_hole_clearance_reaches_through_the_vias_ring(tmp_path):
    _, plain = _plan(tmp_path / "a")
    _, plan = _plan(tmp_path / "b", '(rule holes (constraint physical_hole_clearance (min 1mm)))')
    D, d = plan.classes[plan.net_class["VIN"]].via
    assert _ww(plan, "VIN", "GND")[1] == pytest.approx(1.0 - (D - d) / 2, abs=2e-3)
    assert _ww(plan, "VIN", "GND")[0] == _ww(plain, "VIN", "GND")[0]


@pytest.mark.parametrize("dru,sev", [
    ('(rule r (severity warning) (constraint physical_clearance (min 0.7mm)))', {}),
    ('(rule r (constraint physical_clearance (min 0.7mm)))', {"clearance": "ignore"})])
def test_a_rule_kicad_does_not_count_binds_nothing(tmp_path, dru, sev):
    _, plan = _plan(tmp_path, dru, sev)
    assert _ww(plan, "VIN", "GND")[0] < 0.7 and plan.unheld_rules == []


def test_an_areas_physical_rule_is_a_hazard_not_a_board_wide_clearance(tmp_path):
    _, plan = _plan(tmp_path, '(rule r (condition "A.insideArea(\'HV\')") (constraint physical_clearance (min 3mm)))')
    assert _ww(plan, "VIN", "GND")[0] < 3 and _codes(plan)["physical_area"]["severity"] == "warn"


def test_creepage_is_a_hazard(tmp_path):
    dru = '(rule barrier (condition "A.NetName == \'VIN\'") (constraint creepage (min 6.4mm)))'
    h = _codes(_plan(tmp_path / "a", dru)[1])["creepage"]
    assert h["severity"] == "warn" and h["category"] == "safety" and h["objects"] == ["barrier"]
    assert h["evidence"]["largest_mm"] == 6.4
    assert _plan(tmp_path / "b", dru, {"creepage": "ignore"})[1].unheld_rules == []


def test_disallow_via_names_the_nets(tmp_path):
    _, plan = _plan(tmp_path, '(rule rf (condition "A.Type == \'Via\' && A.NetName == \'VIN\'") (constraint disallow via))')
    assert _codes(plan)["disallow_via"]["objects"] == ["rf", "VIN"]
    # micro and buried vias are never laid: forbidding them asks for nothing
    _, plan = _plan(tmp_path / "b", '(rule no (constraint disallow micro_via buried_via))')
    assert plan.unheld_rules == []


def test_disallow_in_an_area_the_condition_names(tmp_path):
    _, plan = _plan(tmp_path, '(rule quiet (condition "A.intersectsArea(\'RF\')") (constraint disallow track via))')
    assert list(_codes(plan)) == ["disallow_area"]
