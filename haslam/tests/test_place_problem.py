# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.place.problem: what moves, what is fixed, and the rectangles legality is judged on."""
import math
import random
from pathlib import Path

import numpy as np
import shapely

from haslam.board import transform
from haslam.board.kicad_file import load
from haslam.place.cpsat import disjoint_union
from haslam.place.problem import Problem, cover_rects, rot_rect, sat, sat_query

FIXTURE = Path(__file__).parent / "data" / "board" / "fixture.kicad_pcb"


def _problem():
    return Problem.build(load(FIXTURE))


def test_movable_fixed_and_obstacles():
    P = _problem()
    parts = {p.ref: p for p in P.parts}
    assert not parts["U6"].movable                   # locked: stays, becomes an obstacle
    assert parts["U7"].movable                       # off-board (staged) but unlocked
    assert all(p.side == p.fp.side for p in P.parts)  # v0 keeps sides
    whys = " ".join(o.why for o in P.obstacles)
    assert "locked U6" in whys
    assert "no_tracks" in whys                       # a rule area that keeps out footprints
    assert "ant_keepout" not in whys                 # a tracks/vias-only rule area does not block parts
    assert set(P.mov) == {p.i for p in P.parts if p.movable}


def test_rects_bound_courtyards_pads_and_pins_in_every_rotation():
    P = _problem()
    g = P.g
    for p in P.parts:
        if not p.movable:
            continue
        assert len(p.rots) == 4
        for r in p.rots:
            ext = transform.courtyard(p.fp, 0.0, 0.0, r.rot, p.side, which="extent")
            if ext:
                bx = shapely.total_bounds(np.asarray(ext, dtype=object))
                assert r.own[0] <= bx[0] + 1e-9 and r.own[1] <= bx[1] + 1e-9
                assert r.own[2] >= bx[2] - 1e-9 and r.own[3] >= bx[3] - 1e-9
            for k, pd in enumerate(p.fp.pads):
                ex, ey = transform.pad_xy(p.fp, pd, 0.0, 0.0, r.rot, p.side)
                assert math.hypot(r.pins[k, 0] - ex, r.pins[k, 1] - ey) < 1e-9
                # every pad centre lies inside the occupancy and the board rectangles
                assert r.own[0] <= ex <= r.own[2] and r.own[1] <= ey <= r.own[3]
                assert r.board[0] <= ex <= r.board[2] and r.board[1] <= ey <= r.board[3]
            a, b, c, d = r.g_own                     # grid rectangles round outward
            assert a * g <= r.own[0] + 1e-9 and b * g >= r.own[2] - 1e-9
            assert c * g <= r.own[1] + 1e-9 and d * g >= r.own[3] - 1e-9


def test_quarter_turns_are_rigid():
    """The rectangle at rotation k+1 is the rectangle at k turned by +90 degrees about the
    origin (macros rotate their members this way)."""
    P = _problem()
    for p in P.parts:
        if not p.movable:
            continue
        for k in range(4):
            a, b, c, d = p.rots[k].g_own
            a2, b2, c2, d2 = p.rots[(k + 1) % 4].g_own
            # (x, y) -> (y, -x): x-range of the turned box is the old y-range, y-range is -x
            assert (a2, b2) == (c, d) and (c2, d2) == (-b, -a)


def test_through_hole_parts_block_the_other_side():
    P = _problem()
    tht = [p for p in P.parts if p.tht]
    smd = [p for p in P.parts if not p.tht and not p.fp.courtyard_back and not p.fp.edge_cuts]
    assert tht and smd
    for p in tht:
        assert p.rots[0].opp, p.ref
    for p in smd:
        assert not p.rots[0].opp, p.ref
    j1 = next(p for p in P.parts if p.ref == "J1")
    assert j1.fp.courtyard_back and j1.rots[0].opp


def test_rot_rect_matches_transform():
    rng = random.Random(3)
    for _ in range(50):
        r = sorted([rng.uniform(-5, 5), rng.uniform(-5, 5)])
        q = sorted([rng.uniform(-5, 5), rng.uniform(-5, 5)])
        rect = (r[0], q[0], r[1], q[1])
        for rot in (0, 90, 180, 270):
            for side in ("F", "B"):
                got = rot_rect(rect, rot, transform.side_sign(side))
                pts = transform.transform_coords([(rect[0], rect[1]), (rect[2], rect[1]), (rect[2], rect[3]),
                                                  (rect[0], rect[3])], 0, 0, rot, side)
                exp = (pts[:, 0].min(), pts[:, 1].min(), pts[:, 0].max(), pts[:, 1].max())
                assert np.allclose(got, exp)


def test_outline_raster_and_cover():
    P = _problem()          # the fixture's outline has rounded corners and two cut-outs
    cov = np.zeros_like(P.inside)
    for (i0, i1, j0, j1) in P.cover:
        assert P.inside[i0:i1, j0:j1].all()
        cov[i0:i1, j0:j1] = True
    assert cov.sum() >= 0.95 * P.inside.sum()
    assert not P.rect_board
    # an L-shaped mask: rectangles stay inside and cover nearly all of it
    m = np.ones((40, 30), dtype=bool)
    m[20:, 15:] = False
    rects = cover_rects(m)
    cov = np.zeros_like(m)
    for (a, b, c, d) in rects:
        assert m[a:b, c:d].all()
        cov[a:b, c:d] = True
    assert cov.sum() >= 0.98 * m.sum() and len(rects) >= 2


def test_sat_counts_outside_cells_and_beyond_grid():
    m = np.zeros((10, 8), dtype=bool)
    m[2:5, 3:6] = True
    S = sat(m)
    assert sat_query(S, 0, 10, 0, 8, 10, 8) == 9
    assert sat_query(S, 2, 3, 3, 4, 10, 8) == 1
    assert sat_query(S, -2, 1, 0, 1, 10, 8) == 2     # cells beyond the grid count as set


