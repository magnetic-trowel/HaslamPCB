# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A saturated placement must leave time to write and route the selected stage."""
import math
import subprocess
from types import SimpleNamespace

import pytest

from haslam import budget
from haslam.board import pcbnew_io
from haslam.joint.stages import _placement_window


@ pytest.fixture
def clock(monkeypatch):
    clock = budget.Clock(mode="work")
    clock.hard = None
    clock.ceiling = 408
    clock.elapsed = 0
    monkeypatch.setattr(clock, "wall", lambda: clock.elapsed)
    monkeypatch.setattr(budget, "_clock", clock)
    monkeypatch.setenv("HASLAM_KICAD_PYTHON", "configured-python")
    pcbnew_io.kicad_python.cache_clear()
    yield clock
    pcbnew_io.kicad_python.cache_clear()


def test_nested_wall_window_restores_room_for_stage_and_preserves_finish(clock):
    report = {}
    with budget.keep_wall(lambda: 241.7):
        with _placement_window(report, 38.1, {"budget_s":127}):
            assert budget.kept_room() == pytest.approx((408 - 241.7) * .3)
            clock.elapsed = 51
            assert math.isinf(budget.now())
        assert math.isfinite(budget.now())
        assert budget.kept_room() == pytest.approx(408 - 241.7 - 51)
    assert report["placement_windows"][0]["placement_wall_s"] == pytest.approx(49.89)
    assert not clock.keeps


def test_no_stage_or_no_ceiling_does_not_reserve_time(clock):
    with _placement_window(None, 38.1, {"budget_s":127}):
        assert not clock.keeps
    clock.ceiling = None
    with _placement_window({}, 38.1, {"budget_s":127}):
        assert not clock.keeps


def test_expired_stage_does_not_misdiagnose_a_missing_runtime(clock, monkeypatch):
    calls = []
    def probe(*args, **kwargs):
        calls.append(args)
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(pcbnew_io.proc, "run", probe)
    clock.elapsed = 203.91
    with budget.keep_wall(lambda: 241.7):
        with pytest.raises(pcbnew_io.PcbnewError, match="no wall time"):
            pcbnew_io.kicad_python()
    assert not calls
    assert pcbnew_io.kicad_python() == ("configured-python",)
    assert len(calls) == 1


def test_probe_timeout_is_distinct_from_an_import_failure(clock, monkeypatch):
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("probe", .01)
    monkeypatch.setattr(pcbnew_io.proc, "run", timeout)
    with pytest.raises(pcbnew_io.PcbnewError, match="probe timed out"):
        pcbnew_io.kicad_python()
    monkeypatch.setattr(pcbnew_io.proc, "run", lambda *a, **kw: SimpleNamespace(returncode=1))
    with pytest.raises(pcbnew_io.PcbnewError, match="no Python with pcbnew"):
        pcbnew_io.kicad_python()


def test_drc_reports_effective_subprocess_timeout(clock, tmp_path, monkeypatch):
    from haslam.route import drc
    monkeypatch.setattr(drc, "kicad_cli", lambda: "cli")
    monkeypatch.setattr(pcbnew_io, "zone_layers", lambda board: 0)
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("cli", .125)
    monkeypatch.setattr(drc.proc, "run", timeout)
    with pytest.raises(drc.DrcError, match="after 0.125s"):
        drc._run(tmp_path/"x.kicad_pcb",tmp_path/"x.json",335.,False,1.)
