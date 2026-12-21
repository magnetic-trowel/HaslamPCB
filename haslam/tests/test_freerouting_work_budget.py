# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.route.freerouting under counted budgets: a build with autorouter.max_work gets the budget as its
own work budget (a counted stop) and the optimizer a pass cap; a run is charged by the work units it
logs (only when the build takes the budget), its start-up and its optimizer passes; an older build keeps the pass cap."""
from pathlib import Path

import pytest

from haslam import budget
from haslam.route import freerouting as F

DSN = "(pcb t (network (net A (pins U1-1 U2-1)) (net B (pins U1-2 U2-2 U3-1))))\n"
LOG = "\n".join([
    "2026-11-11 19:00:00.000 INFO   [j] Auto-routing stage started on board 'h' with baseline score 1.00 for 3 unrouted items.",
    "2026-11-11 19:00:01.000 INFO   [j] Auto-routing pass #1: 9000 search steps and 12000 work units so far in the pass loop.",
    "2026-11-11 19:00:01.001 INFO   [j] Auto-routing pass #1 on board 'h' was completed in 1.00 seconds with score 5.0 (1 unrouted and 0 violations), using 1 CPU seconds and the job allocated 0.10 GB of memory so far.",
    "2026-11-11 19:00:02.000 INFO   [j] Auto-routing pass #2: 15000 search steps and 20000 work units so far in the pass loop.",
    "2026-11-11 19:00:02.001 INFO   [j] Auto-routing pass #2 on board 'h' was completed in 1.00 seconds with score 6.0 (1 unrouted and 0 violations), using 2 CPU seconds and the job allocated 0.20 GB of memory so far.",
])


@pytest.fixture
def fake(monkeypatch, tmp_path):
    calls = []

    def _route(dsn, ses, workdir, **kw):
        calls.append(kw)
        return F.Run(rc=0, ses=None, log=LOG, seconds=2.0, report={})
    monkeypatch.setattr(F, "_route", _route)
    d = tmp_path / "board.dsn"
    d.write_text(DSN)
    return calls, d


def test_work_mode_hands_freerouting_its_work_budget_and_charges_what_it_logged(fake, monkeypatch):
    calls, dsn = fake
    monkeypatch.setattr(F, "has_work_budget", lambda cmd=None: True)
    monkeypatch.setattr(F, "takes_setting", lambda name, cmd=None: False)
    c = budget.set_mode("work", rates={"poll": 0.0})
    F.route(dsn, dsn.with_suffix(".ses"), dsn.parent, budget_s=100.0)
    s = calls[0]["settings"]
    r = c.rates
    g = F.work_scale(5)                                  # the board has 5 pins
    want = int((100.0 - r["fr_run"] - r["fr_dsn_kb"] * dsn.stat().st_size / 1e3) / (r["fr_work"] * g))
    assert s["autorouter.max_work"] == str(want)
    # a pass's weights in this board's search steps: FR_PASS_S per pin over the step's nominal seconds
    assert float(s["autorouter.work_pass_weight"]) == pytest.approx(F.FR_PASS_S / (r["fr_work"] * g), rel=1e-5)
    assert float(s["autorouter.work_unrouted_weight"]) == pytest.approx(F.FR_UNROUTED_S / (r["fr_work"] * g), rel=1e-5)
    assert s["optimizer.max_passes"] == str(F.FR_OPT_MAX_PASSES)
    assert "autorouter.work_fill_weight" not in s       # a build without the setting does not get it
    assert calls[0]["passes"] == 0                       # no pass cap: the work budget binds
    assert c.units["fr_work"] == pytest.approx(20000 * g) and c.units["fr_run"] == 1 and "fr_pass_pin2" not in c.units
    budget.set_mode("time")


@pytest.mark.parametrize("bad", [float("inf"), float("-inf"), float("nan")])
def test_a_budget_from_the_infinite_clock_is_no_time_not_endless_time(fake, monkeypatch, bad):
    calls, dsn = fake
    monkeypatch.setattr(F, "has_work_budget", lambda cmd=None: True)
    monkeypatch.setattr(F, "takes_setting", lambda name, cmd=None: False)
    budget.set_mode("work", rates={"poll": 0.0})
    F.route(dsn, dsn.with_suffix(".ses"), dsn.parent, budget_s=bad)
    assert calls[0]["settings"]["autorouter.max_work"] == "1"
    assert calls[0]["budget_s"] == budget.STAGE_WALL_FLOOR
    budget.set_mode("time")


def test_a_stage_started_while_the_clock_is_infinite_gets_its_own_budget_once_it_runs():
    c = budget.set_mode("work", rates={"poll": 0.0})
    budget.set_ceiling(100.0)
    need = [2000.0]
    try:
        with budget.keep_wall(lambda: need[0]):
            assert budget.now() == float("inf")
            t0 = budget.start()
            assert t0 == c.spent
            need[0] = 0.0                                # the need fell (a faster host): the clock runs again
            c.keep_at = (float("-inf"), 0.0)
            assert 60.0 - (budget.now() - t0) == pytest.approx(60.0)
    finally:
        budget.set_mode("time")


def test_an_older_build_keeps_the_pass_cap(fake, monkeypatch):
    calls, dsn = fake
    monkeypatch.setattr(F, "has_work_budget", lambda cmd=None: False)
    c = budget.set_mode("work", rates={"poll": 0.0})
    F.route(dsn, dsn.with_suffix(".ses"), dsn.parent, budget_s=100.0)
    assert "autorouter.max_work" not in calls[0]["settings"]
    assert calls[0]["passes"] >= 1
    # charged as an old build even if it logs work units (HASLAM_FR_WORK_BUDGET=0 on a new build must
    # leave every count as d137fd1 gives it)
    assert c.units["fr_pass_pin2"] > 0 and "fr_work" not in c.units
    budget.set_mode("time")


def test_time_mode_only_counts(fake, monkeypatch):
    calls, dsn = fake
    monkeypatch.setattr(F, "has_work_budget", lambda cmd=None: True)
    c = budget.set_mode("time")
    F.route(dsn, dsn.with_suffix(".ses"), dsn.parent, budget_s=100.0)
    assert "autorouter.max_work" not in (calls[0]["settings"] or {})
    assert c.units["fr_work"] == pytest.approx(20000 * F.work_scale(5))


def test_work_scale_grows_with_the_board():
    assert F.work_scale(F.FR_SCALE_REF_PINS) == pytest.approx(1.0)
    assert F.work_scale(148) < 0.25 < 2.0 < F.work_scale(821) < F.work_scale(1184)
    assert F.work_scale(1) == F.FR_SCALE_MIN and F.work_scale(10 ** 6) == F.FR_SCALE_MAX


def test_a_job_with_several_pass_loops_is_charged_for_all():
    # 9cf145d counted each pass loop (the fallbacks) from zero; abefc74 counts the job
    assert F.job_work(["100", "250", "40", "90"]) == 340
    assert F.job_work(["100", "250", "340"]) == 340


OPT_LOG = LOG + "\n" + "\n".join([
    "2026-11-11 19:00:03.000 INFO   [j] Optimization stage started on board 'h'. Baseline router score: 6.00, optimizer score: 1.00, incomplete connections: 1, clearance violations: 0.",
    "2026-11-11 19:00:04.000 INFO   [j] Optimizer pass #1 on board 'h' was completed in 1.00 seconds with the score of 7.0.",
    "2026-11-11 19:00:04.001 INFO   [j] Optimizer work after pass #1: 26000 work units so far in the job.",
])


def _opt_run(monkeypatch, tmp_path, log):
    calls = []

    def _route(dsn, ses, workdir, **kw):
        calls.append(kw)
        return F.Run(rc=0, ses=None, log=log, seconds=3.0, report={})
    monkeypatch.setattr(F, "_route", _route)
    d = tmp_path / "board.dsn"
    d.write_text(DSN)
    monkeypatch.setattr(F, "has_work_budget", lambda cmd=None: True)
    # a build without tree metering (work units are pins-scaled steps): not whatever build this host has pinned
    monkeypatch.setattr(F, "takes_setting", lambda name, cmd=None: name != "work_tree_weight")
    c = budget.set_mode("work", rates={"poll": 0.0})
    F.route(d, d.with_suffix(".ses"), d.parent, budget_s=100.0)
    budget.set_mode("time")
    return c


def test_a_build_that_counts_its_optimizer_is_charged_its_work_once(monkeypatch, tmp_path):
    # the optimizer's work is in the job's last count: no optimizer passes on top of it
    monkeypatch.setattr(F, "counts_optimizer_work", lambda cmd=None: True)
    c = _opt_run(monkeypatch, tmp_path, OPT_LOG)
    assert c.units["fr_work"] == pytest.approx(26000 * F.work_scale(5))
    assert "fr_opt_pass_pin2" not in c.units


def test_a_build_that_does_not_count_its_optimizer_is_charged_its_passes(monkeypatch, tmp_path):
    monkeypatch.setattr(F, "counts_optimizer_work", lambda cmd=None: False)
    log = OPT_LOG.rsplit("\n", 1)[0]          # such a build logs no optimizer work
    c = _opt_run(monkeypatch, tmp_path, log)
    assert c.units["fr_work"] == pytest.approx(20000 * F.work_scale(5))
    assert c.units["fr_opt_pass_pin2"] == 25        # one "Optimizer pass #" line x 5 pins^2


def test_the_optimizer_work_line_is_read_as_the_jobs_count():
    assert F.job_work(F._WORK_LINE.findall(OPT_LOG)) == 26000


def test_counts_optimizer_work_reads_the_jar(tmp_path):
    import zipfile
    new, old = tmp_path / "new.jar", tmp_path / "old.jar"
    with zipfile.ZipFile(new, "w") as z:
        z.writestr("app/freerouting/autoroute/pipeline/BatchOptimizer.class", b"..Optimizer work after pass #%d..")
    with zipfile.ZipFile(old, "w") as z:
        z.writestr("app/freerouting/autoroute/pipeline/BatchOptimizer.class", b"..Optimizer pass #%d..")
    assert F.counts_optimizer_work(["java", "-jar", str(new)])
    assert not F.counts_optimizer_work(["java", "-jar", str(old)])


def test_a_build_that_prices_fills_and_optimizer_steps_gets_their_weights(fake, monkeypatch):
    calls, dsn = fake
    monkeypatch.setattr(F, "has_work_budget", lambda cmd=None: True)
    monkeypatch.setattr(F, "takes_setting", lambda name, cmd=None: name != "work_tree_weight")
    c = budget.set_mode("work", rates={"poll": 0.0})
    F.route(dsn, dsn.with_suffix(".ses"), dsn.parent, budget_s=100.0)
    s = calls[0]["settings"]
    step = c.rates["fr_work"] * F.work_scale(5)
    assert float(s["autorouter.work_fill_weight"]) == pytest.approx(F.FR_FILL_S / step, rel=1e-5)
    assert float(s["autorouter.work_optimizer_step_weight"]) == F.FR_OPT_STEP
    budget.set_mode("time")


def test_an_optimizer_stopped_by_the_work_budget_says_so():
    log = "x INFO [j] Stopping the optimizer before pass #2: the job's work budget is spent (9 of 8 work units)."
    assert F._optimizer_stop(log) == "work_budget"
    assert F._optimizer_stop("x INFO [j] Skipping optimization stage: the job's work budget is spent (9 of 8).") == "skipped"


def test_work_mode_job_timeout_is_this_calls_wall_limit_not_the_runs_ceiling(fake, monkeypatch):
    # socket7 (2026-11-18): a 900 s run's Freerouting got the job timeout up to the run's 3,600 s
    # ceiling, and its failed counted stop used 2,600 s of it
    calls, dsn = fake
    monkeypatch.setattr(F, "has_work_budget", lambda cmd=None: True)
    monkeypatch.setattr(F, "takes_setting", lambda name, cmd=None: False)
    c = budget.set_mode("work", rates={"poll": 0.0})
    budget.set_ceiling(900.0)
    F.route(dsn, dsn.with_suffix(".ses"), dsn.parent, budget_s=100.0)
    assert calls[0]["budget_s"] == pytest.approx(budget.CEILING_FACTOR * 100.0)
    assert "wall_stops" not in c.report()
    F.route(dsn, dsn.with_suffix(".ses"), dsn.parent, budget_s=10.0)
    assert calls[1]["budget_s"] == budget.STAGE_WALL_FLOOR
    budget.set_mode("time")


def test_a_run_stopped_at_its_wall_limit_is_reported(monkeypatch, tmp_path):
    def _route(dsn, ses, workdir, **kw):
        return F.Run(rc=0, ses=None, log=LOG, seconds=400.0, report={"final_state": "TIMED_OUT"})
    monkeypatch.setattr(F, "_route", _route)
    monkeypatch.setattr(F, "has_work_budget", lambda cmd=None: True)
    monkeypatch.setattr(F, "takes_setting", lambda name, cmd=None: False)
    d = tmp_path / "board.dsn"
    d.write_text(DSN)
    c = budget.set_mode("work", rates={"poll": 0.0})
    run = F.route(d, d.with_suffix(".ses"), tmp_path, budget_s=100.0)
    assert run.report["wall_stop"] is True
    assert c.report()["wall_stops"] == {"freerouting": 1}
    budget.set_mode("time")


def test_autorouter_stop_reads_the_work_budget_stop():
    assert F._autorouter_stop("Stopping the auto-router before pass #3: its work budget is spent (5 of 4 "
                              "work units).", "COMPLETED") == "WORK_BUDGET"
    assert F._autorouter_stop("Stopping the auto-router in pass #1: its work budget is spent (5 of 4 "
                              "work units).", "COMPLETED") == "WORK_BUDGET"
    assert F._autorouter_stop("", "COMPLETED") == "COMPLETED"


@pytest.mark.parametrize("mode,expect", [("work", 54.0), ("time", 14.0)])
def test_a_slot_wait_shortens_freerouting_only_in_time_mode(monkeypatch, tmp_path, mode, expect):
    """A wait for a host-wide Freerouting slot is wall time: in work mode it must not shorten Freerouting's run
    (a loaded host otherwise gave one of two identical counted-work runs a 5 s router), in time mode it is part
    of the caller's budget."""
    class Slot:
        def __init__(self, timeout=None):
            self.waited, self.gave_up, self.f = 40.0, False, None

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass
    seen = {}

    def argv(dsn, ses, user, result, job_s, passes, settings):
        seen["job_s"] = job_s
        raise RuntimeError("stop here")
    monkeypatch.setattr(F, "_Slot", Slot)
    monkeypatch.setattr(F, "_argv", argv)
    monkeypatch.setattr(F, "fork_settings", lambda dsn, s: dict(s or {}))
    budget.set_mode(mode, rates={"poll": 0.0})
    try:
        d = tmp_path / "board.dsn"
        d.write_text(DSN)
        with pytest.raises(RuntimeError):
            F._route(d, tmp_path / "board.ses", tmp_path, budget_s=60.0, margin_s=6.0)
    finally:
        budget.set_mode("time")
    assert seen["job_s"] == expect