def test_disjoint_union_is_exact():
    rng = random.Random(1)
    for _ in range(200):
        rs = []
        for _ in range(rng.randint(1, 7)):
            a, c = rng.randint(0, 15), rng.randint(0, 15)
            rs.append((a, a + rng.randint(1, 6), c, c + rng.randint(1, 6)))
        d = disjoint_union(rs)

        def cells(R):
            return {(i, j) for r in R for i in range(r[0], r[1]) for j in range(r[2], r[3])}
        assert cells(rs) == cells(d)
        assert sum((r[1] - r[0]) * (r[3] - r[2]) for r in d) == len(cells(d))


def test_far_side_smd_copper_blocks_the_other_side():
    """Regression (emberone): an SMD pad with copper on the far side of its footprint (a
    back thermal pad under a front part, *.Cu) must take room there, or a back part lands on
    it with zero clearance while the grid calls the placement legal."""
    b = load(FIXTURE)
    fp = next(f for f in b.footprints if f.ref == "U1")
    pd = next(p for p in fp.pads if not p.drill)
    pd.layers = ["B.Cu", "B.Mask"] if fp.side == "F" else ["F.Cu", "F.Mask"]
    P = Problem.build(b)
    p = next(q for q in P.parts if q.ref == "U1")
    k = fp.pads.index(pd)
    for r in p.rots:
        x, y = r.pins[k]
        assert any(o[0] <= x <= o[2] and o[1] <= y <= o[3] for o in r.opp), r.rot


def test_project_severity_relaxes_courtyards(tmp_path):
    """Regression (stickhub): a project that rates courtyards_overlap 'ignore' lets courtyards
    overlap (KiCad reports no error), so only copper takes room."""
    import json
    import shutil
    src = FIXTURE
    dst = tmp_path / "board.kicad_pcb"
    shutil.copy(src, dst)
    shutil.copy(src.with_suffix(".kicad_dru"), dst.with_suffix(".kicad_dru"))
    pro = json.loads(src.with_suffix(".kicad_pro").read_text())
    pro.setdefault("board", {}).setdefault("design_settings", {})["rule_severities"] = {"courtyards_overlap": "ignore"}
    dst.with_suffix(".kicad_pro").write_text(json.dumps(pro))
    strict = {p.ref: p for p in Problem.build(load(FIXTURE)).parts}
    relaxed_P = Problem.build(load(dst), severity="board")
    assert not relaxed_P.is_error("courtyards_overlap") and relaxed_P.is_error("clearance")
    relaxed = {p.ref: p for p in relaxed_P.parts}
    hz = relaxed_P.severity_hazards()
    assert [h["code"] for h in hz] == ["project_check_ignored"] and hz[0]["objects"] == ["courtyards_overlap"]
    # level_c (default) keeps courtyards an error on the same project, at IPC Level C, with a warn hazard
    fixed_P = Problem.build(load(dst))
    assert fixed_P.severity_mode == "level_c" and fixed_P.is_error("courtyards_overlap")
    assert fixed_P.downgraded == {"courtyards_overlap": "ignore"}
    assert [(h["code"], h["severity"]) for h in fixed_P.severity_hazards()] == [("project_check_kept_strict", "warn")]
    # ... at IPC Level C: courtyards taken in by 0.15 mm, never down to the pads only
    assert abs(fixed_P.cy_shrink - 0.15) < 1e-9
    for p in fixed_P.parts:
        a, f, r = strict[p.ref].rots[0].own, p.rots[0].own, relaxed[p.ref].rots[0].own
        area = lambda q: (q[2] - q[0]) * (q[3] - q[1])   # noqa: E731
        assert area(r) - 1e-9 <= area(f) <= area(a) + 1e-9
    # 'strict' keeps the drawn courtyards, with an info hazard
    strict_P = Problem.build(load(dst), severity="strict")
    assert strict_P.severity_mode == "strict" and strict_P.cy_shrink == 0.0 and strict_P.is_error("courtyards_overlap")
    assert [(h["code"], h["severity"]) for h in strict_P.severity_hazards()] == [("project_check_kept_strict", "info")]
    assert all(p.rots[0].own == strict[p.ref].rots[0].own for p in strict_P.parts)
    relaxed = {p.ref: p for p in relaxed_P.parts}
    shrunk = 0
    for ref, p in strict.items():
        a, r = p.rots[0].own, relaxed[ref].rots[0].own
        assert (r[2] - r[0]) * (r[3] - r[1]) <= (a[2] - a[0]) * (a[3] - a[1]) + 1e-9
        if p.has_courtyard and (r[2] - r[0]) * (r[3] - r[1]) < (a[2] - a[0]) * (a[3] - a[1]) - 1e-6:
            shrunk += 1
    assert shrunk > 0


def test_free_angles_keep_right_angles_first_and_rects_conservative():
    """--angles: parts that may turn freely get every multiple of the step after the four
    right angles; quarter-turn and ring tables stay consistent; odd-angle rectangles contain
    the turned courtyard and pads (grid-legal stays legal at the actual angle)."""
    P = Problem.build(load(FIXTURE), angle_step=45.0)
    for p in P.parts:
        if not p.movable:
            assert len(p.rots) == 1
            continue
        angles = [r.rot % 360.0 for r in p.rots]
        assert angles[:4] == [0.0, 90.0, 180.0, 270.0] and p.n_ortho == 4
        assert sorted(angles) == [0.0, 45.0, 90.0, 135.0, 180.0, 225.0, 270.0, 315.0]
        for k, a in enumerate(angles):
            for q in range(4):
                assert abs((angles[p.turn[k][q]] - a - 90.0 * q) % 360.0) < 1e-9
            prv, nxt = p.ring[k]
            assert abs((angles[nxt] - a) % 360.0 - 45.0) < 1e-9 and abs((a - angles[prv]) % 360.0 - 45.0) < 1e-9
        for r in p.rots[4:]:
            poly = transform.courtyard(p.fp, 0.0, 0.0, r.rot, p.side, which="own")
            if poly:
                gx0, gy0, gx1, gy1 = shapely.union_all(poly).bounds
                o = r.own
                assert o[0] <= gx0 + 1e-6 and o[1] <= gy0 + 1e-6 and gx1 <= o[2] + 1e-6 and gy1 <= o[3] + 1e-6
            for x, y in r.pins:
                assert r.own[0] - 1e-6 <= x <= r.own[2] + 1e-6 and r.own[1] - 1e-6 <= y <= r.own[3] + 1e-6


