# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.joint.scorecard and haslam.joint.loop with stand-in stages (no KiCad, no router)."""
import copy
from pathlib import Path

import pytest

from haslam.joint.feedback import PartGeom
from haslam.joint.loop import JointLoop, derive_seed
from haslam.joint.scorecard import Scorecard, accept, physics_guard, physics_total


def card(unc=0, err=0, pe=0, mods=None):
    return Scorecard(placement_errors=pe, unconnected=unc, errors=err, modules=dict(mods or {}))


def test_accept_uses_the_delivered_results_ranked_judge():
    """haslam.rank.board_rank, as restart.py ranks attempts: legal, clean, opens, then DRC errors."""
    # bestelampe (loop-win-smoke6): the finishing try took 7 open connections to 5 at 4 -> 14 DRC errors
    keep, why = accept(card(unc=7, err=4, pe=2, mods={"a": 1.0}), card(unc=5, err=14, pe=2, mods={"a": 1.3}))
    assert keep and "unconnected" in why                             # fewer opens win, physics does not veto
    assert not accept(card(unc=5, err=14), card(unc=7, err=4))[0]    # ... and not the other way round
    # illegal ranks last: a legal board beats an illegal one whatever its opens and errors
    assert accept(card(unc=0, pe=1), card(unc=9, err=9))[0]
    assert not accept(card(unc=9, err=9), card(unc=0, pe=1))[0]
    # clean before not clean: a clean board beats one with fewer DRC errors... none can; and among
    # not-clean boards, opens before DRC errors
    assert accept(card(unc=1), card(unc=0))[0]
    assert accept(card(unc=0, err=1), card(unc=0, err=0))[0]          # clean: no DRC error left
    assert not accept(card(unc=0), card(unc=0, err=1))[0]             # clean beats not clean
    assert accept(card(unc=2, err=0), card(unc=1, err=5))[0]          # not clean: fewer opens first
    assert accept(card(unc=1, err=5), card(unc=1, err=4))[0]          # same opens: fewer errors
    # an equal rank: routed physics decides, beyond float noise
    assert accept(card(unc=2, mods={"a": 1.0}), card(unc=2, mods={"a": 0.8}))[0]
    assert not accept(card(unc=2, mods={"a": 1.0}), card(unc=2, mods={"a": 1.002}))[0]
    assert not accept(card(unc=2, mods={"a": 1.0}), card(unc=2, mods={"a": 1.05}))[0]


def test_physics_guard_is_lexicographic_with_hard_guards():
    accept = physics_guard            # the older rule, kept for re-laid critical copper
    base = card(unc=2, err=0, mods={"a": 1.0})
    assert accept(base, card(unc=1, mods={"a": 1.0}))[0]                 # completion better
    assert accept(base, card(unc=2, mods={"a": 0.8}))[0]                 # physics better
    assert not accept(base, card(unc=2, mods={"a": 1.0}))[0]             # nothing better
    assert not accept(base, card(unc=3, mods={"a": 0.5}))[0]             # completion must not drop
    assert not accept(base, card(unc=1, err=1, mods={"a": 1.0}))[0]      # DRC errors must not rise
    assert not accept(base, card(unc=0, pe=1, mods={"a": 1.0}))[0]       # legality first
    assert accept(base, card(unc=1, mods={"a": 1.08}))[0]                # a completion gain within the slack
    assert not accept(base, card(unc=1, mods={"a": 1.2}))[0]             # beyond the slack
    assert accept(base, card(unc=0, mods={"a": 1.15}))[0]                # two items gained: twice the slack
    assert accept(card(unc=1, mods={"a": 1.0}), card(unc=0, mods={"a": 2.5}))[0]   # clean outranks physics
    assert not accept(base, card(unc=0, err=1, mods={"a": 1.5}))[0]      # DRC must not rise
    assert not accept(base, card(unc=1, mods={"a": 1.08}), phys_slack=0.0)[0]   # strict reading
    assert not accept(base, card(unc=2, mods={"a": 1.002}))[0]           # equal completion: float noise
    assert not accept(base, card(unc=2, mods={"a": 1.05}))[0]            # equal completion: physics worse
    # a module losing its value counts as missing, capped utilizations
    assert physics_total({"a": None, "b": 99.0, "c": 0.5}) == 3.0 + 5.0 + 0.5
    assert not accept(base, card(unc=1, mods={"a": None}))[0]


def test_accept_prices_missing_at_the_cap_and_compares_like_with_like():
    """A module losing its copper must not beat its measured value, and physics compares only
    the modules both cards measured the same way (audit repro: 5.4 -> 3.8 and 10.2 -> 2.6 were
    'physics better')."""
    assert not accept(card(unc=2, err=1, mods={"cell1": 4.6, "dec1": 0.8}),
                      card(unc=2, err=1, mods={"cell1": None, "dec1": 0.8}))[0]
    old = card(unc=3, mods={"cell1": 1.2})
    old.method = "recheck"
    new = card(unc=3, mods={"cell1": 1.4, "dec1": 0.5, "dec2": 0.6, "xtal": 0.1})
    new.method = "board_physics"
    assert not accept(old, new)[0]
    new.method = "recheck"
    assert not accept(old, new)[0]                                        # cell1 1.2 -> 1.4: worse
    # a module leaving the candidate's set is not counted against it
    assert accept(card(unc=3, mods={"cell1": 0.9, "dec1": 0.5}), card(unc=3, mods={"dec1": 0.45}))[0]


