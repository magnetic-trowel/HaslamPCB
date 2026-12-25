# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""What elastic's board model holds and what it returns: rule areas of movable footprints, copper graphics, a pad's own
clearance, surface copper between bodies, the placer's repair of illegal poses, KiCad's errors fed back. No KiCad."""
from __future__ import annotations

import argparse
from pathlib import Path

import pytest
from shapely.geometry import box

from haslam.board import kicad_file
from haslam.elastic import __main__ as main
from haslam.elastic import io, loop, settle
from haslam.elastic import relax as R
from haslam.elastic.model import Body, Design, Drawn, NetSpec, PadShape, ViaSite
from haslam.elastic.realise import check

FIXTURE = Path(__file__).parent / "data" / "board" / "fixture.kicad_pcb"
CU = ("F.Cu",)


def _part(name, x, y, pads, half=0.3, **kw):
    """pads: [(dx, dy, size, net, clearance)] square front lands; the outline is a square of +-half."""
    ps = [PadShape(name, str(k + 1), net, box(dx - s / 2, dy - s / 2, dx + s / 2, dy + s / 2), CU, clearance=c)
          for k, (dx, dy, s, net, c) in enumerate(pads)]
    return Body(name, (name,), ps, box(-half, -half, half, half), x=x, y=y, part_poses={name: (0.0, 0.0, 0.0, "F")}, **kw)


def _design(bodies, **kw):
    nets = {}
    for bi, b in enumerate(bodies):
        for pi, p in enumerate(b.pads):
            if p.net:
                nets.setdefault(p.net, NetSpec(p.net, 0.2, 0.2, 0.2)).pins.append((bi, pi))
    return Design(bodies=bodies, nets=nets, outline=box(0, 0, 30, 30), layers=["F.Cu", "B.Cu"], min_clearance=0.2, **kw)


def _track(net, layer, a, b):
    return dict(net=net, layer=layer, width=0.2, a=list(a), b=list(b))


def _edited(tmp_path, *edits):
    txt = FIXTURE.read_text()
    for old, new in edits:
        assert old in txt
        txt = txt.replace(old, new, 1)
    p = tmp_path / "edited.kicad_pcb"
    p.write_text(txt)
    return p


def _body(d, ref):
    return next(b for b in d.bodies if ref in b.refs)


# ---- the board model ------------------------------------------------------------------------------------------------

def test_keepout_of_a_movable_footprint_rides_with_its_body():
    board = kicad_file.load(str(FIXTURE), rules=True)
    fp = next(f for f in board.footprints if f.ref == "AE1")
    d = io.load(FIXTURE)
    b = _body(d, "AE1")
    assert not b.fixed and not any("AE1" in n and "ignored" in n for n in d.notes)
    b.x, b.y, b.theta, b.side = fp.x, fp.y, fp.rot, fp.side
    (g, lays, kinds, owner), = [a for a in d.rule_areas() if a[3] >= 0]
    assert d.bodies[owner] is b and set(lays) == {"F.Cu", "B.Cu"} and kinds == {"tracks", "vias", "pours"}
    assert g.symmetric_difference(box(48, 19, 51, 23)).area < 1e-6              # the file's polygon at the file's pose
    b.x += 3.0
    (g, *_), = [a for a in d.rule_areas() if a[3] >= 0]
    assert g.symmetric_difference(box(51, 19, 54, 23)).area < 1e-6


def test_drawn_track_in_a_carried_keepout_is_a_violation():
    a = _part("A1", 5, 5, [(0, 0, 0.6, "S", 0)], keepouts=[(box(2, -1, 4, 1), CU, {"tracks", "vias"})])
    d = _design([a, _part("R1", 15, 5, [(0, 0, 0.6, "S", 0)])])
    dr = Drawn(tracks=[_track("S", "F.Cu", (5.0, 5.0), (15.0, 5.0))])
    assert check(d, dr)
    a.keepouts = []
    assert not check(d, dr)


def test_board_and_footprint_copper_graphics_are_copper(tmp_path):
    rect = ('(gr_rect (start 30 30) (end 32 31) (stroke (width 0) (type solid)) (fill yes) (layer "B.Cu") '
            '(uuid "00000000-0000-4000-8000-0000000000f1"))\n\t(gr_line')
    logo = ('(attr smd)\n\t\t(duplicate_pad_numbers_are_jumpers no)\n\t\t(fp_poly (pts (xy 2 -1) (xy 3 -1) (xy 3 1) '
            '(xy 2 1)) (stroke (width 0) (type solid)) (fill yes) (layer "F.Cu") '
            '(uuid "00000000-0000-4000-8000-0000000000f2"))\n\t\t(fp_rect\n\t\t\t(start -1.5 -2.5)')
    p = _edited(tmp_path, ("(gr_line", rect),
                ("(attr smd)\n\t\t(duplicate_pad_numbers_are_jumpers no)\n\t\t(fp_rect\n\t\t\t(start -1.5 -2.5)", logo))
    d = io.load(p)
    back = [(g, net, bi) for g, net, bi, _ in d.copper_on("B.Cu") if bi < 0]
    assert len(back) == 1 and back[0][0].area == pytest.approx(2.0, abs=1e-3) and not back[0][1]
    ant = _body(d, "AE1")
    assert [q.shape.area for q in ant.pads if not q.number] == [pytest.approx(2.0, abs=1e-3)]
    # a track of any net through the board's graphic is a violation, as KiCad has it
    net = next(iter(d.nets))
    dr = Drawn(tracks=[_track(net, "B.Cu", (29.0, 30.5), (33.0, 30.5))])
    assert any(k == "clearance" and net in (a, b) for k, a, b, *_ in check(d, dr))


def test_pad_clearance_override_is_kept_and_held(tmp_path):
    p = _edited(tmp_path, ('(size 0.8 0.8)\n\t\t\t(layers "F.Cu" "F.Mask")\n\t\t\t(net "SIG1")',
                           '(size 0.8 0.8)\n\t\t\t(layers "F.Cu" "F.Mask")\n\t\t\t(clearance 0.9)\n\t\t\t(net "SIG1")'))
    d = io.load(p)
    assert _body(d, "AE1").pads[0].clearance == pytest.approx(0.9)
    d = _design([_part("FID1", 5, 5, [(0, 0, 1.0, "", 0.9)]), _part("R1", 15, 6.2, [(0, 0, 0.6, "S", 0)]),
                 _part("R2", 2, 6.2, [(0, 0, 0.6, "S", 0)])])
    near = Drawn(tracks=[_track("S", "F.Cu", (15.0, 6.2), (2.0, 6.2))])         # 0.6 mm off a pad that asks 0.9
    assert check(d, near)
    d.bodies[0].pads[0].clearance = 0.0
    assert not check(d, near)


# ---- legality -------------------------------------------------------------------------------------------------------

def test_surface_pads_past_their_outlines_short():
    """Two parts whose lands stick out of their courtyards: outlines apart, copper touching."""
    a = _part("U1", 10, 10, [(1.0, 0, 1.0, "A", 0)])
    b = _part("U2", 12, 10, [(-1.0, 0, 1.0, "B", 0)])
    d = _design([a, b])
    assert [k for k, *_ in R.legal(d)] == ["copper"]
    b.x = 13.05                                                                 # 0.05 mm apart, the nets ask 0.2
    assert [k for k, *_ in R.legal(d)] == ["copper"]
    b.x = 13.25
    assert R.legal(d) == []
    b.x, b.side = 12.0, "B"                                                     # opposite sides
    assert R.legal(d) == []
    b.side, b.pads[0].net = "F", "A"                                            # one net may touch
    assert R.legal(d) == []


def test_relax_parts_surface_pads_past_their_outlines():
    a = _part("U1", 10, 10, [(1.0, 0, 1.0, "A", 0)], fixed=True)
    d = _design([a, _part("U2", 12.4, 10, [(-1.0, 0, 1.0, "B", 0)])])
    assert R.legal(d)
    R.relax(d, final=True)
    assert R.legal(d) == []


def test_part_over_a_neighbours_keepout_is_illegal():
    a = _part("A1", 5, 5, [(0, 0, 0.4, "S", 0)], keepouts=[(box(1, -1, 4, 1), CU, {"footprints"})])
    d = _design([a, _part("R1", 7, 5, [(0, 0, 0.4, "T", 0)])])
    assert [k for k, *_ in R.legal(d)] == ["keepout"]
    d.bodies[1].x = 12.0
    assert R.legal(d) == []


def test_holes_of_two_bodies_keep_their_distance_on_one_net():
    from shapely.geometry import Point
    from haslam.elastic.model import ALL
    bodies = [_part(f"J{k}", x, 5, []) for k, x in ((1, 5.0), (2, 6.0))]
    for b in bodies:
        b.pads.append(PadShape(b.name, "1", "GND", Point(0, 0).buffer(0.4, 16), (ALL,), drill=0.6))
    d = _design(bodies)
    d.hole_rules = dict(hole_to_hole_pad=0.5, hole_to_hole_via=0.5)
    assert [k for k, *_ in R.legal(d)] == ["copper"]             # 0.4 mm between the holes, 0.5 asked
    R.relax(d, final=True)
    assert R.legal(d) == [] and abs(bodies[1].x - bodies[0].x) + abs(bodies[1].y - bodies[0].y) >= 1.09


def test_ground_slot_stays_out_of_its_own_footprints_keepout():
    from shapely.geometry import Point
    b = _part("U1", 5, 5, [(0, 0, 0.6, "GND", 0)], keepouts=[(box(0.4, -3, 4, 3), CU, {"tracks", "vias"})])
    d = _design([b])
    d.nets["GND"].plane = True
    slot, = io.add_ground_slots(d, "all")
    via = Point(*slot["via"]).buffer(slot["size"] / 2)
    assert not via.intersects(b.keepouts[0][0])
    # and what is drawn keeps off the slot's hole: a via of another net 0.4 mm from it, 0.5 asked
    d.hole_rules = dict(hole_to_hole_pad=0.5, hole_to_hole_via=0.5)
    (x, y), = b.to_board([slot["via"]])
    v = ViaSite("S", x + slot["drill"] / 2 + 0.55, y, 0.5, 0.3)
    assert "hole_to_hole" in [k for k, *_ in check(d, Drawn(vias=[v]))]


# ---- the placer's repair ----------------------------------------------------------------------------------------------

def _spread(d):
    """The file's own poses."""
    board = kicad_file.load(d.source, rules=True)
    for fp in board.footprints:
        b = _body(d, fp.ref)
        b.x, b.y, b.theta, b.side = fp.x, fp.y, fp.rot, fp.side
    return board