def test_heatsink_mount_packages_keep_right_angles():
    from haslam.place.problem import right_angles_only
    b = load(FIXTURE)
    fp = next(f for f in b.footprints if f.ref == "U1")
    assert not right_angles_only(fp)
    fp.lib_id = "Package_TO_SOT_THT:TO-220-3_Vertical"
    pd = fp.pads[0]
    pd.drill, pd.kind, pd.size = 3.2, "np_thru_hole", (3.5, 3.5)
    assert right_angles_only(fp)
    P = Problem.build(b, angle_step=15.0)
    assert len(next(p for p in P.parts if p.ref == "U1").rots) == 4


def test_cluster_rects_is_fast_and_keeps_rows():
    """Regression (latentred-linecard): clustering a 676-ball BGA's pads to 4 groups took the
    O(n^3) pairwise loop minutes (461 s of Problem.build); it is vectorized now."""
    import time as _time
    from haslam.place.problem import _cluster_rects
    pads = [(x * 1.0, y * 1.0, x * 1.0 + 0.4, y * 1.0 + 0.4) for x in range(26) for y in range(26)]
    t0 = _time.monotonic()
    out = _cluster_rects(pads, max_n=4)
    assert len(out) == 4 and _time.monotonic() - t0 < 5.0
    for (x0, y0, x1, y1) in pads:                     # every pad stays covered
        assert any(a <= x0 and b <= y0 and x1 <= c and y1 <= d for (a, b, c, d) in out)
    rows = [(x * 2.54, 0, x * 2.54 + 1.7, 1.7) for x in range(10)] + \
        [(x * 2.54, 2.54, x * 2.54 + 1.7, 4.24) for x in range(10)]
    assert sorted(_cluster_rects(rows, 2)) == [(0.0, 0.0, 24.56, 1.7), (0.0, 2.54, 24.56, 4.24)]
    assert sorted(_cluster_rects([(0, 0, 1, 1), (1, 0, 2, 1), (5, 5, 6, 6)])) == [(0, 0, 2, 1), (5, 5, 6, 6)]


def test_occupancy_pieces_follow_an_l_shaped_courtyard():
    """Regression (obsidian): one box per footprint swallowed the space inside L-shaped
    courtyards and between a module's pin rows; occupancy is now pieces (a cover of the
    courtyard, pad groups outside it) and the box only frames them."""
    from shapely.geometry import Polygon
    b = load(FIXTURE)
    fp = next(f for f in b.footprints if f.ref == "U1")
    x0, y0, x1, y1 = shapely.union_all(fp.courtyard).bounds
    w, h = x1 - x0, y1 - y0
    L = Polygon([(x0, y0), (x1, y0), (x1, y0 + h / 3), (x0 + w / 3, y0 + h / 3), (x0 + w / 3, y1), (x0, y1)])
    fp.courtyard = [L]
    P = Problem.build(b)
    p = next(q for q in P.parts if q.ref == "U1")
    pieces = p.rots[0].own_rects
    assert len(pieces) >= 2
    union = shapely.union_all([shapely.box(*r) for r in pieces])
    assert union.buffer(1e-6).contains(L)                       # the courtyard stays covered
    assert all(union.contains(shapely.Point(q.lx, q.ly)) for q in fp.pads)   # and the copper
    assert union.area < 0.9 * w * h                              # but not the whole box:
    assert not union.contains(shapely.Point(x1 - 0.05, y1 - 0.05))   # the notch corner is free
    st_rects = [k for _, _, k in __import__("haslam.place.state", fromlist=["State"]).State(P).grid_rects(p.i)]
    assert st_rects.count("own") == len(pieces)


def _meander_module(x0, y0, w, h):
    """A module's box with a meander antenna folded into its courtyard (lionv3's E80 module): the box at the
    top left, the meander right of it and reaching below it, its lines 0.5 mm wide on a 3 mm pitch."""
    from shapely.geometry import LineString, box as sbox
    pts, x, top, bot = [], x0 + w + 1.0, y0 + 2.0, y0 + 2.5 * h
    for k in range(8):
        pts += [(x, top), (x, bot)] if k % 2 == 0 else [(x, bot), (x, top)]
        x += 3.0
    m = LineString([(x0 + w, y0 + h / 2), (x0 + w + 1.0, y0 + h / 2), (x0 + w + 1.0, top)] + pts).buffer(0.25)
    return shapely.union_all([sbox(x0, y0, x0 + w, y0 + h), m])


