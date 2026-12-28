# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Joint draws of a generic part's quantities (haslam.parts.generic_joint)."""
import json
from pathlib import Path

import numpy as np
import pytest

from haslam.circuit import capacitors, values as V
from haslam.excite import generics as X, models as M
from haslam.parts import generic as G, generic_joint as J, library

PAIR = ("dcr_mohm", "isat_A")


def _library(folder, makers=8, series=5, values=4, between=0.0, link=-0.8):
    """Inductor records with DCR = 14 L / side^2 mOhm and Isat = 2 side / sqrt(L) A, times factors of the maker (spread `between`) and of the
    series (spread 0.3, correlation `link`), and 0.05 a part."""
    base = json.loads((library.ROOT / "inductor" / "XAL4020-222MEC.json").read_text())
    rng = np.random.default_rng(3)
    root = np.linalg.cholesky([[1, link], [link, 1]])
    (folder / "inductor").mkdir(parents=True)
    for m in range(makers):
        of_maker = between * rng.normal(size=2)
        for s in range(series):
            side, of_series = 3 + s, 0.3 * root @ rng.normal(size=2)
            for L in 2.0 ** np.arange(values):
                f = np.exp(of_maker + of_series + 0.05 * rng.normal(size=2))
                r = dict(base, mpn=f"M{m}S{s}-{L:g}", manufacturer=f"Maker{m}", family=f"XY{s}00")
                r["package"] = dict(base["package"], body_mm=[side, side, 2])
                r["params"] = {k: dict(typ=float(v)) for k, v in dict(inductance_uH=L, dcr_mohm=14 * L / side ** 2 * f[0],
                                                                      isat_30pct_A=2 * side / L ** .5 * f[1]).items()}
                (folder / "inductor" / f"{r['mpn']}.json").write_text(json.dumps(r))
    return folder


def _spread(p, j):
    """The 5 % and 95 % points of a quantity of a population."""
    v, w = p.vectors[:, j], p.weights
    ok = ~np.isnan(v)
    o = np.argsort(v[ok])
    return np.interp((.05, .95), np.cumsum(w[ok][o]) / w[ok].sum(), v[ok][o])


def test_draws_keep_the_dependence_between_the_quantities_of_a_part(tmp_path):
    p = J.draws("inductor", dict(inductance_uH=4, side_mm=5), PAIR, root=_library(tmp_path / "a"))
    assert p.weights.sum() == pytest.approx(1) and p.vectors.shape == (len(p.weights), 2) and len(p.sources) == len(p.weights)
    c = np.cov(np.log(p.vectors).T, aweights=p.weights)
    assert c[0, 1] / np.sqrt(c[0, 0] * c[1, 1]) < -.6
    lo, hi = _spread(p, 0)
    assert lo < 14 * 4 / 25 < hi
    assert np.sqrt(p.within[0, 0]) == pytest.approx(.05, abs=.02)          # what is left within a series, far below its 0.3 between series
    assert np.isnan(p.unit).all()                                          # no record prints typical and maximum


def test_makers_that_differ_widen_the_draws_for_a_maker_not_seen(tmp_path):
    ask = dict(inductance_uH=4, side_mm=5)
    alike, apart = (J.draws("inductor", ask, PAIR, root=_library(tmp_path / str(b), between=b)) for b in (0., .5))
    width = [np.log(_spread(p, 0)[1] / _spread(p, 0)[0]) for p in (alike, apart)]
    assert width[1] > 1.4 * width[0]
    rows = G.rows("inductor", tmp_path / "0.5")
    m = G.Law(list(rows), "dcr_mohm", ("inductance_uH", "side_mm", "height_mm")).fit()
    assert .2 < np.sqrt(m.ratio * m.s2) < 1.1                              # the spread between makers it was made with, 0.5, from 8 of them


def test_the_draws_take_the_estimates_own_fit(tmp_path):
    """One maker fit: the level, the exponents and the spread of a joint draw are those of generic.Law.fit."""
    facts = ("inductance_uH", "side_mm")
    j = J.Joint(G.rows("inductor", _library(tmp_path)), PAIR, dict.fromkeys(PAIR, facts))
    for q in PAIR:
        one, x = j.laws[q].fit(), np.array([1, *np.log([4, 5])])
        assert np.array_equal(j.mixed[q].b, one.b) and j.mixed[q].new(x) == one.new(x)
        assert {k: v for k, v in j.rest[q].items()} == {j._name(q, j.laws[q].rows[i]): e for i, e in zip(one.order, one.rest)}


def test_draws_are_the_same_at_every_call_and_the_key_names_the_unknown():
    ask = dict(inductance_uH=10, side_mm=4)
    a = J.draws("inductor", ask, PAIR)
    J._draws.cache_clear()
    b = J.draws("inductor", dict(reversed(ask.items())), PAIR)
    assert a is not b and a.key == b.key and np.array_equal(a.vectors, b.vectors, equal_nan=True)
    assert J.draws("inductor", dict(ask, side_mm=5), PAIR).key != a.key


def test_a_text_that_leaves_the_kind_open_is_two_populations_and_no_evidence_is_claimed_for_their_shares():
    p = J.draws("capacitor", dict(capacitance_uF=1e-3, area_mm2=1.28), ("esr_mohm",), ("class 1", "class 2"))
    if not p:
        pytest.skip("too few class 1 records in this library")
    assert [c.name for c in p.components] == ["class 1", "class 2"] and not any(c.basis for c in p.components)
    told = [k for k, c in enumerate(p.components) if not c.reason]
    for k in told:
        one = p.only(k)
        assert one.weights.sum() == pytest.approx(1) and len(one.components) == 1 and len(one.weights) == (p.component == k).sum()
    assert all(c.reason for k, c in enumerate(p.components) if k not in told)