class Lay:
    def __init__(self, broken, poses, tag):
        self.broken = set(broken)       # connections still unrouted (by part ref)
        self.poses = dict(poses)
        self.tag = tag
        self.info = {}


class FakeStages:
    """A board of parts on a line; connection k is unrouted until part k is re-placed.
    Re-placing part 'BAD' makes a placement error (rejected). Physics: each move adds 0.01 to
    module 'm' unless the part is 'GOOD'."""

    def __init__(self, broken=("R1", "R2"), bad=(), fail_replace=(), finisher=False):
        self.finisher = finisher
        self.releasable = False
        self.module_parts = {"m": ["u1"]}
        self.broken0 = broken
        self.bad = set(bad)
        self.fail_replace = set(fail_replace)
        self.calls = []

    def place(self, seed, time_s):
        self.calls.append(("place", seed))
        return Lay(self.broken0, {f"u{k}": (10.0 * k, 0.0, 0.0, "F") for k in range(4)}, "placed")

    def layout_from(self, path):
        return self.place(0, 0)

    def modules(self, lay, it, **kw):
        self.calls.append(("modules", it))
        return lay

    def route(self, lay, it, seed, time_s, finish=False):
        self.calls.append(("route", it, seed, finish))
        if finish and (self.finisher or getattr(lay, "released", False)):
            new = copy.deepcopy(lay)
            new.broken = set()
            new.tag = "finished"
            return new
        return lay

    def evaluate(self, lay, it):
        # re-placing BAD makes the placement illegal: rejected by the ranked judge whatever it routes
        c = card(unc=len(lay.broken), pe=len(getattr(lay, "errors", ())), mods={"m": 1.0})
        drc = {"unconnected_items": [
            {"items": [{"description": f"Pad 1 [N{r}] of {r} on F.Cu", "pos": {"x": 10.0 * int(r[1:]), "y": 0.0}},
                       {"description": f"Pad 2 [N{r}] of R0 on F.Cu", "pos": {"x": 10.0 * int(r[1:]) + 3.0, "y": 0.0}}]}
            for r in sorted(lay.broken)], "violations": []}
        return c, dict(drc=drc, recheck={})

    def geometry(self, lay):
        parts = {u: PartGeom(uuid=u, ref=f"R{u[1:]}", bbox=(p[0] - 1, -1, p[0] + 1, 1), locked=(u == "u0"))
                 for u, p in lay.poses.items()}
        return parts, (-5, -5, 50, 5), {u: g.center for u, g in parts.items()}, {u: g.ref for u, g in parts.items()}

    def repair(self, lay, window, history, it, seed, time_s, bump_refs=(), attempt=0, legal_refs=(), drc=None):
        self.calls.append(("repair", it, seed, tuple(window.refs), attempt))
        assert history.total() > 0                 # failures were recorded as congestion history
        refs = set(window.refs)
        if refs & self.fail_replace:
            return None, dict(outcome="illegal after repair")
        new = copy.deepcopy(lay)
        new.broken = lay.broken - refs
        if refs & self.bad:
            new.errors = ("e",)
        return new, dict(seconds=1.0)

    def release_near(self, lay, spots):
        return ["m"] if self.releasable else []

    def release(self, lay, modules):
        new = copy.deepcopy(lay)
        new.released = True
        return new

    def finish(self, lay, out):
        self.writes = getattr(self, "writes", 0) + 1
        self.final = lay
        return dict(output=str(out))


def _run(stages, **kw):
    loop = JointLoop(stages, opts=dict(min_iter_s=0.0, reserve=0.0, max_parts=2, margin=1.0, **kw))
    return loop.run("out.kicad_pcb", time_s=1e6, seed=5)


def test_loop_repairs_until_clean_and_logs_iterations():
    st = FakeStages()
    rep = _run(st)
    assert rep["stop"] == "clean, nothing flagged"
    assert rep["final"]["unconnected"] == 0
    rows = rep["iterations"]
    assert rows[0]["unconnected"] == 2 and rows[0]["accepted"]
    assert all(r["accepted"] for r in rows[1:]) and len(rows) >= 2
    for r in rows[1:]:
        assert {"window", "unconnected", "errors", "physics", "accepted", "seconds"} <= set(r)
    assert ("place", derive_seed(5, 0)) in st.calls


