# SPDX-License-Identifier: GPL-3.0-or-later
from types import SimpleNamespace as NS
from pathlib import Path

import numpy as np
import pytest

from haslam.elastic import loop, relax, negotiate, __main__ as cli
from haslam.elastic.model import Portal, Plan, Band
from haslam.elastic.grounds import metrics
from haslam.route import electrical


def test_gate_compares_identity_and_coverage():
    base = dict(nets={"A", "B", "C"}, fail=["A", "B"])
    assert electrical.compare(base, dict(nets=base["nets"], fail=["A"]))["accepted"]
    assert not electrical.compare(base, dict(nets=base["nets"], fail=["C"]))["accepted"]
    assert not electrical.compare(base, dict(nets={"A", "B"}, fail=[]))["accepted"]
    opened = dict(base, opens=["A"])
    assert not electrical.compare(base, opened)["accepted"]
    assert electrical.compare(opened, base)["accepted"]


def test_gate_reuses_only_unchanged_input(tmp_path, monkeypatch):
    path = tmp_path / "board.kicad_pcb"
    path.write_text("one")
    (tmp_path / "netlist.json").write_text('{"nets":[]}')
    gate = electrical.Gate(path)
    calls = []

    def measure(board, seconds, copper_from=None):
        calls.append(board)
        if seconds <= 0:
            raise TimeoutError()
        return dict(nets={"A"}, fail=[])

    monkeypatch.setattr(gate, "measure", measure)
    for i in range(2):
        assert gate.check(path, "candidate")["accepted"]
    assert calls.count(path) == 1
    path.write_text("two")
    v = gate.check(path, "candidate", lambda: 0)       # no time: unverified, not a rejection
    assert v["accepted"] and v["unverified"]
    assert calls.count(path) == 2


def test_room_prices_only_uncovered_demand():
    design = NS(bodies=[NS(x=0., y=0., theta=0., fixed=False)] * 4)
    b = Band("rail", (2, 0), (3, 0), .2, legs=[("F.Cu", [0])])
    portal = Portal("F.Cu", (0, 0), (1, 0), 0, 1, 1., .7, .5)
    plan = Plan([portal], [b])
    assert portal.over == 0
    assert loop._summarise(design, plan)["widening_shortfall_mm"] == pytest.approx(.2)
    gaps = relax.Gaps()
    gaps.from_plan(design, plan)
    assert gaps.short(design)[1] == pytest.approx(.2)
    portal.owner_a = 2  # exit on the same part
    assert loop._summarise(design, plan)["widening_shortfall_mm"] == 0


def test_plane_price_is_a_tiebreak_only():
    d = NS(ground_field=lambda layer, x, y: np.ones_like(x) * 2., ground_nets={"GND"})
    p = Plan([], [Band(n, (0, 0), (1, 0), .2, path=[("B.Cu", [(0, 0), (3, 4)])]) for n in ("GND", "rail")])
    assert loop._return_cost(d, p) == 10.
    assert loop._plan_key(dict(return_cost_mm=10.), True, 1.) < loop._plan_key(dict(unrouted=1), True, 1.)
    # length decides before the return cost; the return cost only breaks equal lengths
    assert loop._plan_key(dict(length=5., return_cost_mm=100.), True, 1.) < loop._plan_key(dict(length=6.), True, 1.)
    assert loop._plan_key(dict(length=5.), True, 1.) < loop._plan_key(dict(length=5., return_cost_mm=1.), True, 1.)


@pytest.mark.parametrize("opens,reject,winner", [(5, False, "lastmile"), (3, False, "lastmile"), (2, True, "full"), (8, False, "full"), (1, False, "full")])
def test_bridge_tries_local_before_full(tmp_path, monkeypatch, opens, reject, winner):
    out = tmp_path / "engine"
    out.write_text("engine")
    a = NS(board=str(out), out=str(out), finish="negotiate+bridge", optimization=None,
           seed=1, bridge_time=90., fanout_checkpoint="off", lastmile=True)
    calls = []

    def candidate(tag):
        calls.append(tag)
        path = tmp_path / tag
        path.write_text(tag)
        return dict(board=str(path), input=str(out))

    def judge(path, **kwargs):
        n = {"engine": 4 if opens == 5 else 10, "close": opens}.get(Path(path).name, 0)
        return dict(unconnected=[{}] * n, counts={}, summary=dict(signal_unconnected=n))

    def audit(_, design, path):
        if opens == 1 and Path(path).name == "lastmile":
            return dict(hazards=[dict(victims=[dict(net="clock")])])
        return {}

    monkeypatch.setattr(cli, "_audit", audit)
    monkeypatch.setattr(cli.io, "load", lambda *args, **kw: None)
    monkeypatch.setattr(cli.io, "judge", judge)
    monkeypatch.setattr(metrics, "measure", lambda *args, **kw: {})
    monkeypatch.setattr(negotiate, "bridge", lambda *args, **kw: candidate("close" if kw["keep_all"] else "full"))
    def local(start, *args):
        assert Path(start["board"]).name == ("engine" if opens == 5 else "close")
        return candidate("lastmile")

    monkeypatch.setattr(cli, "_last_mile", local)
    monkeypatch.setattr(electrical.Gate, "check", lambda self, old, new:
                        dict(accepted=not (reject and Path(new).name == "lastmile")))
    rep = {}
    cli.bridge_finish(a, NS(), None, None, None, rep, judge(out))
    assert rep["bridge"]["kept"] == out.read_text() == winner
    assert calls == ["close"] + (["lastmile"] if opens <= 5 else []) + (["full"] if winner == "full" else [])


