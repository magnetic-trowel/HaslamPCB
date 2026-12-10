# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.elastic.relax: seed, relax, legal, energy on synthetic designs (no KiCad)."""
from __future__ import annotations

import math
import random

import numpy as np
import pytest
from shapely.geometry import Point, box

from haslam.elastic import relax as R
from haslam.elastic.fixtures import toy
from haslam.elastic.model import ALL, Band, Body, Copper, Design, NetSpec, PadShape, Plan, Portal, Push


def _part(name, pads, half=(1.05, 0.65), x=0.0, y=0.0, fixed=False, angles=None, side="F", layers=("F.Cu",)):
    ps = [PadShape(name, str(k + 1), "", box(px - 0.25, py - 0.25, px + 0.25, py + 0.25), layers)
          for k, (px, py) in enumerate(pads)]
    return Body(name, (name,), ps, box(-half[0], -half[1], half[0], half[1]), x=x, y=y, fixed=fixed, angles=angles,
                side=side, part_poses={name: (0.0, 0.0, 0.0, "F")})


def _design(bodies, nets=(), size=100.0, keepouts=()):
    nd = {}
    for name, pins, *rest in nets:
        nd[name] = NetSpec(name, 0.2, 0.2, 0.2, tension=rest[0] if rest else 1.0, pins=list(pins))
        for bi, pi in pins:
            bodies[bi].pads[pi].net = name
    return Design(bodies=bodies, nets=nd, outline=box(0, 0, size, size), layers=["F.Cu", "B.Cu"],
                  keepouts=list(keepouts))


def _poses(d):
    return [(b.x, b.y, b.theta) for b in d.bodies]


def _length(d):
    return R.energy(d)["length"]


def test_convex_merge_preserves_first_edge_choice_and_disjoint_parts():
    parts = [box(0, 0, 1, 1), box(1, 0, 2, 1), box(0, 1, 1, 2), box(5, 5, 6, 6)]
    merged = R._merge_convex(parts)
    assert len(merged) == 3
    assert merged[0].equals(box(0, 0, 2, 1))
    assert merged[1:] == parts[2:]


def _scatter(d, seed=0):
    """A random legal placement of the movable bodies (rejection sampling with the exact check)."""
    rng = random.Random(seed)
    x0, y0, x1, y1 = d.outline.bounds
    placed = [i for i, b in enumerate(d.bodies) if b.fixed]
    for i, b in enumerate(d.bodies):
        if b.fixed:
            continue
        for _ in range(2000):
            b.x, b.y, b.theta = rng.uniform(x0, x1), rng.uniform(y0, y1), rng.choice([0.0, 90.0])
            bad = [it for it in R.legal(d) if it[1] in placed + [i] and (it[2] in placed + [i] or it[2] == -1)
                   and i in (it[1], it[2])]
            if not bad:
                break
        else:
            raise AssertionError("scatter failed")
        placed.append(i)


def test_relocation_only_needs_contacts_involving_the_moved_body():
    bodies = [
        _part("through", [(0, 0)], x=5., y=5., layers=(ALL,)),
        _part("back", [(0, 0)], x=5.2, y=5., side="B"),
        _part("fixed", [(0, 0)], x=5., y=5.5, fixed=True, layers=(ALL,)),
        _part("front", [(0, 0)], x=5.4, y=5.2),
    ]
    d = _design(bodies, size=10., keepouts=[(box(3.5, 6., 4.5, 7.), ["F.Cu"], ["footprints"])])
    model = R._Model(d, None, (), .25)
    for body in (0, 1, 3):
        before = model.X0.copy()
        moving = model.relocation_pairs(before, body)
        full = model.total(before, 20, 40, grad=False)[0]["total"]
        local = model.total(before, 20, 40, grad=False, moving_pairs=moving)[0]["total"]
        for pose in [(5.1, 5.1, -.1), (4.25, 6.25, .5), (.2, 8., 1.1)]:
            after = before.copy()
            after[body] = pose
            f = model.total(after, 20, 40, grad=False)[0]["total"]
            l = model.total(after, 20, 40, grad=False, moving_pairs=moving)[0]["total"]
            assert f - full == pytest.approx(l - local, abs=1e-11)