CUT_LOG = "\n".join([
    "2026-12-18 11:50:28.764 INFO   [j] Auto-routing stage started on board 'h' with baseline score 1.28 for 3634 unrouted items.",
    "2026-12-18 11:57:39.812 INFO   [j] Auto-routing pass #1: 66203620 search steps and 66203620 work units so far in the job, 0 pour fill work in the pass loop.",
    "2026-12-18 11:57:39.900 INFO   [j] Stopping the auto-router in pass #1: its work budget is spent (66203620 of 66000000 work units).",
    "2026-12-18 11:57:40.082 INFO   [j] Auto-routing stage completed with timeout: started with 3634 unrouted nets, completed in 431.73 seconds, final score: 4.76 (3615 unrouted and 4 violations), using 383.53 total CPU seconds, 155.74 GB total allocated, and 3229.2 MB peak heap usage.",
])


def test_phases_read_where_a_run_stopped_and_what_it_left():
    ph = F.phases(CUT_LOG, 440.0)
    assert ph["route_passes"] == 0 and ph["unrouted0"] == 3634
    assert ph["unrouted_end"] == 3615 and ph["stopped_in_pass"] == 1
    whole = F.phases(LOG, 2.0)                          # two passes finished, no work-budget stop in a pass
    assert whole["route_passes"] == 2 and whole["stopped_in_pass"] is None and whole["unrouted_end"] is None


