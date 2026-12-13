# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import json

import pytest

from haslam.elastic import fanout, loop, relax
from haslam.elastic.model import Band, Plan, Portal, Push
from test_elastic_negotiate import design
from test_elastic_realise import SMD, part


def board():
    return design([
        part("U1", 3, 5, [(0, 0, 0.5, 0.5, "S", SMD)]),
        part("R1", 4, 5, [(0, 0, 0.5, 0.5, "T", SMD)]),
        part("J1", 8, 5, [(0, 0, 0.5, 0.5, "S", SMD)]),
    ], {"S": 0.25, "T": 0.25})


def test_only_actionable_local_blockers_create_gaps():
    d = board()
    binding = dict(against_pad=["R1", "1"], at=[3.5, 5], layer="F.Cu", required=0.2, available=0.05)
    records = [
        dict(pads=["U1.1"], binding=binding),
        dict(pads=["J1.1"], binding=binding),                 # far from the blocked corridor
        dict(pads=["R1.1"], binding=binding),                 # the same rigid body
        dict(pads=["U1.1"], fixed_nets=["T"]),                # no movable blocker identified
    ]
    push, = fanout.blocked_pushes(d, records)
    assert (push.a, push.b, push.layer) == (0, 1, "F.Cu")
    assert push.mm == pytest.approx(0.15)
    gaps = relax.Gaps()
    gaps.begin()
    gaps.from_pushes(d, [push])
    gaps.end()
    assert gaps.short(d) == pytest.approx((1, 0.15))
    d.bodies[0].fixed = d.bodies[1].fixed = True
    assert fanout.blocked_pushes(d, records) == []


def test_probe_is_disposable_and_shares_the_planning_budget(tmp_path, monkeypatch):
    d = board()
    seen = []
    blocked = dict(pads=["U1.1"], binding=dict(against_pad=["R1", "1"], at=[3.5, 5],
                                              required=0.2, available=0.05))

    def bridge(design, plan, drawn, path, **kwargs):
        seen.append(path.parent)
        assert not drawn.tracks and not drawn.vias
        assert kwargs["time_s"] == 60 and kwargs["fanout"] and kwargs["probe"]
        path.write_text(json.dumps({"blocked": {"blocked": [blocked]}}))
        return dict(rc=0, seconds=4, report=path, input=path, board=path)

    monkeypatch.setattr(fanout.negotiate, "bridge", bridge)
    monkeypatch.setattr(fanout.io, "judge", lambda *args, **kw: dict(pushes=[], counts={}))
    probe = fanout.checkpoint(tmp_path / "out.kicad_pcb", 12)
    report, pushes = probe(d, None, 70, lambda *a: None)
    assert report["status"] == "skipped" and not seen and not pushes
    report, pushes = probe(d, None, 120, lambda *a: None)
    assert report["blocked_pushes"] == len(pushes) == 1
    assert not seen[0].exists()
    assert not (tmp_path / "out.kicad_pcb").exists()


def test_plan_checks_probe_feedback_before_stopping(monkeypatch):
    d = board()
    events = []
    relax_board = relax.relax

    def checkpoint(design, plan, remaining, log):
        events.append("probe")
        assert remaining > 0
        a, b = design.bodies[:2]
        return {"status": "completed"}, [Push(0, 1, (a.x, a.y), (b.x, b.y), 0.5)]

    def observe(*args, **kwargs):
        if events == ["probe"]:
            events.append(kwargs["gaps"].short(d)[0])
        return relax_board(*args, **kwargs)

    monkeypatch.setattr(relax, "relax", observe)
    _, _, report = loop.run(d, seed=1, budget=1e6, checkpoint=checkpoint, score_candidates=True, plan_rounds=3,
                            draw_rounds=1, log=lambda *a: None)
    assert events[0] == "probe" and events[1] >= 1
    assert report["fanout_checkpoint"]["relaxed"] and len(report["rounds"]) >= 2
    assert report["rounds"][0]["selection"]["fanout_mm"] == pytest.approx(0.5)
    assert report["draws"][0]["selection"]["routing_mm"] >= 0


def test_selection_can_prefer_physics_and_fanout_to_a_shorter_route():
    d = board()

    class Physics:
        def drive_total(self, design):
            return 10 / design.bodies[1].x

    d.physics = Physics()
    candidate = loop.CandidateCost(pitch=0.7)
    candidate.note(d, [Push(0, 1, (3, 5), (4, 5), 0.5)])
    initial, before = candidate.score(d, "plan", routing_mm=3)
    d.bodies[1].x += 1
    rerouted, after = candidate.score(d, "plan", routing_mm=4)
    assert after["physics"] < before["physics"]
    assert after["fanout_gaps"] == 0 and before["fanout_gaps"] == 1
    assert rerouted < initial
    _, drawing = candidate.score(d, "draw", routing_mm=5)
    assert drawing["fanout_mm"] == after["fanout_mm"]


def test_probe_congestion_prices_shared_portals_once():
    d = board()
    scorer = loop.CandidateCost(pitch=0.7)
    scorer.note(d, [], congested=["S"])
    portal = Portal("F.Cu", (1, 2), (1, 3), -1, -1, length=0.3, load=0.8)
    bands = [Band("S", (i, 0), (i + 1, 0), 0.2, legs=[("F.Cu", [0])]) for i in range(2)]
    plan = Plan([portal], bands)
    crowded, breakdown = scorer.score(d, "plan", routing_mm=1, plan=plan)
    assert breakdown["fanout_congestion_mm"] == 0.5
    portal.load = 0.3
    clear, breakdown = scorer.score(d, "plan", routing_mm=1, plan=plan)
    assert breakdown["fanout_congestion_mm"] == 0 and clear < crowded


def test_short_probe_verifies_returned_board(monkeypatch, tmp_path):
    def bridge(*args, **kwargs):
        return dict(rc=0, seconds=4, report=tmp_path / "missing", input="placed", board="routed")

    def judge(path, design=None):
        if path == "placed":
            return dict(pushes=[], counts={})
        return dict(counts={"clearance": 1}, unconnected=[{}], unconnected_count=3)

    monkeypatch.setattr(fanout.negotiate, "bridge", bridge)
    monkeypatch.setattr(fanout.io, "judge", judge)
    report, _ = fanout.checkpoint(tmp_path / "out.kicad_pcb", 1)(board(), None, 180, print)
    assert report["route_source"] == "refill_drc"
    assert report["route"]["unconnected"] == 3
    assert report["route"]["errors"] == 1