def test_occupancy_of_a_meander_courtyard_frees_the_space_beside_it():
    """Regression (strayshapes, lionv3): four vertical strips over a module whose courtyard takes in its
    meander antenna covered 2.6x the courtyard, the space below the module and above the meander with it, and
    the placement could not be made legal. The cover is now cut where it frees the most per rectangle; it never
    covers more than the strips did, a rectangle stays itself, an L is two rectangles, a frame four."""
    from shapely.geometry import Polygon, box as sbox
    from haslam.place.problem import poly_cover_rects, poly_min_cover_rects

    def area(rs):
        return shapely.union_all([sbox(*r) for r in rs]).area

    def covers(rs, g):
        return shapely.union_all([sbox(*r) for r in rs]).buffer(1e-6).covers(g)
    assert poly_min_cover_rects(sbox(0, 0, 4, 2), 1.0) == [(0.0, 0.0, 4.0, 2.0)]
    L = Polygon([(0, 0), (6, 0), (6, 2), (2, 2), (2, 6), (0, 6)])
    rs = poly_min_cover_rects(L, 1.0)
    assert len(rs) == 2 and covers(rs, L) and area(rs) == L.area
    frame = sbox(0, 0, 10, 10).difference(sbox(2, 2, 8, 8))
    rs = poly_min_cover_rects(frame, 1.0)
    assert len(rs) == 4 and covers(rs, frame) and abs(area(rs) - frame.area) < 1e-9
    disc = shapely.Point(0, 0).buffer(2.75)                      # a mounting hole
    rs = poly_min_cover_rects(disc, 1.0)
    assert covers(rs, disc) and area(rs) <= area(poly_cover_rects(disc, 5.5 / 4)) + 1e-9
    # no count limit: each rectangle a split adds frees the smallest part's box, so a larger part box leaves a
    # coarser cover (or the four strips main took, where they cover less)
    for mg in (0.25, 1.0, 4.0, 30.0):
        rs = poly_min_cover_rects(disc, mg)
        assert covers(rs, disc) and (len(rs) - 1 <= (5.5 * 5.5 - disc.area) / mg + 1e-9
                                     or rs == poly_cover_rects(disc, 5.5 / 4))
    g = _meander_module(0.0, 0.0, 18.0, 12.0)
    x0, y0, x1, y1 = g.bounds
    rs = poly_min_cover_rects(g, 1.0)
    st = poly_cover_rects(g, (x1 - x0) / 4)
    assert covers(rs, g)
    meander = g.difference(sbox(0, 0, 18.75, 12)).bounds         # the module's box and the meander's: no more
    assert area(rs) <= 18 * 12 + 0.75 * 0.5 + area([meander]) + 1e-6 < 0.85 * area(st)
    u = shapely.union_all([sbox(*r) for r in rs])
    assert not u.intersects(sbox(1, 14, 17, 29))                 # below the module, left of the meander: free

    # in the problem: the part's occupancy follows it, the copper stays covered
    b = load(FIXTURE)
    fp = next(f for f in b.footprints if f.ref == "U1")
    cx0, cy0, cx1, cy1 = shapely.union_all(fp.courtyard).bounds
    fp.courtyard = [_meander_module(cx0, cy0, cx1 - cx0, cy1 - cy0)]
    P = Problem.build(b)
    p = next(q for q in P.parts if q.ref == "U1")
    pieces = p.rots[0].own_rects
    union = shapely.union_all([shapely.box(*r) for r in pieces])
    assert union.buffer(1e-6).contains(fp.courtyard[0])
    assert union.area < 0.85 * area(poly_cover_rects(fp.courtyard[0], (fp.courtyard[0].bounds[2] - cx0) / 4))

    # the meander as the module's custom pad (strayshapes folds it so) with its copper modelled
    # (place_custom_pad_copper): inside the courtyard it adds no box of its own, and pads reaching
    # past the courtyard by their clearance share the cover's rectangles instead of forcing it coarse
    q = fp.pads[0]
    q.shape = "custom"
    q.outline = shapely.affinity.translate(fp.courtyard[0].difference(sbox(cx0, cy0, cx1, cy1)).buffer(-0.05),
                                           -q.lx, -q.ly) if q.lrot == 0 else q.outline
    P = Problem.build(b, custom_pad_copper=True)
    p = next(r for r in P.parts if r.ref == "U1")
    union = shapely.union_all([shapely.box(*r) for r in p.rots[0].own_rects])
    assert union.area < 0.85 * area(poly_cover_rects(fp.courtyard[0], (fp.courtyard[0].bounds[2] - cx0) / 4))

    # without a drawn courtyard (a module that draws none, its RF trace folded in as one pad) the copper is
    # covered by its own shape as well, not by its box: the space inside the meander's bend stays free, and the
    # part lies inside the board by those pieces
    mbox = shapely.box(*q.outline.bounds)
    fp.courtyard = []
    P = Problem.build(b, custom_pad_copper=True)
    p = next(r for r in P.parts if r.ref == "U1")
    pieces = shapely.union_all([shapely.box(*r) for r in p.rots[0].own_rects])
    meander = shapely.affinity.translate(q.outline, q.lx, q.ly)
    assert pieces.buffer(1e-6).covers(meander)
    assert pieces.intersection(shapely.affinity.translate(mbox, q.lx, q.ly)).area < 0.85 * mbox.area
    assert len(p.rots[0].boards) > 1


def _folded_meander(b, net):
    """The fixture's U1 with no courtyard and a meander folded into its pad 1 as custom copper (strayshapes folds a
    module's RF trace so), that pad on `net`: (footprint, pad, the meander's box in the library frame)."""
    fp = next(f for f in b.footprints if f.ref == "U1")
    cx0, cy0, cx1, cy1 = shapely.union_all(fp.courtyard).bounds
    g = _meander_module(cx0, cy0, cx1 - cx0, cy1 - cy0).difference(shapely.box(cx0, cy0, cx1, cy1)).buffer(-0.05)
    q = fp.pads[0]
    assert q.lrot == 0
    q.shape, q.net = "custom", net
    q.outline = shapely.affinity.translate(g, -q.lx, -q.ly)
    fp.courtyard = []
    return fp, q, shapely.affinity.translate(shapely.box(*q.outline.bounds), q.lx, q.ly)