def test_loop_reverts_worse_iterations_and_gives_up_on_exhausted_windows():
    st = FakeStages(broken=("R2",), bad=("R2",))
    rep = _run(st, max_attempts=2)
    assert rep["final"]["unconnected"] == 1 and rep["accepted"] == 0
    assert rep["stop"] == "no window left to try"
    attempts = [c[4] for c in st.calls if c[0] == "repair"]
    assert attempts == [0, 1]                  # retried once, larger, then exhausted
    assert st.final.tag == "placed" and not getattr(st.final, "errors", ())


def test_loop_counts_illegal_replacements_and_moves_on():
    st = FakeStages(broken=("R1", "R3"), fail_replace=("R1",))
    rep = _run(st, max_attempts=1)
    rows = rep["iterations"]
    assert any(r.get("why") == "illegal after repair" for r in rows)
    assert rep["final"]["unconnected"] == 1    # R3's connection repaired, R1's window failed


def test_loop_is_deterministic():
    a = _run(FakeStages(broken=("R1", "R2", "R3")))
    b = _run(FakeStages(broken=("R1", "R2", "R3")))
    strip = lambda rows: [{k: v for k, v in r.items() if k != "seconds"} for r in rows]
    assert strip(a["iterations"]) == strip(b["iterations"])


def test_loop_respects_the_time_budget():
    st = FakeStages(broken=("R1", "R2"))
    loop = JointLoop(st, opts=dict(min_iter_s=60.0, reserve=0.0))
    rep = loop.run("out.kicad_pcb", time_s=30.0, seed=0)
    assert rep["stop"].startswith("time") and not [c for c in st.calls if c[0] == "repair"]


def test_staged_baseline_has_no_iterations_and_no_modules():
    st = FakeStages()
    rep = _run(st, max_iters=0, modules=False, finish=False)
    assert rep["stop"] == "iteration cap" and len(rep["iterations"]) == 1
    assert not [c for c in st.calls if c[0] == "modules"]


def test_a_failing_window_does_not_lose_the_incumbent():
    class Boom(FakeStages):
        def repair(self, *a, **k):
            raise RuntimeError("window exploded")
    st = Boom(broken=("R1",))
    rep = _run(st, max_attempts=1)
    assert rep["final"]["unconnected"] == 1 and st.final.tag == "placed"
    assert any("error" in (r.get("why") or "") for r in rep["iterations"][1:])


def test_finishing_stage_runs_in_its_reserve_and_is_judged_like_a_window():
    st = FakeStages(broken=("R2",), bad=("R2",), finisher=True)
    rep = _run(st, max_attempts=1, finish_min_s=0.0)
    last = rep["iterations"][-1]
    assert last.get("finish") and last["accepted"] and rep["final"]["unconnected"] == 0
    assert st.final.tag == "finished"
    assert [c for c in st.calls if c[0] == "route" and c[3]]          # one finishing route
    # without a finisher that helps, the incumbent stands
    st2 = FakeStages(broken=("R2",), bad=("R2",), finisher=False)
    rep2 = _run(st2, max_attempts=1, finish_min_s=0.0)
    assert rep2["iterations"][-1].get("finish") and not rep2["iterations"][-1]["accepted"]


def test_second_finish_releases_module_copper_on_open_corridors():
    st = FakeStages(broken=("R2",), bad=("R2",), finisher=False)
    st.releasable = True
    rep = _run(st, max_attempts=1, finish_min_s=0.0)
    fin = [r for r in rep["iterations"] if r.get("finish")]
    assert [r["finish"] for r in fin] == [True, "release"]
    assert fin[0]["accepted"] is False and fin[1]["accepted"] and fin[1]["released"] == ["m"]
    assert rep["final"]["unconnected"] == 0


def test_longer_budgets_give_more_attempts_and_no_iteration_cap():
    for budget, want in ((900.0, 2), (3600.0, 4), (9000.0, 7)):
        st = FakeStages(broken=("R2",), bad=("R2",))
        loop = JointLoop(st, opts=dict(min_iter_s=0.0, reserve=0.0, max_parts=2, margin=1.0, finish=False))
        rep = loop.run("out.kicad_pcb", time_s=budget, seed=5)
        attempts = [c[4] for c in st.calls if c[0] == "repair"]
        assert rep["max_attempts"] == want and attempts == list(range(want))
        assert rep["stop"] == "no window left to try"


def test_exhausted_windows_are_sampled_again_while_time_is_left():
    import time as _t

    class Slow(FakeStages):
        def repair(self, *a, **k):
            _t.sleep(0.02)
            return super().repair(*a, **k)
    st = Slow(broken=("R2",), bad=("R2",))
    loop = JointLoop(st, opts=dict(min_iter_s=0.0, reserve=0.0, max_parts=2, margin=1.0, finish=False,
                                   max_attempts=1, min_cycle_s=0.01, max_iters=5, patience_cycles=10))
    rep = loop.run("out.kicad_pcb", time_s=1e6, seed=5)
    seeds = [c[2] for c in st.calls if c[0] == "repair"]
    assert len(seeds) == 5 and len(set(seeds)) == 5 and rep["cycles"] == 5   # new seeds each cycle
    # patience: two full cycles in a row with nothing kept end the loop
    st2 = Slow(broken=("R2",), bad=("R2",))
    loop2 = JointLoop(st2, opts=dict(min_iter_s=0.0, reserve=0.0, max_parts=2, margin=1.0, finish=False,
                                     max_attempts=1, min_cycle_s=0.01))
    rep2 = loop2.run("out.kicad_pcb", time_s=1e6, seed=5)
    assert rep2["stop"] == "no improvement (cycle 1)" and len([c for c in st2.calls if c[0] == "repair"]) == 2