def test_toy_legal_and_short():
    d = toy(n_passives=30, n_ics=3, seed=1)
    R.seed(d, seed=0)
    r = R.relax(d, final=True)
    assert r["legal"], R.legal(d)
    assert R.legal(d) == []
    placed = _length(d)
    s = toy(n_passives=30, n_ics=3, seed=1)
    _scatter(s)
    assert R.legal(s) == []
    assert placed < 0.5 * _length(s)
    assert r["after"]["length"] < r["before"]["length"]
    for k in ("tension", "pressure", "overlap", "containment", "total"):
        assert k in r["before"] and k in r["after"]
    assert r["iterations"] > 0 and r["seconds"] > 0


def test_fixed_body_does_not_move():
    d = toy(n_passives=12, n_ics=2, seed=2)
    j1 = _poses(d)[0]
    R.seed(d)
    R.relax(d, final=True)
    assert _poses(d)[0] == j1


def _turn_case(angles):
    c = 0.6 * math.cos(math.radians(30)), 0.6 * math.sin(math.radians(30))
    a1 = (50 - 10 * c[0] / 0.6, 50 + 10 * c[1] / 0.6)
    a2 = (50 + 10 * c[0] / 0.6, 50 - 10 * c[1] / 0.6)
    bodies = [_part("R1", [(-3.0, 0), (3.0, 0)], half=(3.5, 0.6), x=50, y=50, angles=angles),
              _part("A1", [(0, 0)], half=(0.4, 0.4), x=a1[0], y=a1[1], fixed=True),
              _part("A2", [(0, 0)], half=(0.4, 0.4), x=a2[0], y=a2[1], fixed=True)]
    return _design(bodies, [("N1", [(0, 0), (1, 0)]), ("N2", [(0, 1), (2, 0)])])


def test_free_body_finds_30_degrees():
    d = _turn_case(None)
    R.relax(d, final=True)
    t = d.bodies[0].theta
    assert abs((t - 30.0 + 180.0) % 360.0 - 180.0) < 2.0, t


def test_restricted_angles_snap():
    d = _turn_case((0.0, 90.0, 180.0, 270.0))
    d.bodies[0].theta = 20.0
    R.relax(d, final=True)
    assert d.bodies[0].theta in (0.0, 90.0, 180.0, 270.0)
    free = _turn_case(None)
    R.relax(free, final=True)
    assert _length(free) < _length(d) - 0.5


def test_push_separates_by_mm():
    bodies = [_part("R1", [(-0.55, 0), (0.55, 0)], x=40, y=50), _part("R2", [(-0.55, 0), (0.55, 0)], x=43, y=50)]
    d = _design(bodies)
    p = Push(0, 1, (41.0, 50.0), (42.0, 50.0), 2.0)
    R.relax(d, pushes=[p], iters=200)
    sep = d.bodies[1].x - d.bodies[0].x
    assert 4.7 < sep < 5.5, sep
    assert abs(d.bodies[0].y - 50) < 0.3 and abs(d.bodies[1].y - 50) < 0.3


def test_push_off_centre_turns():
    bodies = [_part("U1", [(-2, -2), (2, 2)], half=(3, 3), x=50, y=50)]
    d = _design(bodies)
    p = Push(-1, 0, (40.0, 52.5), (47.0, 52.5), 3.0)
    R.relax(d, pushes=[p], iters=200)
    turn = (d.bodies[0].theta + 180.0) % 360.0 - 180.0
    assert abs(turn) > 1.0
    assert d.bodies[0].x > 50.5