def test_an_antenna_part_is_covered_like_any_other():
    """A part carrying an antenna (a meander on an RF net folded into it) gets the cover of its shape like a heat
    spreader's copper does: the placer may use its free space, and haslam.place.antenna.hazards says so."""
    from haslam.place.antenna import antenna_parts
    for net, is_ant in (("/RF/ANT_915", True), ("GND", False)):
        b = load(FIXTURE)
        fp, q, mbox = _folded_meander(b, net)
        assert (fp.uuid in antenna_parts(b)) is is_ant
        P = Problem.build(b, custom_pad_copper=True)
        p = next(r for r in P.parts if r.ref == "U1")
        u = shapely.union_all([shapely.box(*r) for r in p.rots[0].own_rects])
        assert u.intersection(mbox).area < 0.85 * mbox.area and len(p.rots[0].boards) > 1


def test_a_part_placed_into_an_antenna_s_free_space_is_a_hazard():
    """antenna_space_changed names the antenna part and each part the placement moved into the free space the input
    left around it (the boxes of its courtyard and copper), and asks for an openEMS re-simulation; a placement that
    leaves that space as it was, or moves the antenna with its space clear, raises none."""
    from haslam.place.antenna import _reserved, _to_board, hazards
    b = load(FIXTURE)
    ae1 = next(f for f in b.footprints if f.ref == "AE1")
    same = {fp.uuid: (fp.x, fp.y, fp.rot, fp.side) for fp in b.footprints}
    assert hazards(b, same) == []
    c = _to_board(_reserved(ae1), ae1, None).centroid
    others = [fp for fp in b.footprints if fp.uuid != ae1.uuid and fp.pads]
    q = others[0]
    moved = dict(same)
    moved[q.uuid] = (c.x, c.y, q.rot, q.side)
    hz = hazards(b, moved)
    assert len(hz) == 1 and hz[0]["code"] == "antenna_space_changed" and hz[0]["severity"] == "warn"
    assert hz[0]["objects"][0] == "AE1" and q.ref in hz[0]["objects"] and "openEMS" in hz[0]["fix"]
    # in the placement report the LLM reads: hoisted into its hazards by haslam.hazards.finalize
    from haslam import hazards as H
    from haslam.place.pipeline import antenna_hazards
    rep = {}
    antenna_hazards(rep, b, moved)
    rep = H.finalize(rep)
    assert [h["code"] for h in rep["hazards"]] == ["antenna_space_changed"] and rep["hazard_summary"]["warn"] == 1
    # the antenna moved far from everything: its space is clear, nothing to re-simulate for
    far = dict(same)
    far[ae1.uuid] = (ae1.x + 500.0, ae1.y + 500.0, ae1.rot, ae1.side)
    assert hazards(b, far) == []


def test_antenna_parts_from_board_facts():
    """Antennas by their text (reference, value, library), and copper past a land on a net that carries RF, by its
    name or by the antenna KiCad named it after; shaped lands on other nets (touch pads, inductors) are none."""
    from haslam.place.antenna import antenna_parts
    b = load(FIXTURE)
    ae1 = next(f for f in b.footprints if f.ref == "AE1")
    assert antenna_parts(b) == {ae1.uuid: "classed an antenna by its reference, value or library"}
    for net, is_ant in (("Net-(AE101-Pad1)", True), ("/RF/ANT_915", True), ("ANT", True),
                        ("COL2", False), ("GND", False), ("+3V3", False), ("Net-(C17-Pad1)", False)):
        b = load(FIXTURE)
        fp, q, _ = _folded_meander(b, net)
        assert (fp.uuid in antenna_parts(b)) is is_ant, net
    # a chip antenna under another reference, named by its footprint (easyeda2kicad:ANT-SMD_L3.2-W1.6, U6)
    b = load(FIXTURE)
    u1 = next(f for f in b.footprints if f.ref == "U1")
    u1.lib_id = "easyeda2kicad:ANT-SMD_L3.2-W1.6"
    assert "names an antenna" in antenna_parts(b)[u1.uuid]
    u1.lib_id = "easyeda2kicad:ANTMAN-12"
    assert u1.uuid not in antenna_parts(b)
    # an RF pad whose custom shape stays inside its land is no radiator
    b = load(FIXTURE)
    fp, q, _ = _folded_meander(b, "ANT")
    w, h = q.size
    q.outline = shapely.box(-w / 2, -h / 2, w / 2, h / 2)
    assert fp.uuid not in antenna_parts(b)


def test_relaxing_bodies_frees_a_locked_module_too():
    """Regression (obsidian): a locked courtyard-less module (an Arduino under its shield)
    kept its whole body as an obstacle when the board was too full; relax_bodies now frees
    locked bodies too, keeping their pads."""
    from shapely.geometry import box as sbox
    b = load(FIXTURE)
    fp = next(f for f in b.footprints if f.ref == "U6")          # locked in the fixture
    fp.courtyard = []
    fp.body = [sbox(-8, -8, 8, 8)]
    P = Problem.build(b)
    big = sum((o.g[1] - o.g[0]) * (o.g[3] - o.g[2]) for o in P.obstacles if "U6" in o.why)
    assert "U6" not in P.relax_bodies()
    assert "U6" in P.relax_bodies(raised={fp.uuid})
    small = sum((o.g[1] - o.g[0]) * (o.g[3] - o.g[2]) for o in P.obstacles if "U6" in o.why)
    assert 0 < small < 0.5 * big


def _state_at_input(P):
    from haslam.place.state import State
    st = State(P)
    for p in P.parts:
        if p.movable:
            st.X[p.i], st.Y[p.i] = P.grid_of(p.x0, p.y0)
            st.K[p.i] = min(range(len(p.rots)), key=lambda k: abs(((p.rots[k].rot - p.rot0) + 180) % 360 - 180))
    return st


