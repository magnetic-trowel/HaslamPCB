# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage member placement against the whole stage's occupancy (haslam.stage.cells._place_plan): a member without a
role is an obstacle where it stands, a member may push placed ones aside when that lowers the stage's objective,
member courtyards keep out of the escape lanes of the stage's signal pads, anchored parts never move. KiCad-free: the
synthetic critical fixture board, zone fills given as {}."""
import math

import pytest

from critical_fixtures import write_board

from haslam.board import transform
from haslam.board.kicad_file import load
from haslam.circuit.brief import build
from haslam.stage import cells as C
from haslam.stage import poses as P
from haslam.stage.copper import net_clearance, stage_info
from haslam.stage.escape import _spec

BST = "Net-(U1-BST)"
# a resistor far from the stage on U1's bootstrap pin net: that net leaves the stage, so U1.6 needs a way out
RBST = ("R9", "10k", "Resistor_SMD:R_0402_1005Metric", 136.0, 126.0, 0.0,
        [("1", BST, -0.48, 0.0, 0.56, 0.62, "smd", 0.0, "", "passive"),
         ("2", "Net-(R9-2)", 0.48, 0.0, 0.56, 0.62, "smd", 0.0, "", "passive")], (0.95, 0.5))


# a boost beside the buck: a 555-style controller (no switch-node pin) drives the low-side switch Q3; D3 to the output
# HV, C7 the output (hot-loop) cap, C8 the input cap on the inductor's far end; R7 loads HV
G3, SW3, HV, VB = "Net-(Q3-G)", "Net-(D3-A)", "HV", "VB"


def _two(ref, val, lib, x, y, n1, n2, half, dx, w, h):
    return (ref, val, lib, x, y, 0.0, [("1", n1, -dx, 0.0, w, h, "smd", 0.0, "", "passive"),
                                       ("2", n2, dx, 0.0, w, h, "smd", 0.0, "", "passive")], half)


BOOST = (
    ("U3", "TLC555xD", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", 106.0, 124.0, 0.0,
     [("1", "GND", -2.475, -1.905, 1.95, 0.6, "smd", 0.0, "GND", "power_in"),
      ("2", "Net-(U3-THR)", -2.475, -0.635, 1.95, 0.6, "smd", 0.0, "TR", "input"),
      ("3", G3, -2.475, 0.635, 1.95, 0.6, "smd", 0.0, "Q", "output"),
      ("4", VB, -2.475, 1.905, 1.95, 0.6, "smd", 0.0, "R", "input"),
      ("5", "Net-(U3-CV)", 2.475, 1.905, 1.95, 0.6, "smd", 0.0, "CV", "input"),
      ("6", "Net-(U3-THR)", 2.475, 0.635, 1.95, 0.6, "smd", 0.0, "THR", "input"),
      ("7", "Net-(U3-DIS)", 2.475, -0.635, 1.95, 0.6, "smd", 0.0, "DIS", "input"),
      ("8", VB, 2.475, -1.905, 1.95, 0.6, "smd", 0.0, "VCC", "power_in")], (3.7, 2.7)),
    ("Q3", "IRLML6344", "Package_TO_SOT_SMD:SOT-23", 103.0, 128.0, 0.0,
     [("1", G3, -0.95, 1.1, 0.6, 0.7, "smd", 0.0, "G", "input"),
      ("2", "GND", 0.95, 1.1, 0.6, 0.7, "smd", 0.0, "S", "passive"),
      ("3", SW3, 0.0, -1.1, 0.6, 0.7, "smd", 0.0, "D", "passive")], (1.7, 1.6)),
    _two("L3", "10uH", "Inductor_SMD:L_1210_3225Metric", 110.0, 128.0, VB, SW3, (2.4, 1.8), 1.5, 1.2, 2.7),
    _two("D3", "SS34", "Diode_SMD:D_SMA", 104.0, 116.5, HV, SW3, (3.5, 1.6), 2.0, 2.5, 1.7),
    _two("C7", "10uF", "Capacitor_SMD:C_0805_2012Metric", 109.0, 116.5, HV, "GND", (1.7, 1.0), 0.95, 1.0, 1.45),
    _two("C8", "22uF", "Capacitor_SMD:C_0805_2012Metric", 114.0, 128.0, VB, "GND", (1.7, 1.0), 0.95, 1.0, 1.45),
    _two("R7", "10k", "Resistor_SMD:R_0402_1005Metric", 112.0, 118.0, HV, "Net-(R7-2)", (0.95, 0.5), 0.48, 0.56,
         0.62),
)


def _stage(path):
    b = load(path)
    cell = [s for s in build(b, facts=False)["structures"] if s["kind"] == "commutation_cell"][0]
    info = stage_info(b, cell)
    members = P._order(cell, P.movable(b, cell, info))
    return b, cell, info, members, P.Scene(b, cell, info, members, fills={})


@pytest.fixture(scope="module")
def stage(tmp_path_factory):
    return _stage(write_board(tmp_path_factory.mktemp("jostle") / "b"))


def _by_ref(members, ref):
    return next(fp for fp in members if fp.ref == ref)


def _pads_at(fp, x, y, rot):
    return {p.number: transform.pad_xy(fp, p, x, y, rot, fp.side) for p in fp.pads}


def _total(st, plan_targets):
    return sum(C._objective(fp, st["out"][fp.uuid], t) for fp, t in plan_targets)


def _legal_together(sc, members, out):
    """Every member's pose is legal with every other member where it ends (the stage's whole occupancy)."""
    for fp in members:
        x, y, r, _s = out[fp.uuid]
        others = [(g.uuid, P._court(g, *out[g.uuid][:3]), out[g.uuid][:3]) for g in members if g is not fp]
        if sc.member_conflict(fp, x, y, r, others):
            return False
    return True


def test_a_member_without_role_is_an_obstacle(stage):
    """A member whose role gives no targets keeps its input pose; a member placed before or after it never lands on
    it (it used to be added only after the others were placed, so they were posed through it)."""
    b, cell, info, members, sc = stage
    c1, c2 = _by_ref(members, "C1"), _by_ref(members, "C2")
    onto = _pads_at(c1, c2.x, c2.y, c2.rot)                 # C1's targets: exactly where C2 stands
    plan = [(c1, lambda st: ("input_cap", onto, None)), (c2, lambda st: None)]
    st, _order = C._place_plan(sc, plan, members, aim="nearest")
    assert st["out"][c2.uuid][:3] == (c2.x, c2.y, c2.rot)
    assert st["roles"]["C2"] == "kept"
    assert _legal_together(sc, members, st["out"])
    assert "C2" in st["held"]                               # found stale on the first run, held from the start


def _c2_then_c1(c1, c2, x0=107.0, y0=124.0):
    """C2 wants only its pad 1 at an open spot (it may turn about it at no cost); C1 wants both pads centred on C2's
    pad 2."""
    t2 = {"1": transform.pad_xy(c2, c2.pads[0], x0, y0, 0.0, c2.side)}
    return t2


def test_a_push_is_priced_with_the_targets_derived_after_it(stage):
    """C1's targets follow C2's pose (centred on C2's pad 2 wherever C2 stands). Pushing C2 to give C1 the spot C2's
    pad 2 had would only move C1's targets with it: priced with the targets derived again after the push, it gains
    nothing, so C2 stays and C1 takes the legal pose nearest its targets (a push priced against the targets from before
    it once tore the rectifier off its switch-node exit; tag archive/stage-jostle-stale-push-targets)."""
    b, cell, info, members, sc = stage
    c1, c2 = _by_ref(members, "C1"), _by_ref(members, "C2")
    t2 = _c2_then_c1(c1, c2)

    def f1(st):
        x, y, r = st["out"][c2.uuid][:3]
        q2 = transform.pad_xy(c2, c2.pads[1], x, y, r, c2.side)
        return "input_cap", _pads_at(c1, q2[0], q2[1], r), None
    plan = [(c2, lambda st: ("output_cap", t2, None)), (c1, f1)]
    st, _o = C._place_plan(sc, plan, members, aim="nearest")
    assert st["pushes"] == 0
    assert _legal_together(sc, members, st["out"])


def test_a_member_pushes_another_aside_when_the_stage_gains(stage, monkeypatch):
    """C2 wants only its pad 1 at a spot (it may turn about it at no cost); C1 wants both pads centred on where C2's
    pad 2 first lands (targets that do not follow C2). Pushing C2 (it turns about its pad 1) gives C1 its exact fit: the
    total objective is lower than with C2 fixed, and the poses are legal together."""
    b, cell, info, members, sc = stage
    c1, c2 = _by_ref(members, "C1"), _by_ref(members, "C2")
    t2 = _c2_then_c1(c1, c2)
    alone, _o = C._place_plan(sc, [(c2, lambda st: ("output_cap", t2, None))], members, aim="nearest")
    x, y, r = alone["out"][c2.uuid][:3]
    q2 = transform.pad_xy(c2, c2.pads[1], x, y, r, c2.side)
    t1 = _pads_at(c1, q2[0], q2[1], r)
    plan = [(c2, lambda st: ("output_cap", t2, None)), (c1, lambda st: ("input_cap", t1, None))]
    with_push, _o = C._place_plan(sc, plan, members, aim="nearest")
    monkeypatch.setattr(C, "_push", lambda *a, **k: None)
    fixed, _o = C._place_plan(sc, plan, members, aim="nearest")
    assert with_push["pushes"] >= 1 and fixed["pushes"] == 0
    pt = [(c2, t2), (c1, t1)]
    assert _total(with_push, pt) < _total(fixed, pt) - 0.1
    assert C._objective(c1, with_push["out"][c1.uuid], t1) == pytest.approx(0.0, abs=0.05)
    for st in (with_push, fixed):
        assert _legal_together(sc, members, st["out"])
        for fp in (c1, c2):
            others = [e for e in st["placed"] if e[0] != fp.uuid]
            assert sc.legal(fp, *st["out"][fp.uuid][:3], others)


def test_a_submodule_is_never_torn_apart(stage):
    """The push above with C2 in a submodule with L1 (held where it stands, far away): C2 is not pulled out of it. The
    whole block would have to move, and moving L1 costs more than C1 gains, so C2 stays where it first landed; a
    submodule holding a part that is not a member (the anchor) is never pushed either."""
    b, cell, info, members, sc = stage
    c1, c2, l1 = _by_ref(members, "C1"), _by_ref(members, "C2"), _by_ref(members, "L1")
    t2 = _c2_then_c1(c1, c2)
    alone, _o = C._place_plan(sc, [(c2, lambda st: ("output_cap", t2, None))], members, aim="nearest")
    x, y, r = alone["out"][c2.uuid][:3]
    q2 = transform.pad_xy(c2, c2.pads[1], x, y, r, c2.side)
    t1 = _pads_at(c1, q2[0], q2[1], r)
    plan = [(c2, lambda st: ("output_cap", t2, None)), (c1, lambda st: ("input_cap", t1, None))]
    for block in ({c2.uuid, l1.uuid}, {c2.uuid, cell.get("controller") or (cell.get("switches") or {}).get("high")}):
        st, _o = C._place_plan(sc, plan, members, aim="nearest", blocks=[block])
        assert st["out"][c2.uuid][:3] == alone["out"][c2.uuid][:3]
        assert st["out"][l1.uuid][:3] == (l1.x, l1.y, l1.rot)
        assert _legal_together(sc, members, st["out"])


def test_a_block_push_translates_every_part_rigidly(stage):
    """_push_block moves a submodule out of a pusher's way as one rigid body: every part by the same translation, none
    turned, each legal against the rest."""
    b, cell, info, members, sc = stage
    c1, c2, l1 = _by_ref(members, "C1"), _by_ref(members, "C2"), _by_ref(members, "L1")
    occ = lambda fp, x, y, r: P._court(fp, x, y, r)            # noqa: E731
    by = {fp.uuid: fp for fp in members}
    home = {fp.uuid: _pads_at(fp, fp.x, fp.y, fp.rot) for fp in members}
    st = dict(by=by, occ=occ, step=0.2, tg=home, retarget=lambda u, moves, cur: cur)
    pose = (c2.x, c2.y, c1.rot)                               # C1 dropped onto C2
    cur = [(f.uuid, occ(f, f.x, f.y, f.rot), (f.x, f.y, f.rot)) for f in (c2, l1)] + [(c1.uuid, occ(c1, *pose), pose)]
    got = C._push_block(sc, st, c1, pose, frozenset({c2.uuid, l1.uuid}), frozenset(), cur, {})
    assert got is not None
    mv, dcost, _tg = got
    assert set(mv) == {c2.uuid, l1.uuid} and dcost > 0
    d2 = (mv[c2.uuid][0] - c2.x, mv[c2.uuid][1] - c2.y)
    assert (mv[l1.uuid][0] - l1.x, mv[l1.uuid][1] - l1.y) == pytest.approx(d2, abs=1e-9)
    assert mv[c2.uuid][2] == c2.rot and mv[l1.uuid][2] == l1.rot
    assert math.hypot(*d2) > 0
    rest = [(c1.uuid, occ(c1, *pose), pose)]
    for f in (c2, l1):
        assert sc.legal(f, *mv[f.uuid], rest)


def test_escape_lane_from_the_board_rules_and_kept_free(tmp_path):
    """U1.6 (bootstrap pin) is on a net with a pad off the stage: its lane runs out through the nearest side of U1's
    courtyard, one track of its class plus the clearance on each side wide, a via plus the clearance past the
    courtyard; the members' courtyards keep out of it."""
    b, cell, info, members, sc = _stage(write_board(tmp_path / "b", extra=(RBST,)))
    assert BST in sc.leaving_nets()
    lanes = dict(sc.fixed_lanes())
    assert set(lanes) == {"lane:U1"}
    lane = lanes["lane:U1"]
    u1 = next(f for f in b.footprints if f.ref == "U1")
    w, via, _d = _spec(b, BST)
    clr = net_clearance(b, BST)
    x0, y0, x1, y1 = lane.bounds
    p6 = next(p for p in u1.pads if p.number == "6")
    px, py = transform.pad_xy(u1, p6)
    cx1 = P._court(u1, u1.x, u1.y, u1.rot).bounds[2]
    assert (x0, y1 - y0) == pytest.approx((px, w + 2 * clr))
    assert x1 == pytest.approx(cx1 + via + clr)
    for knobs in (C.DEFAULT, dict(C.DEFAULT, ind_dir=7)):
        out, notes = C.poses(b, cell, info, knobs, fills={})
        assert notes["unplaced"] == []
        for fp in members:
            c = P._court(fp, *out[fp.uuid][:3])
            assert c.intersection(lane).area < 1e-4, (fp.ref, knobs)
    # without the off-stage pad the net is joined inside the stage: no lane
    _b, _c, _i, _m, sc0 = _stage(write_board(tmp_path / "b0"))
    assert sc0.fixed_lanes() == []


def test_anchored_parts_never_move(tmp_path, stage):
    """Locked parts and parts carrying Edge.Cuts are not movable, so no placement or push moves them."""
    b, cell, info, members, sc = stage
    from shapely.geometry import LineString
    c2 = _by_ref(members, "C2")
    try:
        c2.edge_cuts = [LineString([(0, 0), (1, 0)])]
        assert c2.uuid not in {fp.uuid for fp in P.movable(b, cell, info)}
        c2.edge_cuts = []
        c2.locked = True
        assert c2.uuid not in {fp.uuid for fp in P.movable(b, cell, info)}
    finally:
        c2.edge_cuts, c2.locked = [], False
    # a push only ever moves members of the plan's scene
    c1 = _by_ref(members, "C1")
    others = [fp for fp in members if fp is not c1]
    sc1 = P.Scene(b, cell, info, [c1], fills={})
    onto = _pads_at(c1, c2.x, c2.y, c2.rot)
    st, _o = C._place_plan(sc1, [(c1, lambda st: ("input_cap", onto, None))], [c1], aim="nearest")
    assert st["pushes"] == 0 and set(st["out"]) == {c1.uuid}
    assert sc1.legal(c1, *st["out"][c1.uuid][:3], [])
    assert all(fp.uuid not in st["out"] for fp in others)


def test_boost_with_a_driven_low_side_switch_gives_every_member_a_role(tmp_path):
    """A boost whose controller has no switch-node pin: its loop is posed at the driven low-side switch's pins (the
    switch carrying the switch node), the output side is the hot rail. Every member gets a role (on main only the
    input cap did, posed at the controller's supply pin, and the rest stayed where they stood under it)."""
    b = load(write_board(tmp_path / "b", extra=BOOST))
    cell = next(s for s in build(b, facts=False)["structures"] if s.get("id") == "cell:boost:U3")
    info = stage_info(b, cell)
    want = {"D3": "rectifier", "C7": "input_cap", "L3": "inductor", "C8": "output_cap"}
    for driven in (False, True):
        out, notes = C.poses(b, cell, info, C.DEFAULT, fills={}, driven=driven)
        assert notes["roles"] == dict(want, **({"Q3": "driven"} if driven else {}))
        assert notes["unplaced"] == [] and "held" not in notes
        members = P.movable(b, cell, info, driven=driven)
        sc = P.Scene(b, cell, info, members, fills={})
        assert _legal_together(sc, members, out)
