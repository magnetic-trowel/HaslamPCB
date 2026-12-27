# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from types import SimpleNamespace as NS

import pytest
import shapely as sh

from haslam.route import thermal_close as tc


def fault(uid, kind="starved_thermal", severity="error"):
    return dict(type=kind, severity=severity, description="failure on pad",
                items=[dict(uuid=uid), dict(uuid="zone")])


def report(*violations):
    return dict(violations=list(violations), unconnected_items=[])


def test_recover_connected_host_rechecks_refill_before_acceptance(tmp_path, monkeypatch):
    from haslam.route import repair
    cand = tmp_path / "candidate.kicad_pcb"
    cand.write_bytes(b"original")
    best = dict(errors=1, unconnected=1)
    before = report(fault("a"), fault("b"))
    def challenge(source, target, *args, **kwargs):
        target.write_bytes(b"corrected")
        return dict(kept=True)
    monkeypatch.setattr(tc, "challenge", challenge)
    def run(checked):
        monkeypatch.setattr(repair.drc, "run", lambda *a, **kw: checked)
        return repair._recover_connected_host(cand, cand, tmp_path, before, best, None,
                                              repair.clock_now() + 60, {}, print)
    assert run(report(fault("different"))) is None
    assert run(dict(report(), unconnected_count=1)) is None
    assert run(before) is None
    target, checked = run(report(fault("a")))
    assert target.read_bytes() == b"corrected" and cand.read_bytes() == b"original"
    assert checked == report(fault("a"))


def test_partial_relief_cannot_transfer_opens_to_another_net(tmp_path, monkeypatch):
    from haslam.route import repair
    def opened(net, *errors):
        pair = dict(items=[dict(description=f"Pad 1 [{net}] of R1 on F.Cu")])
        return dict(report(*errors), unconnected_items=[pair])
    before = opened("A", fault("a"), fault("b"))
    cand = tmp_path/"board.kicad_pcb"
    cand.write_bytes(b"input")
    assert not tc._improved(before, opened("A"))
    calls = []
    def challenge(*args, **kwargs):
        calls.append(kwargs["partial"])
        return dict(kept=True)
    monkeypatch.setattr(tc, "challenge", challenge)
    def recover(trial, count):
        monkeypatch.setattr(repair.drc, "run", lambda *a, **kw: trial)
        return repair._recover_connected_host(cand, cand, tmp_path, before,
            dict(errors=1, unconnected=count), None, repair.clock_now()+60, {}, print)
    assert recover(opened("A"), 1) is None and not calls
    assert recover(opened("B"), 2) is None
    assert recover(opened("A", fault("other")), 2) is None
    assert recover(opened("A", fault("a")), 2)
    assert calls == [True]*3


def test_second_thermal_contact_cannot_become_a_narrow_feed():
    pad = sh.box(-.5, -.5, .5, .5)
    pour = sh.box(-1, .4, 2, 2).union(sh.box(1, -1, 2, 1))
    assert tc._parallel_spoke(pad, pour, (0, 0), (1.5, 0), .5)
    # No pre-existing contact, point-only contact, or an additional island.
    assert not tc._parallel_spoke(pad, sh.box(1, -1, 2, 1), (0, 0), (1.5, 0), .5)
    assert not tc._parallel_spoke(pad, sh.box(.5, 0, 2, 1), (0, 0), (1.5, .1), .5)
    assert not tc._parallel_spoke(pad, pour.union(sh.box(.6, -.1, .7, .1)), (0, 0), (1.5, 0), .5)
    assert not tc._parallel_spoke(pad, pour, (.49, 0), (1.5, 0), .5)


