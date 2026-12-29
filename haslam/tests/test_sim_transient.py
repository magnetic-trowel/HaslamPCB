# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Generated cells take all measurements from one complete waveform."""
from types import SimpleNamespace

import pytest

from haslam.sim import ngspice as ng

cases = pytest.mark.parametrize


@cases("text,code", [
    ("", 0),                                      # no completion check
    ("haslam_cell_complete\nsimulation(s) aborted", 0),
    ("haslam_cell_complete\nError: no such vector time", 0),
    ("haslam_cell_complete", 1),
])
def test_peak_from_incomplete_control_is_not_available(tmp_path, monkeypatch, text, code):
    monkeypatch.setenv("HASLAM_SIM_KLU", "0")
    monkeypatch.setattr(ng, "command", lambda: ["ngspice"])
    monkeypatch.setattr(ng.subprocess, "run", lambda *a, **k: SimpleNamespace(
        stdout="vsw_max = 12.0\n" + text + "\n", stderr="", returncode=code))
    r = ng.run("fixture\n" + ng.CELL_TRANSIENT + "\n.end\n", tmp_path, ["vsw_max"])
    assert not r.ok and r.failed == ["vsw_max"] and not r.meas


def test_partial_measurements_cannot_supply_peak_to_loop_budget(tmp_path, monkeypatch):
    monkeypatch.setattr(ng, "command", lambda: ["ngspice"])
    monkeypatch.setattr(ng, "_klu", lambda cmd: False)
    monkeypatch.setattr(ng.subprocess, "run", lambda *a, **k: SimpleNamespace(
        stdout="vsw_max = 12.0\nhaslam_cell_complete\n", stderr="", returncode=0))
    r = ng.run("fixture\n" + ng.CELL_TRANSIENT + "\n.end\n", tmp_path, ["vsw_max", "v_far"])
    assert not r.ok and not r.meas


@cases("supported", [False, True])
def test_solver_requires_positive_detection_and_a_generated_cell(tmp_path, monkeypatch, supported):
    monkeypatch.delenv("HASLAM_SIM_KLU", raising=False)
    monkeypatch.setattr(ng, "command", lambda: [f"synthetic-{supported}"])
    seen = []

    def batch(args, **kw):
        seen.append(args)
        if "input" in kw:
            assert ".option klu" in kw["input"]
            return SimpleNamespace(stdout="No. of Data Rows : 1\n",
                                   stderr="Using KLU" if supported else "Unsupported option klu", returncode=0)
        return SimpleNamespace(stdout="v = 12\nhaslam_cell_complete\n", stderr="", returncode=0)

    monkeypatch.setattr(ng.subprocess, "run", batch)
    custom = "custom\n.tran 1n 1u\n.meas tran v MAX v(a)\n.end\n"
    assert ng.run(custom, tmp_path, ["v"]).ok and len(seen) == 1
    assert (tmp_path / "deck.cir").read_text() == custom
    deck = "fixture\n" + ng.CELL_TRANSIENT + "\n.end\n"
    assert ng.run(deck, tmp_path, ["v"]).ok
    assert (".option klu" in (tmp_path / "deck.cir").read_text()) == supported
    assert ng.run(deck, tmp_path, ["v"]).ok and len(seen) == 4