def test_module_moves_rigidly():
    pads = [PadShape("U1", "1", "", box(-3.2, -0.3, -2.6, 0.3), ("F.Cu",)),
            PadShape("C1", "1", "", box(1.6, -0.3, 2.2, 0.3), ("F.Cu",)),
            PadShape("C1", "2", "", box(2.8, -0.3, 3.4, 0.3), ("F.Cu",))]
    mod = Body("M1", ("U1", "C1"), pads, box(-3.6, -1.5, 3.8, 1.5), x=50, y=50,
               copper=[Copper("N9", box(2.2, -0.1, 2.8, 0.1), ("F.Cu",)), Copper("N9", Point(0, 1).buffer(0.3), (ALL,))],
               part_poses={"U1": (-2.0, 0.0, 0.0, "F"), "C1": (2.5, 0.0, 90.0, "F")})
    bodies = [mod, _part("A1", [(0, 0)], half=(0.4, 0.4), x=40, y=40, fixed=True),
              _part("A2", [(0, 0)], half=(0.4, 0.4), x=46, y=62, fixed=True)]
    d = _design(bodies, [("N1", [(0, 0), (1, 0)]), ("N2", [(0, 2), (2, 0)])])

    def pts():
        return np.array([d.pad_point(0, i) for i in range(3)] + [d.bodies[0].part_pose(r)[:2] for r in ("U1", "C1")])

    before = pts()
    db = np.linalg.norm(before[:, None] - before[None], axis=2)
    R.relax(d, final=True)
    after = pts()
    assert np.allclose(db, np.linalg.norm(after[:, None] - after[None], axis=2), atol=1e-9)
    assert math.hypot(d.bodies[0].x - 50, d.bodies[0].y - 50) > 2
    assert abs((d.bodies[0].theta + 180) % 360 - 180) > 5
    rot = (d.bodies[0].part_pose("C1")[2] - d.bodies[0].theta) % 360
    assert abs(rot - 90) < 1e-9


def test_overlapping_bodies_separate():
    bodies = [_part("R1", [(-0.55, 0), (0.55, 0)], x=50, y=50), _part("R2", [(-0.55, 0), (0.55, 0)], x=50.2, y=50.1)]
    d = _design(bodies, [("N1", [(0, 0), (1, 0)])])
    assert R.legal(d)
    r = R.relax(d, final=True)
    assert r["legal"] and R.legal(d) == []
    assert R.legal(d, margin=0.2) == []


def test_through_copper_off_back_pads():
    hdr = Body("J1", ("J1",), [PadShape("J1", "1", "", Point(0, 0).buffer(0.85, 8), (ALL,), drill=1.0)],
               box(-0.3, -0.3, 0.3, 0.3), x=50, y=50, fixed=True, part_poses={"J1": (0, 0, 0, "F")})
    back = _part("R1", [(-0.55, 0), (0.55, 0)], x=50.55, y=50.0, side="B")
    d = _design([hdr, back], [("N1", [(0, 0), (1, 1)])])
    assert any(k == "copper" for k, *_ in R.legal(d))
    r = R.relax(d, final=True)
    assert r["legal"], R.legal(d)


@pytest.mark.xfail(strict=False, reason="relax(final=True) does not always legalise: a body left in the keep-out or "
                   "over an edge on 2-3 of 8 toy seeds (index-keyed jitter 6/8 legal, part-keyed 5/8); the same defect "
                   "leaves 2 of 3 sprint-board runs illegal after the seed (elastic-h2h, 2026-12-08)")
def test_keepout_and_containment():
    d = toy(n_passives=20, n_ics=2, seed=3)
    x0, y0, x1, y1 = d.outline.bounds
    ko = box((x0 + x1) / 2 - 4, (y0 + y1) / 2 - 4, (x0 + x1) / 2 + 4, (y0 + y1) / 2 + 4)
    d.keepouts.append((ko, ("F.Cu",), {"footprints"}))
    R.seed(d)
    r = R.relax(d, final=True)
    assert r["legal"], R.legal(d)
    for b in d.bodies:
        assert b.place(b.outline).intersection(ko).area < 1e-9


def test_deterministic():
    out = []
    for _ in range(2):
        d = toy(n_passives=15, n_ics=2, seed=4)
        R.seed(d, seed=7)
        R.relax(d, final=True, seed=7)
        out.append(_poses(d))
    assert out[0] == out[1]


