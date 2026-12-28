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


def test_log_distinguishes_failed_iteration_from_delivery_check():
    from haslam.joint.loop import _check_line
    c = card(unc=10**6, err=10**6)
    c.checked.update(drc=False, physics=False)
    assert _check_line(c) == "DRC unavailable, physics unavailable"
    assert _check_line(c, dict(unconnected=0, errors=4)) == "delivered 0 unconnected, 4 errors, physics unavailable"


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
    # a module only the candidate has is no loss of the incumbent's
    assert accept(card(unc=3, mods={"dec1": 0.5}), card(unc=3, mods={"cell1": 0.9, "dec1": 0.45}))[0]


def test_open_loops_never_read_as_better_physics():
    """An open loop is measured as a straight strip, which reads lower than routed copper (28 of 29 real boards
    improved when every track and via was deleted): it leaves the sum and counts as open."""
    from haslam.joint.scorecard import no_worse, physics_change
    routed = {f"m{i}": 1.0 + i for i in range(4)}
    old = card(unc=3, err=1, mods=routed)
    for lost in (["m0"], ["m1", "m3"], list(routed)):
        new = card(unc=3, err=1, mods={k: 0.3 * u if k in lost else u for k, u in routed.items()})
        new.open_modules = set(lost)
        p0, p1, opened, closed = physics_change(old, new)
        assert p0 == p1 and (opened, closed) == (lost, [])
        for rule in (accept, no_worse, physics_guard):
            assert not rule(old, new)[0], (rule.__name__, lost)
        # the other way round, closing them is a gain although the routed loops read higher
        assert accept(new, old)[0] and no_worse(new, old)[0]
    # one closed at the cost of worse physics on the rest: not a gain on both, reverted
    new = card(unc=3, err=1, mods=dict(routed, m1=2.5))
    a = card(unc=3, err=1, mods=routed)
    a.open_modules = {"m0"}
    assert not accept(a, new)[0]
    assert a.to_dict()["open_modules"] == ["m0"]


def test_a_loop_that_opens_is_not_paid_for_by_one_that_closes():
    """The rules compared how many modules are open: the worst one could open while another closed."""
    from haslam.joint.scorecard import no_worse
    old = card(unc=3, err=1, mods={"a": 4.9, "b": 5.0, "c": 1.0, "d": 2.0})
    old.open_modules = {"b", "d"}
    for still_open in ({"a", "d"}, {"a"}):                                # as many open; fewer open
        new = card(unc=3, err=1, mods={"a": 1.0, "b": 5.0, "c": 0.98, "d": 2.0})
        new.open_modules = still_open
        for rule in (accept, no_worse, physics_guard):
            keep, why = rule(old, new)
            assert not keep and "(a)" in why, (rule.__name__, still_open, why)
    new.open_modules = {"d"}
    assert accept(old, new)[0] and no_worse(old, new)[0]                   # one closed, none opened


def test_a_module_the_new_card_lacks_is_open():
    """It left the comparison without a word: accept could take the rest's gain and no_worse kept the board."""
    from haslam.joint.scorecard import no_worse
    old = card(unc=3, err=1, mods={"a": 4.0, "b": 1.0})
    new = card(unc=3, err=1, mods={"b": 0.9})
    for rule in (accept, no_worse, physics_guard):
        keep, why = rule(old, new)
        assert not keep and "(a)" in why, (rule.__name__, why)
    # open or without a value before: nothing is lost
    old.open_modules = {"a"}
    assert accept(old, new)[0] and no_worse(old, new)[0]
    assert no_worse(card(mods={"a": None, "b": 1.0}), card(mods={"b": 1.0}))[0]
    # measured another way: no module is compared
    old.open_modules, new.method = set(), "recheck"
    assert no_worse(old, new)[0]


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
    (tmp_path / "in.kicad_pcb").write_text("locked")     # each restart's uuid stream is seeded by the locked board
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
    (tmp_path / "in.kicad_pcb").write_text("locked")     # each restart's uuid stream is seeded by the locked board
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


def test_no_worse_keeps_equal_boards_and_refuses_worse_ones():
    from haslam.joint.scorecard import no_worse
    base = card(unc=1, err=2, mods={"a": 1.0})
    assert no_worse(base, card(unc=1, err=2, mods={"a": 1.0}))[0]           # equal: the added copper is kept
    assert no_worse(base, card(unc=0, err=2, mods={"a": 1.0}))[0]           # better rank
    assert not no_worse(base, card(unc=2, err=2, mods={"a": 1.0}))[0]       # completion lost
    assert not no_worse(base, card(unc=1, err=3, mods={"a": 1.0}))[0]       # DRC worse
    assert not no_worse(base, card(unc=0, pe=1, mods={"a": 1.0}))[0]        # legality first
    assert not no_worse(base, card(unc=1, err=2, mods={"a": 1.05}))[0]      # routed physics worse
    unchecked = card(unc=1, err=2, mods={"a": 1.0})
    unchecked.checked["drc"] = False
    assert not no_worse(base, unchecked)[0]