def _with_owned_keepouts(b, layers=("F.Cu",)):
    """U2 (front, 90 deg at (20, 10)) owns a pads/footprints keepout to its right and one
    over itself (its own pads inside: KiCad does not apply it to them)."""
    from shapely.geometry import box as sbox
    from haslam.board.model import Keepout
    u2 = next(f for f in b.footprints if f.ref == "U2")
    for n, r in (("right", (22.5, 8.0, 25.5, 12.0)), ("self", (18.0, 8.0, 22.0, 12.0))):
        b.keepouts.append(Keepout(uuid=f"ko-{n}", name=n, layers=list(layers), outline=sbox(*r), pads=True,
                                  footprints=True, footprint=u2.uuid))
    return b


def test_footprint_rule_area_moves_with_its_part():
    """Regression (obsidian): a rule area owned by a footprint (keepout under a module or
    beside a sensor) was a fixed obstacle where the input board had the footprint, and the
    exact check looked for it there too; KiCad moves it with the part and does not apply it
    to the part's own items. It is now part of the owner's occupancy (pieces) and moves."""
    from haslam.place.legalize import exact_check
    b = _with_owned_keepouts(load(FIXTURE))
    P = Problem.build(b)
    assert not any(o.why in ("keepout right", "keepout self") for o in P.obstacles)
    u2 = next(p for p in P.parts if p.ref == "U2")
    k90 = next(k for k, r in enumerate(u2.rots) if r.rot == 90.0)
    pieces = shapely.union_all([shapely.box(*(np.add(r, (u2.x0, u2.y0, u2.x0, u2.y0)))) for r in u2.rots[k90].own_rects])
    assert pieces.buffer(1e-6).contains(shapely.box(22.5, 8.0, 25.5, 12.0))
    st = _state_at_input(P)
    ref = {p.ref: p.i for p in P.parts}
    assert not [v for v in exact_check(P, st) if v["type"] == "items_not_allowed"]   # own pads exempt
    # move U2 by (+10, +10): its keepout follows, the old place is free
    st.X[ref["U2"]] += int(round(10 / P.g))
    st.Y[ref["U2"]] += int(round(10 / P.g))
    st.X[ref["U1"]], st.Y[ref["U1"]] = P.grid_of(34.0, 20.0)
    hits = [v for v in exact_check(P, st) if v["type"] == "items_not_allowed"]
    assert hits and all(v["refs"] == ["U1", "U2"] for v in hits)   # the part inside, then the owner
    st.X[ref["U1"]], st.Y[ref["U1"]] = P.grid_of(24.0, 10.0)
    assert not [v for v in exact_check(P, st) if v["type"] == "items_not_allowed"]


def test_rule_areas_follow_project_severity_and_copper_layers(tmp_path):
    """items_not_allowed rated warning (obsidian's project) makes rule areas no obstacle and
    no finding; a rule area only on non-copper layers (a library keepout on Dwgs.User) applies
    to no side (it used to block both)."""
    import json
    import shutil
    from shapely.geometry import box as sbox
    from haslam.board.model import Keepout
    from haslam.place.legalize import exact_check
    dst = tmp_path / "board.kicad_pcb"
    shutil.copy(FIXTURE, dst)
    shutil.copy(FIXTURE.with_suffix(".kicad_dru"), dst.with_suffix(".kicad_dru"))
    pro = json.loads(FIXTURE.with_suffix(".kicad_pro").read_text())
    pro.setdefault("board", {}).setdefault("design_settings", {})["rule_severities"] = {"items_not_allowed": "warning"}
    dst.with_suffix(".kicad_pro").write_text(json.dumps(pro))
    P = Problem.build(_with_owned_keepouts(load(dst)), severity="board")
    assert not P.is_error("items_not_allowed")
    assert Problem.build(_with_owned_keepouts(load(dst))).is_error("items_not_allowed")   # default profile
    u2 = next(p for p in P.parts if p.ref == "U2")
    bare = next(p for p in Problem.build(load(dst), severity="board").parts if p.ref == "U2")
    assert u2.rots[0].own_rects == bare.rots[0].own_rects
    assert not any("keepout" in o.why for o in P.obstacles)
    st = _state_at_input(P)
    ref = {p.ref: p.i for p in P.parts}
    st.X[ref["U1"]], st.Y[ref["U1"]] = P.grid_of(24.0, 10.0)
    assert not [v for v in exact_check(P, st) if v["type"] == "items_not_allowed"]
    b = load(FIXTURE)
    b.keepouts.append(Keepout(uuid="ko-dwgs", name="dwgs", layers=["Dwgs.User"], outline=sbox(20, 20, 30, 30),
                              pads=True, footprints=True))
    assert not any(o.why == "keepout dwgs" for o in Problem.build(b).obstacles)


def test_padless_footprint_and_far_side_lands_take_no_room_on_the_near_side():
    """Regression (myra-sip-interposer): a mechanical lid (no pads, no courtyard) took its
    body's room, the whole board, and relax_bodies skipped parts without pads; an LGA
    footprint on F whose lands are all on B.Cu took room on the front."""
    from shapely.geometry import box as sbox
    from haslam.place.problem import POINT
    b = load(FIXTURE)
    s1 = next(f for f in b.footprints if f.ref == "S1")
    s1.pads, s1.courtyard, s1.edge_cuts, s1.body = [], [], [], [sbox(-20, -20, 20, 20)]
    s1.draws = ["F.SilkS", "User.9"]                    # the lid's outline: more than artwork (haslam.board.drawings)
    u1 = next(f for f in b.footprints if f.ref == "U1")
    u1.courtyard = []
    for pd in u1.pads:
        pd.layers, pd.kind, pd.drill = ["B.Cu", "B.Mask"], "smd", 0.0
    P = Problem.build(b)
    parts = {p.ref: p for p in P.parts}
    assert parts["S1"].rots[0].own_rects != (POINT,)    # a logo's graphics may bridge pads
    P.relax_bodies()                                    # a crowded board frees it
    assert parts["S1"].rots[0].own_rects == (POINT,)
    u = parts["U1"]
    assert u.rots[0].own_rects == (POINT,)
    assert u.rots[0].opp                     # its lands occupy the back