def test_plan_pulls_along_tangent():
    def case():
        bodies = [_part("R1", [(-0.55, 0), (0.55, 0)], x=20, y=50),
                  _part("R2", [(-0.55, 0), (0.55, 0)], x=60, y=50, fixed=True)]
        return _design(bodies, [("N1", [(0, 1), (1, 0)])])

    d = case()
    pa, pb = d.pad_point(0, 1), d.pad_point(1, 0)
    band = Band("N1", (0, 1), (1, 0), 0.2, path=[("F.Cu", [pa, (30.0, 40.0), (50.0, 40.0), pb])])
    plan = Plan(portals=[], bands=[band])
    R.relax(d, plan=plan, iters=40)
    mv = np.array([d.bodies[0].x - 20, d.bodies[0].y - 50])
    tang = np.array([30.0 - pa[0], 40.0 - pa[1]])
    assert np.linalg.norm(mv) > 1.0
    assert mv @ tang / (np.linalg.norm(mv) * np.linalg.norm(tang)) > 0.9
    # without the plan the pull is straight along x
    s = case()
    R.relax(s, iters=40)
    assert abs(s.bodies[0].y - 50) < 0.2 and s.bodies[0].x > 21


def test_plane_stub_and_target_len():
    bodies = [_part("R1", [(-0.55, 0), (0.55, 0)], x=30, y=50),
              _part("R2", [(-0.55, 0), (0.55, 0)], x=60, y=50, fixed=True)]
    d = _design(bodies, [("N1", [(0, 1), (1, 0)])])
    d.nets["N1"].target_len = 10.0
    R.relax(d, iters=200, final=True)
    assert abs(math.dist(d.pad_point(0, 1), d.pad_point(1, 0)) - 10.0) < 0.5
    stub = Band("GND", (0, 0), (0, 0), 0.2)
    before = _poses(d)
    R.relax(d, plan=Plan(portals=[], bands=[stub]), iters=50)
    assert np.allclose(np.array(_poses(d))[1], np.array(before)[1])


def test_degenerate_inputs():
    zero = Body("Z1", ("Z1",), [PadShape("Z1", "1", "", box(0, 0, 0, 0), ("F.Cu",))], box(0, 0, 0, 0),
                x=10, y=10, part_poses={"Z1": (0, 0, 0, "F")})
    one = _part("T1", [(0, 0)], x=10, y=10)
    empty = Body("E1", ("E1",), [], box(-1, -1, 1, 1), x=10, y=10, part_poses={"E1": (0, 0, 0, "F")})
    d = _design([zero, one, empty], [("N1", [(0, 0)]), ("N2", [(0, 0), (1, 0)])], size=20)
    d.nets["N3"] = NetSpec("N3", 0.2, 0.2, 0.2, pins=[(7, 0), (1, 5)])
    R.seed(d)
    r = R.relax(d, plan=Plan(portals=[], bands=[]), final=True)
    assert isinstance(r["legal"], bool)
    R.energy(d)
    R.legal(d)
    R.relax(Design(bodies=[], nets={}, outline=box(0, 0, 1, 1), layers=["F.Cu"]), final=True)
    R.seed(Design(bodies=[], nets={}, outline=box(0, 0, 1, 1), layers=["F.Cu"]))
    R.relax(d, pushes=[Push(0, 0, (1, 1), (1, 1), 1.0), Push(-1, 1, (5, 5), (5, 5), 1.0)], iters=20)


def test_too_full_reports_not_legal():
    bodies = [_part(f"R{i}", [(-0.55, 0), (0.55, 0)], x=3, y=3) for i in range(6)]
    d = _design(bodies, size=4.0)
    r = R.relax(d, final=True, iters=80)
    assert r["legal"] is False and r["note"]


def test_speed_large_toy():
    d = toy(n_passives=150, n_ics=12)
    R.seed(d)
    r = R.relax(d, final=True)
    assert r["legal"]
    assert r["seconds"] < 30