def test_gate_loads_design_current_paths(tmp_path, monkeypatch):
    project = tmp_path / "scratch/placed.kicad_pcb"
    nl = tmp_path / "source/out/netlist.json"
    nl.parent.mkdir(parents=True)
    hint = nl.parent.parent / "width_injections.json"
    hint.write_text("{}")
    monkeypatch.setenv("HASLAM_POWER_NETLIST", str(nl))
    monkeypatch.delenv("HASLAM_WIDTH_INJECTIONS", raising=False)
    assert electrical.Gate(project).injections == hint
    monkeypatch.setenv("HASLAM_WIDTH_INJECTIONS", str(tmp_path / "manual.json"))
    assert electrical.Gate(project).injections == tmp_path / "manual.json"


def test_an_electrical_check_that_cannot_run_does_not_reject(tmp_path, monkeypatch):
    monkeypatch.setenv("HASLAM_POWER_NETLIST", str(tmp_path / "netlist.json"))
    (tmp_path / "netlist.json").write_text('{"nets": []}')
    gate = electrical.Gate(tmp_path / "b.kicad_pcb")
    assert gate.enabled

    def boom(board, seconds, copper_from=None):
        raise TimeoutError("no electrical verification budget")

    monkeypatch.setattr(gate, "measure", boom)
    (tmp_path / "a").write_text("a")
    v = gate.check(tmp_path / "a", tmp_path / "b")
    assert v["accepted"] and v["unverified"] and "TimeoutError" in v["error"]


def test_a_malformed_netlist_gives_no_loads(tmp_path, monkeypatch):
    monkeypatch.setenv("HASLAM_POWER_NETLIST", str(tmp_path / "netlist.json"))
    (tmp_path / "netlist.json").write_text('{"nets": [{"name": "VIN", "i_max": "lots"}]}')
    assert electrical.loads(tmp_path / "b.kicad_pcb") == {}
    with pytest.raises(ValueError):
        electrical.loads(tmp_path / "b.kicad_pcb", strict=True)


def test_the_checker_is_part_of_the_package(tmp_path, monkeypatch):
    """The gate's checker is haslam.physics.width_check: it runs from any directory and with no PYTHONPATH, so
    an enabled gate never depends on a research checkout being present."""
    import subprocess
    import sys
    monkeypatch.setenv("HASLAM_POWER_NETLIST", str(tmp_path / "netlist.json"))
    monkeypatch.delenv("PYTHONPATH", raising=False)
    assert electrical.Gate(tmp_path / "b.kicad_pcb").enabled
    r = subprocess.run([sys.executable, "-m", "haslam.physics.width_check", "--help"], cwd=tmp_path,
                       env=electrical._checker_env(), capture_output=True, text=True)
    assert r.returncode == 0 and "--optimization" in r.stdout


def test_lastmile_is_opt_in(tmp_path, monkeypatch):
    out = tmp_path / "engine"
    out.write_text("engine")
    a = NS(board=str(out), out=str(out), finish="negotiate+bridge", optimization=None,
           seed=1, bridge_time=90., fanout_checkpoint="off")
    calls = []

    def bridge(*args, **kw):
        tag = "close" if kw["keep_all"] else "full"
        calls.append(tag)
        (tmp_path / tag).write_text(tag)
        return dict(board=str(tmp_path / tag), input=str(out))

    def judge(path, **kwargs):
        n = {"engine": 10, "close": 3}.get(Path(path).name, 0)
        return dict(unconnected=[{}] * n, counts={}, summary=dict(signal_unconnected=n))

    monkeypatch.setattr(cli, "_audit", lambda *a: {})
    monkeypatch.setattr(cli.io, "load", lambda *args, **kw: None)
    monkeypatch.setattr(cli.io, "judge", judge)
    monkeypatch.setattr(metrics, "measure", lambda *args, **kw: {})
    monkeypatch.setattr(negotiate, "bridge", bridge)
    monkeypatch.setattr(cli, "_last_mile", lambda *a: pytest.fail("lastmile ran without --lastmile"))
    cli.bridge_finish(a, NS(), None, None, None, {}, judge(out))
    assert calls == ["close", "full"]


def test_the_candidate_is_judged_with_the_originals_current_estimates(tmp_path, monkeypatch):
    """Estimated currents and their confidence read copper (net_current's copper tier): the candidate is checked
    with the original's copper, so widening a net cannot turn its warn into a new failure."""
    path = tmp_path / "board.kicad_pcb"
    path.write_text("one")
    (tmp_path / "netlist.json").write_text('{"nets":[]}')
    gate = electrical.Gate(path)
    seen = []

    def measure(board, seconds, copper_from=None):
        seen.append((board, copper_from))
        return dict(nets={"A"}, fail=[])

    monkeypatch.setattr(gate, "measure", measure)
    assert gate.check(path, "candidate")["accepted"]
    assert seen == [(path, None), ("candidate", path)]
