# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the public post-route pass with synthetic KiCad export metadata."""

import importlib.util
import math
import json
from pathlib import Path
import sys

import numpy as np
import pytest
import critical_fixtures as F
from haslam.board.kicad_file import load
from haslam.route import copper_opt as opt, power_copper as pc

LIMITS = dict(amps=60 / 10.8, drop_mv=25, rise_c=10, max_width_mm=6, hz=400, detour_mm=3.5)


@pytest.fixture
def board(monkeypatch, tmp_path):
    # The probe builds its own synthetic part list and board size.
    monkeypatch.setattr(F, "PARTS", F.PARTS)
    monkeypatch.setattr(F, "SIZE", F.SIZE)
    monkeypatch.setattr(sys, "path", sys.path.copy())
    path = Path(__file__).resolve().parents[2] / "tools/research/routing/converter/probe.py"
    spec = importlib.util.spec_from_file_location("probe", path)
    probe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(probe)

    def make(length=0):
        return probe.fixture(tmp_path, length, 0)

    return make


def planner(p, config, mode="widen"):
    return pc.PowerCopper(
        p,
        dict(optimization=config, mode=mode, vector_out="zones", neck="selective"),
        info=F.synth_info(load(p)),
        fills={},
        brief=dict(nets={"VIN": {"role": "rail"}}),
        log=lambda *a: None,
    )


@pytest.mark.parametrize(
    "key,value", [("objective", "cheap"), ("budget", 0), ("price_per_mm", -1), ("typo", 1), ("nets", {})]
)
def test_invalid_policy_is_explicit(key, value):
    cfg = dict(objective="cheapest", nets={"VIN": LIMITS})
    cfg[key] = value
    with pytest.raises(ValueError):
        opt.parse_policy(cfg, {"VIN"})


def test_mode_and_pricing(board, tmp_path):
    p = board()
    scores = []
    for objective in ("cheapest", "efficiency"):
        config = tmp_path / "policy.json"
        config.write_text(json.dumps(dict(objective=objective, price_per_mm2=0.02, nets={"VIN": LIMITS})))
        obj = planner(p, config, "vector")
        obj.vector_or_widen()
        report = obj.stats["optimization"]["VIN"]
        q = report["selected"]
        assert report["status"] == "pass" and q["cost"] == pytest.approx(0.02 * q["area_mm2"])
        assert len(report["trials"]) <= 7 and obj.edits and not obj.zones
        scores.append(q)
    assert scores[0]["cost"] < scores[1]["cost"]
    assert scores[1]["loss_mw"] < scores[0]["loss_mw"]


def test_parallel_bypass_and_reload(board, tmp_path):
    p = board(16)
    obj = planner(p, dict(objective="efficiency", nets={"VIN": LIMITS}))
    obj.vector_or_widen()
    r = obj.stats["optimization"]["VIN"]
    assert r["status"] == "pass" and r["selected"]["path"] == "parallel"
    dst = tmp_path / "out.kicad_pcb"
    obj.write(dst)
    tracks = [t for t in load(dst).tracks if t.net == "VIN"]
    assert len({t.uuid for t in tracks}) == len(tracks) > 2
    for t in tracks:
        assert not obj.sp.track_violations(t.net, t.layer, t.width, t.start, t.end)
    assert (
        min(min(t.start[1], t.end[1]) for t in tracks) < 106 < max(max(t.start[1], t.end[1]) for t in tracks)
    )


def test_locked_and_infeasible(board):
    p = board(16)
    obj = planner(p, dict(objective="cheapest", budget=1, nets={"VIN": LIMITS}))
    for t in obj.board.tracks:
        t.locked = True
    obj.vector_or_widen()
    assert not obj.edits
    assert obj.stats["optimization"]["VIN"]["status"] == "unmet"


def test_bad_injections(board):
    obj = planner(board(), dict(objective="efficiency", nets={"VIN": dict(LIMITS, injections={"wrong": 1})}))
    with pytest.raises(ValueError, match="injections"):
        obj.vector_or_widen()


def test_objective_defaults_to_efficiency():
    assert opt.parse_policy(dict(nets={"VIN": LIMITS}), {"VIN"})["objective"] == "efficiency"


def test_auto_policy_is_the_default(board, monkeypatch):
    p = board(0)
    assert pc.DEFAULTS["optimization"] == "auto"
    off = planner(p, "off")
    off.vector_or_widen()
    assert off.o["optimization"] is None and "optimization" not in off.stats
    # no operating current: the default leaves the board to the normal pass
    assert planner(p, None).o["optimization"] is None
    obj = planner(p, "off")
    obj.current = {"VIN": LIMITS["amps"]}
    import haslam.physics.build as build
    monkeypatch.setattr(build, "_volts", lambda n: 12.0 if n == "VIN" else None)
    policy = opt.auto_policy(obj)
    assert policy["objective"] == "efficiency" and set(policy["nets"]) == {"VIN"}
    assert policy["nets"]["VIN"]["drop_mv"] == pytest.approx(120.0)
    obj.o["optimization"] = policy
    obj.vector_or_widen()
    r = obj.stats["optimization"]["VIN"]
    assert r["objective"] == "efficiency" and r["selected"]["path"] != "original" and obj.edits
    assert r["selected"]["loss_mw"] < r["trials"][0]["loss_mw"]