def test_settle_repairs_poses_the_check_rejects():
    d = io.load(FIXTURE)
    _spread(d)
    base = settle.findings(d)
    a, b = [x for x in d.bodies if not x.fixed and x.pads and x.side == "F"][:2]
    b.x, b.y = a.x + 0.3, a.y                                                   # one part on the other
    before = settle.findings(d)
    assert len(before) > len(base)
    fixed = {x.name: (x.x, x.y, x.theta) for x in d.bodies if x.fixed}
    rep = settle.settle(d, 30.0)
    after = settle.findings(d)
    assert rep["moved"] and rep["after"] < rep["before"] and len(after) <= len(base)
    assert fixed == {x.name: (x.x, x.y, x.theta) for x in d.bodies if x.fixed}


def test_settle_leaves_a_legal_placement_alone():
    d = io.load(FIXTURE)
    _spread(d)
    settle.settle(d, 30.0)
    poses = loop.poses(d)
    assert settle.settle(d, 30.0)["moved"] == [] and loop.poses(d) == poses


# ---- the loop's own report and KiCad's --------------------------------------------------------------------------------

def test_churn_counts_a_searched_band_once():
    # the planner's `rerouted` holds its dirty bands; two bands had no route before and have none now
    s = dict(bands=12, dirty=4, rerouted=5, hopeless=2)
    assert loop._churn(s) == pytest.approx(3 / 10)
    assert loop._churn(dict(bands=3, dirty=3, rerouted=3, hopeless=3)) == 0.0


