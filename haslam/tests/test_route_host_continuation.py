# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import json
from types import SimpleNamespace as NS

from haslam.route import host_close as h


def test_web_reservation_does_not_change_rule_input():
    zones = [dict(uuid="x", clearance=.18)]
    held = h.reserve_web(zones, NS(zones=[NS(uuid="x", min_thickness=.21)]))
    assert held == [dict(uuid="x", clearance=.18, reserved_web=.21)]
    assert "reserved_web" not in zones[0]


def test_continue_only_from_best_remaining_board(tmp_path, monkeypatch):
    parent = tmp_path/"partial"
    parent.mkdir()
    (parent/"before.json").write_text(json.dumps(dict(violations=[], unconnected_items=[
        dict(items=[dict(description=f"Pad 1 [{n}] of R1 on F.Cu")]) for n in ["A", "B"]])))
    def run(src, root, seconds, fixed_trial, reserve):
        assert src == parent/"after/board.kicad_pcb" and not fixed_trial and reserve
        (root/"after.json").write_text('{"violations": [], "unconnected_items": []}')
        return dict(accepted=True, before={"B": 1}, after={})
    monkeypatch.setattr(h, "attempt", run)
    monkeypatch.setattr(h.pcbnew_io, "zone_fills", lambda path: {"zones": []})
    monkeypatch.setattr(h, "preserved", lambda *args: True)
    first = (dict(accepted=True, before={"A": 1, "B": 1}, after={"B": 1}), parent)
    trials = [(dict(accepted=False, after={}), tmp_path/"invalid"), first]
    h.refine_partial(trials, tmp_path/"a", 30)
    row, _ = trials[-1]
    assert row["accepted"] and row["intermediate"] == {"B": 1}
    assert row["before"] == first[0]["before"]
    h.refine_partial(trials, tmp_path/"b", 30)
    assert len(trials) == 3
    trials = [first]
    monkeypatch.setattr(h, "lost_core", lambda *args: {"a": .001})
    h.refine_partial(trials, tmp_path/"c", 30)
    assert not trials[-1][0]["accepted"] and first[0]["accepted"]


def test_failed_continuation_retains_checked_parent(tmp_path, monkeypatch):
    def unavailable(*args, **kwargs):
        raise RuntimeError("timeout")
    monkeypatch.setattr(h, "attempt", unavailable)
    trials = [(dict(accepted=True, after={"A": 1}), tmp_path)]
    h.refine_partial(trials, tmp_path/"more", 1)
    assert "timeout" in trials[-1][0]["reason"]
    assert trials[0][0]["accepted"]


def test_first_access_retry_uses_failed_paths_only_and_skips_closed_hosts(tmp_path, monkeypatch):
    def check(src, root, seconds, reserve, difficult):
        assert reserve and difficult == ["V"]
        return dict(accepted=True, after={})
    monkeypatch.setattr(h, "attempt", check)
    initial = dict(accepted=False, before={"G": 2, "V": 1},
                   routing={"V": ["no route"], "G": ["joined"]})
    trials = [(initial, tmp_path)]
    h.retry_constrained(trials, tmp_path/"board", tmp_path/"guard", 1)
    assert trials[-1][0]["accepted"]
    h.retry_constrained(trials, tmp_path/"board", tmp_path/"guard2", 1)
    assert len(trials) == 2
