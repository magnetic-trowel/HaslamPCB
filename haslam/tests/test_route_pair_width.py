# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""KiCad's engine prefers a class's diff-pair width for every net with a complement, so a battery's Vbat+ and Vbat-
were planned at the pair width of their class (qubik: 0.2 mm in a 0.25 mm class, and still 0.2 mm in a 1 mm one). Only
a pair a rule, a class or an interface asks for takes it (constraints.routed_pairs)."""
import pytest

import critical_fixtures as F
from haslam.board.kicad_file import load
from haslam.route import constraints as CN

NC = F.NETCLASS


def _two(ref, x, y, a, b):
    pads = [("1", a, -0.8, 0.0, 0.8, 0.9, "smd", 0.0, "", "passive"), ("2", b, 0.8, 0.0, 0.8, 0.9, "smd", 0.0, "", "passive")]
    return (ref, "Two", "x:Two", x, y, 0.0, pads, (1.4, 0.7))


def _widths(tmp_path, dru="", probes=False):
    p = F.write_board(tmp_path, extra=[_two("J8", 104.0, 125.0, "Vbat+", "Vbat-"), _two("J9", 124.0, 125.0, "Vbat+", "Vbat-")])
    if dru:
        p.with_suffix(".kicad_dru").write_text("(version 1)\n" + dru)
    info = F.synth_info(load(p))
    if probes:      # what KiCad's engine answers for the two nets
        for n in ("Vbat+", "Vbat-"):
            info["probes"][n] = dict(track={l: dict(width=[0.0, NC["dp_width"], None]) for l in info["copper"]})
    plan = CN.plan(info, p, dict(width_drop=0, width_current_margin=0))
    return {n: set(plan.classes[plan.net_class[n]].widths.values()) for n in ("Vbat+", "Vbat-", "VIN")}


@pytest.mark.parametrize("probes", [False, True])
def test_a_pair_by_name_alone_takes_its_class_width(tmp_path, probes):
    assert NC["dp_width"] < NC["track_width"]
    w = _widths(tmp_path, probes=probes)
    assert w["Vbat+"] == w["Vbat-"] == {NC["track_width"]}


def test_a_pair_a_rule_asks_for_keeps_the_pair_width(tmp_path):
    w = _widths(tmp_path, '(rule pair (condition "A.inDiffPair(\'Vbat\')") (constraint diff_pair_gap (min 0.2mm)))')
    assert w["Vbat+"] == w["Vbat-"] == {NC["dp_width"]}


def test_a_width_a_custom_rule_prefers_stays(tmp_path):
    w = _widths(tmp_path, '(rule wide (condition "A.NetName == \'Vbat+\'") (constraint track_width (min 0.1mm) (opt 0.6mm)))')
    assert w["Vbat+"] == {0.6} and w["Vbat-"] == {NC["track_width"]}


def test_an_unreadable_brief_leaves_kicads_width(tmp_path, monkeypatch):
    def boom(*a, **k):
        raise ValueError
    monkeypatch.setattr("haslam.circuit.brief.build", boom)
    assert _widths(tmp_path)["Vbat+"] == {NC["dp_width"]}