def _err(kind, *items):
    return dict(type=kind, items=list(items), severity="error")


def _judge(errors=(), opens=0):
    return dict(errors=list(errors), unconnected=[{}] * opens, report={}, invalid=[], counts={})


PADS = _err("shorting_items", "Pad 1 [A] of U1 on F.Cu", "Pad 1 [B] of U2 on F.Cu")
TRACK = _err("clearance", "Track [A] on F.Cu, length 1.0 mm", "Pad 1 [B] of U2 on F.Cu")


def test_errors_are_split_by_who_can_clear_them():
    j = _judge([PADS, TRACK, _err("starved_thermal", "Zone [GND] on F.Cu", "Pad 2 [GND] of C1 on F.Cu")])
    assert main._placement_errors(j) == [PADS]
    assert [e["type"] for e in main._wiring_errors(j)] == ["clearance", "starved_thermal"]


def _feedback(monkeypatch, judged):
    """main.drc_feedback on a two-body design; `judged`: what KiCad says after each repair. (result, writes, x of U2)"""
    d = _design([_part("U1", 5, 5, [(0, 0, 0.6, "A", 0)]), _part("U2", 5.3, 5, [(0, 0, 0.6, "B", 0)])])

    def repair(design, seconds, report=None, **_):
        design.bodies[1].x += 2.0
        return dict(before=1, after=0, moved=["U2"], stuck=[], kicad={})
    writes, left = [], list(judged)
    monkeypatch.setattr(settle, "settle", repair)
    monkeypatch.setattr(loop, "redraw", lambda design, plan, seed: ("plan2", Drawn()))
    monkeypatch.setattr(io, "write", lambda design, drawn, out: writes.append(design.bodies[1].x) or {})
    monkeypatch.setattr(io, "judge", lambda out, design=None: left.pop(0))
    a = argparse.Namespace(out="x", seed=0, finish="none", _need_draw=1.0)
    rep = {}
    return main.drc_feedback(a, d, "plan", Drawn(), rep, _judge([PADS]), 1.0), writes, d.bodies[1].x, rep