def test_held_relief_uses_zone_width_only_for_a_verified_second_contact(monkeypatch):
    pad = sh.box(-.5, -.5, .5, .5)
    pour = sh.box(-1, .4, 2, 2).union(sh.box(1, -1, 2, 1))
    zone = dict(net="G", layers={"F.Cu": [[list(pour.exterior.coords)]]})
    monkeypatch.setattr(tc, "_zone_rules", lambda *args: (.5, .5, .25))
    monkeypatch.setattr(tc.repair, "_Space", lambda *args: None)
    monkeypatch.setattr(tc.repair, "spoke_tracks", lambda *args, **kw: [dict(a=(0, 0), b=(1.5, 0))])
    sp = NS(opts={}, width_limits=lambda *args: (.15, 2., None),
            track_violations=lambda *args, **kw: [], add_track=lambda *args: None)
    def propose(count, held=True):
        desc = f"thermal relief incomplete (layer F.Cu; zone min spoke count 2; actual {count})"
        monkeypatch.setattr(tc, "_thermal", lambda *args: [({}, zone, "F.Cu", pad, desc)])
        return tc._spokes(report(), {}, [], NS(tracks=[]), NS(current_nets={"G": 2.}),
                          sp, [], lambda: False, held=held)
    assert not propose(0)
    assert not propose(1, held=False)
    assert propose(1)[0][2] == .5
    sp.opts = {"width_min_mm": {"G": .6}}
    assert not propose(1)


def test_parallel_contact_requires_existing_path_across_both_barrels(monkeypatch):
    monkeypatch.setattr(tc.C, "_poly", lambda g: g)
    pad = sh.box(-.5, -.5, .5, .5)
    left, right = sh.box(-2, -.6, .1, .6), sh.box(1, -.6, 3, .6)
    plane = sh.box(-2, -1, 3, 1)
    rings = {"F.Cu": [left, right], "B.Cu": [plane]}
    zones = [dict(net="G", layers=rings)]
    board = NS(stackup=NS(copper=list(rings)), tracks=[], footprints=[], vias=[])
    def parallel():
        existing = tc._connected_copper(board, zones, "G", "F.Cu", pad)
        return tc._parallel_spoke(pad, left.union(right), (0,0), (1.5,0), .5, existing)
    assert not parallel()
    board.vias = [NS(x=x, y=0, size=.6, drill=.3, type="through", net="G") for x in (-1,2)]
    assert parallel()
    board.vias[1].net = "other"
    assert not parallel()
    board.vias[1].net = "G"
    board.vias[1].type = "blind"
    assert not parallel()
    board.vias[1].type = "through"
    rings["B.Cu"] = [left, right]
    assert not parallel()
    board.tracks = [NS(layer="B.Cu", start=(-1,0), end=(2,0), width=.4, mid=None, net="G")]
    assert parallel()


def test_no_new_warning_or_shifted_hazard():
    original = report(fault("a"), fault("b"))
    assert tc._improved(original, report(fault("b")))
    assert not tc._improved(original, report(fault("other")))
    assert not tc._improved(original, report(fault("a", "hole_clearance")))
    assert not tc._improved(original, report(fault("a", "solder_mask_bridge", "warning")))
    assert not tc._improved(original, original)
    assert not tc._improved(original, dict(report(), unconnected_items=[dict(items=[
        dict(description="Pad 5 [GND] of U1 on F.Cu"), dict(description="Pad 1 [GND] of C1 on F.Cu")])]))


@ pytest.mark.parametrize("min_w,max_w,current,web,opts", [
    (.51, None, 0., 0., {}), (.1, .49, 0., 0., {}),
    (.1, None, .51, 0., {}), (.1, None, 0., .51, {}),
    (.1, None, 0., 0., {"width_min_mm": {"N": .51}}),
    (.1, None, 0., 0., {"width_max_mm": {"N": .49}})])
def test_zone_width_never_overrides_electrical_or_fab_constraints(min_w, max_w, current, web, opts):
    assert not tc._permitted(.5, (min_w, .8, max_w), current, web, opts, "N")
    assert tc._permitted(.5, (.15, .8, None), .4, .25, {}, "N")


