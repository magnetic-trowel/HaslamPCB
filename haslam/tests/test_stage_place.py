# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage member placement (haslam.stage.cells.poses) and its free-space search (haslam.stage.poses.Scene.place):
the raster configuration space is conservative, the search finds the best legal pose over the whole board (no search
radius), a knob direction is kept by the ray rule, and a member that finds no room is placed first. KiCad-free: the
synthetic critical fixture board, zone fills given as {}."""
import math

import numpy as np
import pytest

from critical_fixtures import write_board

from haslam.board import transform
from haslam.board.kicad_file import load
from haslam.circuit.brief import build
from haslam.stage import cells as C
from haslam.stage import poses as P
from haslam.stage.copper import stage_info


@pytest.fixture(scope="module")
def stage(tmp_path_factory):
    b = load(write_board(tmp_path_factory.mktemp("place") / "b"))
    cell = [s for s in build(b, facts=False)["structures"] if s["kind"] == "commutation_cell"][0]
    info = stage_info(b, cell)
    members = P._order(cell, P.movable(b, cell, info))
    sc = P.Scene(b, cell, info, members, 0.2, fills={})
    return b, cell, info, members, sc


def _by_ref(members, ref):
    return next(fp for fp in members if fp.ref == ref)


def test_correlate_matches_brute_force():
    rng = np.random.default_rng(1)
    for _ in range(100):
        ny, nx = (int(v) for v in rng.integers(5, 30, 2))
        O = rng.random((ny, nx)) < 0.1
        K = rng.random(tuple(int(v) for v in rng.integers(1, 7, 2))) < 0.6
        a0, b0 = (int(v) for v in rng.integers(-7, 3, 2))
        G = np.zeros_like(O)
        for a, b in zip(*np.nonzero(K)):
            for i in range(ny):
                for j in range(nx):
                    ii, jj = i + a + a0, j + b + b0
                    if 0 <= ii < ny and 0 <= jj < nx and O[ii, jj]:
                        G[i, j] = True
        assert (P.Scene._correlate(O, K, a0, b0) == G).all()


def test_forbidden_is_conservative(stage):
    """Every origin the raster leaves free is legal (obstacles and shapes are over-covered, so the raster can only
    forbid too much; legal() decides there)."""
    b, cell, info, members, sc = stage
    lv = sc._level(0)
    h = lv["h"]
    rng = np.random.default_rng(0)
    for fp in members:
        for q in (0.0, 90.0):
            F = sc.forbidden(lv, fp, q, [])
            I, J = np.nonzero(~F)
            assert len(I)
            pick = rng.choice(len(I), size=min(300, len(I)), replace=False)
            for i, j in zip(I[pick], J[pick]):
                x, y = lv["x0"] + (j + 0.5) * h, lv["y0"] + (i + 0.5) * h
                assert sc.legal(fp, x, y, q, []), (fp.ref, x, y, q)


def test_surely_illegal_is_illegal(stage):
    """Every origin the under-covered raster forbids fails legal() (so skipping them loses no legal pose)."""
    b, cell, info, members, sc = stage
    lv = sc._level(0)
    h = lv["h"]
    rng = np.random.default_rng(0)
    pad = int(math.ceil(sc.reach_max / h)) + 2
    for fp in members:
        for q in (0.0, 90.0):
            F = sc.forbidden(lv, fp, q, [], "_in")
            F[:pad, :] = F[-pad:, :] = False                 # the grid's border is forbidden for want of data
            F[:, :pad] = F[:, -pad:] = False
            I, J = np.nonzero(F)
            assert len(I)
            pick = rng.choice(len(I), size=min(300, len(I)), replace=False)
            for i, j in zip(I[pick], J[pick]):
                x, y = lv["x0"] + (j + 0.5) * h, lv["y0"] + (i + 0.5) * h
                assert not sc.legal(fp, x, y, q, []), (fp.ref, x, y, q)


def _objective(fp, targets, x, y, q):
    return sum(math.dist(transform.pad_xy(fp, p, x, y, q, fp.side), targets[p.number]) ** 2
               for p in fp.pads if p.number in targets)


def test_place_finds_the_best_legal_pose(stage):
    """Targets inside the controller's courtyard: the pose kept is legal and no legal pose on a fine grid around
    the fit scores better (up to the raster pitch)."""
    b, cell, info, members, sc = stage
    fp = _by_ref(members, "C1")
    u1 = next(f for f in b.footprints if f.ref == "U1")
    targets = {"1": (u1.x - 0.4, u1.y - 0.5), "2": (u1.x - 0.4, u1.y + 0.5)}
    got = sc.place(fp, targets, [])
    assert got is not None and sc.legal(fp, *got, [])
    best = _objective(fp, targets, *got)
    cx, cy = u1.x - 0.4, u1.y
    for q in (0.0, 90.0, 180.0, 270.0):
        for x in np.arange(cx - 5, cx + 5, 0.1):
            for y in np.arange(cy - 5, cy + 5, 0.1):
                if _objective(fp, targets, x, y, q) < best - 0.05 and sc.legal(fp, x, y, q, []):
                    pytest.fail(f"legal pose {(x, y, q)} beats the search's {got}")


def test_place_has_no_search_radius(stage):
    """Targets 25 mm off the board: the nearest legal pose is still found (the former ring search stopped at its
    10 mm radius and left the member unplaced)."""
    b, cell, info, members, sc = stage
    fp = _by_ref(members, "L1")
    x1 = sc.board_box[2]
    targets = {"1": (x1 + 25.0, 110.0), "2": (x1 + 28.0, 110.0)}
    got = sc.place(fp, targets, [])
    assert got is not None and sc.legal(fp, *got, [])
    assert got[0] < x1


def test_ray_keeps_the_knob_direction(stage):
    """A blocked fit moves along the ray to the first legal pose beyond the obstacle."""
    b, cell, info, members, sc = stage
    fp = _by_ref(members, "C1")
    u1 = next(f for f in b.footprints if f.ref == "U1")
    targets = {"1": (u1.x - 0.5, u1.y - 0.95), "2": (u1.x + 0.5, u1.y - 0.95)}
    fits = sc.fits(fp, targets)
    for d in ((0.0, -1.0), (0.0, 1.0)):
        x, y, q = sc.place(fp, targets, [], ray=d)
        cx, cy = fits[q][:2]
        assert sc.legal(fp, x, y, q, [])
        t = (x - cx) * d[0] + (y - cy) * d[1]
        off = abs((x - cx) * d[1] - (y - cy) * d[0])
        assert t > 0 and off < 1e-6               # on the ray, ahead of the fit
        assert not sc.legal(fp, cx + d[0] * (t - 0.1), cy + d[1] * (t - 0.1), q, [])


def test_poses_are_legal_and_placed(stage):
    b, cell, info, members, sc = stage
    for knobs in (C.DEFAULT, dict(C.DEFAULT, ind_dir=4, out_dir=2, cin_gap=1.5)):
        for aim in ("ray", "nearest"):
            out, notes = C.poses(b, cell, info, knobs, fills={}, aim=aim)
            assert notes["unplaced"] == []
            placed = []
            for fp in P._order(cell, P.movable(b, cell, info)):
                x, y, r, _s = out[fp.uuid]
                assert sc.legal(fp, x, y, r, placed), (fp.ref, aim)
                placed.append((fp.uuid, P._court(fp, x, y, r), (x, y, r)))


def test_member_without_room_is_placed_first(stage, monkeypatch):
    """When an earlier member takes a later one's only room, the stage is placed again with that member first."""
    b, cell, info, members, sc = stage
    ind = _by_ref(members, "L1")
    caps = {fp.uuid for fp in members if fp.ref != "L1"}
    orig = P.Scene.place

    def place(self, fp, targets, placed, **kw):
        if fp.uuid == ind.uuid and any(e[0] in caps for e in placed):
            return None                             # the inductor's room is gone once a cap is placed
        return orig(self, fp, targets, placed, **kw)
    monkeypatch.setattr(P.Scene, "place", place)
    monkeypatch.setattr(C, "_push", lambda *a, **k: None)        # the caps cannot be pushed aside
    out, notes = C.poses(b, cell, info, C.DEFAULT, fills={})
    assert notes["unplaced"] == []
    assert notes["unplaced_first_pass"] == ["L1"]
    assert notes["order"][0] == "L1"


