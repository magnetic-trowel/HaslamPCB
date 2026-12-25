# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.physics.flat (the place terms as arrays, priced in numba) against place_terms.Terms, and the annealer's
compiled moves of physics parts and macros (haslam.place.slowmoves) against the Python ones they replace."""
import math
import random

import numpy as np
import pytest
from shapely.geometry import box

pytest.importorskip("numba")

from haslam.board.model import Zone
from haslam.physics import build as BU
from haslam.physics import flat as FL
from haslam.physics import priors as PR
from haslam.physics import structures as ST
from haslam.physics.distribution import TransportComp
from haslam.physics.place_terms import Struct, Terms
from haslam.place import engine, slowmoves
from haslam.place.clusters import Layout, Macro
from haslam.place.problem import Problem
from haslam.place.state import State
from place_terms_fixtures import buck_board, cap0402

COMPS = {v for k, v in vars(FL).items() if k.startswith("C_")}


def _term(bv, ref, num):
    p = next(q for q in bv.parts if q.ref == ref)
    k = list(p.pad_num).index(num)
    return ST.Term(p.i, p.pad_lx[k], p.pad_ly[k], 0.6, p.pad_net[k], (k,))


def _every_component(terms):
    """Structures of every component class and reduction, on the buck board."""
    bv = terms.bv
    t = lambda s: _term(bv, *s.split("."))
    gnd = {"GND"}

    def loop(*ts, gh=None):
        T = [t(s) for s in ts]
        n = len(T)
        kinds = ["body" if T[k].i == T[(k + 1) % n].i else "board" for k in range(n)]
        return ST.LoopComp(bv, T, kinds, [0.4] * n, [0.3 if k == "body" else 0.0 for k in kinds], gnd_hop=gh, gnd_nets=gnd,
                           detour=0.125)

    def decap(cap):
        return ST.DecapLoop(bv, loop("U1.1", f"{cap}.1", f"{cap}.2", "U1.3", gh=2), [("In2.Cu", "In1.Cu", 1.2)], "VIN",
                            gnd, lambda h: 0.5 + h, lambda h: 0.3 + 0.5 * h)

    a, b = decap("C2"), decap("C1")
    pair = ST.DecapPairLoop(a, b, loop("U1.1", "C2.1", "C2.2", "U1.3", "C1.2", "C1.1"))
    near = ST.NearestLoopComp([decap("C5"), loop("D1.1", "C5.1", "C5.2", "D1.2", gh=2)])
    pour = {"VIN": [box(2, 2, 18, 12), box(30, 20, 45, 33).difference(box(34, 24, 40, 30))]}
    hops = [(t("J1.1"), t("C2.1")), (t("J1.1"), t("U1.1")), (t("U1.2"), t("L1.1"))]
    rows = [("decap", [a, b, pair], "loopnet"), ("decap", [near], "single"),
            ("decap", [loop("D2.1", "L1.1", "L1.2", "D2.2")], "max"), ("decap", [decap("C1"), decap("C5")], "wparallel"),
            ("decap", [decap("C1"), decap("C5")], "parallel"),
            ("crystal", [ST.CrystalComp(bv, [t("R1.1"), t("R2.1")], [t("U1.4"), t("R2.2")], 9.0, detour=0.1)], "single"),
            ("crystal", [ST.CrystalClearanceComp([t("C5.1"), t("C5.2")], [t("U1.4")], 9.0)], "single"),
            ("antenna", [ST.FeedComp([t("J1.1"), t("R1.1"), t("D1.1"), t("L1.2")], 0.02)], "single"),
            ("power_hop", [ST.TreeLossComp([t("J1.1"), t("U1.1"), t("C2.1"), t("D1.1")], [3.0, -1.5, -1.0, -0.5], 0.3)],
             "single"),
            ("distribution", [TransportComp(hops, [(2.0, (0,)), (0.7, (1, 2)), (0.3, (1,))], 0.125, pour)], "single")]
    for k, (kind, comps, red) in enumerate(rows):
        info = dict(weights=[0.9, 0.4]) if red == "wparallel" else {}
        terms.structs.append(Struct(id=f"x{k}", kind=kind, conf=0.5 + 0.05 * k, alloc=PR.Belief(2.0, "", ""), comps=comps,
                                    reduce=red, labels=[str(q) for q in range(len(comps))], info=info))


@pytest.fixture
def terms(monkeypatch):
    b, brief = buck_board()
    b.footprints.append(cap0402("C5", "VIN", "GND", 24.0, 8.0))
    # two pieces of VIN over part of In2, no plane under the board's right end
    b.zones = [Zone(uuid="g", name="", net="GND", layers=["In1.Cu"], outline=box(0, 0, 40, 35.6)),
               Zone(uuid="v1", name="", net="VIN", layers=["In2.Cu"], outline=box(0, 0, 24, 35.6)),
               Zone(uuid="v2", name="", net="VIN", layers=["In2.Cu"], outline=box(28, 0, 50, 35.6))]
    orig = BU.build_structures

    def build(t):
        orig(t)
        _every_component(t)
    monkeypatch.setattr(BU, "build_structures", build)
    T = Terms(b, brief)
    assert not T.warnings
    return b, T


def test_flat_terms_price_every_component_as_terms_does(terms):
    b, T = terms
    poses = T.bv.pose0()
    F, why = FL.flatten(T, poses)
    assert why is None
    kinds = set(F.F.C.t[:, 0].tolist()) | {k for c in (F.F.C.I,) for k in (FL.C_DECAP,)}
    assert kinds >= COMPS - {FL.C_DECAP}, "a component class without a flat form in this test"
    assert len(F.F.C.D) >= 5
    rng = random.Random(3)
    us = sorted(T.parts())
    pours = moved = 0
    for n in range(1500):
        far = 4.0 if n % 2 else 25.0
        mv = []
        for u in rng.sample(us, rng.choice((1, 1, 1, 2, 3))):
            x, y, _, side = poses[u]
            mv.append((u, (min(max(x + rng.uniform(-far, far), 0), 50), min(max(y + rng.uniform(-far, far), 0), 35),
                           rng.choice((0.0, 90.0, 180.0, 270.0, 33.0)), side)))
        want = T.delta(poses, [u for u, _ in mv], dict(mv))
        assert F.delta(mv) == pytest.approx(want, rel=1e-9, abs=1e-10)
        if rng.random() < 0.6:
            F.commit()
            poses.update(mv)
            moved += want != 0.0
        T.total(poses)
        pours += T.structs[-10].comps[0].mode == "pour"
    assert moved > 500 and 50 < pours < 1450            # both ways of a decap loop were priced
    fresh = Terms(b, T.brief).total(poses)
    assert F.total() == pytest.approx(fresh, rel=1e-9)
    assert F.scratch() == pytest.approx(fresh, rel=1e-9)
    # the pieces too, component by component
    fs = F.F.S
    for q, c in enumerate(c for s in T.structs for c in s.comps):
        assert fs.v[q].sum() == pytest.approx(c.value(T.st), rel=1e-9, abs=1e-12)


def test_unknown_component_is_left_to_python(terms, monkeypatch):
    b, T = terms

    class NewComp(ST.FeedComp):
        pass
    c = T.structs[-3].comps[0]
    T.structs[-3].comps[0] = NewComp(c.T, c.alpha)
    F, why = FL.flatten(T, T.bv.pose0())
    assert F is None and "NewComp" in why
    P = Problem.build(b)
    fa = engine.FastAnnealer(P, State(P), terms=T, seed=1)
    fa.run(cpu_s=1e9, max_moves=2000)
    assert "NewComp" in fa.python_why and fa.stats["moves"] > 1000


def test_a_model_the_flat_form_does_not_follow_is_left_to_python(terms, monkeypatch):
    _, T = terms
    monkeypatch.setattr(ST.CrystalClearanceComp, "value", lambda self, st: 1.0 + self.d_min)
    F, why = FL.flatten(T, T.bv.pose0())
    assert F is None and "x6" in why


def test_the_twister_draws_as_random_does():
    r = random.Random(12)
    mt = np.array(r.getstate()[1], np.int64)
    for k in range(3000):
        n = 1 + r.getrandbits(16) if k % 7 == 0 else 3
        if k % 7 == 0:
            slowmoves._below(mt, 1 << 16)               # getrandbits(16) of a 17-bit bound is not the same draw
            mt = np.array(r.getstate()[1], np.int64)
        assert slowmoves._below(mt, n) == r.randrange(n)
        assert slowmoves._random(mt) == r.random()
    assert mt.tolist() == list(r.getstate()[1])


def _macros(P, rigid):
    i = {p.ref: p.i for p in P.parts}
    off = lambda *v: dict(zip([i["U1"], i["C2"], i["C5"]], v))
    lay = [Layout(offsets=off((0, 0, 0), (-30, 4, 1), (5, 25, 2)), size=(8.0, 8.0), cx=0.0, cy=0.0, cost=0.0),
           Layout(offsets=off((2, 1, 1), (28, -4, 0), (-6, 25, 3)), size=(8.0, 8.0), cx=0.0, cy=0.0, cost=0.1)]
    out = [Macro(members=[i["U1"], i["C2"], i["C5"]], anchor=i["U1"], layouts=lay, structs=[])]
    if rigid:
        o = {i["D2"]: (0, 0, 0), i["L1"]: (40, 0, 0)}
        out.append(Macro(members=list(o), anchor=i["D2"], structs=[], rigid=True,
                         layouts=[Layout(offsets=o, size=(12.0, 8.0), cx=0.0, cy=0.0, cost=0.0)]))
    return out


@pytest.mark.parametrize("case", ["plain", "macros", "rigid", "window"])
def test_compiled_moves_are_the_python_moves(terms, monkeypatch, case):
    """Same draws, same proposals, same decisions, same end state and counts, through the run and the quench."""
    b, T = terms
    # Terms prices about one in 300 moves that change nothing at +-1e-14, the arrays at 0: a sign the decision reads
    delta = T.delta
    monkeypatch.setattr(T, "delta", lambda *a: d if abs(d := delta(*a)) > 1e-11 else 0.0)
    P = Problem.build(b)
    kw = dict(macros=_macros(P, case == "rigid")) if case in ("macros", "rigid") else {}
    if case == "window":
        kw = dict(subset=list(P.mov)[:5], window=(0, P.ncx // 2, 0, P.ncy))
    out = []
    for compiled in (None, False):
        fa = engine.FastAnnealer(P, State(P), terms=T, seed=5, **kw)
        fa._compiled = compiled
        fa.delta_budget = math.inf                       # Python samples its costly parts less, by the clock
        fa.run(cpu_s=1e9, max_moves=16000)
        fa.E.tot[engine.T_LEG] += 1                      # the quench runs whatever the anneal left
        rep = fa.quench(3000)
        out.append((fa.X.tolist(), fa.Y.tolist(), fa.K.tolist(), fa.rng.getstate(), fa.stats, fa.poses, rep))
        assert bool(fa._compiled) is (compiled is None)
        fresh = Terms(b, T.brief).total({fa.ann.uuid[p.i]: fa._pose(p.i) for p in P.parts})
        assert fa.phys == pytest.approx(fresh, rel=1e-9)
    assert out[0] == out[1]
    tried = out[0][4]["by_move"]
    assert {"macro_shift", "macro_rotate", "macro_relayout"} <= set(tried) or case in ("plain", "window")