def test_a_run_cut_in_its_first_pass_is_not_reported_as_a_clean_completion():
    rep = dict(F._summary({"final_state": "COMPLETED",
                           "board_statistics": {"connections": {"maximum_count": 3641, "incomplete_count": 3615}}},
                          CUT_LOG), phases=F.phases(CUT_LOG, 440.0))
    assert rep["final_state"] == "COMPLETED" and rep["autorouter_stop"] == "WORK_BUDGET"
    assert rep["incomplete"] == 3615 and rep["connections"] == 3641
    assert F.first_pass_cut(rep)
    assert F.stop_text(rep) == "stop=WORK_BUDGET passes=0 (its work budget ran out inside pass 1: 3615 of 3634 unrouted)"


def test_a_run_that_finished_passes_is_not_a_first_pass_cut():
    rep = dict(F._summary({"final_state": "COMPLETED"}, LOG), phases=F.phases(LOG, 2.0))
    assert not F.first_pass_cut(rep)
    assert F.stop_text(rep) == "stop=COMPLETED passes=2"
    # a clock stop before the first pass finished is a cut too; without a report, nothing is claimed
    timed = dict(autorouter_stop="TIMED_OUT", phases=dict(route_passes=0, unrouted0=10, unrouted_end=9))
    assert F.first_pass_cut(timed) and "its time ran out inside pass 1: 9 of 10" in F.stop_text(timed)
    assert not F.first_pass_cut({}) and not F.first_pass_cut(None)