def test_kicad_placement_errors_are_fed_back(monkeypatch):
    clean = _judge()
    (plan, _, j), writes, x, rep = _feedback(monkeypatch, [clean])
    assert plan == "plan2" and j is clean and x == pytest.approx(7.3) and len(rep["drc_feedback"]) == 1


def test_a_repair_kicad_does_not_confirm_is_undone(monkeypatch):
    (plan, _, j), writes, x, rep = _feedback(monkeypatch, [_judge([PADS, PADS])])
    assert plan == "plan" and j["errors"] == [PADS] and x == pytest.approx(5.3)
    assert writes[-1] == pytest.approx(5.3) and rep["drc_feedback"][0]["reverted"]


@pytest.mark.parametrize("errors, tried", [([TRACK], ["bridge"]), ([PADS], []), ([], [])])
def test_bridge_runs_for_errors_a_router_can_clear(monkeypatch, errors, tried):
    from haslam.elastic import negotiate
    from haslam.elastic.grounds import metrics
    from haslam.route import drc, electrical
    ran = []
    monkeypatch.setattr(main, "_audit", lambda *a, **k: {})
    monkeypatch.setattr(metrics, "measure", lambda *a, **k: {})
    monkeypatch.setattr(io, "load", lambda *a, **k: None)
    monkeypatch.setattr(negotiate, "rank_key", lambda j, *a: (0, len(j["unconnected"]), len(j["errors"]), 0, 0))
    monkeypatch.setattr(negotiate, "bridge", lambda *a, tag, **k: ran.append(tag) or {})
    monkeypatch.setattr(drc, "wall_need_s", lambda *a: 1.0)
    monkeypatch.setattr(electrical, "Gate", lambda *a: None)
    a = argparse.Namespace(finish="negotiate+bridge", fanout_checkpoint="off", board="b", out="o", optimization=None,
                           bridge_time=1.0, seed=0)
    j = main.bridge_finish(a, _design([]), None, Drawn(), None, {}, _judge(errors))
    assert ran == tried and j["errors"] == errors
