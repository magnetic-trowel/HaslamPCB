# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A bad host join must neither poison the entire batch nor bypass verification."""
import json
import shutil

import critical_fixtures as F
from haslam.board.kicad_file import load
from haslam.route import critical_write as W, host_close as H, join_salvage as S


def _report(*opens, errors=()):
    return dict(unconnected_items=[dict(items=[dict(description=f"Pad 1 [{n}] of C1 on F.Cu")])
                                   for n in opens], violations=list(errors))


def _thermal():
    return dict(severity="error", type="starved_thermal",
                description="Thermal relief connection to zone incomplete (layer B.Cu; 1 spoke)",
                items=[dict(description="PTH pad 1 [GND] of C1", uuid="pad", pos=dict(x=107, y=102))])


def _fills(x=105):
    ring = [(x, 100), (109, 100), (109, 101), (x, 101)]
    return [dict(name="haslam-pst:rail", uuid="pour", net="GND", layers={"F.Cu": [[ring]]})]


def _batch(tmp_path):
    src = F.write_board(tmp_path)
    dst = tmp_path / "candidate.kicad_pcb"
    rows = [("VIN", "F.Cu", 105), ("VIN", "B.Cu", 109), ("GND", "B.Cu", 108), ("+3V3", "F.Cu", 107)]
    ids = [W.new_uuid() for _ in rows]
    W.append_items(src, dst, tracks=[(n, layer, .2, (x, 101), (x, 103), uid, False)
                                     for (n, layer, x), uid in zip(rows, ids)])
    return src, dst, ids


def test_recovers_after_two_distinct_conflicts(tmp_path, monkeypatch):
    src, dst, ids = _batch(tmp_path)
    original = src.read_bytes()
    calls = []
    def check(path, report, *, cache):
        assert not cache
        calls.append([t.uuid for t in load(path).tracks if t.uuid in ids])
        if len(calls) == 1:
            return _report("VIN", errors=[_thermal()])
        return _report("VIN", "GND")

    monkeypatch.setattr(S.drc, "run", check)
    monkeypatch.setattr(S.pcbnew_io, "zone_fills", lambda p: {"zones": _fills(105.1 if p == dst else 105)})
    history = []
    got = S.recover(src, dst, _report("VIN", "GND", "+3V3"), _report(errors=[_thermal()]),
                    _fills(), ids, tmp_path, history)
    assert got == _report("VIN", "GND")
    assert [row["removed_net"] for row in history] == ["VIN", "GND"]
    assert history[-1]["accepted"]
    assert [set(items) for items in calls] == [set(ids[2:]), {ids[-1]}]
    assert [t.uuid for t in load(dst).tracks if t.uuid in ids] == [ids[-1]]
    assert src.read_bytes() == original


def test_rollback_budget_and_hazard_gate(tmp_path, monkeypatch):
    src, dst, ids = _batch(tmp_path)
    original = dst.read_bytes()
    before = _report("VIN", "GND", "+3V3")
    after = _report(errors=[dict(severity="error", type="clearance", items=[dict(uuid=ids[-1])])])
    monkeypatch.setattr(S.drc, "run", lambda *a, **kw: _report("+3V3", errors=[_thermal()]))
    monkeypatch.setattr(S.pcbnew_io, "zone_fills", lambda p: {"zones": _fills()})
    history = []
    assert S.recover(src, dst, before, after, _fills(), ids, tmp_path, history, limit=1) is None
    assert len(history) == 1 and history[0]["removed_net"] == "+3V3"
    assert dst.read_bytes() == original


def test_no_recovery_of_ripped_unknown_or_locked_items(tmp_path):
    src, dst, ids = _batch(tmp_path)
    nets = {"GND", "VIN", "+3V3"}
    assert not S._groups(load(src), load(dst), set(ids[:-1]), nets)
    assert not S._groups(load(src), load(dst), set(ids), nets - {"GND"})
    W.edit(dst, dst, lock=[ids[0]])
    assert not S._groups(load(src), load(dst), set(ids), nets)
    W.append_items(src, src, tracks=[("VIN", "F.Cu", .2, (106, 104), (107, 104), W.new_uuid(), False)])
    W.edit(dst, dst, unlock=[ids[0]])
    assert not S._groups(load(src), load(dst), set(ids), nets)


def test_fixed_attempt_reports_the_subset_only(tmp_path, monkeypatch):
    src, dst, ids = _batch(tmp_path)
    wd = tmp_path / "trial"
    before = _report("VIN", "GND", "+3V3")
    rejected = _report(errors=[_thermal()])
    accepted = _report("GND")
    replies = iter([before, rejected, accepted])

    def check(path, report, *, cache):
        assert not cache
        result = next(replies)
        report.write_text(json.dumps(result))
        return result

    def close(base, info, plan, zones, candidate, **kw):
        shutil.copy2(dst, candidate)
        return dict(nets={"GND": ["joined"]}, joined=3, added=ids)

    monkeypatch.setattr(H.drc, "run", check)
    monkeypatch.setattr(H.pcbnew_io, "zone_fills", lambda p: {"zones": _fills()})
    monkeypatch.setattr(H.pcbnew_io, "export_dsn", lambda *a: {})
    monkeypatch.setattr(H.constraints, "plan", lambda *a: None)
    monkeypatch.setattr(H.lastmile, "close", close)
    result = H.attempt(src, wd, 10)
    assert result["accepted"] and result["after"] == {"GND": 1}
    assert result["routing"]["GND"][-1] == "rolled back: starved_thermal"
    assert json.loads((wd / "rejected.json").read_text()) == rejected
    assert json.loads((wd / "after.json").read_text()) == accepted