def test_incumbent_is_written_after_every_acceptance():
    st = FakeStages(broken=("R1", "R2"))
    rep = _run(st)
    kept = sum(1 for r in rep["iterations"][1:] if r.get("accepted"))
    assert st.writes == 1 + kept + 1            # iteration 0, each kept window, the final write


def test_last_mile_line_reads_counts():
    # lastmile.close reports joined/failed as counts; a len() on them killed every window
    from haslam.joint.stages import last_mile_line
    assert last_mile_line(dict(joined=2, failed=1, ripped=5, seconds=3.2)) == "joined 2, failed 1, ripped 5 (3.2s)"
    assert last_mile_line(dict(error="RuntimeError: x", seconds=0.1)) == "error RuntimeError: x"
    assert last_mile_line(None) == "nothing"


def test_cli_first_route_keeps_the_last_mile_unless_set_off(tmp_path, monkeypatch):
    import haslam.joint.cli as cli
    import haslam.joint.loop as L
    import haslam.joint.stages as S
    from haslam import settings
    monkeypatch.delenv(settings.ENV, raising=False)
    seen = {}

    class Stub:     # resolves its options as the real stages do: the caller's, the run's on top
        def __init__(self, inp, wd, opts=None, log=None):
            seen["sopts"] = settings.merge("stages", {}, opts)

    class Loop:
        def __init__(self, stages, opts=None, log=None):
            pass

        def run(self, out, **kw):
            return {}

    monkeypatch.setattr(S, "HaslamStages", Stub)
    monkeypatch.setattr(L, "JointLoop", Loop)
    base = ["run", str(tmp_path / "in.kicad_pcb"), str(tmp_path / "out.kicad_pcb"), "--time", "10"]
    cli.main(base)
    assert "first_last_mile" not in seen["sopts"]          # the bridge's default (last mile on), loop or not
    cli.main(base + ["--max-iters", "0"])
    assert "first_last_mile" not in seen["sopts"]
    cli.main(base + ["--set", "first_last_mile=0"])
    assert seen["sopts"]["first_last_mile"] == 0


def test_a_restart_portfolio_finish_has_no_release_try():
    st = FakeStages(broken=("R2",), bad=("R2",), finisher=False)
    st.releasable = True
    st.finish_restarts = True
    rep = _run(st, max_attempts=1, finish_min_s=0.0)
    assert [r["finish"] for r in rep["iterations"] if r.get("finish")] == [True]


def test_window_restarts_keep_the_fewest_open(tmp_path, monkeypatch):
    import haslam.route.incremental as I
    from haslam.joint.stages import HaslamStages
    opened = {0: 3, 7919: 1, 2 * 7919: 2}           # by seed offset: the second restart wins

    def fake(inp, out, seed=0, time_s=0, workdir=None, opts=None, log=None):
        Path(out).write_text(f"seed {seed}")
        return dict(status="routed", router=dict(incomplete=opened[seed - 5]))
    monkeypatch.setattr(I, "route_open", fake)
    st = HaslamStages.__new__(HaslamStages)
    st.opts, st.wd, st.log = dict(route_parallel=2), tmp_path, lambda m: None
    raw = tmp_path / "raw.kicad_pcb"
    rep = st._route_window(tmp_path / "in.kicad_pcb", raw, 1, 5, 60.0)
    assert rep["restart_kept"] == 1 and raw.read_text() == f"seed {5 + 7919}"
    st.opts = dict(route_parallel=1)                 # default: one run, as before
    rep = st._route_window(tmp_path / "in.kicad_pcb", raw, 2, 5, 60.0)
    assert "restarts" not in rep and raw.read_text() == "seed 5"


def test_window_router_budget_grows_after_timeouts_and_shrinks_back():
    from haslam.joint.stages import HaslamStages
    st = HaslamStages.__new__(HaslamStages)
    st.opts, st.log = dict(budget_s=9000.0), (lambda m: None)
    assert st.window_route_s == 60.0
    for want in (120.0, 240.0, 450.0, 450.0):          # cap: 5 % of the budget
        st._adapt_window_s(dict(router=dict(autorouter_stop="TIMED_OUT", seconds=40.0)))
        assert st.window_route_s == want
    st._adapt_window_s(dict(router=dict(autorouter_stop="COMPLETED", seconds=10.0)))
    assert st.window_route_s == 225.0
    st._adapt_window_s(dict(router=dict(autorouter_stop="COMPLETED", seconds=100.0)))
    assert st.window_route_s == 225.0


