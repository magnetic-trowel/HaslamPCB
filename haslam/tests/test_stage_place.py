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
                placed.append((fp.uuid, P._court(fp, x, y, r)))


def test_member_without_room_is_placed_first(stage, monkeypatch):
    """When an earlier member takes a later one's only room, the stage is placed again with that member first."""
    b, cell, info, members, sc = stage
    ind = _by_ref(members, "L1")
    caps = {fp.uuid for fp in members if fp.ref != "L1"}
    orig = P.Scene.place

    def place(self, fp, targets, placed, **kw):
        if fp.uuid == ind.uuid and any(u in caps for u, _c in placed):
            return None                             # the inductor's room is gone once a cap is placed
        return orig(self, fp, targets, placed, **kw)
    monkeypatch.setattr(P.Scene, "place", place)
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