class PowerStages(FakeStages):
    """FakeStages with the kept board's power-copper pass: `outcome` "kept" (copper added, same rank), "worse" (an
    open connection more), "none" (the gate kept nothing)."""

    def __init__(self, outcome="kept", **kw):
        super().__init__(**kw)
        self.outcome = outcome

    def power_copper_need(self, parts=None):
        return 77.0 if parts is None else 40.0

    def power_copper(self, lay, it, time_s, drc=None, parts=None):
        self.calls.append(("power_copper", it, time_s, parts))
        if self.outcome == "none":
            return None
        new = copy.deepcopy(lay)
        new.tag = "power" if parts is None else "power alone"
        if self.outcome == "worse" or (self.outcome == "worse-bundle" and parts is None):
            new.broken = set(lay.broken) | {"R3"}
        return new


def test_power_copper_runs_last_in_its_own_budget_and_is_judged_no_worse():
    st = PowerStages(broken=())
    rep = _run(st, max_iters=0)
    pc = [c for c in st.calls if c[0] == "power_copper"]
    assert pc and pc[0][2] == 77.0                    # its own need, not what the loop left
    assert st.calls[-1][0] == "power_copper"          # after every routing stage
    last = rep["iterations"][-1]
    assert last["finish"] == "power copper" and last["accepted"] and last["budget_s"] == 77.0
    assert st.final.tag == "power"
    # a board the pass made worse is not kept; nor is anything when the gate kept nothing
    for outcome in ("worse", "none"):
        st2 = PowerStages(outcome=outcome, broken=())
        rep2 = _run(st2, max_iters=0)
        assert not rep2["iterations"][-1]["accepted"] and st2.final.tag == "placed"
    # the copper parts worse as one candidate: the power part alone is a candidate of its own, in its own budget
    st4 = PowerStages(outcome="worse-bundle", broken=())
    rep4 = _run(st4, max_iters=0)
    pc4 = [c for c in st4.calls if c[0] == "power_copper"]
    assert [c[3] for c in pc4] == [None, ["power"]] and pc4[1][2] == 40.0
    assert rep4["iterations"][-1]["finish"] == "power copper (power alone)" and st4.final.tag == "power alone"
    # nothing kept by the gate: no retry
    st5 = PowerStages(outcome="none", broken=())
    _run(st5, max_iters=0)
    assert len([c for c in st5.calls if c[0] == "power_copper"]) == 1
    # the off switch
    st3 = PowerStages(broken=())
    _run(st3, max_iters=0, final_power_copper=False)
    assert not [c for c in st3.calls if c[0] == "power_copper"]


class LinkStages(PowerStages):
    def link_repair_need(self):
        return 55.0

    def link_repair(self, lay, it, time_s):
        self.calls.append(("link_repair", it, time_s))
        if self.outcome == "none":
            return None
        new = copy.deepcopy(lay)
        new.tag = "links"
        if self.outcome == "worse":
            new.broken = set(lay.broken) | {"R3"}
        return new


def test_link_repair_runs_after_the_power_copper_in_its_own_budget_and_is_judged_no_worse():
    st = LinkStages(broken=())
    rep = _run(st, max_iters=0)
    assert [c[0] for c in st.calls[-2:]] == ["power_copper", "link_repair"]
    assert st.calls[-1][2] == 55.0                    # its own need, not what the loop left
    last = rep["iterations"][-1]
    assert last["finish"] == "link repair" and last["accepted"] and st.final.tag == "links"
    for outcome in ("worse", "none"):
        st2 = LinkStages(outcome=outcome, broken=())
        rep2 = _run(st2, max_iters=0)
        assert not rep2["iterations"][-1]["accepted"] and st2.final.tag == "placed"
    st3 = LinkStages(broken=())
    _run(st3, max_iters=0, final_link_repair=False)
    assert not [c for c in st3.calls if c[0] == "link_repair"]


class HeavyStages(PowerStages):
    """PowerStages whose kept board has a track that burns; `after`: {protect: nets left burnt, nets left open}."""

    def __init__(self, after, **kw):
        super().__init__(broken=(), **kw)
        self.after, self.starts = after, []

    def evaluate(self, lay, it):
        card, fb = super().evaluate(lay, it)
        card.burnt = [dict(net=n) for n in getattr(lay, "burnt", ("VSW", "VOUT"))]
        return card, fb

    def heavy_first(self, lay, it, nets, seed, time_s, protect):
        self.calls.append(("heavy_first", it, nets, protect))
        self.starts.append(lay.tag)
        if self.after is None:
            return None, dict(laid={}, why="no burnt net could be laid")
        new = copy.deepcopy(lay)
        burnt, new.broken = self.after[protect]
        new.burnt, new.tag = burnt, f"heavy {protect}"
        return new, dict(laid={n: [1, 0] for n in nets})


def _heavy(st):
    return [c[2:] for c in st.calls if c[0] == "heavy_first"]


