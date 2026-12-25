# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The placer's wirelength weights: a net's role changes none of them (only grounds, rails and fast-edge nets
differ from 1); what a clock, RF or analog net costs is priced by the physics terms."""
from pathlib import Path

from haslam.board.kicad_file import load
from haslam.circuit.brief import build
from haslam.place import pipeline
from haslam.place.problem import Problem

FIXTURE = Path(__file__).parent / "data" / "board" / "fixture.kicad_pcb"


def _weights(monkeypatch, brief):
    seen = {}
    summary = Problem.summary
    monkeypatch.setattr(Problem, "summary",
                        lambda self: seen.update({n.name: n.weight for n in self.nets}) or summary(self))
    r = pipeline._place_rung(load(FIXTURE), time_s=5, physics=False, brief=brief, max_util=0.0)
    assert r.report["aborted"]          # stopped right after the problem was built
    return seen


def test_a_nets_role_does_not_change_its_wirelength_weight(monkeypatch):
    brief = build(load(FIXTURE))
    sig = [n for n, d in brief["nets"].items() if d["role"] not in ("ground", "rail")]
    assert sig
    for role in ("signal", "clock", "high_speed", "analog", "rf", "switch_node"):
        for n in sig:
            brief["nets"][n] = dict(brief["nets"][n], role=role, subrole=None)
        got = _weights(monkeypatch, brief)
        assert [got[n] for n in sig] == [1.0] * len(sig), role