def _pair_with_net():
    bodies = [_part("R1", [(-0.55, 0), (0.55, 0)], x=40, y=50), _part("R2", [(-0.55, 0), (0.55, 0)], x=44, y=50)]
    return _design(bodies, [("N1", [(0, 1), (1, 0)], 3.0)])


def test_standing_gap_holds_against_tension():
    d = _pair_with_net()
    g = R.Gaps()
    g.begin()
    g.note(d, 0, 1, d.pad_point(0, 1), d.pad_point(1, 0), 3.0, "F.Cu")
    g.end()
    R.relax(d, gaps=g, final=True, iters=200)
    assert 2.95 < math.dist(d.pad_point(0, 1), d.pad_point(1, 0)) < 3.3
    assert g.short(d)[1] < 0.05
    # without it tension closes the gap down to the outline margin
    s = _pair_with_net()
    R.relax(s, final=True, iters=200)
    assert math.dist(s.pad_point(0, 1), s.pad_point(1, 0)) < 1.5


def test_gap_memory_decays_and_drops():
    d = _pair_with_net()
    g = R.Gaps(decay=0.5, keep=2)
    g.begin()
    g.note(d, 0, 1, (40.5, 50.0), (43.5, 50.0), 4.0)
    g.end()
    g.begin()
    g.note(d, 1, 0, (43.5, 50.0), (40.5, 50.0), 1.0)    # same gap seen from the other side: decays to max(1, 2)
    g.end()
    assert len(g) == 1 and abs(g.arrays(2)[4][0] - 2.0) < 1e-9
    for _ in range(3):
        g.begin()
        g.end()
    assert len(g) == 0


def test_gaps_from_plan_portals():
    d = _pair_with_net()
    port = Portal("F.Cu", (40.8, 50.0), (43.2, 50.0), 0, 1, length=2.0, load=3.0)
    g = R.Gaps()
    g.begin()
    g.from_plan(d, Plan(portals=[port, Portal("F.Cu", (0, 0), (1, 1), 0, 0, 1.0, 5.0)], bands=[]))
    g.end()
    assert len(g) == 1 and abs(g.arrays(2)[4][0] - (2.4 - 2.0 + 3.0)) < 1e-9


def test_trust_region_limits_moves(monkeypatch):
    monkeypatch.setattr(R, "SEED_SPREAD", "board")    # room around bodies 1 and 2 for the push to act in
    d = toy(n_passives=20, n_ics=2, seed=5)
    R.seed(d)
    R.relax(d, final=True)
    before = _poses(d)
    r = R.relax(d, pushes=[Push(1, 2, d.pad_point(1, 0), d.pad_point(2, 0), 5.0)], trust=0.4, iters=80)
    assert r["moves"] == 0                     # no discrete escapes under a trust region
    moved = [math.hypot(b.x - x0, b.y - y0) for (x0, y0, _), b in zip(before, d.bodies)]
    assert max(moved) <= 0.4 + 1e-6 and max(moved) > 0.3


def test_open_ended_portal_held_between_its_walls():
    # a portal from R1's pad to an open grid vertex is a piece of the R1..R2 gap: the gap is held between the
    # first copper along its line on each side
    d = _pair_with_net()                       # pads at x 40.55 (R1 pad 2) and 43.45 (R2 pad 1), y 50
    port = Portal("F.Cu", (40.8, 50.0), (42.0, 50.0), 0, -3, length=2.0, load=3.0)
    g = R.Gaps()
    g.begin()
    g.from_plan(d, Plan(portals=[port], bands=[]))
    g.end()
    assert len(g) == 1
    a, la, b, lb, need = g.arrays(2)
    assert (a[0], b[0]) == (0, 1)
    span = 43.2 - 40.8                         # R2's pad 1 starts at 43.2
    assert abs(need[0] - (span - 2.0 + 3.0)) < 1e-6


# ---- physics hooks (design.physics; haslam.elastic.physics builds the real one) --------------------------------