def test_mask_and_copper_graphics_take_room_and_are_checked():
    """Regression (stickhub): logos' and LEDs' mask apertures bridged other parts' pads
    (KiCad solder_mask_bridge) because footprint graphics were not in the model. A mask
    graphic now takes room on its side and the exact check reports a pad under it."""
    from shapely.geometry import box as sbox
    from haslam.place.legalize import exact_check
    b = load(FIXTURE)
    u1 = next(f for f in b.footprints if f.ref == "U1")       # front, 0 deg at (10, 10)
    u1.graphics = {"F.Mask": [sbox(3.0, -1.0, 5.0, 1.0)]}      # beyond its courtyard (x < 1.9)
    P = Problem.build(b)
    p = next(q for q in P.parts if q.ref == "U1")
    pieces = shapely.union_all([shapely.box(*r) for r in p.rots[0].own_rects])
    assert pieces.contains(shapely.box(3.0, -1.0, 5.0, 1.0))
    st = _state_at_input(P)
    ref = {q.ref: q.i for q in P.parts}
    u7 = P.parts[ref["U7"]]
    pad = u7.fp.pads[2]                                        # put a U7 pad under the aperture
    st.X[u7.i], st.Y[u7.i] = P.grid_of(14.0 - pad.lx, 10.0 - pad.ly)
    st.K[u7.i] = 0
    hits = [v for v in exact_check(P, st, max_items=500) if v["type"] == "solder_mask_bridge"]
    assert hits and all(set(v["refs"]) == {"U1", "U7"} for v in hits)


def test_board_mask_apertures_and_copper_graphics_are_fixed():
    """Board-level copper (text, graphics) keeps clearance from every pad and a board-level
    mask aperture may not expose a part's pads (haslam.board Board.graphics)."""
    from shapely.geometry import box as sbox
    from haslam.place.legalize import exact_check
    b = load(FIXTURE)
    b.graphics = {"F.Mask": [sbox(20.0, 30.0, 24.0, 34.0)], "F.Cu": [sbox(40.0, 30.0, 41.0, 31.0)]}
    P = Problem.build(b)
    assert any(o.why.startswith("fixed copper") for o in P.obstacles)
    st = _state_at_input(P)
    u = next(p for p in P.parts if p.ref == "U1")
    pad = u.fp.pads[2]
    st.X[u.i], st.Y[u.i] = P.grid_of(22.0 - pad.lx, 32.0 - pad.ly)
    st.K[u.i] = 0
    assert any(v["type"] == "solder_mask_bridge" for v in exact_check(P, st, parts=[u.i]))
    # copper the board file's shapes do not explain (text, estimated by haslam.board) is a grid
    # obstacle; the exact check leaves it to KiCad's DRC
    assert not P.fixed_copper


def test_logo_graphics_on_several_layers_are_read(tmp_path):
    """Regression (tuxkeychain): KiCad 9+ writes a copper logo's shapes with (layers "F.Cu"
    "F.Mask"); haslam.board read only (layer ...), so the logos had no copper, landed on pads
    and the board edge, and KiCad found 25 clearance and 7 shorting errors."""
    import shutil
    src = FIXTURE.read_text()
    anchor = '(uuid "00000000-0000-4000-8000-000000000011")'
    poly = ('(fp_poly (pts (xy 3 -1) (xy 5 -1) (xy 5 1) (xy 3 1)) (stroke (width 0) (type solid)) (fill yes) '
            '(layers "F.Cu" "F.Mask") (uuid "00000000-0000-4000-8000-0000000099aa"))')
    assert src.count(anchor) == 1
    dst = tmp_path / "board.kicad_pcb"
    dst.write_text(src.replace(anchor, anchor + "\n\t\t" + poly))
    for ext in (".kicad_pro", ".kicad_dru"):
        shutil.copy(FIXTURE.with_suffix(ext), dst.with_suffix(ext))
    u1 = next(f for f in load(dst).footprints if f.ref == "U1")
    assert set(u1.graphics) >= {"F.Cu", "F.Mask"}
    assert abs(sum(g.area for g in u1.graphics["F.Cu"]) - 4.0) < 1e-6


def test_mask_opening_over_another_nets_zone_bridges():
    """Regression (latentred-pdu): a mounting hole's 0.5 mm mask expansion reached past the
    0.25 mm gap the 12V zone's fill keeps from it, exposing both (solder_mask_bridge)."""
    from shapely.geometry import box as sbox
    from haslam.board.model import Zone
    from haslam.place.legalize import exact_check
    b = load(FIXTURE)
    u1 = next(f for f in b.footprints if f.ref == "U1")
    for pd in u1.pads:
        pd.layers = list(pd.layers) + ["F.Mask"] if "F.Mask" not in pd.layers else pd.layers
    b.zones.append(Zone(uuid="z", name="", net="ZNET", layers=["F.Cu"], outline=sbox(0, 0, 30, 30), clearance=0.25))
    P = Problem.build(b)
    st = _state_at_input(P)
    i = next(p.i for p in P.parts if p.ref == "U1")

    def bridged():
        return [v for v in exact_check(P, st, parts=[i], max_items=500)
                if v["type"] == "solder_mask_bridge" and "zone" in v["detail"]]
    for pd in u1.pads:
        pd.mask_margin = 0.05
    assert not bridged()
    for pd in u1.pads:
        pd.mask_margin = 0.5
    assert bridged()


