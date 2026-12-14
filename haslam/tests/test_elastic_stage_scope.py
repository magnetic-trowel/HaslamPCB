# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.elastic's stage options bind held stage modules only; the stage steps' failures never abort a run."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from haslam.elastic import __main__ as M
from haslam.elastic import io, loop, plan, relax, stages

REPO = Path(__file__).resolve().parents[2]
BUCK = REPO / "tools/research/routing/power_width_bench/boards/buck_tssop/buck_tssop.kicad_pcb"
FIXTURE = Path(__file__).parent / "data" / "board" / "fixture.kicad_pcb"


def _state(d):
    """What the stage options could change on a design: net sizing, obstacles, in-pad permissions, pad bonds."""
    return dict(
        nets={n: (s.width, s.via_size, s.via_drill) for n, s in sorted(d.nets.items())},
        keepouts=len(d.keepouts), margin=len(getattr(d, "margin_walls", ()) or ()),
        permissions=hasattr(d, "stage_pad_permissions"),
        bonds={n: [sorted(g) for g in plan._bonded_groups(d, s.pins)] for n, s in sorted(d.nets.items())})


def _planned(d, seed=0):
    relax.seed(d, seed=seed)
    relax.relax(d, seed=seed, final=True)
    p = plan.plan(d, rounds=4, seed=seed)
    return loop.poses(d), loop._summarise(d, p)


def test_stage_options_without_a_held_module_change_nothing():
    plain = io.load(str(BUCK))
    with stages.portfolio_environment():
        staged = io.load(str(BUCK))
    assert _state(staged) == _state(plain)
    with stages.portfolio_environment():
        held = _planned(io.load(str(BUCK)))
    assert held == _planned(io.load(str(BUCK)))


def test_auto_holding_nothing_loads_as_none(monkeypatch, tmp_path):
    """The CLI path: --stages auto whose synthesis holds no module reaches the loop with the design --stages none
    gives, the budget clock's limits started after the stage steps."""
    seen = {}

    class Stop(Exception):
        pass

    def run(design, **kw):
        seen.setdefault("designs", []).append((_state(design), kw["budget"]))
        raise Stop

    monkeypatch.setattr(stages, "synthesize", lambda *a, **k: ([], dict(modules=[], failed=[], partial=[],
                                                                        synth_charged_s=0.0)))
    monkeypatch.setattr(stages, "synth_need", lambda board, x=1.0: 0.0)
    monkeypatch.setattr(loop, "run", run)
    for mode in ("none", "auto"):
        with pytest.raises(Stop):
            M.main([str(BUCK), str(tmp_path / f"{mode}.kicad_pcb"), "--seed", "0", "--outline", "fixed",
                    "--stages", mode, "--no-judge", "--finish", "none"])
    (none, t_none), (auto, t_auto) = seen["designs"]
    assert auto == none and t_auto == t_none


def test_malformed_electrical_request_is_reported_not_fatal(monkeypatch, tmp_path):
    from haslam.stage import electrical_request

    def bad(board):
        raise ValueError("knobs.stage.electrical: not an object")

    monkeypatch.setattr(electrical_request, "read", bad)
    assert M.read_electrical("board") == (None, "ValueError: knobs.stage.electrical: not an object")

    class Stop(Exception):
        pass

    seen = {}

    def choose(*a):
        raise AssertionError("an unreadable request must not be chosen from")

    def stage_modules(a, deadline_s=None):
        rep = dict(modules=[])
        seen["rep"] = rep
        return None, rep

    monkeypatch.setattr(electrical_request, "choose", choose)
    monkeypatch.setattr(M, "stage_modules", stage_modules)
    monkeypatch.setattr(stages, "synth_need", lambda board, x=1.0: 0.0)
    monkeypatch.setattr(loop, "run", lambda *a, **k: (_ for _ in ()).throw(Stop()))
    with pytest.raises(Stop):
        M.main([str(BUCK), str(tmp_path / "o.kicad_pcb"), "--outline", "fixed", "--no-judge", "--finish", "none"])
    assert seen["rep"]["electrical"] == dict(state="invalid_request",
                                             error="ValueError: knobs.stage.electrical: not an object",
                                             verified=False)


def test_pick_hint_failure_leaves_specs_without_hints(monkeypatch):
    spec = dict(name="stage:U1", ext=stages.EXT, ports=[{"net": "VCC"}], parts={"U1": [0, 0, 0, "F"]})

    def broken(*a, **k):
        raise KeyError("pad")

    monkeypatch.setattr(io, "load", broken)
    out, report = stages.pick(str(FIXTURE), [spec], log=lambda *_: None)
    assert out == [spec] and "escape_hint" not in out[0]
    assert report[-1]["hints_error"].startswith("KeyError")


def test_synthesis_report_without_portfolio_trials(monkeypatch, tmp_path):
    monkeypatch.setenv("HASLAM_STAGE_CACHE", str(tmp_path))
    monkeypatch.setattr(stages, "_key", lambda *a: "k")
    (tmp_path / f"{BUCK.stem}.k.json").write_text(json.dumps(dict(modules=[], failed=[], seconds=1.0)))
    specs, rep = stages.synthesize(str(BUCK), deadline_s=1.0, log=lambda *_: None)
    assert specs == [] and rep["portfolio_trials"] == [] and rep["cached"]