def test_gaps_are_filled_without_touching_what_is_known():
    p = J.draws("inductor", dict(inductance_uH=10, side_mm=4), PAIR)
    c = p.complete()
    known = ~np.isnan(p.vectors)
    assert not known.all() and not np.isnan(c.vectors).any() and np.allclose(c.vectors[known], p.vectors[known])
    drawn = c.at((np.arange(16) + .5) / 16)
    assert drawn.shape == (16, 2) and (np.diff(drawn[:, 0]) >= 0).all()


@pytest.mark.parametrize("known", [dict(inductance_uH=10, side_mm=4), dict(inductance_uH=1e6, side_mm=4), dict(side_mm=4),
                                   dict(inductance_uH=4.7, side_mm=5, height_mm=3, rated_A=4), dict(inductance_uH=68, side_mm=1.58)])
def test_draws_answer_where_the_estimate_does(known):
    p = J.draws("inductor", known, PAIR)
    for q in PAIR:
        assert bool(G.estimate("inductor", q, known)) == (bool(p) and q not in p.refused)


def test_a_bias_beyond_the_records_goes_on_from_their_last_one():
    ask = dict(capacitance_uF=10, area_mm2=5.12, rated_V=50)
    low, high = (J.draws("capacitor", dict(ask, bias_V=v), ("loss_ratio",), "class 2") for v in (24, 40))
    assert bool(low) == bool(high) == bool(G.bias_loss(dict(ask, bias_V=24)))
    assert not low or np.median(high.vectors) > np.median(low.vectors)


def test_a_text_gives_one_population_for_exactly_the_facts_it_is_estimated_for():
    asked = ("N-MOSFET 30V 5A SOT-23", "N-MOSFET 30V 5A 20mohm SOT-23", "Schottky 40V 3A D_SMA", "rectifier 1000V 1A D_SMA", "gate driver SOT-23",
             "10k R_0402", "NMOS")
    for text in asked:
        facts, got = X.facts(text), X.population(text)
        drop = got.pop("V_f_V", None)                                        # a diode's forward drop is no looked-up fact, and of the same part
        assert set(got) == {k for k, v in facts.items() if X.source(v[3]) == "prior"}, text
        assert bool(drop) == ("cj_F" in got) and (not drop or drop[0] is got["cj_F"][0])
        assert len({id(pop) for pop, _, _ in got.values()}) <= 1
        for name, (pop, q, unit) in got.items():
            v = pop.vectors[:, pop.quantities.index(q)] * unit
            lo, hi = np.nanquantile(v, [.01, .99])
            assert lo < facts[name][0] < hi
    assert set(X.population(asked[0])) == {"r_on_ohm", "c_sw_F"} and set(X.population(asked[1])) == {"c_sw_F"}


def test_shares_of_populations_weigh_them_and_name_their_evidence():
    ask, kinds = dict(capacitance_uF=1e-3, area_mm2=1.28), ("class 1", "class 2")
    p = J.draws("capacitor", ask, ("esr_mohm",), kinds, shares=((.25, "counted"), (.75, "counted")))
    if not p or any(c.reason for c in p.components):
        pytest.skip("too few class 1 records in this library")
    assert p.weights[p.component == 0].sum() == pytest.approx(.25) and {c.basis for c in p.components} == {"counted"}


def test_a_can_of_less_than_any_electrolytic_is_none():
    for text, tech in (("22pF X:C_Radial_Special", None), ("10nF X:CP_Radial_D5.0mm_P2.50mm", None), ("0.1uF X:CP_Radial_D5.0mm_P2.50mm", "aluminium electrolytic"),
                       ("470 X:CP_Elec_6.3x7.7", "aluminium electrolytic"), ("330uF 6.3V Sanyo TPB X:D3L", "tantalum polymer")):
        k = capacitors.of(text)
        assert k.tech == tech and bool(k.ambiguous) == (tech is None), text
    assert [V.package(x).through_hole for x in ("E2,5-5", "X:CAP-TH_BD16.0-P7.50", "74th:Capacitor_0603_1608", "X:C_0402_1005Metric")] == [True, True, False, False]


def test_a_refused_resistance_is_said_to_be_a_class_value_of_unknown_range():
    m = M.ceramic(1e-7, 3.3, "0402", "100nF Y5V")
    assert "ESR" not in m["ranges"] and "range unknown" in m["basis"]
    assert "k" in m and M.ceramic(1e-9, 25, "0402", "1nF")["k"] <= 1 and M.mlcc_bias_factor(.99e-9, 25, "0402")[0] == 1


def test_the_calibration_tells_the_populations_of_a_class_apart(monkeypatch):
    """The calibration once held PN diodes out with switching diodes and rectifiers in one law, where a board's text tells them apart."""
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools" / "parts"))
    import generic_calibration as C
    assert {m for marks in C.MARK.values() for m in marks} == set(G.MARKS)
    assert set(C.MARK) <= {same for _, same, *_ in C.CASES}
    for kind, same, quantities, given in C.CASES:
        for mark in C.MARK.get(same, ()):
            assert all(mark in facts for facts in C.laws(kind, same, quantities, given).values())