def test_short_existing_spoke_is_not_an_extra_connection(monkeypatch):
    cop = sh.box(-.5, -.5, .5, .5)
    zone = dict(name="top", net="G", layers={"F.Cu": [
        [list(sh.box(.5, -.3, 2., .3).exterior.coords)],
        [list(sh.box(-.3, -2., .3, -1.).exterior.coords)]]})
    desc = "thermal relief incomplete (layer F.Cu; zone min spoke count 2; actual 1)"
    monkeypatch.setattr(tc, "_thermal", lambda *args: [({}, zone, "F.Cu", cop, desc)])
    monkeypatch.setattr(tc, "_zone_rules", lambda *args: (.5, .5, .25))
    monkeypatch.setattr(tc.repair, "_Space", lambda *args: None)
    def choices(*args, width):
        assert width == .5
        return [dict(a=(0, 0), b=(1., 0)), dict(a=(0, 0), b=(0, -1.5))]
    monkeypatch.setattr(tc.repair, "spoke_tracks", choices)
    sp = NS(opts={}, width_limits=lambda *args: (.15, 2., None),
            track_violations=lambda *args, **kw: [], add_track=lambda *args: None)
    tracks = tc._spokes(report(), {}, [], NS(tracks=[]), NS(current_nets={"G": .4}),
                        sp, [], lambda: False)
    assert len(tracks) == 1 and tracks[0][4] == (0, -1.5)
    sp.track_violations = lambda *args, **kw: ["clearance"]
    assert not tc._spokes(report(), {}, [], NS(tracks=[]), NS(current_nets={}), sp, [], lambda: False)


def test_stitch_annulus_needs_two_real_fills_and_legal_space():
    region = sh.box(-1., -1., 1., 1.).difference(sh.box(-.2, -.2, .2, .2))
    sp = NS(via_violations=lambda *args, **kw: [])
    assert not tc._site(region, "G", 2., .3, sp, lambda: False)
    p = tc._site(region, "G", .6, .3, sp, lambda: False)
    assert p and region.contains(sh.Point(p).buffer(.3))
    assert not tc._site(region, "G", .6, .3, sp, lambda: True)
    sp.via_violations = lambda *args, **kw: ["blocked"]
    assert not tc._site(region, "G", .6, .3, sp, lambda: False)


def test_exact_geometry_required_for_every_prior_item():
    before = NS(tracks=[NS(uuid="old", width=1.)], vias=[], zones=["zone"], footprints=["part"])
    after = NS(tracks=list(before.tracks), vias=[NS(uuid="new")], zones=["zone"], footprints=["part"])
    assert tc._preserved(before, after, {"new"})
    after.tracks[0] = NS(uuid="old", width=.9)
    assert not tc._preserved(before, after, {"new"})
    after.tracks = before.tracks
    after.vias.append(NS(uuid="new"))
    assert not tc._preserved(before, after, {"new"})
    after.vias.pop()
    after.zones.clear()
    assert not tc._preserved(before, after, {"new"})


def test_expiry_leaves_host_and_old_target_untouched(tmp_path):
    src = tmp_path/"in.kicad_pcb"
    dst = tmp_path/"out.kicad_pcb"
    src.write_text("original")
    dst.write_text("old")
    assert not tc.challenge(src, dst, tmp_path/"wd", deadline=-1)["kept"]
    assert not tc.challenge(src, src, tmp_path/"wd")["kept"]
    assert src.read_text() == "original" and dst.read_text() == "old"


def test_offset_exit_uses_full_width_at_pad_and_minimum_web_at_fill():
    pad = sh.box(-.6, -.4, .6, .4)
    narrow = sh.box(1.2, .6, 1.6, .9)
    tracks = list(tc._offsets(pad, narrow, .5, .5, .25))
    assert tracks
    for t in tracks:
        assert pad.contains(sh.Point(t["a"]).buffer(.25))
        assert narrow.contains(sh.Point(t["b"]).buffer(.125))
    assert not list(tc._offsets(pad, narrow, .5, .5, .32))
    assert not list(tc._offsets(pad, narrow, .5, .5, None))
    assert not list(tc._offsets(pad, narrow, .9, .5, .25))


