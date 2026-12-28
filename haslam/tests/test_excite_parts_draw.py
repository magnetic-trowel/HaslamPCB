# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.excite.beliefs.Parts: the values of a part nobody identified come from one possible part, the same for all of its text."""
from dataclasses import replace
import math
from statistics import NormalDist

import numpy as np
import pytest

from haslam.excite import generics, heat as H, params as PA
from haslam.excite.beliefs import Ledger, Param, Parts, Unknown, corners, lookup
from haslam.excite.harm import robust
from haslam.parts.generic_joint import Component, Population

R = np.exp(np.linspace(math.log(5), math.log(50), 60))          # mOhm; the capacitance falls as the resistance rises
C = 9000 / R * np.exp(.1 * np.sin(7 * np.arange(60)))           # pF


def _pop(key="fet", vectors=np.c_[R, C], comps=None, names=("rds_on_mohm", "coss_pF"), unit=0.):
    n = len(vectors)
    comps = comps or np.zeros(n, int)
    return Population((key,), names, tuple(Component(f"kind {k}", 1 / (max(comps) + 1)) for k in range(max(comps) + 1)), np.array(comps), vectors,
                      np.full(n, 1 / n), tuple(map(str, range(n))), float(n), np.zeros((len(names),) * 2), np.full(len(names), unit), {}, "test")


def _fet(subject, text, pop, part=None, lo=(6, 200), hi=(45, 1500)):
    return [Param(subject, n, math.sqrt(a * b) * s, a * s, b * s, "", "prior", "", Unknown(pop, q, s, text, part or subject))
            for n, q, s, a, b in (("R_on_ohm", "rds_on_mohm", 1e-3, lo[0], hi[0]), ("C_sw_F", "coss_pF", 1e-12, lo[1], hi[1]))]


OTHER = [Param("heat", "T_amb_C", 25., 25., 50., "", "prior", ""), Param("heat", "h_W_m2K", 10., 8., 20., "", "prior", "")]


def test_the_values_of_one_part_come_from_one_real_part():
    pairs = {(round(a, 9), round(b, 9)) for a, b in zip(R, C)}
    for p in corners(_fet("c", "FET", _pop()), seed=2)[1:]:
        assert (round(p["c", "R_on_ohm"] * 1e3, 9), round(p["c", "C_sw_F"] * 1e12, 9)) in pairs


def test_parts_of_one_text_are_one_part_and_others_are_not():
    a, b, c = _fet("a", "FET", _pop()), _fet("b", "FET", _pop()), _fet("c", "FET SOT-23", _pop())
    pts = corners(a + b + c, seed=1)[1:17]
    r = lambda s: np.array([p[s, "R_on_ohm"] for p in pts])
    assert np.array_equal(r("a"), r("b")) and abs(np.corrcoef(r("a"), r("c"))[0, 1]) < .7
    # the spread from piece to piece is each one's own, and small
    pop = _pop(unit=.1)
    pts = corners(_fet("a", "FET", pop) + _fet("b", "FET", pop), seed=1)[1:17]
    d = np.log(r("a") / r("b"))
    assert 0 < np.abs(d).max() <= .2


def test_every_other_parameter_keeps_its_points_bit_for_bit():
    alone, beside = corners(OTHER, seed=3), corners(OTHER + _fet("c", "FET", _pop()), seed=3)
    assert all(b[k] == v for a, b in zip(alone, beside) for k, v in a.items())
    assert len(alone) == len(beside)