def test_courtyard_may_be_nearer_the_edge_than_copper(stage):
    """KiCad tests copper against the board edge, never courtyards: a courtyard closer to the edge than the edge
    clearance is legal while its pads keep the clearance; a pad inside the clearance band is not."""
    b, cell, info, members, sc = stage
    fp = _by_ref(members, "C2")
    edge = float(b.rules.edge_clearance)
    assert edge > 0
    x1 = sc.board_box[2]
    c0 = P._court(fp, 0.0, 0.0, 90.0)
    pads = [P._pad_geom(fp, p, 0.0, 0.0, 90.0, sc.layer) for p in fp.pads]
    pad_right = max(g.bounds[2] for g in pads)
    # pads exactly at the edge clearance; the courtyard reaches nearer the edge than that
    x = x1 - edge - pad_right - 1e-3
    y = 104.0
    assert c0.bounds[2] + x > x1 - edge
    assert sc.legal(fp, x, y, 90.0, []), sc.blockers(fp, x, y, 90.0, [])
    assert not sc.legal(fp, x + 0.05, y, 90.0, [])
    assert ("pad-edge", fp.pads[0].number) in sc.blockers(fp, x + 0.05, y, 90.0, []) or \
        ("pad-edge", fp.pads[1].number) in sc.blockers(fp, x + 0.05, y, 90.0, [])


