# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.route.blocked: why open connections are open, on the synthetic board (no KiCad).
Its rules: clearance 0.2 mm (net class Default), track width 0.25 mm (class) and at least 0.15 mm
(board setup)."""
import pytest

from haslam.board.kicad_file import load
from haslam.route import blocked as B
from haslam.route import constraints as CN
from haslam.route import critical_write as W

import critical_fixtures as F

XTAL = "Net-(U2-XTAL1)"      # U2.2, Y1.1, C4.1: three pads, no copper yet


def _report(net, *pads):
    return {"unconnected_items": [{"items": [{"description": f"Pad {n} [{net}] of {r} on F.Cu"} for r, n in pads]}]}


def _diagnose(p, rep, input_ids=(), opts=None):
    info = F.synth_info(load(p))
    plan = CN.plan(info, p, {})
    return B.diagnose(p, info, plan, [], rep, input_ids=input_ids, log=lambda *a: None, opts=opts)


def _boxed(gap, dup=False):
    """SIG's pad S1.1 inside a box of +3V3 pads 0.35 mm away, open by `gap` mm at the bottom
    (no room for a via inside), and its other pad T1.1 5 mm below; `dup`: T1 has a no-net pad
    on top of T1.1 (a footprint with a duplicate pad)."""
    smd = lambda n, net, x, y, w, h: (n, net, x, y, w, h, "smd", 0.0, "", "passive")   # noqa: E731
    side = (2.2 - gap) / 4
    box = [smd("1", "SIG", 0.0, 0.0, 0.5, 0.5),
           smd("2", "+3V3", -0.85, 0.0, 0.5, 2.2), smd("3", "+3V3", 0.85, 0.0, 0.5, 2.2),
           smd("4", "+3V3", 0.0, -0.85, 2.2, 0.5),
           smd("5", "+3V3", -1.1 + side, 0.85, 2 * side, 0.5), smd("6", "+3V3", 1.1 - side, 0.85, 2 * side, 0.5)]
    tgt = [smd("1", "SIG", 0.0, 0.0, 0.5, 0.5)] + ([smd("2", "", 0.0, 0.0, 0.5, 0.5)] if dup else [])
    return [("S1", "box", "Test:Box", 136.0, 118.0, 0.0, box, (1.3, 1.3)),
            ("T1", "pad", "Test:Pad", 136.0, 124.0, 0.0, tgt, (0.5, 0.5))]


def test_congestion_is_not_blamed_on_a_rule(tmp_path):
    """A wall of our own copper (+3V3 across the board on both layers) cuts C4.1 off: a path
    exists without it, so the connection is congestion, not a rule; the same wall as the
    input's own copper is reported as such, with its net."""
    p = F.write_board(tmp_path)
    x = 114.7
    wall = [("+3V3", l, 0.25, (x, 100.6), (x, 129.4), W.new_uuid(), False) for l in ("F.Cu", "B.Cu")]
    W.append_items(p, p, tracks=wall)
    rep = _report(XTAL, ("C4", 1), ("U2", 2))
    out = _diagnose(p, rep)
    # three pads apart: two missing connections, C4.1's behind the wall
    assert not out["blocked"] and [r["cause"] for r in out["congestion"]] == ["congestion"] * 2
    out = _diagnose(p, rep, input_ids={w[5] for w in wall})
    assert [r["cause"] for r in out["blocked"]] == ["fixed copper"] and out["blocked"][0]["fixed_nets"] == ["+3V3"]
    assert out["blocked"][0]["pads"] == ["C4.1"] and len(out["congestion"]) == 1