def test_no_window_restarts_after_a_timeout_or_with_many_open(tmp_path, monkeypatch):
    import haslam.route.incremental as I
    from haslam.joint.stages import HaslamStages
    calls = []

    def fake(inp, out, seed=0, time_s=0, workdir=None, opts=None, log=None):
        calls.append(seed)
        Path(out).write_text("x")
        return dict(status="routed", router=fake.router)
    monkeypatch.setattr(I, "route_open", fake)
    st = HaslamStages.__new__(HaslamStages)
    st.opts, st.wd, st.log = dict(route_parallel=2), tmp_path, lambda m: None
    for router in (dict(incomplete=2, autorouter_stop="TIMED_OUT"), dict(incomplete=40, autorouter_stop="COMPLETED")):
        fake.router, calls[:] = router, []
        st._route_window(tmp_path / "in.kicad_pcb", tmp_path / "raw.kicad_pcb", 1, 5, 60.0)
        assert calls == [5]


def test_accept_copper_tiebreak_is_off_by_default_and_needs_dominance():
    def cc(length, vias, unc=2, u=1.0):
        c = card(unc=unc, mods={"a": u})
        c.track_length_mm, c.vias = length, vias
        return c
    base = cc(100.0, 10)
    assert not accept(base, cc(80.0, 8))[0]                                   # default: copper is reported only
    assert accept(base, cc(80.0, 8), eff_tiebreak=True)[0]
    assert accept(base, cc(100.0, 9), eff_tiebreak=True)[0]                   # fewer vias, no longer
    assert not accept(base, cc(99.5, 10), eff_tiebreak=True)[0]               # within eff_tol: noise
    assert not accept(base, cc(80.0, 11), eff_tiebreak=True)[0]               # shorter but more vias: no dominance
    assert not accept(base, cc(80.0, 8, u=1.05), eff_tiebreak=True)[0]       # physics still guards it
    assert not accept(base, cc(80.0, 8, unc=3), eff_tiebreak=True)[0]        # completion first
    assert cc(80.0, 8).to_dict()["track_length_mm"] == 80.0 and cc(80.0, 8).to_dict()["vias"] == 8


def test_copper_totals_lines_and_arcs():
    import math
    from types import SimpleNamespace as NS
    from haslam.joint.scorecard import copper_totals
    b = NS(tracks=[NS(start=(0, 0), end=(3, 4), mid=None),
                   NS(start=(1, 0), end=(-1, 0), mid=(0, 1)),             # half circle r = 1
                   NS(start=(1, 0), end=(0, -1), mid=(-1, 0)),            # three quarters, r = 1
                   NS(start=(1, 0), end=(0, 1), mid=(math.sqrt(.5), math.sqrt(.5)))],  # a quarter
           vias=[1, 2])
    length, vias = copper_totals(b)
    assert vias == 2 and length == pytest.approx(5 + math.pi + 1.5 * math.pi + 0.5 * math.pi, rel=1e-6)


class _AllLocked(FakeStages):
    """Every part locked: each window is re-route-only, and a re-route changes nothing."""

    def geometry(self, lay):
        parts, bounds, centers, refs = super().geometry(lay)
        parts = {u: PartGeom(uuid=g.uuid, ref=g.ref, bbox=g.bbox, locked=True) for u, g in parts.items()}
        return parts, bounds, centers, refs

    def repair(self, lay, window, history, it, seed, time_s, bump_refs=(), attempt=0, legal_refs=(), drc=None):
        self.calls.append(("repair", it, seed, tuple(window.refs), attempt))
        return copy.deepcopy(lay), dict(seconds=1.0)


def _repairs_per_window(exhaust):
    st = _AllLocked(broken=("R2",))
    _run(st, exhaust_repeats=exhaust, max_attempts=6, recycle=False)
    return [c for c in st.calls if c[0] == "repair"]


def test_a_reroute_only_window_that_repeats_its_result_is_exhausted():
    """olimex-esp32-c5-evb: a window with no movable part was re-routed 7 times with an identical result. With
    exhaust_repeats (default) the second identical try ends that window for the cycle; off, it runs every attempt."""
    on, off = _repairs_per_window(True), _repairs_per_window(False)
    assert on and len(on) == 2
    assert len(off) == 6


class SizedStages(FakeStages):
    """FakeStages on a real board file (for split "need"), recording each stage's time_s."""

    def __init__(self, path, **kw):
        super().__init__(**kw)
        self.input = str(path)
        self.times = []

    def place(self, seed, time_s):
        self.times.append(("place", time_s))
        return super().place(seed, time_s)

    def route(self, lay, it, seed, time_s, finish=False):
        self.times.append(("route", time_s, finish))
        return super().route(lay, it, seed, time_s, finish=finish)