def test_a_build_that_meters_tree_work_prices_it_and_keeps_the_level(fake, monkeypatch):
    """A build with work_tree_weight: a work unit is FR_STEP_SHARE_TREE of a step's pins-scaled seconds, a tree
    node costs FR_TREE_S on any board, and an optimizer step keeps its seconds; the budget in seconds, the
    pass terms and the fills keep theirs, and the run is charged at the same unit."""
    calls, dsn = fake
    monkeypatch.setattr(F, "has_work_budget", lambda cmd=None: True)
    monkeypatch.setattr(F, "takes_setting", lambda name, cmd=None: True)
    c = budget.set_mode("work", rates={"poll": 0.0})
    F.route(dsn, dsn.with_suffix(".ses"), dsn.parent, budget_s=100.0)
    s = calls[0]["settings"]
    r = c.rates
    unit = r["fr_work"] * F.work_scale(5) * F.FR_STEP_SHARE_TREE        # a work unit's nominal seconds
    want = int((100.0 - r["fr_run"] - r["fr_dsn_kb"] * dsn.stat().st_size / 1e3) / unit)
    assert s["autorouter.max_work"] == str(want)
    assert float(s["autorouter.work_tree_weight"]) == pytest.approx(F.FR_TREE_S / unit, rel=1e-5)
    assert float(s["autorouter.work_pass_weight"]) == pytest.approx(F.FR_PASS_S / unit, rel=1e-5)
    assert float(s["autorouter.work_fill_weight"]) == pytest.approx(F.FR_FILL_S / unit, rel=1e-5)
    assert float(s["autorouter.work_optimizer_step_weight"]) == pytest.approx(F.FR_OPT_STEP / F.FR_STEP_SHARE_TREE,
                                                                              rel=1e-5)
    # charged at the same unit: 20000 logged units cost 20000 x unit seconds
    assert c.units["fr_work"] * r["fr_work"] == pytest.approx(20000 * unit)
    budget.set_mode("time")


def test_tree_work_is_priced_from_the_fit():
    """The fit's step share and tree price (2026-12-18): a share of a step's rate, a positive price per node."""
    assert 0 < F.FR_STEP_SHARE_TREE < 1 and F.FR_TREE_S > 0
    assert F.unit_scale(430, True) == pytest.approx(F.FR_STEP_SHARE_TREE * F.work_scale(430))
    assert F.unit_scale(430) == F.work_scale(430)