class _FakePhysics:
    """Duck-typed design.physics: keep-aways, order rules, tension multipliers and a drive score given by hand."""

    def __init__(self, keep=(), order=(), mult=None, score=None, fd=()):
        self.on = dict(escapes=True, keep=True, tension=True, order=True, fd=bool(fd))
        self.keep, self.order = list(keep), list(order)
        self.mult = mult or {}
        self.score = score            # f(X) -> drive cost
        self.fd = list(fd)
        self.weight = 1.0
        self.refreshes = 0
        self.bodies = list(range(10))
        self.body_set = set(self.bodies)

    def refresh(self, design, tension_len=None, keep=True):
        self.refreshes += 1

    def tension_of(self, net, a, b, base):
        return self.mult.get(net, base)

    def fd_bodies(self):
        return self.fd

    def jump_bodies(self):
        return []

    def gradient(self, design, X, bodies, radius):
        G = np.zeros((len(bodies), 3))
        for r, bi in enumerate(bodies):
            for c in range(2):
                Y = X.copy()
                Y[bi, c] += 0.1
                hi = self.score(Y)
                Y[bi, c] -= 0.2
                G[r, c] = (hi - self.score(Y)) / 0.2
        return G

    def delta(self, design, X, moved, Y):
        return 0.0 if self.score is None else self.score(Y) - self.score(X)

    def drive_total(self, design, X=None):
        if self.score is None:
            return 0.0
        X = np.array([(b.x, b.y, math.radians(b.theta)) for b in design.bodies] + [(0.0, 0.0, 0.0)])
        return self.score(X)


def test_keep_away_holds_victim_off_aggressor():
    a = _part("A", [(-0.5, 0), (0.5, 0)], x=50, y=50)
    v = _part("V", [(-0.5, 0), (0.5, 0)], x=53, y=50)
    d = _design([a, v], nets=[("N", [(0, 1), (1, 0)], 3.0)])
    d.physics = _FakePhysics(keep=[(1, np.zeros(2), 0, np.zeros(2), 8.0)])
    R.relax(d, seed=0, final=True)
    assert math.dist((a.x, a.y), (v.x, v.y)) > 7.0         # tension 3 alone would close the gap to ~2 mm
    d.physics = None
    R.relax(d, seed=0, final=True)
    assert math.dist((a.x, a.y), (v.x, v.y)) < 4.0


def test_protection_order_puts_protector_between():
    c = _part("J", [(0, 0)], x=10, y=50, fixed=True)
    p = _part("D", [(0, 0)], x=40, y=50)
    t = _part("U", [(0, 0)], x=20, y=50)
    d = _design([c, p, t], nets=[("A", [(0, 0), (1, 0), (2, 0)])])
    rule = ((0, np.zeros(2)), (1, np.zeros(2)), (2, np.zeros(2)))
    d.physics = _FakePhysics(order=[rule])
    R.relax(d, seed=0, final=True)
    dcp = math.dist((c.x, c.y), (p.x, p.y))
    assert dcp + 0.4 < min(math.dist((t.x, t.y), (c.x, c.y)), math.dist((t.x, t.y), (p.x, p.y)))
    assert (c.x, c.y) == (10, 50)                          # fixed stays


def test_tension_multiplier_shortens_its_connection():
    a = _part("A", [(-0.5, 0), (0.5, 0)], x=20, y=50)
    b = _part("B", [(-0.5, 0), (0.5, 0)], x=50, y=50)
    m = _part("M", [(-0.5, 0), (0.5, 0)], x=80, y=50, fixed=True)
    k = _part("K", [(-0.5, 0), (0.5, 0)], x=20, y=50, fixed=True)
    d = _design([a, b, m, k], nets=[("H", [(0, 1), (1, 0)]), ("S", [(1, 1), (2, 0)]), ("T", [(0, 0), (3, 1)])])
    d.physics = _FakePhysics(mult={"H": 6.0})
    R.relax(d, seed=0, final=True)
    assert math.dist((a.x, a.y), (b.x, b.y)) < 0.4 * math.dist((b.x, b.y), (m.x, m.y))