def test_a_layer_change_with_no_via_is_stranded_copper(tmp_path):
    """A track from C4.1 on F.Cu and one on B.Cu end on one point with no via there (eurovibes belegt's
    +3V3 at (125.34, 109.702)): the B.Cu side reaches no pad. It is diagnosed as stranded copper at that
    point, a layer change, which the last mile takes out (unlocked) or a via must join (the input's),
    not left out of the diagnosis (it said "0 rules, 0 congestion, 0 not diagnosed" for it)."""
    p = F.write_board(tmp_path)
    a, b = W.new_uuid(), W.new_uuid()
    W.append_items(p, p, tracks=[(XTAL, "F.Cu", 0.25, (112.52, 120.5), (112.52, 118.0), a, False),
                                 (XTAL, "B.Cu", 0.25, (112.52, 118.0), (110.0, 118.0), b, False)])
    rep = _report(XTAL, ("C4", 1), ("U2", 2))
    out = _diagnose(p, rep)
    assert len(out["stranded"]) == 1 and not out["unseen"]
    st = out["stranded"][0]
    assert st["cause"] == "stranded" and st["layer_change"] and st["items"] == [b] and not st["fixed"]
    assert st["at"] == [112.52, 118.0] and st["layers"] == ["B.Cu"]
    assert "no via there" in st["line"] and st["line"] in out["summary"]
    out = _diagnose(p, rep, input_ids={b})
    assert out["stranded"][0]["fixed"] == [b] and "a via or a route" in out["stranded"][0]["line"]


def test_a_gap_a_narrower_track_fits_blames_the_minimum_width(tmp_path):
    """A 0.54 mm gap between +3V3 pads at 0.2 mm clearance leaves 0.14 mm for a track: the board's
    0.15 mm minimum (board setup) binds, and the report says which narrower track would pass,
    found by binary search, and that the fab builds it in its standard class (JLCPCB 2 layers:
    0.10 mm)."""
    p = F.write_board(tmp_path, extra=_boxed(0.54))
    out = _diagnose(p, _report("SIG", ("S1", 1), ("T1", 1)))
    assert len(out["blocked"]) == 1 and not out["congestion"]
    r = out["blocked"][0]
    b = r["binding"]
    assert r["cause"] == "rule" and r["pads"] in (["S1.1"], ["T1.1"])
    assert b["constraint"] == "track_width" and b["required"] == 0.15 and 0.1 <= b["available"] < 0.14
    assert "board setup minimum track width" in b["where"] and b["source"] == "board"
    assert b["clearance"]["required"] == 0.2
    assert b["fab"] == "JLCPCB" and b["fab_class"] == "standard" and not out["hazards"]
    assert "relax to" in r["line"] and "(JLCPCB standard)" in r["line"] and out["summary"] == [r["line"]]


FINE = {"fine": dict(name="FineFab", two_layer=dict(
    standard=dict(track=0.1, space=0.1, pad_track=0.1, via=(0.45, 0.2), via_in_pad=False, cost="no surcharge"),
    hdi=dict(track=0.05, space=0.05, pad_track=0.05, via=(0.2, 0.1), via_in_pad=True, cost="HDI")))}


def test_no_track_below_the_fab_is_suggested_and_a_finer_class_is_a_hazard(tmp_path):
    """0.1 mm of room: JLCPCB's 2-layer floor (0.10 mm) does not pass on the search grid, so no
    narrower track is suggested (the clearance binds, labelled with the class that builds
    what is available); a fab with a 0.05 mm HDI class gets the narrower track, labelled hdi,
    and a manufacturing hazard (warn) that names its cost."""
    p = F.write_board(tmp_path, extra=_boxed(0.5))
    rep = _report("SIG", ("S1", 1), ("T1", 1))
    b = _diagnose(p, rep)["blocked"][0]["binding"]
    assert b["constraint"] != "track_width" or b["available"] >= 0.1
    out = _diagnose(p, rep, opts=dict(fab="fine", fab_profiles=FINE))
    b = out["blocked"][0]["binding"]
    assert b["constraint"] == "track_width" and 0.05 <= b["available"] < 0.1 and b["fab_class"] == "hdi"
    (h,) = out["hazards"]
    assert h["code"] == "relaxation_beyond_standard_fab" and h["severity"] == "warn"
    assert h["category"] == "manufacturing" and "FineFab's hdi class" in h["message"] and "SIG" in h["objects"]


