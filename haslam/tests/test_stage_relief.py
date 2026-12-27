# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
from types import SimpleNamespace

import pytest
from shapely.geometry import box

from haslam.board.model import Zone
from haslam.route import critical_recheck, drc
from haslam.stage import dispatch, relief


def zone(name, priority, net="GND", layer="F.Cu"):
    return Zone(name, name, net, [layer], box(0, 0, 10, 10), priority=priority)


@ pytest.mark.parametrize("fault", [None, "open", "new_pad", "retention", "lost_fill", "changed", "timeout"])
def test_pre_route_spokes_keep_existing_opens_but_never_trade_failures(tmp_path, monkeypatch, fault):
    from haslam.route import thermal_close as thermal

    source, bare, trial = [tmp_path / name for name in ("source", "bare", "trial")]
    for path in (source, bare, trial):
        path.write_text(path.name)
    def error(pad):
        return dict(type="starved_thermal", severity="error", description="layer F.Cu;",
                    items=[dict(uuid="zone", description="Zone [GND]"), dict(uuid=pad, description="Pad 1 [GND]")])
    def report(path, *args, **kwargs):
        assert kwargs["cache"] is False and source.read_text() == "source"
        issues = [error("prior")]
        if Path(path).read_text() == "source":
            issues.append(error("new"))
        if Path(path) == trial:
            if fault == "timeout":
                raise TimeoutError()
            if fault == "changed":
                trial.write_text("stale")
            if fault == "new_pad":
                issues = [error("different")]
        net = "B" if Path(path) == trial and fault == "open" else "A"
        return dict(violations=issues, unconnected_items=[dict(items=[dict(description=f"Pad 1 [{net}]")])])
    monkeypatch.setattr(drc, "run", report)
    monkeypatch.setattr(thermal, "held_spokes", lambda *a: [("spokes", trial, ["track"], [])])
    monkeypatch.setattr(thermal.pcbnew_io, "zone_fills", lambda *a: {"zones": []})
    monkeypatch.setattr(thermal, "lost_core", lambda *a: fault == "lost_fill")
    monkeypatch.setattr(dispatch, "load", lambda p: p)
    monkeypatch.setattr(dispatch, "measure", lambda *a: {"retained": fault != "retention"})
    result = relief.connect_host(source, bare, {}, [error("new")])
    assert result["ok"] == (fault is None), result
    assert source.read_text() == ("trial" if fault is None else "source")


CELL = "cell:buck:U201"
GROUND = f"haslam-pst:{CELL}:gnd"
SIGNAL = f"haslam-pst:{CELL}:sw"
TARGET = {("host", GROUND)}


def test_priority_across_separate_modules_requires_clearance_even_in_cutouts(monkeypatch):
    from haslam.stage import copper, integrate
    host, m = zone("host", 0), zone(GROUND, 1)
    other = zone("haslam-pst:cell:converter:U3:sw", 1, "SW")
    zones = [host, m, other]
    other.clearance = 0.5
    assert not relief.priorities(zones, TARGET)
    for gap in (0., 0.4, 0.5, 0.6):
        other.outline = box(10 + gap, 0, 15, 10)
        assert bool(relief.priorities(zones, TARGET)) == (gap > other.clearance)
    other.outline = box(-5, -5, 15, 15).difference(box(-1, -1, 11, 11))
    assert relief.priorities(zones, TARGET)
    monkeypatch.setattr(copper, "net_clearance", lambda *_: 0.3)
    monkeypatch.setattr(integrate, "_custom_reach", lambda *_: 1.1)
    assert not relief.priorities(zones, TARGET, board=object())
    other.name = "host-other"
    assert not relief.priorities(zones, TARGET)


def test_host_first_preserves_layer_order_and_respects_locks():
    h, m, s = zone("host", 0), zone(GROUND, 1), zone(SIGNAL, 1, "SW")
    bottom = zone("other", 0, layer="B.Cu")
    bottom.locked = True
    zones = [h, m, s, bottom]
    assert relief.priorities(zones, TARGET) == {"host": 1, GROUND: 0, SIGNAL: 2}
    for z in [h, m, s]:
        z.locked = True
        assert not relief.priorities(zones, TARGET)
        z.locked = False
    # An unrelated pour at host priority cannot reverse against the module.
    assert not relief.priorities(zones + [zone("unrelated", 0, "VBAT")], TARGET)
    h.priority = 1
    m.priority = s.priority = 2
    assert relief.priorities(zones, TARGET) == {GROUND: 0}
    m.net = "VBAT"
    assert not relief.priorities(zones, TARGET)