def test_the_hypercube_takes_one_part_from_every_share_of_the_population():
    parts = Parts(_fet("c", "FET", _pop()), 12, 0, lambda p: p["c", "R_on_ohm"])
    assert sorted(r // 5 for r in parts.rows[("fet", "FET")][1:13]) == list(range(12))


def test_the_worst_share_of_the_parts_is_represented_by_its_mean_harm():
    """A few parts far worse than the rest: the middle one of the last sixteenth hides them from a mean."""
    r = np.r_[np.linspace(5, 10, 60), 10, 10, 12, 50]                    # the last sixteenth: 10, 10, 12, 50
    ps = _fet("c", "FET", _pop(vectors=np.c_[r, 9000 / r]))[:1]
    parts = Parts(ps, 16, 0, lambda p: p["c", "R_on_ohm"])
    drawn = sorted(r[i] for i in parts.rows["fet", "FET"][1:17])
    assert drawn[-1] == 12                                               # nearest their mean, 20.5
    assert np.abs(np.array(drawn[:-1]) - np.sort(r)[:60].reshape(15, 4).mean(1)).max() < .1


def test_the_parts_of_several_texts_are_paired_without_correlation():
    ps = [p for i in range(6) for p in _fet(f"c{i}", f"FET {i}", _pop())[:1]]
    for seed in range(5):
        rows = np.array([Parts(ps, 16, seed).rows["fet", f"FET {i}"][1:17] for i in range(6)])
        assert all(sorted(r) == sorted(rows[0]) for r in rows)
        z = np.array([NormalDist().inv_cdf((i + .5) / 16) for i in range(16)])[rows.argsort(1).argsort(1)]
        assert np.abs(np.corrcoef(z) - np.eye(6)).max() < .1          # by chance .6
    # the pairing does not know the harm
    a, b = (Parts(ps, 16, 3, lambda p: sum(k(i) * p[f"c{i}", "R_on_ohm"] for i in range(6))).rows for k in (lambda i: 1 + i, lambda i: 9 - i))
    assert all(a[k][1:17] == b[k][1:17] for k in a)


def test_a_part_is_at_its_own_end_alone_and_nearer_the_middle_among_many():
    ps = [p for i in range(16) for p in _fet(f"c{i}", f"FET {i}", _pop())[:1]]
    watts = lambda n: lambda p: sum(p[f"c{i}", "R_on_ohm"] for i in range(n))
    share = lambda n: np.mean(R * 1e-3 <= corners(ps[:n], score=watts(n))[-1]["c0", "R_on_ohm"] * (1 + 1e-9))
    assert share(1) == pytest.approx(.95, abs=.02)
    assert share(4) == pytest.approx(.79, abs=.03) and share(16) == pytest.approx(.66, abs=.03)          # Phi(1.645 / sqrt(k))


def _true(harm, k, one):
    rng = np.random.default_rng(0)
    i = np.repeat(rng.integers(60, size=(20000, 1)), k, 1) if one else rng.integers(60, size=(20000, k))
    t = np.sort(harm(R[i]))
    return t[-4000:].mean(), np.quantile(t, .95)


@pytest.mark.parametrize("name,harm,sign", [("ripple of parallel capacitors", lambda r: 1 / (1 / r).sum(-1), 1), ("the hottest of them", lambda r: r.max(-1), -1)])
def test_the_shared_draw_keeps_a_worse_and_a_better_case(name, harm, sign):
    """Ten equal parts: in parallel one unknown resistance is worse than ten that average out, for the hottest one it is better."""
    k = 10
    one, own = _true(harm, k, True), _true(harm, k, False)
    assert sign * (one[0] - own[0]) > .02 * one[0]
    for true, text in ((one, lambda i: "C"), (own, lambda i: f"C {i}")):
        ps = [p for i in range(k) for p in _fet(f"c{i}", text(i), _pop())[:1]]
        h = lambda p: float(harm(np.array([p[f"c{i}", "R_on_ohm"] for i in range(k)]))) * 1e3
        got = [[h(p) for p in corners(ps, seed=s, score=h)] for s in range(8)]
        assert np.median([robust(g)[0] for g in got]) == pytest.approx(true[0], rel=.17), (name, text(1))      # (the design point is 14 to 16 % high where the harm levels off)
        assert np.median([max(g) for g in got]) >= .95 * true[1]


def test_kinds_a_text_leaves_open_are_not_averaged_in_the_worst_point():
    """Two kinds of can, ten times apart, and nothing says how often each is meant: the vertices are the ends of the better and of the worse."""
    v = np.r_[np.linspace(10, 20, 40), np.linspace(100, 200, 40)]
    pop = _pop(vectors=v[:, None], comps=[0] * 40 + [1] * 40, names=("esr_mohm",))
    p = Param("C1", "ESR_ohm", .05, .01, .2, "ohm", "prior", "", Unknown(pop, "esr_mohm", 1e-3, "100uF", "C1"))
    pts = corners([p])
    assert pts[-1]["C1", "ESR_ohm"] == pytest.approx(.195, abs=.006) and pts[-2]["C1", "ESR_ohm"] == pytest.approx(.0105, abs=.001)


def test_a_limit_is_told_by_the_share_of_the_parts_that_keep_it():
    ps = _fet("c", "FET", _pop())[:1]
    parts = Parts(ps, 16, 0, lambda p: p["c", "R_on_ohm"])
    pts = corners(ps, parts=parts)
    u = lambda lim, noise=0.: [p["c", "R_on_ohm"] / lim * (1 + noise * math.sin(9 * i)) for i, p in enumerate(pts)]
    assert parts.holds(u(.02))["holds"] == pytest.approx(np.mean(R <= 20), abs=.02) and parts.holds(u(.02))["text"] == "FET"
    assert parts.holds(u(.02, .1))["holds"] == pytest.approx(np.mean(R <= 20), abs=.12)
    assert parts.holds(u(.004))["holds"] == 0                            # every possible part breaks it
    assert parts.holds(u(1.)) is None                                    # none does
    assert parts.holds([1.2 + .1 * math.sin(5 * i) for i in range(21)]) is None        # broken, but not by this part


def test_the_two_bands_of_the_evaluator_see_the_same_fet(monkeypatch):
    """The switching corners and the heat band's draw from their own seeds; R_on, C_sw and the cell's other values stay together."""
    pop = _pop()
    monkeypatch.setattr(generics, "population", lambda text: {"r_on_ohm": (pop, "rds_on_mohm", 1e-3)})
    found = {"r_on_ohm": (.015, .006, .045, generics.MARK + "x")}
    un = PA._unknown("N-FET", "r_on_ohm", found, "c")
    assert un.key == ("fet", "N-FET") and PA._unknown("N-FET", "r_on_ohm", {"r_on_ohm": (.01, .01, .01, generics.STATED)}, "c") is None
    r, c = _fet("c", "N-FET", pop)
    P = {"cell:c": dict(R_on=replace(r, unknown=un), C_sw=c, I=Param("c", "I_A", 2., 1., 3., "A", "prior", ""), V=Param("c", "V_V", 12., 12., 12., "V", "board", ""))}
    a = corners(P["cell:c"].values(), seed=0, parts=H.part_draws(P, 16, 0))
    b = corners([replace(P["cell:c"]["R_on"], subject="heat:U1")], seed=2, parts=H.part_draws(P, 16, 0))
    assert [p["c", "R_on_ohm"] for p in a] == [p["heat:U1", "R_on_ohm"] for p in b]
    L = Ledger()
    L.add(P["cell:c"]["R_on"])
    assert set(L.rows()[0]) == {"subject", "name", "typ", "lo", "hi", "unit", "source", "basis"}
    assert not H.part_draws({"cell:c": dict(I=P["cell:c"]["I"])}, 16, 0)


def test_a_diode_of_known_kind_and_ratings_has_its_own_forward_drop():
    """The class range 0.3 .. 0.5 V is that of a small low-voltage Schottky; a 100 V one drops 0.8 V at its rated current."""
    from types import SimpleNamespace as NS
    cell = dict(id="c", cls="buck", src="cell:c", vin="VIN", vout="5V", sw="SW", ctrl="U1", rect="D1", ind="L1")
    dcp = NS(loads=[], self_loads=[], feeds={"5V": dict(kind="cell", cell=cell, ref="U1"), "VIN": dict(kind="linear", ref="D2")})
    bd = NS(part_kind={"D1": ("diode",), "D2": ("diode",)}, net_of={})
    drop = lambda text, amps=None: {p.subject: p for p in H.params(bd, dcp, {}, {}, {"D1": text, "D2": text}, amps) if p.name == "V_f_V"}
    e = generics.G.estimate("diode", "vf_V", dict(vrrm_V=100., if_avg_A=1.), "Schottky")
    got = drop("Schottky 100V 1A")
    assert {r: (p.typ, p.lo, p.hi) for r, p in got.items()} == {f"heat:{r}": pytest.approx((e.typ, e.low, e.high)) for r in ("D1", "D2")} and e.typ > .6
    # at the current it carries: less than at its rating, and the spread of the curves between the two on top
    p = drop("Schottky 100V 1A", {"D1": .1})["heat:D1"]
    assert p.typ < e.typ and p.hi / p.lo > e.high / e.low and "at the 0.1 A it carries" in p.basis and p.unknown.scale == pytest.approx(p.typ / e.typ)
    # a rectifier of no kind, no ratings, or a chip: the range over the records of its kind, or of both (a series diode's: test_excite_dc)
    for text in ("D", "Schottky", "TVS 100V 1A", "synchronous converter Schottky 100V 1A"):
        assert drop(text)["heat:D1"].basis.count("ASSUMED: no record names it; the range over") == 1
    # a part the library names: what its record prints
    p = H.forward_drop("D1", None, {"D1": "SS34-E3/57T D_SMA"}, None)
    assert p.source == "part_table" and p.unknown is None and p.typ == lookup("SS34-E3/57T D_SMA")["vf_V"][0]


def test_a_diodes_forward_drop_and_capacitance_come_from_one_part():
    """The switching band draws C_j and the heat band V_f: at every corner both are those of one possible diode."""
    text = "D_Schottky 40V 3A Diode_SMD:D_SMA"
    vf, found = H.forward_drop("D1", None, {"D1": text}, None), generics.facts(text)
    csw = Param("c", "C_sw_F", *found["cj_F"][:3], "F", "prior", "", PA._unknown(text, "cj_F", found, "c rectifier"))
    assert vf.unknown.key == csw.unknown.key and vf.unknown.population is csw.unknown.population
    P = {"cell:c": dict(C_sw=csw, V_f=vf, I=Param("c", "I_A", 2., 1., 3., "A", "prior", ""), V=Param("c", "V_V", 12., 12., 12., "V", "board", ""))}
    pop = vf.unknown.population.complete()
    real = {(round(c * 1e-12, 16), round(v, 6)) for c, v in pop.vectors[:, [pop.quantities.index(q) for q in ("cj_5V_pF", "vf_V")]]}
    parts = H.part_draws(P, 16, 0)
    a, b = corners([csw], seed=0, parts=parts), corners([vf], seed=2, parts=parts)
    pairs = [(x["c", "C_sw_F"] / parts._of_unit(csw.unknown)[i], y["heat:D1", "V_f_V"] / parts._of_unit(vf.unknown)[i])
             for i, (x, y) in enumerate(zip(a, b))][1:]
    assert all((round(c, 16), round(v, 6)) in real for c, v in pairs)


@pytest.mark.parametrize("k", (1, 4, 16))
@pytest.mark.parametrize("known_shares", (True, False))
def test_the_points_of_a_quantity_with_two_humps_are_parts_of_one_of_them(k, known_shares):
    """A can that may be a polymer one (20 mOhm, 3 A) or an electrolytic one (1 Ohm, 0.2 A): no point has the resistance of the one and the
    ripple rating of the other, or a resistance between them."""
    esr = np.r_[np.linspace(15, 40, 20), np.linspace(300, 3000, 60)]
    amps = np.r_[np.linspace(4, 2, 20), np.linspace(.4, .1, 60)]
    pop = _pop(vectors=np.c_[esr, amps], comps=[0] * 20 + [1] * 60, names=("esr_mohm", "ripple_A"))
    if known_shares:
        pop = replace(pop, components=(Component("polymer", .25, "census"), Component("electrolytic", .75, "census")))
    ps = [Param(f"C{i}", n, *v, "", "prior", "", Unknown(pop, q, s, f"100uF {i}", f"C{i}")) for i in range(k)
          for n, q, s, v in (("ESR_ohm", "esr_mohm", 1e-3, (.3, .02, 2.9)), ("ripple_A", "ripple_A", 1., (.5, .1, 3.9)))]
    real = {(round(a, 6), round(b, 6)) for a, b in zip(esr * 1e-3, amps)}
    for score in (None, lambda p: sum(p[f"C{i}", "ESR_ohm"] for i in range(k)), lambda p: sum(p[f"C{i}", "ripple_A"] - p[f"C{i}", "ESR_ohm"] for i in range(k))):
        for p in corners(ps, seed=1, score=score)[1:]:
            assert all((round(p[f"C{i}", "ESR_ohm"], 6), round(p[f"C{i}", "ripple_A"], 6)) in real for i in range(k))
