# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A stage run that falls back delivers the default flow's own result: the same command without stage settings, run
afresh (haslam.joint.cli)."""
from haslam.joint import cli


def test_failed_control_cannot_deliver_stale_or_partial_files(tmp_path, monkeypatch):
    import subprocess
    from pathlib import Path
    from types import SimpleNamespace as NS

    out = tmp_path / "out.kicad_pcb"
    old = tmp_path / "out.default.kicad_pcb"
    old_report = tmp_path / "out.default.report.json"
    old.write_text("existing board")
    old_report.write_text('{"status":"ok"}')
    a = NS(argv=["run", "in", str(out), "--report=host.json", "--workdir=host"],
           output=str(out), input="in")
    calls = []

    def failed(args, **kw):
        calls.append(args)
        Path(args[args.index("run") + 2]).write_text("incomplete")
        Path(args[args.index("--report") + 1]).write_text('{"status":"error"}')
        return NS(returncode=2, stderr="routing failed")

    monkeypatch.setattr(subprocess, "run", failed)
    result = cli._default_flow(a, out, tmp_path / "work")
    assert not result["ok"] and "routing failed" in result["error"]
    assert "--report=host.json" not in calls[0] and "--workdir=host" not in calls[0]
    assert old.read_text() == "existing board" and old_report.read_text() == '{"status":"ok"}'
    assert set(tmp_path.iterdir()) == {old, old_report}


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


def test_a_default_check_that_cannot_run_falls_back_to_the_default_runs_own_counts(tmp_path, monkeypatch):
    """Past this process's wall deadline the default board's DRC got 0.01 s and failed; a failed check counted as the
    worst board, so an unclean held board was delivered (buildacubesat r12b-s1). The default run's own final counts
    stand in."""
    import json
    import subprocess
    from types import SimpleNamespace as NS
    out = tmp_path / "out.kicad_pcb"

    def fake_run(args, **kw):
        alt = args[args.index("run") + 2]
        rep = args[args.index("--report") + 1]
        open(alt, "w").write("(kicad_pcb)")
        json.dump(dict(final=dict(unconnected=1, errors=1, errors_by_type={"copper_edge_clearance": 1})), open(rep, "w"))
        return NS(returncode=0, stderr="")
    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr(cli, "kicad_check", lambda *a, **k: dict(error="DrcError: DRC timed out after 0.01s"))
    a = NS(argv=["run", "in.kicad_pcb", str(out), "--report", "r.json", "--workdir", "w"], output=str(out),
           input="in.kicad_pcb")
    got = cli._default_flow(a, out, tmp_path / "work")
    assert got["ok"] and got["check"]["unconnected"] == 1 and got["check"]["errors"] == 1
    assert cli.cleaner(got["check"], dict(unconnected=4, errors=1))


def test_the_default_flow_inherits_no_stage_setting_by_environment():
    # haslam.settings passes --set overrides to child processes by environment: the default flow's must drop them too
    run = {"power_pull": 1, "stages.stage_modules": "auto", "stages.stage_soft_out": 1, "loop.reserve": 30.0}
    assert cli.default_settings(run) == {"loop.reserve": 30.0}


def test_elastic_synthesizes_with_this_checkouts_stage_package_by_default(monkeypatch):
    from haslam.elastic import stages
    monkeypatch.delenv("HASLAM_STAGE_SRC", raising=False)
    assert (stages.stage_src() / "haslam" / "src" / "haslam" / "stage" / "menu.py").is_file()


def test_the_run_budget_keeps_the_stage_menus_folder(monkeypatch):
    """run() builds the stage menu (stage_modules=auto), sets stage_modules to the menu's folder, then computes the run's
    budget: that must not put --set stage_modules=auto back, or the stages would read "auto" as a folder."""
    import types
    from haslam import settings as S
    # S.use writes directly to os.environ. Register restoration even when the
    # variable started absent, so the next route still runs power copper.
    monkeypatch.setenv(S.ENV, "{}")
    sets = ["stage_modules=auto", "final_power_copper=0", "final_link_repair=0", "final_heavy_first=0", "second_router="]
    S.use(sets)
    S.use(["stage_modules=/menu/modules/board"])
    a = types.SimpleNamespace(time=900, set=sets, input="in.kicad_pcb")
    assert cli._run_budget(a) == 900.0
    a.set = [*sets[:-1], "second_router=trouting"]     # the second router gets the first route's share of --time again, on top
    from haslam.joint.loop import DEFAULTS
    assert cli._run_budget(a) == 900.0 * (1 + DEFAULTS["route_share"])
    assert S.merge("stages", {}, {})["stage_modules"] == "/menu/modules/board"
