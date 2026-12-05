# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A stage run that falls back delivers the default flow's own result: the same command without stage settings, run
afresh (haslam.joint.cli)."""
from haslam.joint import cli


def test_default_argv_drops_stage_settings_and_redirects_output():
    argv = ["run", "in.kicad_pcb", "out.kicad_pcb", "--seed", "1", "--time", "900", "--max-iters", "0", "--no-modules",
            "--report", "rep.json", "--workdir", "work", "--keep", "--set", "stage_modules=/m", "--set",
            "stage_feed_copper=1", "--set", "power_pull=i2r", "--set", "connector_edge=1"]
    got = cli.default_argv(argv, "out.kicad_pcb", "o.default.kicad_pcb", "o.default.report.json", "work/default_flow")
    assert got == ["run", "in.kicad_pcb", "o.default.kicad_pcb", "--seed", "1", "--time", "900", "--max-iters", "0",
                   "--no-modules", "--set", "connector_edge=1", "--report", "o.default.report.json", "--workdir",
                   "work/default_flow", "--keep"]
    assert cli.default_argv(["run", "a", "b"], "elsewhere", "x", "y", "z") is None


def test_the_default_flow_is_delivered_only_when_kicad_finds_it_cleaner():
    """Any open net or error of the held board counts, on whatever net (an open net the default flow routes is the
    hold's failure); a held board no worse than the default flow's stays."""
    held = dict(unconnected=1, errors=0)
    assert cli.cleaner(dict(unconnected=0, errors=0), held)                  # canhat: one net left open by the hold
    assert cli.cleaner(dict(unconnected=0, errors=0), dict(unconnected=0, errors=1))   # an edge-clearance error
    assert not cli.cleaner(dict(unconnected=1, errors=0), held)              # the default flow is no cleaner
    assert not cli.cleaner(dict(unconnected=3, errors=0), held)              # nor worse: the held board stays
    assert not cli.cleaner(dict(error="KiCad did not run"), held)