def test_a_gap_no_track_fits_blames_the_net_class_clearance(tmp_path):
    p = F.write_board(tmp_path, extra=_boxed(0.3))
    out = _diagnose(p, _report("SIG", ("S1", 1), ("T1", 1)))
    b = out["blocked"][0]["binding"]
    assert out["blocked"][0]["cause"] == "rule"
    assert b["constraint"] == "clearance" and b["required"] == 0.2 and b["available"] < 0.2
    assert "net class 'Default'" in b["where"] and b["against"].startswith("pad S1.")


def test_a_pad_under_another_pad_is_geometry(tmp_path):
    """T1.1 lies under a no-net pad of its own footprint: no path even with every clearance at
    zero; the report names the pad that walls it in."""
    p = F.write_board(tmp_path, extra=_boxed(1.0, dup=True))
    out = _diagnose(p, _report("SIG", ("S1", 1), ("T1", 1)))
    r = out["blocked"][0]
    assert r["cause"] == "geometry" and any("pad T1.2" in w for w in r["walled_by"])


def test_rule_sources():
    """Constraint rule names map to where the rule lives, haslam's own defaults with their override."""
    assert B._source("netclass 'Power'")[1] == ".kicad_pro net class 'Power'"
    assert B._source("my_bga_rule")[1] == ".kicad_dru rule 'my_bga_rule'"
    assert B._source("my_bga_rule (inside its area)")[1] == ".kicad_dru rule 'my_bga_rule'"
    k = B._source("clearance not checked on this board (floor 0.1 mm)")
    assert k[0] == "haslam" and "HASLAM_IGNORED_CLEARANCE_FLOOR" in k[2]


def test_hole_clearance_of_a_routed_via_counts_its_own_ring(tmp_path):
    """Hole clearance is from the drill: a 0.6/0.3 mm via at 0.25 mm hole clearance needs
    0.10 mm of copper gap to a track. With the via the item being routed, the report said
    0.25 (only the other item's ring was taken off)."""
    from shapely.geometry import LineString
    from haslam.route.critical_space import Item
    sp = F.session(tmp_path).space
    t = Item("track", "GND", ["F.Cu"], LineString([(110, 105), (115, 105)]), 0.125, None)
    t.width = 0.25
    hc = [v for v, c, *_ in B._terms(sp, t, "+3V3", "via", "F.Cu", None) if c == "hole_clearance"]
    assert hc == [pytest.approx(0.25 - (0.6 - 0.3) / 2)]
    v = sp.add_via("GND", 110, 105)
    hc = [v_ for v_, c, *_ in B._terms(sp, v, "+3V3", "via", "F.Cu", None) if c == "hole_clearance"]
    assert hc == [pytest.approx(0.10)]


def test_our_own_copper_is_never_called_the_inputs(tmp_path, monkeypatch):
    """A later routing pass starts from a board that already carries our copper (the joint finish): what that
    copper blocks is congestion, and only the task's own tracks are the input's (they were called the input's
    own copper on tasks that have no tracks at all)."""
    import shutil
    from haslam.board import pcbnew_io
    from haslam.route import bridge as BR
    (tmp_path / "in").mkdir()
    (tmp_path / "wd").mkdir()
    task = F.write_board(tmp_path / "in")
    ours = tmp_path / "routed.kicad_pcb"
    x = 114.7
    W.append_items(task, ours, tracks=[("+3V3", l, 0.25, (x, 100.6), (x, 129.4), W.new_uuid(), False)
                                       for l in ("F.Cu", "B.Cu")])

    def stage(board, project, d):
        d.mkdir(parents=True, exist_ok=True)
        return shutil.copy(board, d / "b.kicad_pcb")
    monkeypatch.setattr(BR.drc, "stage_board", stage)
    monkeypatch.setattr(pcbnew_io, "zone_fills", lambda p: dict(zones=[]))
    info = F.synth_info(load(ours))
    plan, rep = CN.plan(info, ours, {}), _report(XTAL, ("C4", 1), ("U2", 2))

    def causes(given):
        out = BR.diagnose(ours, ours, given, info, plan, rep, {}, tmp_path / "wd", None,
                          log=lambda *a: None)
        return [r["cause"] for r in out["blocked"]], len(out["congestion"])
    assert causes(task) == ([], 2)
    assert causes(ours) == (["fixed copper"], 1)