def test_board_min_clearance_floors_the_pad_inflation():
    """The setup's min_clearance is a floor under every netclass (KiCad DRC, and the exact
    check's legalize._net_clr). Raising it above the netclass clearance used to *shrink* the
    pads' own rectangles (0.15 -> 0.5 mm took 0.1 mm off each side), so grid-disjoint parts
    sat 0.2 mm apart where the board asks 0.5 mm."""
    b = load(FIXTURE)
    b.rules.clearance = 0.5
    P = Problem.build(b)
    assert P.clr_min >= 0.5 and all(v >= 0.5 for v in P.netclass_clr.values())
    from haslam.place.problem import pad_lib_rect, rect_union
    p = next(q for q in P.parts if q.fp.pads and q.fp.pads[0].kind == "smd")
    raw, own = rect_union([pad_lib_rect(pd) for pd in p.fp.pads]), p._lib["own_pads"]
    # every pad grows by at least half the floor, so two disjoint parts' pads keep it
    assert own[0] <= raw[0] - 0.25 + 1e-9 and own[1] <= raw[1] - 0.25 + 1e-9
    assert own[2] >= raw[2] + 0.25 - 1e-9 and own[3] >= raw[3] + 0.25 - 1e-9, (raw, own)


def _project_with(tmp_path, severities=None, text_vars=None):
    import json
    import shutil
    dst = tmp_path / "board.kicad_pcb"
    shutil.copy(FIXTURE, dst)
    shutil.copy(FIXTURE.with_suffix(".kicad_dru"), dst.with_suffix(".kicad_dru"))
    pro = json.loads(FIXTURE.with_suffix(".kicad_pro").read_text())
    if severities:
        pro.setdefault("board", {}).setdefault("design_settings", {})["rule_severities"] = severities
    if text_vars:
        pro["text_variables"] = text_vars
    dst.with_suffix(".kicad_pro").write_text(json.dumps(pro))
    return dst


def test_strict_profile_keeps_edge_clearance_and_the_project_variable_selects_the_mode(tmp_path):
    """The default profile keeps copper-to-edge an error on a project that ignores it;
    HASLAM_PLACE_SEVERITY=board in the project restores the project's severities; an explicit
    argument wins over the variable; an unknown mode is refused."""
    import pytest
    sev = {"copper_edge_clearance": "ignore", "hole_clearance": "warning"}
    dst = _project_with(tmp_path, sev)
    fixed = Problem.build(load(dst))
    assert fixed.is_error("copper_edge_clearance") and fixed.is_error("hole_clearance")
    assert fixed.edge_clearance == Problem.build(load(FIXTURE)).edge_clearance
    board = Problem.build(load(dst), severity="board")
    assert board.edge_clearance == 0.0 and not board.is_error("hole_clearance")
    assert sorted(h["objects"][0] for h in board.severity_hazards()) == ["copper_edge_clearance", "hole_clearance"]
    dst2 = _project_with(tmp_path / "v", sev, {"HASLAM_PLACE_SEVERITY": "board"}) if (tmp_path / "v").mkdir() is None else None
    assert Problem.build(load(dst2)).severity_mode == "board"
    assert Problem.build(load(dst2), severity="level-c").severity_mode == "level_c"
    with pytest.raises(ValueError):
        Problem.build(load(dst), severity="lenient")


def test_clearance_hazard_only_where_haslam_drops_the_check(tmp_path):
    """Pad clearance and shorts are checked by the exact model in both modes: a project that
    ignores them gets no 'ignored' hazard in the board mode (haslam still checks them)."""
    dst = _project_with(tmp_path, {"clearance": "ignore", "shorting_items": "warning"})
    assert Problem.build(load(dst), severity="board").severity_hazards() == []
    assert {h["code"] for h in Problem.build(load(dst)).severity_hazards()} == {"project_check_kept_strict"}


def test_edge_connector_and_castellated_pads_are_exempt_from_edge_clearance():
    """KiCad skips castellated pads and edge-connector ('connect') pads in its copper-to-edge
    check (drc_test_provider_edge_clearance.cpp); so do the occupancy and the exact model."""
    from haslam.place.legalize import exact_check
    from haslam.place.problem import edge_exempt
    b = load(FIXTURE)
    assert all(q.fab == "" for f in b.footprints for q in f.pads)
    P = Problem.build(b)
    assert P.edge_clearance > 0
    p = next(q for q in P.parts if q.movable and len(q.fp.pads) >= 2 and not q.tht)
    st = _state_at_input(P)

    def edge_findings(PP, s):
        return [v for v in exact_check(PP, s) if p.ref in str(v.get("parts", v)) or p.ref in str(v)]
    # slide the part left until its copper crowds the edge, before any pad leaves the board
    hit = None
    for _ in range(4000):
        st.X[p.i] -= 1
        f = edge_findings(P, st)
        if any(v["type"] == "pad_outside" for v in f):
            break
        if any(v["type"] == "copper_edge_clearance" for v in f):
            hit = st.X[p.i]
            break
    assert hit is not None
    for q in p.fp.pads:
        q.fab = "castellated"
    assert all(edge_exempt(q) for q in p.fp.pads)
    P2 = Problem.build(b)
    a, r = P.parts[p.i].rots[0].board, P2.parts[p.i].rots[0].board
    assert (r[2] - r[0]) * (r[3] - r[1]) <= (a[2] - a[0]) * (a[3] - a[1]) + 1e-9
    st2 = _state_at_input(P2)
    st2.X[p.i] = hit
    assert not [v for v in edge_findings(P2, st2) if v["type"] == "copper_edge_clearance"]


def test_place_severity_from_the_environment(monkeypatch, tmp_path):
    """Problem.build without a mode (the joint loop's windows) follows HASLAM_PLACE_SEVERITY in the
    environment when the project sets none; the project's variable wins over it."""
    dst = _project_with(tmp_path, {"courtyards_overlap": "ignore"})
    monkeypatch.setenv("HASLAM_PLACE_SEVERITY", "board")
    assert Problem.build(load(dst)).severity_mode == "board"
    (tmp_path / "v").mkdir()
    dst2 = _project_with(tmp_path / "v", {"courtyards_overlap": "ignore"}, {"HASLAM_PLACE_SEVERITY": "level_c"})
    assert Problem.build(load(dst2)).severity_mode == "level_c"