def test_legalize_template_poses(stage):
    """Template poses: legal ones are kept as given, an illegal one moves to the nearest legal pose, a member put on
    the other side is unplaced."""
    b, cell, info, members, sc = stage
    human = {fp.uuid: (fp.x, fp.y, fp.rot, fp.side) for fp in members}
    out, notes = C.legalize(b, cell, info, human, fills={})
    assert notes["unplaced"] == []
    for fp in members:
        if sc.legal(fp, fp.x, fp.y, fp.rot, []):
            assert out[fp.uuid][:3] == pytest.approx((fp.x, fp.y, fp.rot))
    u1 = next(f for f in b.footprints if f.ref == "U1")
    c1 = _by_ref(members, "C1")
    moved = dict(human, **{c1.uuid: (u1.x, u1.y, 0.0, c1.side)})        # on top of the controller
    out, notes = C.legalize(b, cell, info, moved, fills={})
    assert notes["unplaced"] == []
    assert out[c1.uuid][:2] != (u1.x, u1.y)
    flipped = dict(human, **{c1.uuid: (c1.x, c1.y, c1.rot, "B" if c1.side == "F" else "F")})
    out, notes = C.legalize(b, cell, info, flipped, fills={})
    assert notes["unplaced"] == ["C1"]


def _scene(tmp_path, dru=None, **rules):
    p = write_board(tmp_path / "b")
    if dru:
        p.with_suffix(".kicad_dru").write_text(dru)
    b = load(p)
    for k, v in rules.items():
        setattr(b.rules, k, v)
    cell = [s for s in build(b, facts=False)["structures"] if s["kind"] == "commutation_cell"][0]
    info = stage_info(b, cell)
    members = P._order(cell, P.movable(b, cell, info))
    return b, cell, info, members, P.Scene(b, cell, info, members, fills={})


def _pad_item_index(sc, ref, number):
    return next(j for j, s in enumerate(sc.item_src) if s[:3] == ("pad", ref, number))


def test_pad_clearance_follows_net_classes_and_custom_rules(tmp_path):
    """A member pad keeps KiCad's clearance for the pair: the larger net class, a custom .kicad_dru rule."""
    b, cell, info, members, sc = _scene(tmp_path)
    fp = _by_ref(members, "C1")
    gnd = next(p for p in fp.pads if p.net == "GND")
    j = _pad_item_index(sc, "U1", "5")                                     # the switch node pin
    base = sc.need(sc.sig(fp, gnd), j)
    classes = {n: c.clearance for n, c in b.rules.netclasses.items() if c.clearance is not None}
    tol = 2 * P.ARC_ERR                       # (both polygons' arcs may lie ARC_ERR outside them)
    assert base == pytest.approx(max(b.rules.clearance, classes[sc.rules.netclass("GND")],
                                     classes[sc.rules.netclass("Net-(U1-SW)")]) + tol)
    dru = ('(version 1)\n(rule "gnd_sw" (constraint clearance (min 0.8mm)) '
           '(condition "A.NetName == \'GND\' && B.NetName == \'Net-(U1-SW)\'"))\n')
    b2, _c, _i, members2, sc2 = _scene(tmp_path / "dru", dru=dru)
    fp2 = _by_ref(members2, "C1")
    gnd2 = next(p for p in fp2.pads if p.net == "GND")
    assert sc2.need(sc2.sig(fp2, gnd2), _pad_item_index(sc2, "U1", "5")) == pytest.approx(0.8 + tol)