def test_narrow_island_needs_full_drill_and_opposite_annulus():
    plane = sh.box(-2., -2., 2., 2.)
    island = sh.box(-.2, -.6, .2, .6)
    sp = NS(via_violations=lambda *args, **kw: [])
    def find(target, source):
        return tc._site(target, "G", .6, .3, sp, lambda: False, island=source)
    assert not tc._site(island, "G", .6, .3, sp, lambda: False)
    p = sh.Point(find(plane, island))
    assert plane.contains(p.buffer(.3)) and island.contains(p.buffer(.15))
    assert not find(island, plane)
    assert not find(plane, island.buffer(-.06))
    sp.via_violations = lambda *args, **kw: ["blocked"]
    assert not find(plane, island)


def test_spoke_lands_on_plane_and_prefers_the_existing_fragment():
    cop = sh.box(-.4,-.4,.4,.4)
    plane = sh.box(-2,-1,2,1)
    sp = NS(via_violations=lambda *a,**kw: [], track_violations=lambda *a,**kw: [])
    def link(other, stop=lambda:False):
        return tc._plane_link(cop,other,"G","F.Cu",.5,.5,.6,.3,sp,stop,
                              landing=sh.box(1.,-.4,1.5,.4))
    a,b = link(plane)
    assert cop.contains(sh.Point(a).buffer(.25))
    assert plane.contains(sh.Point(b).buffer(.3))
    assert b[0] > .9
    assert not link(sh.box(-.2,-.2,.2,.2))
    assert not link(plane,lambda:True)
    sp.track_violations = lambda *a,**kw: ["blocked"]
    assert not link(plane)
    sp.track_violations = lambda *a,**kw: []
    sp.via_violations = lambda *a,**kw: ["blocked"]
    assert not link(plane)


def test_offset_escape_respects_obstacles_and_existing_spoke(monkeypatch):
    cop = sh.box(-.6, -.4, .6, .4)
    existing = sh.box(-2., -.25, 0., .25)
    target = sh.box(1.2, .6, 1.6, .9)
    zone = dict(net="G", layers={"F.Cu": [[list(g.exterior.coords)] for g in (existing, target)]})
    desc = "thermal relief incomplete (layer F.Cu; zone min spoke count 2; actual 1)"
    monkeypatch.setattr(tc, "_thermal", lambda *args: [({}, zone, "F.Cu", cop, desc)])
    monkeypatch.setattr(tc, "_zone_rules", lambda *args: (.5, .5, .25))
    sp = NS(opts={}, width_limits=lambda *args: (.15, 2., None),
            track_violations=lambda *args, **kw: [], add_track=lambda *args: None)

    def escape():
        return tc._spokes(report(), {}, [], NS(tracks=[]), NS(current_nets={"G": .4}),
                          sp, [], lambda: False, offset=True)

    track, = escape()
    assert track[2] == .5 and target.contains(sh.Point(track[4]))
    sp.track_violations = lambda *args, **kw: ["blocked"]
    assert not escape()


def test_shift_keeps_parallel_paths_at_full_width_and_preserves_endpoints():
    from haslam.route.thermal_shift import proposals
    from haslam.board.model import Track
    a = Track("a","bus","F.Cu",.3,(-4.,1.),(4.,1.))
    b = Track("b","other","F.Cu",.2,(6.,2.),(-6.,2.))
    board = NS(tracks=[a,b])
    failures = [("G","F.Cu",sh.box(-.4,-.4,.4,.4),.5,.5,.25)]
    (removed,added), *_ = proposals(board,failures)
    assert removed == ("a","b")
    for t in (a,b):
        group = [i for i in added if i["net"]==t.net]
        assert tuple(group[0]["a"])==t.start and tuple(group[-1]["b"])==t.end
        assert all(x["width"]==t.width and x["layer"]==t.layer for x in group)
        assert group[1]["a"][1] > t.start[1]
    b.locked=True
    assert all(ids==("a",) for ids,_ in proposals(board,failures))
    assert not list(proposals(board,failures,protected={"bus"}))
