# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The first routed board needs a KiCad verdict before the final pass."""
import math

import pytest

from haslam import budget
from haslam.joint.timing import FinalCopper, initial_checks
from haslam.route import drc


@ pytest.fixture
def clock(monkeypatch):
    c = budget.Clock(mode="work")
    c.hard = None
    c.ceiling = 815.6
    c.elapsed = 566.5
    c.spent = 169.2
    monkeypatch.setattr(c, "wall", lambda: c.elapsed)
    monkeypatch.setattr(budget, "_clock", c)
    monkeypatch.setattr(drc, "wall_need_s", lambda board: 9.)
    return c


def test_recorded_route_end_keeps_first_verdict_checkable(clock):
    with budget.keep_wall(FinalCopper(lambda: 243.6)):
        assert budget.kept_room() == pytest.approx(5.5)
        with initial_checks("routed", "spread", 2, following=2):
            assert budget.kept_room() == pytest.approx(18.)
            clock.elapsed += 14.
            assert budget.kept_room() == pytest.approx(4.)
        assert math.isinf(budget.now())
        spent = clock.spent
        for phase in ("evaluate", "checkpoint"):
            with initial_checks("routed", phase, 1):
                assert budget.kept_room() == pytest.approx(9.)
                assert math.isfinite(budget.now())
                clock.elapsed += 6.
            assert math.isinf(budget.now())
        assert clock.spent > spent
    assert not clock.ceiling_hit and not clock.keeps
    assert budget.room() == pytest.approx(223.1)
    assert [e["phase"] for e in clock.events if e["name"] == "initial_check_reserve"] == [
        "spread", "evaluate", "checkpoint"]


def test_keep_from_another_stage_survives_and_exception_restores(clock):
    with budget.keep_wall(lambda: 246.), budget.keep_wall(FinalCopper(lambda: 248.)):
        with pytest.raises(TimeoutError):
            with initial_checks("board", "evaluate", 1):
                assert budget.kept_room() == pytest.approx(3.1)
                raise TimeoutError("external check failed")
        assert budget.kept_room() == pytest.approx(1.1)


def test_new_rate_estimate_cannot_consume_a_running_check(clock):
    reserve = [200.]
    with budget.keep_wall(FinalCopper(lambda: reserve[0])):
        with initial_checks("board", "evaluate", 1):
            clock.elapsed += 2.
            reserve[0] = 300.
            assert budget.kept_room() == pytest.approx(7.)
        assert budget.kept_room() < 0


def test_reserve_includes_measured_rule_cost_and_second_refill(clock):
    clock.ledger["place/kicad-drc"].update(n=4, wall=33.826)
    clock.ledger["route/pcbnew:copper-items"].update(n=1, wall=2.835)
    with budget.keep_wall(FinalCopper(lambda: 243.6)):
        with initial_checks("routed", "evaluate", 1):
            assert budget.kept_room() == pytest.approx((33.826/4 + 2.835)*drc.DRC_NEED_Q)


def test_optional_check_cannot_borrow_last_two_drc_slots(clock):
    clock.elapsed = clock.ceiling - 18.
    with budget.keep_wall(FinalCopper(lambda: 240.)):
        with initial_checks("board", "spread", 2, following=2):
            assert budget.kept_room() <= 0
        with initial_checks("board", "evaluate", 1):
            assert budget.kept_room() == pytest.approx(9.)


def test_real_deadlines_still_expire(clock, monkeypatch):
    monkeypatch.setattr(budget, "wall_left", lambda: 3.)
    with budget.keep_wall(FinalCopper(lambda: 240.)):
        with initial_checks("board", "evaluate", 1):
            assert budget.kept_room() == pytest.approx(3.)
            clock.elapsed = clock.ceiling + .1
            assert math.isinf(budget.now())
            assert clock.ceiling_hit


def test_unrelated_reserves_and_time_mode_are_unchanged(clock):
    for mode, keep in (("time", FinalCopper(lambda: 249.)), ("work", lambda: 249.)):
        clock.mode = mode
        with budget.keep_wall(keep):
            before = budget.kept_room()
            with initial_checks("routed", "evaluate", 1):
                assert budget.kept_room() == before
    assert not clock.events


@ pytest.mark.parametrize("broken", [(), ("R1",)])
def test_joint_loop_checks_before_spending_final_copper_reserve(clock, tmp_path, broken):
    from test_joint_loop import PowerStages, _run

    class Stages(PowerStages):
        def route(self, *args, **kw):
            # Exhaust the ordinary wall at the end of the first route.
            clock.elapsed = clock.ceiling - self.power_copper_need() + 1
            return super().route(*args, **kw)

        def evaluate(self, lay, it):
            assert budget.kept_room() >= 8.
            clock.elapsed += 7.
            return super().evaluate(lay, it)

        def finish(self, lay, output):
            assert budget.kept_room() >= 8.
            return super().finish(lay, output)

        def close_open(self, *args, **kw):
            pytest.fail("no wall available for an optional retry")

    stages = Stages(outcome="none", broken=broken)
    stages.input = tmp_path / "board.kicad_pcb"
    stages.input.write_text("(kicad_pcb)")
    report = _run(stages, max_iters=0)
    assert math.isfinite(report["initial"]["seconds"])
    assert not report.get("interim_write_errors")
    assert bool(report.get("last_mile_skipped")) == bool(broken)
    assert [k[0] for k in stages.calls].count("power_copper") == 1
    assert not clock.keeps