def test_identify_only_overlapping_thermal_on_the_affected_net(monkeypatch):
    pad = SimpleNamespace(uuid="pad", net="GND", layers=["F.Cu"])
    h, m = zone("host", 0), zone(GROUND, 1)
    board = SimpleNamespace(footprints=[SimpleNamespace(pads=[pad])], zones=[h, m])
    fault = [{"items": [{"uuid": "host"}, {"uuid": "pad"}]}]
    monkeypatch.setattr(critical_recheck, "pad_poly", lambda *args: box(2, 2, 3, 3))
    assert relief._targets(board, CELL, fault) == TARGET
    assert not relief._targets(board, "cell:buck:U301", fault)
    m.net = "VIN"
    assert not relief._targets(board, CELL, fault)
    m.net = "GND"
    m.outline = box(6, 6, 7, 7)
    assert not relief._targets(board, CELL, fault)


def test_soft_copper_keeps_thermal_priority(tmp_path, monkeypatch):
    from haslam.board import kicad_file
    from haslam.stage import copper, integrate

    board = SimpleNamespace(zones=[zone("host", 1), zone(GROUND, 0), zone(SIGNAL, 2, "SW")])
    monkeypatch.setattr(kicad_file, "load", lambda path: board)
    monkeypatch.setattr(integrate, "_apart", lambda b, zones: zones)
    monkeypatch.setattr(copper, "_append_zones", lambda *args: None)
    src = tmp_path / "held.kicad_pcb"
    src.write_text('(kicad_pcb\n' + ''.join(
        f'\t(zone\n\t\t(uuid "{z.uuid}") (name "{z.name}") (priority {z.priority}))\n'
        for z in board.zones) + ')')
    integrate.add_soft(src, src, [], extra=[("VIN", "F.Cu", [], "soft", 0, 0.2)])
    text = src.read_text()
    assert f'(name "{GROUND}") (priority 0)' in text
    assert f'(name "{SIGNAL}") (priority 3)' in text
    assert '(name "host") (priority 1)' in text


@ pytest.mark.parametrize("failure", ["drc", "open", "retention", "timeout", "refill", None])
def test_trial_keeps_input_until_gates_pass(tmp_path, monkeypatch, failure):
    src = tmp_path/"held.kicad_pcb"
    bare = tmp_path/"bare.kicad_pcb"
    data = f'(kicad_pcb\n\t(zone\n\t\t(uuid "host"))\n\t(zone\n\t\t(uuid "{GROUND}")\n\t\t(priority 1))\n)'
    src.write_text(data)
    bare.write_text("bare")
    def load(path):
        original = path == src
        return SimpleNamespace(zones=[zone("host", int(not original)), zone(GROUND, int(original))])
    monkeypatch.setattr(dispatch, "load", load)
    monkeypatch.setattr(dispatch, "measure", lambda *_: {"retained":failure != "retention"})
    monkeypatch.setattr(relief, "_targets", lambda *_: TARGET)
    calls = []
    def inspect(path, report, *, cache):
        assert cache is False and src.read_text() == data
        calls.append(path)
        if len(calls) == 1:
            assert Path(path).read_text() == "bare"
            return {}
        if failure == "timeout":
            raise TimeoutError("runtime budget")
        if failure == "drc":
            return {"violations":[{"severity":"error", "type":"clearance"}]}
        if failure == "open":
            return {"unconnected_items":[{"items":[{"description":"Pad 1 [GND]"}]}]}
        return {}
    monkeypatch.setattr(drc, "run", inspect)
    def fills(path):
        if failure == "refill":
            raise RuntimeError("refill failed")
        return {"GND":{"F.Cu":[box(0, 0, 2 if path == src else 1, 1)]}}
    monkeypatch.setattr(critical_recheck, "fills_of", fills)
    result = relief.host_first(src, bare, CELL, {}, [])
    assert len(calls) == 2
    assert result["ok"] == (failure is None)
    if failure:
        assert src.read_text() == data
    else:
        assert '(priority 0)' in src.read_text()
        assert dispatch.digest(src) == result["candidate_sha256"]
        assert result["filled_mm2"][0]["lost"] == 1
