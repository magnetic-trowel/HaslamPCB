# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""`haslam.route.cli lastmile`: the post-route stage alone, as the restart wrapper's final pass calls it."""
import json

from haslam.route import bridge, cli


def test_lastmile_command_passes_board_input_and_options(monkeypatch, capsys, tmp_path):
    seen = {}

    def fake(input_path, board_path, output_path, time_s, seed, workdir, opts):
        seen.update(input=input_path, board=board_path, output=output_path, time=time_s, seed=seed, opts=opts)
        return dict(status="repaired", final=dict(unconnected=0, errors=0))
    monkeypatch.setattr(bridge, "last_mile_only", fake)
    rc = cli.main(["lastmile", "in.kicad_pcb", "best.kicad_pcb", "out.kicad_pcb", "--time", "90", "--seed", "7",
                   "--set", "last_mile_free_first=false", "--report", str(tmp_path / "r.json")])
    assert rc == 0
    assert seen["input"] == "in.kicad_pcb" and seen["board"] == "best.kicad_pcb" and seen["output"] == "out.kicad_pcb"
    from haslam import settings
    # a --set is the run's setting (haslam.settings): the bridge reads it whatever dict reaches it
    assert seen["time"] == 90.0 and seen["seed"] == 7 and settings.overrides("bridge")["last_mile_free_first"] is False
    assert json.loads((tmp_path / "r.json").read_text())["status"] == "repaired"


def test_lastmile_command_fails_cleanly(monkeypatch, capsys):
    def boom(*a, **k):
        raise RuntimeError("no board")
    monkeypatch.setattr(bridge, "last_mile_only", boom)
    assert cli.main(["lastmile", "a", "b", "c"]) == 2
    assert json.loads(capsys.readouterr().out.strip().splitlines()[-1])["status"] == "error"