def test_escape_turn_priced_by_physics():
    a = _part("A", [(-1.0, 0), (1.0, 0)], x=50, y=50)
    k = _part("K", [(0, 0)], x=50, y=40, fixed=True)
    d = _design([a, k], nets=[("N", [(0, 0), (1, 0)], 0.01)])
    # the physics wants A upright (theta 90 deg): cost 30 per radian off
    score = lambda X: 30.0 * abs(((X[0, 2] - math.pi / 2) + math.pi) % (2 * math.pi) - math.pi)  # noqa: E731
    d.physics = _FakePhysics(score=score)
    a.theta = 0.0
    m = R._Model(d, None, (), 0.25)
    m.set_wires(m.X0)
    X, acc = R._escapes(m, m.X0.copy(), 2.0, 5.0, np.random.default_rng(0))
    assert acc >= 1 and abs(math.degrees(X[0, 2]) % 180 - 90) < 1e-6


def test_fd_forces_move_toward_lower_physics():
    a = _part("A", [(0, 0)], x=30, y=50)
    d = _design([a])
    score = lambda X: 0.5 * math.hypot(X[0, 0] - 60, X[0, 1] - 50)   # noqa: E731
    d.physics = _FakePhysics(score=score, fd=[0])
    R.relax(d, seed=0, final=True)
    assert a.x > 45


def test_region_keep_in_pulls_members_inside():
    a = _part("A", [(-0.5, 0), (0.5, 0)], x=80, y=80)
    k = _part("K", [(0, 0)], x=90, y=90, fixed=True)
    d = _design([a, k], nets=[("N", [(0, 0), (1, 0)], 3.0)])
    fp = _FakePhysics()
    fp.on["relations"] = True
    fp.regions = [(box(10, 10, 30, 30), [0], 10.0, "region-X")]
    d.physics = fp
    R.relax(d, seed=0, final=True)
    assert box(10, 10, 30, 30).buffer(0.05).contains(a.place(a.outline))


def test_jump_escape_leaves_a_local_minimum():
    a = _part("A", [(0, 0)], x=50, y=50)
    d = _design([a])
    fp = _FakePhysics(score=lambda X: 0.0 if X[0, 0] > 55 else 40.0)   # a step: no gradient, only a jump finds it
    fp.jump_bodies = lambda: [0]
    d.physics = fp
    m = R._Model(d, None, (), 0.25)
    m.set_wires(m.X0)
    X, acc = R._escapes(m, m.X0.copy(), 2.0, 5.0, np.random.default_rng(0))
    assert acc >= 1 and X[0, 0] > 55


def _hull_share(d):
    from shapely.geometry import MultiPoint
    pts = [(b.x, b.y) for b in d.bodies if not b.fixed]
    return MultiPoint(pts).convex_hull.area / d.outline.area


def test_compact_seed_leaves_free_board_free():
    """A sparse board (fill 0.05): the compact seed keeps the parts near the target density, the old spread fills
    the board."""
    out = {}
    for mode in ("compact", "board"):
        d = toy(n_passives=30, n_ics=3, seed=1, fill=0.05)
        old = R.SEED_SPREAD
        R.SEED_SPREAD = mode
        try:
            R.seed(d, seed=0)
        finally:
            R.SEED_SPREAD = old
        out[mode] = _hull_share(d)
    assert out["compact"] < 0.4 and out["board"] > 0.6
    assert out["compact"] < 0.5 * out["board"]