def _board(tmp_path, pads, fps):
    p = tmp_path / "b.kicad_pcb"
    fp = '(footprint "x"\n' + '(pad "1" smd)\n' * (pads // fps) + ')\n'
    p.write_text('(kicad_pcb\n' + fp * fps + ')\n')
    return p


def test_need_budgets_come_from_the_board_not_from_what_is_left(tmp_path):
    """Split "need" (the default): the placer, the first route and each finishing try get their own fitted budgets
    (haslam.budget.stage_need); the router's share of a route follows the router's and repair rounds' needs; an
    earlier stage that overran does not shrink a later one, and the run's time grows to the sum."""
    from haslam import budget as B
    from haslam.joint.loop import need_plan
    p = _board(tmp_path, 400, 40)
    size = B.board_size(p)
    assert size == dict(pads=400, footprints=40)
    plan = need_plan(p)
    assert plan["place_s"] == pytest.approx(B.stage_need("place", size))
    assert plan["route_s"] == pytest.approx(B.stage_need("router", size) + B.stage_need("repair", size))
    assert plan == need_plan(p, time_s=0)          # no time_s: no floor
    assert plan["finish_s"] == pytest.approx(plan["route_s"])
    assert plan["total_s"] == pytest.approx(plan["place_s"] + 3 * plan["route_s"])
    st = SizedStages(p, finisher=False)
    st.releasable = True
    import haslam.joint.loop as L
    t = [0.0]
    orig = L.clock_now
    L.clock_now = lambda: t[0]
    real_place = st.place

    def slow_place(seed, time_s):            # the placer overruns its budget tenfold (matgla's 50 min stage hold)
        t[0] += 10 * time_s
        return real_place(seed, time_s)
    st.place = slow_place
    try:
        rep = JointLoop(st, opts=dict(max_iters=0, finish=True)).run("out.kicad_pcb", time_s=60.0, seed=5)
    finally:
        L.clock_now = orig
    routes = [x for x in st.times if x[0] == "route"]
    assert routes[0][1] == pytest.approx(plan["route_s"])                      # not 0.6 of what the placer left
    assert all(r[1] == pytest.approx(plan["route_s"]) for r in routes[1:]) and any(r[2] for r in routes[1:])
    assert st.router_share == pytest.approx(B.stage_need("router", size) / plan["route_s"])
    assert rep["time_s"] == pytest.approx(plan["total_s"]) and rep["need_plan"]["size"] == size


def test_share_split_keeps_the_old_behaviour(tmp_path):
    st = SizedStages(_board(tmp_path, 400, 40))
    JointLoop(st, opts=dict(max_iters=0, finish=False, split="share", reserve=0.0)).run("out.kicad_pcb", time_s=1000.0, seed=5)
    assert st.times[0] == ("place", pytest.approx(300.0)) and not getattr(st, "router_share", None)


def test_stage_need_grows_with_the_board_and_takes_registered_stages():
    from haslam import budget as B
    small, big = B.stage_need("router", dict(pads=100)), B.stage_need("router", dict(pads=1000))
    assert big / small == pytest.approx(10 ** B.NEEDS["router"][2])
    B.register_need("elastic_test", 2.0, "pads", 1.0, 1.5)
    try:
        assert B.stage_need("elastic_test", dict(pads=10)) == pytest.approx(30.0)
    finally:
        B.NEEDS.pop("elastic_test")


def test_rate_stop_stops_rounds_that_buy_less_than_the_next_use(monkeypatch):
    """haslam.route.repair.RateStop: over the last FAILS rounds, open connections removed per nominal hour below the
    exchange rate stop the rounds; off without a rate; the joint loop's need plan carries haslam.budget.EXCHANGE."""
    import haslam.route.repair as RP
    from haslam import budget as B
    t = [0.0]
    monkeypatch.setattr(RP, "clock_now", lambda: t[0])
    r = RP.RateStop(16.6, 53)
    t[0] = 1800.0
    assert not r.note(43)                  # one round: too few to judge
    t[0] = 3600.0
    assert not r.note(26)                  # 27 open in an hour
    t[0] = 5400.0
    assert not r.note(21)                  # 22 in the last hour
    t[0] = 9000.0
    assert r.note(17)                      # 9 in the last 1.5 h: 6 per hour, below 16.6
    off = RP.RateStop(None, 10)
    t[0] = 1e6
    assert not off.note(10) and not off.note(10) and not off.note(10)
    assert B.EXCHANGE["route"] > B.EXCHANGE["finish"] > 0


class HandoffStages(SizedStages):
    """The first route's rounds fall below the exchange rate at 2 open; the continued route closes them."""

    def __init__(self, path, **kw):
        super().__init__(path, **kw)
        self.branch_calls = []

    def route(self, lay, it, seed, time_s, finish=False):
        out = super().route(lay, it, seed, time_s, finish=finish)
        out.board, out.crit = "main", set()
        out.info = dict(route=dict(stops=dict(repair="below exchange rate"), unconnected=len(out.broken), errors=0))
        return out

    def route_branch(self, board, tag, seed, time_s, rate_per_h=None):
        self.branch_calls.append((tag, board, rate_per_h))
        return dict(board=f"{tag}-board", rank=(0, 0), report={})

    def evaluate(self, lay, it):
        if getattr(lay, "board", "").endswith("-board"):
            lay.broken = set()
        return super().evaluate(lay, it)


def test_handoff_keeps_the_route_searching_and_one_judge_picks(tmp_path):
    """Split "need" with handoff: the route's board goes on to the finishing tries; the route keeps searching in a
    branch (no rate stop); its strictly better result gets a finishing branch of its own; every branch runs to its end
    and the loop's one rule (accept) delivers the best board. Off by default."""
    p = _board(tmp_path, 400, 40)
    st = HandoffStages(p)
    rep = JointLoop(st, opts=dict(max_iters=0, finish=True, branches=2)).run("out.kicad_pcb", time_s=60.0, seed=5)
    assert [c[0] for c in st.branch_calls] == ["route", "finish"]
    assert st.branch_calls[0][1] == "main" and st.branch_calls[0][2] == 0          # no rate stop while it searches
    assert st.branch_calls[1][1] == "route-board" and st.branch_calls[1][2] > 0    # the finishing branch's rate
    assert rep["handoff"]["delivered"] == "route continued" and rep["final"]["unconnected"] == 0
    st = HandoffStages(p)
    rep = JointLoop(st, opts=dict(max_iters=0, finish=True)).run("out.kicad_pcb", time_s=60.0, seed=5)
    assert st.branch_calls == [] and "handoff" not in rep


def test_branches_queue_within_the_jobs_cpus():
    """haslam.budget.Branches: cpus // per_branch slots, the caller's own stage holding one; a branch waits for a slot."""
    import threading
    from haslam.budget import Branches
    assert not Branches(branches=4, cpus=2, per_branch=2).enabled          # the job's CPUs hold one line
    b = Branches(branches=2, cpus=4, per_branch=2, mem_free=lambda: 1e6, peak=lambda: 1.0)
    assert b.slots == 2
    b.hold()
    b.hold()                                     # one slot for the caller
    started = threading.Event()
    f = b.submit(lambda: started.set() or 7)
    assert f.result(timeout=5) == 7 and started.is_set()   # the second slot was free
    b.shutdown()
    assert Branches(branches=8, cpus=8, per_branch=2).slots == 4 and Branches(branches=1, cpus=64).slots == 1
    assert Branches(branches=1, cpus=64).submit(lambda: 1) is None           # off: nothing ever starts


def test_branches_one_is_the_plain_run_bit_for_bit(tmp_path):
    """loop.branches=1 (the default) runs exactly the plain rate-stop scheme: the same stage calls with the same seeds
    and budgets, and the same report, as a run that never heard of branches."""
    p = _board(tmp_path, 400, 40)
    runs = []
    for extra in ({}, dict(branches=1)):
        st = HandoffStages(p)
        rep = JointLoop(st, opts=dict(max_iters=0, finish=True, **extra)).run("out.kicad_pcb", time_s=60.0, seed=5)
        strip = lambda rows: [{k: v for k, v in r.items() if k != "seconds"} for r in rows]
        runs.append((st.calls, st.times, st.branch_calls, strip(rep["iterations"]), rep["final"],
                     {k: v for k, v in rep.items() if k not in ("iterations", "final", "opts", "elapsed_s")}))
    assert runs[0] == runs[1] and runs[0][2] == []


def test_branch_that_does_not_fit_in_memory_is_skipped_and_logged():
    """A branch starts only when the run's measured peak fits the memory the job may still take; it waits for the
    caller's line to end, then is skipped (logged, counted) if it still does not fit."""
    from haslam.budget import Branches
    msgs = []
    b = Branches(branches=2, cpus=4, per_branch=2, mem_free=lambda: 500.0, peak=lambda: 2000.0, log=msgs.append)
    b.hold()
    f = b.submit(lambda: "ran")
    b.release()
    assert f.result(timeout=5) is None and b.stats["skipped"] == 1 and b.stats["started"] == 0
    assert any("skipped" in m and "2000 MB" in m for m in msgs)
    b.shutdown()


class TimedHandoffStages(HandoffStages):
    """HandoffStages whose route reports a measured round of `round_s` and whose branches record their budgets."""

    def __init__(self, path, round_s, **kw):
        super().__init__(path, **kw)
        self.round_s = round_s

    def route(self, lay, it, seed, time_s, finish=False):
        out = super().route(lay, it, seed, time_s, finish=finish)
        out.info["route"]["round_s"] = self.round_s
        return out

    def route_branch(self, board, tag, seed, time_s, rate_per_h=None):
        self.branch_calls.append((tag, board, rate_per_h, time_s))
        return dict(board=f"{tag}-board", rank=(0, 0), report={})


def _timed_run(tmp_path, round_s, left_at_handoff, **opts):
    """A need-split run whose clock reads `left_at_handoff` seconds before the main line's projected end when the
    first route hands off; the branches' budgets are what the test reads."""
    import haslam.joint.loop as L
    from haslam.joint.loop import need_plan
    p = _board(tmp_path, 400, 40)
    plan = need_plan(p)
    st = TimedHandoffStages(p, round_s)
    t = [0.0]
    orig = L.clock_now
    L.clock_now = lambda: t[0]
    real_route, real_place = st.route, st.place

    def place(seed, time_s):                           # the placer ends 10 s before the hand-off point
        t[0] = plan["total_s"] - left_at_handoff - 10.0
        return real_place(seed, time_s)

    def route(lay, it, seed, time_s, finish=False):
        out = real_route(lay, it, seed, time_s, finish=finish)
        if it == 0 and not finish:
            t[0] += 10.0                                 # the first route took 10 s and hands off here
        return out
    st.route, st.place = route, place
    try:
        rep = JointLoop(st, opts=dict(max_iters=0, finish=True, branches=2, **opts)).run("out.kicad_pcb", time_s=60.0, seed=5)
    finally:
        L.clock_now = orig
    return st, rep, plan


def test_branches_share_one_end_and_are_cut_or_skipped(tmp_path):
    """loop.branch_end "main" (the default): a branch gets only the time left until the main line's projected finish,
    not a fresh stage budget (cut short, counted); with less than one measured round left it is not started (skipped,
    counted, logged). "none": its full stage budget. The main line's own budgets never change."""
    st, rep, plan = _timed_run(tmp_path, round_s=100.0, left_at_handoff=500.0)
    route_b = [c for c in st.branch_calls if c[0] == "route"]
    assert route_b and route_b[0][3] == pytest.approx(500.0, abs=1.0)
    assert rep["handoff"]["cut_short"] >= 1 and rep["handoff"]["end"] == "main"
    assert [x[1] for x in st.times if x[0] == "route"][0] == pytest.approx(plan["route_s"])   # main untouched
    st, rep, plan = _timed_run(tmp_path, round_s=100.0, left_at_handoff=50.0)
    assert st.branch_calls == [] and rep["handoff"]["skipped_time"] == 1
    st, rep, plan = _timed_run(tmp_path, round_s=100.0, left_at_handoff=50.0, branch_end="none")
    assert [c[0] for c in st.branch_calls] == ["route", "finish"] and st.branch_calls[1][3] == pytest.approx(plan["route_s"])


def test_round_cap_gives_a_round_only_what_its_gain_is_worth(monkeypatch):
    """RateStop.round_cap: the next round may take what buys, at the exchange rate, what the last round bought (at
    least one open connection; before any round, all open ones); infinite when off."""
    import math
    import haslam.route.repair as RP
    t = [0.0]
    monkeypatch.setattr(RP, "clock_now", lambda: t[0])
    r = RP.RateStop(5.0, 14)
    assert r.round_cap() == pytest.approx(14 / 5.0 * 3600)      # no round yet: all 14 open at most
    t[0] = 600.0
    r.note(13)                                                  # the last round bought 1
    assert r.round_cap() == pytest.approx(3600 / 5.0)           # 12 min
    r.note(13)                                                  # bought nothing: still one open's worth
    assert r.round_cap() == pytest.approx(3600 / 5.0)
    assert RP.RateStop(None, 10).round_cap() == math.inf


def test_need_never_gives_a_stage_less_than_the_old_split(tmp_path):
    """The floor: on a small board the fitted need is below what the old split of time_s gave; each stage then gets the
    old allocation, the router the bridge's own share, and the rate stop leaves that time alone (hasanberkdasar: the
    router got 8.3 s against 89 s, and an open the old repair rounds closed stayed open)."""
    from haslam.joint.loop import need_plan, DEFAULTS
    p = _board(tmp_path, 40, 20)
    T = 900.0
    plan = need_plan(p, time_s=T)
    reserve = max(DEFAULTS["reserve"], 0.04 * T)
    place_old = DEFAULTS["place_share"] * T
    route_old = DEFAULTS["route_share"] * (T - reserve - place_old)
    assert plan["route_s"] == pytest.approx(route_old) and plan["router_share"] is None
    assert plan["place_s"] >= place_old and plan["floor_s"]["route"] == pytest.approx(route_old)
    assert plan["finish_s"] >= plan["floor_s"]["finish"] > 0
    big = need_plan(_board(tmp_path, 900, 90), time_s=T)
    assert big["route_s"] > big["floor_s"]["route"] and big["router_share"] is not None


def test_rate_stop_leaves_the_floor_alone(monkeypatch):
    """Before the stage's floor is spent the rate stop neither stops the rounds nor caps a round below the time left."""
    import haslam.route.repair as RP
    t = [0.0]
    monkeypatch.setattr(RP, "clock_now", lambda: t[0])
    r = RP.RateStop(16.6, 2, free_until=1000.0)
    for x in (100.0, 200.0, 300.0):
        t[0] = x
        assert not r.note(2)                     # nothing closed, but inside the floor
    assert r.round_cap() == pytest.approx(700.0)  # at least the floor's rest
    t[0] = 1200.0
    assert r.note(2)                              # past the floor: two rounds closed nothing
