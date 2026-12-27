# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.budget: time mode is the wall clock; work mode advances by charged work only, wall time only
past the safety ceiling, and reports what it counted."""
import os
import time
from pathlib import Path

import pytest

from haslam import budget


def test_time_mode_is_the_wall_clock_and_only_counts():
    c = budget.Clock("time", rates={"x": 10.0})
    a = c.now()
    c.charge("x", 5)
    assert abs(c.now() - time.monotonic()) < 0.05 and c.now() - a < 1.0
    assert c.units["x"] == 5 and c.report()["charged_s"] == 50.0


def test_work_mode_advances_by_charged_work_only():
    c = budget.Clock("work", rates={"move": 1 / 64, "poll": 0.0})
    d = c.deadline(1.0)
    n = 0
    while c.now() < d:
        c.charge("move")
        n += 1
    assert n == 64                       # exactly the counted work, whatever the host does
    assert c.report()["units"]["move"] == 64


def test_work_mode_ignores_wall_time_until_the_ceiling(monkeypatch):
    c = budget.Clock("work", rates={"poll": 0.0})
    t = [100.0]
    monkeypatch.setattr(budget.time, "monotonic", lambda: t[0])
    c.t0 = 100.0
    d = c.deadline(1.0)
    t[0] += 50.0                         # a slow host: nothing charged, no budget spent
    assert c.left(d) == 1.0
    c.ceiling = 60.0
    t[0] += 20.0                         # past the ceiling: every deadline has passed
    assert c.now() == float("inf") and c.left(d) < 0 and c.report()["ceiling_hit"]


def test_mode_from_environment(monkeypatch):
    monkeypatch.setenv("HASLAM_BUDGET", "work")
    assert budget.Clock().mode == "work"
    monkeypatch.setenv("HASLAM_BUDGET", "fast")
    with pytest.raises(ValueError):
        budget.Clock()


def test_a_loop_that_only_polls_ends_after_a_counted_number_of_checks():
    c = budget.Clock("work", rates={"poll": 1 / 16})
    d = c.deadline(1.0)                  # the check in deadline() itself counts
    n = 0
    while c.now() < d:
        n += 1
    assert n == 15


def test_deadline_made_past_the_ceiling_has_passed():
    """Past the wall ceiling now() is infinite: a Deadline made then has passed and has no time
    left (a hand-written `now() + s` was inf, and `now() > inf` never held)."""
    budget.set_mode("work", rates={"poll": 0.0})
    try:
        d = budget.Deadline(10.0)
        assert not d.passed() and d.left() == 10.0
        budget.clock().ceiling = -1.0             # the ceiling is behind us: now() is inf
        assert d.passed() and d.left() == -1.0
        late = budget.Deadline(10.0)
        assert late.passed() and late.left() == -1.0
        assert late.part(5.0).passed()
        budget.charge("poll", 1)
        assert late.elapsed() == 0.0 and d.elapsed() == 0.0
    finally:
        budget.set_mode("time")


def test_deadline_reports_finite_work_across_temporary_reservation():
    budget.set_mode("work", rates={"poll": 0., "probe": .5})
    try:
        d = budget.Deadline(3)
        budget.charge("probe", 2)
        budget.clock().ceiling = 100.
        with budget.keep_wall(lambda: 101.):
            late = budget.Deadline(3)
            assert d.passed() and late.passed()
            budget.charge("probe", 3)
            assert d.elapsed() == 2.5
            assert late.part(1).elapsed() == 1.5
        assert not d.passed()
        assert late.elapsed() == 1.5
    finally:
        budget.set_mode("time")


def test_a_deadline_handed_on_as_a_number_has_passed_on_an_infinite_clock():
    """`now() > deadline` and `deadline - now() < s` are both false for a deadline made past the wall (inf > inf, nan):
    loops of haslam.route had no time limit then."""
    budget.set_mode("work", rates={"poll": 0.0})
    try:
        d = budget.now() + 10.0
        assert not budget.passed(d) and budget.left(d) == 10.0
        assert not budget.passed(None) and budget.left(None) == float("inf")
        c = budget.clock()
        c.ceiling = -1.0
        late = budget.now() + 10.0
        assert late == float("inf")
        for x in (d, late):
            assert budget.passed(x) and budget.left(x) == -1.0
        late_d = budget.Deadline(10.0)
        c.ceiling = None                          # a spent keep_wall was left: the clock runs again, the deadline is past
        assert budget.passed(late) and late_d.passed() and not budget.passed(d)
    finally:
        budget.set_mode("time")


def test_lend_opens_a_spent_keep_for_a_bounded_wall_time(monkeypatch):
    monkeypatch.delenv("HASLAM_DEADLINE", raising=False)
    try:
        budget.set_mode("work", rates={"poll": 0.0})
        budget.set_ceiling(100.0)                      # 400 s of wall room
        with budget.keep_wall(lambda: 1e6):
            assert budget.now() == float("inf") and budget.kept_room() < 0
            with budget.lend(30.0):
                assert budget.now() < float("inf") and 29.0 < budget.kept_room() <= 30.0
            assert budget.now() == float("inf")
            with budget.lend(1e6):                     # never past the run's own room
                assert 399.0 < budget.kept_room() <= 400.0
        with budget.keep_wall(lambda: 100.0), budget.lend(30.0):
            assert budget.kept_room() > 299.0          # and never less than the keep leaves
    finally:
        budget.set_mode("time")


def test_start_run_turns_sigterm_into_an_exit_that_flushes_and_reports(tmp_path):
    """A run killed with SIGTERM (a job queue's timeout) exits 143 through SystemExit: `finally` blocks and exit
    handlers run, so buffered output and the clock's report are not lost."""
    import subprocess
    import sys
    prog = ("import os, signal, sys, time\n"
            "from haslam import budget\n"
            "budget.start_run(10)\n"
            "budget.charge('poll', 3)\n"
            "print('buffered line')\n"           # not flushed: a plain SIGTERM would drop it
            "try:\n"
            "    os.kill(os.getpid(), signal.SIGTERM); time.sleep(10)\n"
            "finally:\n"
            "    os.kill(os.getpid(), signal.SIGTERM)\n"    # a second one (haslamq and restart.py both send it)
            "    print('cleanup ran')\n")
    src = Path(budget.__file__).resolve().parents[1]
    r = subprocess.run([sys.executable, "-c", prog], capture_output=True, text=True, timeout=60,
                       env=dict(os.environ, PYTHONPATH=str(src), HASLAM_BUDGET="work"))
    assert r.returncode == 143
    assert r.stdout.splitlines()[:2] == ["buffered line", "cleanup ran"]
    assert r.stdout.splitlines()[-1].startswith("[haslam.budget] ")


def test_stage_wall_is_a_multiple_of_the_stage_budget_within_the_runs_hard_deadline(monkeypatch):
    budget.set_mode("time")
    assert budget.stage_wall(30.0) == 30.0                      # time mode: the budget is the wall
    c = budget.set_mode("work")
    t = [100.0]
    monkeypatch.setattr(budget.time, "monotonic", lambda: t[0])
    c.t0 = 100.0
    budget.set_ceiling(900.0)                                   # 3,600 s of wall for the run
    assert budget.stage_wall(500.0) == budget.CEILING_FACTOR * 500.0
    assert budget.stage_wall(5.0) == budget.STAGE_WALL_FLOOR
    c.hard = budget.time.time() + 600.0                         # 600 s to the hard deadline: it binds
    assert budget.stage_wall(500.0) == pytest.approx(600.0, abs=1.0)
    budget.note_wall_stop("freerouting")
    assert c.report()["wall_stops"] == {"freerouting": 1}
    budget.set_mode("time")



def test_frame_counts_from_zero_and_adds_its_work_to_the_total():
    c = budget.set_mode("work", rates={"x": 0.1, "poll": 0.0})
    try:
        budget.charge("x", 263.6125)
        before = c.spent
        with budget.frame():
            assert c.spent == 0.0            # the block reads a fresh process's clock
            budget.charge("x", 3)
            with budget.frame():             # nested: no new origin
                budget.charge("x", 2)
            inner = c.spent
        assert inner == 0.1 * 3 + 0.1 * 2
        assert c.spent == before + inner and not c.framed
        assert c.units["x"] == 263.6125 + 5
    finally:
        budget.set_mode("time")


def test_frame_is_a_no_op_in_time_mode():
    c = budget.set_mode("time")
    with budget.frame():
        assert not c.framed


def _field_units(tmp_path, k):
    from hotloop_fixtures import plane_fills, write_hotloop_board
    from haslam.em import solve as ES
    from haslam.excite.evaluate import evaluate
    ES.Operator._cache.clear()                    # a fresh process: every kernel table is built again
    c = budget.set_mode("time")
    p = write_hotloop_board(tmp_path / f"ev{k}", "closed")
    evaluate(str(p), pitch=0.25, fills=plane_fills(), log=lambda *a: None, dc=False, cell_pitch=0.25, scope="losses")
    return {kd: v for kd, v in c.units.items() if kd.startswith("em_")}


def test_an_evaluation_charges_its_field_work_and_the_same_on_a_second_run(tmp_path):
    """The evaluator's kernel tables, factorisations, COCG iterations and raster paint are counted work: before they
    were charged, a cell quote cost the clear step's work clock nothing (it overran its budget 2-3x)."""
    try:
        a = _field_units(tmp_path, 0)
        b = _field_units(tmp_path, 1)
    finally:
        budget.set_mode("time")
    for kd in ("em_kernel", "em_factor", "em_iter", "em_paint"):
        assert a.get(kd, 0) > 0, (kd, a)
    assert a == b


def test_room_is_the_sooner_of_the_hard_deadline_and_the_work_ceiling(monkeypatch):
    monkeypatch.delenv("HASLAM_DEADLINE", raising=False)
    try:
        budget.set_mode("time")
        assert budget.room() == float("inf")
        budget.set_ceiling(100.0)                    # hard: 5 x the budget; time mode has no ceiling of its own
        assert 499.0 < budget.room() <= 500.0
        budget.set_mode("work")
        budget.set_ceiling(100.0)                    # work mode: the 4 x ceiling comes first
        assert 399.0 < budget.room() <= 400.0
        monkeypatch.setenv("HASLAM_DEADLINE", f"{time.time() + 50:.0f}")
        budget.set_mode("work")
        budget.set_ceiling(100.0)
        assert budget.room() <= 51.0
    finally:
        monkeypatch.delenv("HASLAM_DEADLINE", raising=False)
        budget.set_mode("time")


def test_keep_wall_ends_the_enclosed_work_before_the_wall_a_later_stage_needs(monkeypatch):
    """finish-budget-5: routing's counted deadlines let it use the wall finish needed on a busy host (wall per
    counted second 2.8-3.4). Under keep_wall(need) the clock is infinite once room() less need() is spent, without
    failing the run, a child gets no more than that, and the clock runs again after the block."""
    monkeypatch.delenv("HASLAM_DEADLINE", raising=False)
    try:
        c = budget.set_mode("work", rates={"poll": 0.0})
        budget.set_ceiling(100.0)                      # 400 s of wall room
        assert budget.kept_room() == float("inf")      # no keep: children bounded only by the hard deadline
        kept = [100.0]
        with budget.keep_wall(lambda: kept[0]):
            assert budget.now() < float("inf") and 299.0 < budget.kept_room() <= 300.0
            kept[0] = 1e6                              # the need grew (a slower host measured): re-evaluated
            c.keep_at = (-float("inf"), 0.0)
            assert budget.now() == float("inf") and budget.Deadline(10).passed()
            assert not c.ceiling_hit                   # the run has not failed
        assert budget.now() < float("inf") and budget.kept_room() == float("inf")
    finally:
        budget.set_mode("time")


def test_wall_rate_is_measured_once_its_sample_is_as_large_as_its_use():
    try:
        c = budget.set_mode("work", rates={"x": 1.0, "poll": 0.0})
        m = budget.mark()
        assert budget.wall_rate(m, min_s=10.0) == 1.0          # nothing counted yet: counted = wall
        c.charge("x", 5.0)
        assert budget.wall_rate(m, min_s=10.0) == 1.0          # 5 counted s cannot predict 10
        c.charge("x", 5.0)
        w0 = c.wall()
        r = budget.wall_rate(m, min_s=10.0)
        w1 = c.wall()
        assert (w0 - m[0]) / 10.0 <= r <= (w1 - m[0]) / 10.0    # wall per counted second since the mark
        budget.set_mode("time")
        assert budget.wall_rate(min_s=0.0) == 1.0
    finally:
        budget.set_mode("time")
