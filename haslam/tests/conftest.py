# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test isolation for haslam's process-wide state. Every test runs haslam.excite.quantity in strict mode: a value its
type forbids raises where it is made, instead of being marked invalid as in production. A test of the production mode
removes HASLAM_QUANTITY_STRICT itself."""
import pytest


@pytest.fixture(autouse=True)
def _fresh_budget_clock():
    """Each test ends with haslam.budget's process clock dropped. A test that runs a CLI in-process (haslam.cli place
    --time 45) leaves that run's hard deadline (budget.start_run: HARD_FACTOR x its budget from its start) on the
    shared clock; a pcbnew call minutes later in another test then got a timeout of 0.01 s."""
    yield
    from haslam import budget
    budget._clock = None


@pytest.fixture(autouse=True)
def _no_run_settings(monkeypatch):
    """Each test starts and ends without a run's --set settings (haslam.settings, HASLAM_SET): a test that runs a CLI
    in-process exports the run's settings, which every module would read in the tests after it."""
    from haslam import settings
    monkeypatch.delenv(settings.ENV, raising=False)
    yield
    import os
    os.environ.pop(settings.ENV, None)
    settings._NOTICES.clear()


@pytest.fixture(autouse=True)
def _one_joint_start(monkeypatch):
    """A test that runs haslam.joint.cli in-process with stages of its own gets one start: the several starts of a run
    (haslam.joint.starts) are processes that would not see what the test replaced."""
    from haslam.joint import starts
    monkeypatch.setenv(starts.CHILD, "1")


@pytest.fixture(autouse=True)
def _quantity_strict(monkeypatch):
    monkeypatch.setenv("HASLAM_QUANTITY_STRICT", "1")


@pytest.fixture
def work_budget(monkeypatch):
    """Counted-work budgets for the test (HASLAM_BUDGET=work: CP-SAT bounded by its deterministic time on one worker),
    so a time-bounded stage such as haslam.place.legalize ends at the same placement on an idle or a loaded host. In
    wall-clock mode a 30 s legalize could end elsewhere under load (a rotated U1 failed the mask-bridge test once).
    Test files whose assertions depend on where legalize ends use it: pytestmark = pytest.mark.usefixtures(...)."""
    from haslam import budget
    monkeypatch.setenv("HASLAM_BUDGET", "work")
    budget._clock = None
    yield
