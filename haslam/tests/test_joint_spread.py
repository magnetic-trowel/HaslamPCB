# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
from types import SimpleNamespace

import pytest

from haslam.joint.stages import HaslamStages
from haslam.route import drc
from haslam.stage import integrate


def report(net, pad):
    return dict(unconnected_items=[dict(items=[dict(description=f"via [{net}]")])],
                violations=[dict(type="starved_thermal", severity="error",
                                 items=[dict(uuid=pad, description="pad [GND]", pos=dict(x=1, y=2))])])


@ pytest.mark.parametrize("case", ["safe", "opens", "thermal", "failure", "reduced"])
def test_spread_checks_whole_host_and_publishes_only_verified_copper(tmp_path, monkeypatch, case):
    board = tmp_path / "input.kicad_pcb"
    board.write_text("routed")
    board.with_suffix(".kicad_dru").write_text("rules")
    s = SimpleNamespace(input=board, _stage_mods=[], _stage_cells={"held"}, stage_report={}, log=print)
    before = report("VIN", "P")
    def add(src, dst, modules, cells, extra):
        assert cells == {"held"} and Path(src).read_text() == "routed"
        text = "combined" if extra else "module"
        if case == "reduced" and len(extra) == 1:
            assert extra[0][0] == "A"
            text = "reduced"
        Path(dst).write_text(text)
        return 1 + len(extra)

    def check(path, out):
        path = Path(path)
        assert path.with_suffix(".kicad_dru").read_text() == "rules"
        if path == board:
            return before
        if case == "failure":
            raise drc.DrcError("timeout")
        if case == "thermal":
            return report("VIN", "Q")  # replaces one faulty pad with a different one
        if case in {"opens", "reduced"} and path.read_text() == "combined":
            return report("GND", "P")  # same total opens, different net
        return report("VIN", "P")

    monkeypatch.setattr(integrate, "add_soft", add)
    monkeypatch.setattr(drc, "run", check)
    feeds = [("A", "F.Cu", [[(0, 0), (2, 0), (2, 2)]])]
    if case == "reduced":
        feeds.append(("B", "B.Cu", [[(0, 0), (4, 0), (4, 4)]]))
    count, checked = HaslamStages._stage_spread(s, board, tmp_path, feeds)
    assert checked == before
    assert count == {"safe": 2, "opens": 1, "reduced": 2}.get(case, 0)
    expected = "reduced" if case == "reduced" else ["routed", "module", "combined"][count]
    assert board.read_text() == expected
    trials = s.stage_report["spread_trials"]
    assert len(trials) == (2 if case in {"opens", "thermal", "reduced"} else 1)
    if case == "opens":
        assert trials[0]["nets_more_open"] == ["GND"] and trials[1]["kept"]
    if case == "failure":
        assert "timeout" in trials[0]["error"]