def test_solder_mask_web_between_pads_of_two_nets(tmp_path):
    """Two pads of different nets keep their mask apertures (copper grown by the mask margin) a web apart."""
    b, cell, info, members, sc = _scene(tmp_path, mask_margin=0.1, mask_min_width=0.4)
    fp = _by_ref(members, "C1")
    gnd = next(p for p in fp.pads if p.net == "GND")
    j = _pad_item_index(sc, "U1", "5")
    assert sc.need(sc.sig(fp, gnd), j) == pytest.approx(0.1 + 0.1 + 0.4 + 2 * P.ARC_ERR)


def test_member_pads_keep_clearance_from_placed_members(stage):
    """legal() measures a member's pads against the pads of members placed before it, at the pair's clearance."""
    b, cell, info, members, sc = stage
    c1, c2 = _by_ref(members, "C1"), _by_ref(members, "C2")
    x0, y0 = 110.0, 104.0
    placed = [(c1.uuid, P._court(c1, x0, y0, 0.0), (x0, y0, 0.0))]
    g1 = [P._pad_geom(c1, p, x0, y0, 0.0, sc.layer) for p in c1.pads]
    # C2 beside C1, courtyards just apart: the pads are farther than any clearance (legal), then the same with the
    # courtyard check alone passing but pads too close (a placed member given without courtyard)
    w = P._court(c1, 0, 0, 0.0).bounds[2] - P._court(c2, 0, 0, 0.0).bounds[0]
    assert sc.legal(c2, x0 + w + 0.01, y0, 0.0, placed)
    near = [(c1.uuid, None, (x0, y0, 0.0))]
    h1 = max(g.bounds[3] for g in g1) - y0                    # C1's pads reach this far below its origin
    h2 = y0 - min(P._pad_geom(c2, q, x0, y0, 0.0, sc.layer).bounds[1] for q in c2.pads)
    y2 = y0 + h1 + h2 + 0.05                                   # C2's pads 0.05 mm below C1's, of other nets
    assert not sc.legal(c2, x0, y2, 0.0, near)
    assert any(x[0] == "member-pad" for x in sc.blockers(c2, x0, y2, 0.0, near))
    assert sc.legal(c2, x0, y2 + 1.0, 0.0, near) or sc.blockers(c2, x0, y2 + 1.0, 0.0, near)[0][0] != "member-pad"


def test_poses_keep_pair_clearances(tmp_path):
    """Every member pad of a placed stage keeps the pair's requirement from every other item and member pad."""
    b, cell, info, members, sc = _scene(tmp_path, mask_margin=0.05, mask_min_width=0.25)
    for knobs in (C.DEFAULT, dict(C.DEFAULT, ind_dir=4, out_dir=2, cin_gap=0.1)):
        out, notes = C.poses(b, cell, info, knobs, fills={})
        assert notes["unplaced"] == []
        done = []
        for fp in members:
            x, y, r, _s = out[fp.uuid]
            for p in fp.pads:
                g = P._pad_geom(fp, p, x, y, r, sc.layer)
                s = sc.sig(fp, p)
                for j, gi in enumerate(sc.items):
                    v = sc.need(s, j)
                    if v is not None:
                        assert g.distance(gi) >= v - 1e-6 or (v == 0 and not g.intersects(gi)), (fp.ref, sc.item_src[j])
                for of, (ox, oy, orot) in done:
                    for q in of.pads:
                        v = sc.need_pad(s, of, q)
                        if v is not None:
                            assert g.distance(P._pad_geom(of, q, ox, oy, orot, sc.layer)) >= v - 1e-6
            done.append((fp, (x, y, r)))