def test_burnt_tracks_are_laid_again_first_and_the_better_board_stays():
    # protected closes both and leaves one light net open: better, and nothing burns any more, so no second try
    st = HeavyStages({True: ((), {"R3"})}, outcome="none")
    rep = _run(st, max_iters=0, finish=False)
    assert _heavy(st) == [(["VOUT", "VSW"], True)]
    assert st.starts == ["placed"]                  # from the board before its power copper
    row = next(r for r in rep["iterations"] if "heavy" in str(r.get("finish")))
    assert row["accepted"] and st.final.tag == "heavy True"
    # protected opens as many as it saves: not kept, and the free try gets its turn
    st2 = HeavyStages({True: ((), {"R1", "R2"}), False: (("VSW",), set())}, outcome="none")
    _run(st2, max_iters=0, finish=False)
    assert [p for _n, p in _heavy(st2)] == [True, False] and st2.final.tag == "heavy False"
    # nothing laid: the board stays
    st3 = HeavyStages(None, outcome="none")
    _run(st3, max_iters=0, finish=False)
    assert len(_heavy(st3)) == 2 and st3.final.tag == "placed"
    st4 = HeavyStages(None, outcome="none")
    _run(st4, max_iters=0, finish=False, final_heavy_first=False)
    assert not _heavy(st4)


class TwoRouters(LinkStages):
    """LinkStages with a second router that leaves `after` open (None: it raises); `why`: why it cannot run."""

    def __init__(self, after=(), why=None, **kw):
        super().__init__(outcome="none", **kw)
        self.after, self.why = after, why

    def second_router_missing(self, name):
        return self.why

    def second_route(self, lay, it, seed, time_s, router):
        self.calls.append(("second_route", it, time_s, router))
        if self.after is None:
            raise RuntimeError("no board")
        new = copy.deepcopy(lay)
        new.broken, new.tag = set(self.after), "second"
        return new


def test_a_board_left_open_goes_to_the_second_router_and_the_better_board_stays():
    st = TwoRouters(broken=("R1", "R2"))
    rep = _run(st, max_iters=0, finish=False)
    kinds = [c[0] for c in st.calls]
    assert kinds[-3:] == ["second_route", "power_copper", "link_repair"]     # after our tries, before the added copper
    assert st.calls[-3][3] == "trouting" and st.final.tag == "second"
    assert rep["second_router"]["kept"] and rep["second_router"]["before"][0] == 2 and rep["second_router"]["after"][0] == 0
    # no better, or it fails: our board stays, and the report says what happened
    for after in (("R1", "R2", "R3"), None):
        st = TwoRouters(after=after, broken=("R1", "R2"))
        rep = _run(st, max_iters=0, finish=False)
        assert st.final.tag == "placed" and rep["second_router"]["kept"] is False
        assert (rep["second_router"]["after"] is None) == (after is None)


def test_the_second_router_is_not_asked_when_it_is_not_needed_not_installed_or_off():
    for kw, opts in (({"broken": ()}, {}), ({"broken": ("R1",)}, dict(second_router=""))):
        st = TwoRouters(**kw)
        rep = _run(st, max_iters=0, finish=False, **opts)
        assert not [c for c in st.calls if c[0] == "second_route"] and "second_router" not in rep
    st = TwoRouters(broken=("R1",), why="trouting is not installed")
    rep = _run(st, max_iters=0, finish=False)
    assert not [c for c in st.calls if c[0] == "second_route"]
    assert rep["second_router"] == dict(router="trouting", skipped="trouting is not installed")     # said, not silent


def test_the_second_router_runs_only_in_wall_time_our_own_stages_left(tmp_path, monkeypatch):
    from haslam import budget
    from haslam.route import bridge
    (tmp_path / "in.kicad_pcb").write_text("(kicad_pcb)\n")
    monkeypatch.setattr(bridge, "finish_wall_need", lambda board, need, mark: lambda: 500.0)
    for room, runs in ((499.0, False), (501.0, True)):
        monkeypatch.setattr(budget, "room", lambda: room)
        st = TwoRouters(broken=("R1",))
        st.input = str(tmp_path / "in.kicad_pcb")
        rep = _run(st, max_iters=0, finish=False, final_power_copper=False)
        assert bool([c for c in st.calls if c[0] == "second_route"]) is runs
        assert runs or rep["second_router"]["skipped"] == "499 s of wall time left, about 500 s needed"


def test_carry_pc_zones_appends_only_power_copper_pours(tmp_path):
    from haslam.joint.stages import carry_pc_zones
    src = tmp_path / "src.kicad_pcb"
    dst = tmp_path / "dst.kicad_pcb"
    src.write_text('(kicad_pcb\n\t(version 20250114)\n\t(zone\n\t\t(net "GND")\n\t\t(name "keep")\n\t)\n'
                   '\t(zone\n\t\t(net "+5V")\n\t\t(name "haslam-pc:+5V")\n\t)\n)\n', encoding="utf-8")
    dst.write_text('(kicad_pcb\n\t(version 20250114)\n\t(zone\n\t\t(net "GND")\n\t\t(name "keep")\n\t)\n)\n',
                   encoding="utf-8")
    assert carry_pc_zones(src, dst) == 1
    text = dst.read_text(encoding="utf-8")
    assert text.count("haslam-pc:+5V") == 1 and text.count('(name "keep")') == 1