def test_cache_key_tracks_power_scripts_and_synthesis_environment(monkeypatch, tmp_path):
    board = tmp_path / "board.kicad_pcb"
    board.write_text("same input")
    (tmp_path / "haslam/src/haslam/stage").mkdir(parents=True)
    power = tmp_path / "tools/research/power/search.py"
    power.parent.mkdir(parents=True)
    power.write_text("v = 1")
    monkeypatch.delenv("HASLAM_PLANNED_HEAT", raising=False)
    monkeypatch.delenv("HASLAM_STAGE_FEEDS", raising=False)
    first = stages._key(board, {}, tmp_path)
    power.write_text("v = 2")
    second = stages._key(board, {}, tmp_path)
    assert second != first
    monkeypatch.setenv("HASLAM_PLANNED_HEAT", "on")
    third = stages._key(board, {}, tmp_path)
    assert third != second
    monkeypatch.setenv("HASLAM_STAGE_FEEDS", '{"c": 1}')
    assert stages._key(board, {}, tmp_path) != third


def test_planned_heat_restored(monkeypatch):
    import os
    monkeypatch.setenv("HASLAM_PLANNED_HEAT", "off")
    monkeypatch.setattr(M, "_run", lambda a: os.environ["HASLAM_PLANNED_HEAT"])
    assert M.main(["in", "out", "--planned-heat", "on"]) == "on"
    assert os.environ["HASLAM_PLANNED_HEAT"] == "off"


def test_planned_total_keeps_placement_need_and_adds_synthesis(monkeypatch):
    monkeypatch.setattr(stages, "synth_need", lambda board, x=1.0: 1000.0 * x)
    base = M.need_plan(str(BUCK))
    p = M.planned_total(str(BUCK))
    assert p["synth"] == 1000.0 and p["plan"]["total_s"] == pytest.approx(base["total_s"])
    assert p["total_s"] == pytest.approx(1000.0 + base["total_s"])
    # --time below the total: nothing shrinks; above it: only the placement and routing stages grow
    assert M.planned_total(str(BUCK), time_s=10.0)["plan"]["total_s"] == pytest.approx(base["total_s"])
    big = M.planned_total(str(BUCK), time_s=5000.0 + base["total_s"])
    assert big["synth"] == 1000.0 and big["total_s"] == pytest.approx(5000.0 + base["total_s"])
    assert M.planned_total(str(BUCK), stages="none")["synth"] == 0.0


def test_final_audit_judges_only_added_vias_in_stage_pads(monkeypatch):
    from haslam.stage import assembly

    via = lambda net, x, y, drill=0.3: SimpleNamespace(net=net, x=x, y=y, drill=drill, size=0.6)  # noqa: E731
    pad = lambda n: SimpleNamespace(number=n, net="GND", drill=0, layers=("F.Cu",), kind="smd")  # noqa: E731
    fps = [SimpleNamespace(ref="U1", pads=[pad("9")]), SimpleNamespace(ref="U2", pads=[pad("9")])]
    board = SimpleNamespace(footprints=fps, vias=[via("GND", 0, 0), via("GND", 10, 0), via("GND", 0.0005, 5)])
    source = SimpleNamespace(footprints=fps, vias=[via("GND", 0, 0)])
    assert stages._added_vias(board.vias, source.vias) == board.vias[1:]
    seen = {}

    def check(view, policy, **kw):
        seen.update(refs=[f.ref for f in view.footprints], vias=list(view.vias), kw=kw)
        return []

    monkeypatch.setattr(assembly, "check_board", check)
    assert stages.stage_via_violations(board, source, {"U1"}, False) == []
    assert seen["refs"] == ["U1"] and seen["vias"] == board.vias[1:] and seen["kw"] == {}

    def check_baseline(view, policy, *, complete=True, baseline=None):
        seen.update(refs=[f.ref for f in view.footprints], vias=list(view.vias), baseline=baseline)
        return []

    monkeypatch.setattr(assembly, "check_board", check_baseline)
    stages.stage_via_violations(board, source, {"U2"}, False)
    assert seen["refs"] == ["U2"] and seen["vias"] == board.vias and seen["baseline"] is source


def _charging_trial(job):
    from haslam import budget
    budget.charge("seconds", job)
    return dict(job=job)


def test_synthesis_trials_in_workers_are_charged(monkeypatch):
    """The synthesis' deadline is counted work: the trials its pool workers ran are charged to its clock."""
    monkeypatch.syspath_prepend(str(REPO / "tools/research/elastic"))
    import stage_synth
    from haslam import budget

    monkeypatch.setattr(stage_synth, "_trial", _charging_trial)
    clock = budget.set_mode("work")
    try:
        out = stage_synth._run_trial_jobs({0: 2.0, 1: 3.0}, 2)
        assert out == {0: dict(job=2.0), 1: dict(job=3.0)}
        assert clock.spent == pytest.approx(5.0)
        assert clock.by_kind["child_s"] == pytest.approx(5.0)       # charged here from the workers' clocks
    finally:
        budget.set_mode("time")


def test_no_converter_cell_needs_no_synthesis(monkeypatch, tmp_path):
    monkeypatch.setenv("HASLAM_STAGE_CACHE", str(tmp_path))
    assert stages.synth_need(str(FIXTURE)) == 0.0
    monkeypatch.setattr(stages.subprocess, "run", lambda *a, **k: pytest.fail("no synthesis to run"))
    specs, rep = stages.synthesize(str(FIXTURE), log=lambda *_: None)
    assert specs == [] and rep["skipped"] == "no commutation cell" and rep["portfolio_trials"] == []