def test_cut_region_follows_the_margin(stage):
    """The stage-net copper the scene drops is what the synthesis surely cuts: the fixed parts' hull grown by the
    trial's margin."""
    b, cell, info, members, sc = stage
    from haslam.stage.copper import region_of
    fixed = [fp for fp in info["fps"] if fp.uuid not in {m.uuid for m in members}]
    for m in (0.5, 2.0):
        s2 = P.Scene(b, cell, info, members, fills={}, margin=m)
        assert s2.cut_region.equals(region_of(b, dict(info, fps=fixed), m))


def test_margin_lines_count_with_their_stroke(tmp_path):
    """A Margin-layer line is a board edge for KiCad's copper-to-edge clearance, measured from its stroke: a pad must
    keep the edge clearance from the line's centre plus half its width."""
    p = write_board(tmp_path / "b")
    text = p.read_text()
    i = text.rstrip().rfind(")")
    line = ('(gr_line (start 104 101) (end 104 129) (stroke (width 0.4) (type solid)) (layer "Margin") '
            '(uuid "00000000-0000-0000-0000-00000000beef"))\n')
    p.write_text(text[:i] + line + text[i:])
    b = load(p)
    cell = [s for s in build(b, facts=False)["structures"] if s["kind"] == "commutation_cell"][0]
    info = stage_info(b, cell)
    members = P._order(cell, P.movable(b, cell, info))
    sc = P.Scene(b, cell, info, members, fills={})
    fp = _by_ref(members, "C1")
    pads = [P._pad_geom(fp, q, 0.0, 0.0, 0.0, sc.layer) for q in fp.pads]
    left = min(g.bounds[0] for g in pads)
    edge = float(b.rules.edge_clearance)
    x_ok = 104 + 0.2 + edge + 0.01 - left            # pads' left side just past the stroke's edge plus the clearance
    assert not any(x[0] == "margin-edge" for x in sc.blockers(fp, x_ok, 104.0, 0.0, []))
    assert any(x[0] == "margin-edge" for x in sc.blockers(fp, x_ok - 0.1, 104.0, 0.0, []))


def test_other_parts_holes_stay_out_of_member_courtyards(tmp_path):
    """KiCad's pth_inside_courtyard: another part's plated hole inside a member's courtyard is illegal, also when that
    part has no courtyard (test points)."""
    b = load(write_board(tmp_path / "b"))
    j1 = next(f for f in b.footprints if f.ref == "J1")
    j1.courtyard = []
    cell = [s for s in build(b, facts=False)["structures"] if s["kind"] == "commutation_cell"][0]
    info = stage_info(b, cell)
    members = P._order(cell, P.movable(b, cell, info))
    sc = P.Scene(b, cell, info, members, fills={})
    fp = _by_ref(members, "L1")
    hole = next(q for q in j1.pads if q.drill)
    bl = sc.blockers(fp, hole.x, hole.y, 0.0, [])
    assert ("hole-in-courtyard", "J1", hole.number) in bl


def test_members_stay_on_the_stage_side_of_margin_lines(tmp_path):
    """A Margin line across the board is an edge for copper: a member pad beyond it would be cut off from its nets'
    other stage pads, so pads stay in the piece of the board that holds the stage's fixed pads."""
    p = write_board(tmp_path / "b")
    text = p.read_text()
    i = text.rstrip().rfind(")")
    line = ('(gr_line (start 112 99) (end 112 131) (stroke (width 0.1) (type solid)) (layer "Margin") '
            '(uuid "00000000-0000-0000-0000-00000000beee"))\n')
    p.write_text(text[:i] + line + text[i:])
    b = load(p)
    cell = [s for s in build(b, facts=False)["structures"] if s["kind"] == "commutation_cell"][0]
    info = stage_info(b, cell)
    members = P._order(cell, P.movable(b, cell, info))
    sc = P.Scene(b, cell, info, members, fills={})
    assert sc.stage_area().bounds[0] >= 112.0            # the controller (x 121) is right of the line
    fp = _by_ref(members, "C1")
    assert any(x[0] == "pad-edge" for x in sc.blockers(fp, 108.0, 104.0, 0.0, []))
    u1 = next(f for f in b.footprints if f.ref == "U1")
    targets = {"1": (108.0, 103.5), "2": (108.0, 104.5)}     # asked for the far side: placed on the stage's side
    x, y, r = sc.place(fp, targets, [])
    assert all(P._pad_geom(fp, q, x, y, r, sc.layer).bounds[0] > 112.05 for q in fp.pads)
    assert u1.x > 112