def test_auto_policy_return_takes_its_most_sensitive_rail():
    from types import SimpleNamespace as NS

    def part(*nets):
        return NS(pads=[NS(net=n) for n in nets])
    # GND returns a 12 V converter and a 1.8 V core; AGND only a 3.3 V part; PGND a part with no named rail
    board = NS(footprints=[part("+12V", "GND"), part("+1V8", "GND"), part("+3V3", "AGND"), part("VX", "PGND")])
    pc_ = NS(board=board, power={"+12V", "+1V8", "+3V3", "VX"}, ground={"GND", "AGND", "PGND"},
             current={"GND": 3.0, "AGND": 0.2, "PGND": 1.0, "+12V": 2.0}, o=dict(max_width=3.0))
    nets = opt.auto_policy(pc_)["nets"]
    assert nets["GND"]["drop_mv"] == pytest.approx(18.0)     # 1 % of 1.8 V, not of 12 V
    assert nets["AGND"]["drop_mv"] == pytest.approx(33.0)
    assert nets["PGND"]["drop_mv"] == pytest.approx(18.0)    # the board's lowest rail
    assert nets["+12V"]["drop_mv"] == pytest.approx(120.0) and "VX" not in nets



def test_rail_volts_prefer_the_intent_then_the_brief(monkeypatch):
    from types import SimpleNamespace as NS
    import haslam.intent.facts as facts

    monkeypatch.setattr(facts, "for_board", lambda p: ({"nets": {"VCORE": {"V_V": 0.9}}}, None))
    pc_ = NS(path="b.kicad_pcb", power={"VCORE", "VDD", "+5V", "VX"},
             brief={"nets": {"VCORE": {"volts": 1.0}, "VDD": {"volts": 3.3}, "+5V": {"volts": None}}})
    assert opt.rail_volts(pc_) == {"VCORE": 0.9, "VDD": 3.3, "+5V": 5.0}


def test_plan_injections_scale_sources_and_loads_apart():
    from types import SimpleNamespace as NS

    pad = lambda ref, num, net: NS(kind="pad", net=net, owner=(ref, num))
    pc_ = NS(plan_inj={"J1.1": 2.0, "U1.3": -1.5, "U2.1": -0.5, "U3.1": -0.2},
             sp=NS(pads_by_fp={0: [pad("J1", "1", "VIN"), pad("U1", "3", "VIN"), pad("U2", "1", "VIN"),
                                   pad("U3", "1", "OTHER")]}))
    assert opt.plan_injections(pc_, "VIN") == pytest.approx({"J1.1": 1.0, "U1.3": -0.75, "U2.1": -0.25})
    assert opt.plan_injections(pc_, "OTHER") is None


def test_profile_keeps_the_original_width_where_it_already_violates(board, monkeypatch):
    obj = planner(board(0), "off")
    t = next(t for t in obj.board.tracks if t.net == "VIN")
    it = next(i for i in obj.sp.existing if i.kind == "track" and i.uuid == t.uuid)
    monkeypatch.setattr(obj, "_legal", lambda *a: False)       # nothing is legal, not even the routed width
    got = opt._profile(obj, t, it, [t.start, t.end], 3.0)
    assert got and all(p.width == t.width for p in got)


def test_sided_strip_grows_away_from_a_one_sided_neighbour(board, monkeypatch):
    obj = planner(board(0), "off")
    t = next(t for t in obj.board.tracks if t.net == "VIN" and math.dist(t.start, t.end) > 2 * obj.o["min_run"])
    it = next(i for i in obj.sp.existing if i.kind == "track" and i.uuid == t.uuid)
    pa, pb = np.array(t.start), np.array(t.end)
    n = np.array([-(pb - pa)[1], (pb - pa)[0]]) / math.dist(t.start, t.end)

    def legal(net, layer, w, a, b, ignore):     # a neighbour on the -n side at the original's edge
        return all(np.dot(np.array(q) - pa, n) - w / 2 >= -t.width / 2 - 1e-9 for q in (a, b))

    monkeypatch.setattr(obj, "_legal", legal)
    steps = sorted({w for w in obj.o["ladder"] if t.width < w <= 1.0} | {1.0, t.width}, reverse=True)
    got = opt._sided(obj, t, it, t.start, t.end, t.width, steps)
    assert got and len(got) == 3
    jog1, strip, jog2 = got
    assert strip.width == 1.0 and jog1.start == t.start and jog2.end == t.end
    assert jog1.end == strip.start and strip.end == jog2.start
    assert np.dot(np.array(strip.start) - pa, n) > 0                 # grown to the free side
    monkeypatch.setattr(obj, "_legal", lambda *a: False)
    assert opt._sided(obj, t, it, t.start, t.end, t.width, steps) is None