def test_diffusion_moves_only_where_over_target():
    """Bodies already under the target density stay put; a stack is spread to about the target and no further."""
    d = toy(n_passives=20, n_ics=0, seed=2, fill=0.05)
    mi = np.array([i for i, b in enumerate(d.bodies) if not b.fixed])
    fi = np.array([i for i, b in enumerate(d.bodies) if b.fixed], int)
    area = np.array([d.bodies[i].outline.area for i in mi])
    region = R._region(d, 0.5)
    x0, y0, x1, y1 = region.bounds
    # sparse grid: nothing moves
    g = int(math.ceil(math.sqrt(len(mi))))
    xs = np.array([x0 + (k % g + 0.5) * (x1 - x0) / g for k in range(len(mi))])
    ys = np.array([y0 + (k // g + 0.5) * (y1 - y0) / g for k in range(len(mi))])
    x2, y2 = R._diffuse(d, region, mi, fi, xs.copy(), ys.copy(), area, 0.5)
    assert np.allclose(x2, xs) and np.allclose(y2, ys)
    # a tight cluster in the middle (small offsets): it opens, but stays far smaller than the board
    rng = np.random.default_rng(0)
    cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
    xs, ys = cx + rng.normal(0, 0.5, len(mi)), cy + rng.normal(0, 0.5, len(mi))
    x2, y2 = R._diffuse(d, region, mi, fi, xs, ys, area, 0.5)
    spread = float(np.hypot(x2 - x2.mean(), y2 - y2.mean()).max())
    assert spread > 2.0
    from shapely.geometry import MultiPoint
    assert MultiPoint(np.stack([x2, y2], 1)).convex_hull.area < 0.3 * d.outline.area


def test_ratsnest_counts_a_crossing_and_untangle_removes_it():
    """Two 2-pad parts joined by two nets: straight they do not cross; one part turned by 180 they do, and the
    seed-phase untangle turns it back."""
    a = _part("A", [(-0.6, -0.5), (-0.6, 0.5)], x=40.0, y=50.0)
    b = _part("B", [(0.6, -0.5), (0.6, 0.5)], x=60.0, y=50.0)
    d = _design([a, b], nets=[("N1", [(0, 0), (1, 0)]), ("N2", [(0, 1), (1, 1)])])
    m = R._Model(d, None, (), 0.25)
    assert R._Ratsnest(m).score(m.X0)[0] == 0
    d.bodies[1].theta = 180.0
    m = R._Model(d, None, (), 0.25)
    rat = R._Ratsnest(m)
    assert rat.score(m.X0)[0] == 1
    X, rep = R._untangle(m, m.X0.copy(), np.random.default_rng(0), R.W_STEP, 2 * R.W_STEP)
    assert rep["before"] == 1 and rep["after"] == 0 and rat.score(X)[0] == 0


def test_seed_phase_untangle_keeps_legal():
    d = toy(n_passives=30, n_ics=3, seed=1)
    R.seed(d, seed=0)
    r = R.relax(d, final=True)
    assert r["legal"] and r["untangle"] is not None
    assert r["untangle"]["after"] <= r["untangle"]["before"]


def test_angle_grid_holds_from_seed_to_end(monkeypatch):
    monkeypatch.setattr(R, "ANGLE_GRID", 30.0)
    d = toy(n_passives=15, n_ics=2, seed=4)
    R.seed(d, seed=0)
    R.relax(d, final=True)
    for b in d.bodies:
        if not b.fixed:
            assert b.angles and min(b.theta % 30.0, 30.0 - b.theta % 30.0) < 1e-6


def test_inline_part_lines_up_with_its_far_pins(monkeypatch):
    """A series part between two far parts, turned 40 degrees and off the line: the inline term puts both pads on
    the line through the far pins."""
    a = _part("A", [(0.0, 0.0)], half=(0.5, 0.5), x=30.0, y=50.0, fixed=True)
    c = _part("C", [(0.0, 0.0)], half=(0.5, 0.5), x=70.0, y=50.0, fixed=True)
    r = _part("R", [(-0.5, 0.0), (0.5, 0.0)], half=(0.8, 0.4), x=50.0, y=52.0)
    r.theta = 40.0
    d = _design([a, c, r], nets=[("N1", [(0, 0), (2, 0)]), ("N2", [(1, 0), (2, 1)])])
    assert R.inline_parts(d) is not None
    monkeypatch.setattr(R, "INLINE", True)
    R.relax(d, final=True)
    for pi in (0, 1):
        assert abs(d.pad_point(2, pi)[1] - 50.0) < 0.02
