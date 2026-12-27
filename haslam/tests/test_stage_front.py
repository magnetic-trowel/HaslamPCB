# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.stage.front: archives of objective vectors, the reference-point pick, the knee, the trades."""
import pytest

from haslam.stage import front as F


def test_archive_matches_scalar_dominance_with_ties_and_partial_evidence():
    import random
    rng = random.Random(338)
    for count in (0, 1, 10, 150):
        points = [{k:rng.choice([None,0,0,1,2,3,float("inf"),-1]) for k in "abcd"
                   if rng.randrange(3)} for _ in range(count)]
        points += points[:10] + [{"a":float("nan")}, {}, {"b":None}]
        for axes in (["a"], ["a","b"], F.keys_of(points)):
            expected = [i for i,p in enumerate(points)
                        if not any(F.dominates(q,p,axes) for q in points)]
            assert F.archive(points, keys=axes) == expected
    assert F.archive([]) == []
    assert F.archive([{}, {}, {}]) == [0,1,2]


def test_archive_compares_across_blocks_in_both_directions():
    points = [{"a":i,"b":-i} for i in range(4100)]
    points += [points[0],dict(a=0,b=-1),dict(a=4100,b=0)]
    assert F.archive(points) == [*range(2,4100),4101]


def test_only_dominance_prunes_and_a_limit_above_one_is_not_a_gate():
    pts = [{"W": 1.0, "u.overshoot": 1.4}, {"W": 2.0, "u.overshoot": 0.9}, {"W": 2.5, "u.overshoot": 1.0},
           {"W": 1.0, "u.overshoot": 1.4, "u.pickup": 0.2}]
    assert F.archive(pts) == [0, 1]                      # 2 is dominated by 1; 3 has a harm 0 does not (0 counts as none)


def test_reference_point_pick_reaches_a_non_convex_member_and_states_why():
    # a concave front: a weighted sum of W and u would only ever pick an end; the middle member is closest to the
    # aspiration (u at its bound, W at the front's ideal) in the front's own scale
    front = [{"W": 1.0, "u.overshoot": 2.0}, {"W": 1.6, "u.overshoot": 1.75}, {"W": 3.0, "u.overshoot": 1.0}]
    for w in (0.01, 0.5, 0.99):
        assert min(range(3), key=lambda i: w * front[i]["W"] / 2 + (1 - w) * front[i]["u.overshoot"] / 2) in (0, 2)
    i, d = F.pick(front, {"u.overshoot": 1.0})
    assert i == 1 and d["aspiration"] == {"W": 1.0, "u.overshoot": 1.0}
    assert d["ideal"]["W"] == 1.0 and d["nadir"]["u.overshoot"] == 2.0 and d["binding"] in ("W", "u.overshoot")
    # a limit is scaled by its bound (one whole bound = 1), watts by the front's range: each says which
    assert d["span"] == {"W": 2.0, "u.overshoot": 1.0}
    assert d["scale_of"] == {"W": "front nadir - front ideal", "u.overshoot": "its bound"}
    # an aspiration the intent moves (more margin matters here) moves the pick; no weight was stated
    assert F.pick(front, {"u.overshoot": 0.2, "W": 3.0})[0] == 2
    # an objective on which the front is flat has no scale and takes no part
    assert F.pick([{"W": 1.0, "a": 5.0}, {"W": 2.0, "a": 5.0}])[1]["flat"] == ["a"]


def test_knee_neighbours_growth_and_a_yardstick_as_a_point():
    front = [{"W": 1.0, "u": 4.0}, {"W": 1.2, "u": 1.5}, {"W": 3.0, "u": 1.0}]
    assert F.knee(front) == 1 and F.knee(front[:2]) is None
    nb = F.neighbours(front, 1)
    assert nb["W"]["member"] == 0 and nb["W"]["per_unit"] == {"u": pytest.approx(2.5 / 0.2)}   # u paid per watt saved
    assert nb["u"]["member"] == 2 and nb["u"]["per_unit"] == {"W": pytest.approx(1.8 / 0.5)}   # watts per unit of u
    order = [{"W": 3.0, "u": 3.0}, {"W": 2.0, "u": 2.0}, {"W": 1.0, "u": 4.0}, {"W": 2.5, "u": 2.5}, {"W": 9.0, "u": 9.0}]
    assert F.growth(order, 2) == [1, 1, 0]
    assert F.relation({"W": 1.5, "u": 2.0}, front)["state"] == "dominated"
    r = F.relation({"W": 0.5, "u": 5.0}, front)
    assert r["state"] == "non-dominated" and r["best_on"] == ["W"] and r["worst_on"] == ["u"]
    assert F.relation({"W": 0.9, "u": 0.9}, front)["dominates"] == [0, 1, 2]


def test_vector_keeps_every_limit_apart_and_says_its_basis():
    rec = dict(terms={"loss.loop": 0.010, "loss.swnode": 0.001, "loss.copper": 0.030},
               split_W=dict(stage_W=0.011, feed_W=0.020, rest_W=0.010),
               limit_us={"overshoot": [[0.5, 0.6, 0.7, 0.8, 1.2]], "pickup": [[0.1] * 5, [0.3] * 5]},
               limit_u={"overshoot": 1.2, "pickup": 0.3}, resources=dict(taken_mm2={"F.Cu": 100.0, "B.Cu": 5.0}))
    v = F.vector(rec, k_dev=2.0)
    assert v["W.stage"] == pytest.approx(0.021) and v["W.own"] == 0.020 and v["W.rest"] == 0.010
    assert v["u.overshoot"] == pytest.approx(1.2) and v["u.pickup"] == pytest.approx(0.3)      # CVaR 20 % of 5 corners
    assert v["area.F.Cu"] == 100.0 and "CVaR" in v["_basis"]["u"]
    old = F.vector(dict(terms=rec["terms"], limit_u={"overshoot": 1.2}), k_dev=1.0)
    assert old["W.total"] == pytest.approx(0.041) and "worst-corner" in old["_basis"]["u"]
    s = F.summarize([("t0", rec), ("t1", dict(rec, limit_us=dict(rec["limit_us"], overshoot=[[0.4] * 5]),
                                                resources=dict(taken_mm2={"F.Cu": 150.0, "B.Cu": 5.0})))],
                    yard=dict(rec, limit_us=dict(rec["limit_us"], overshoot=[[2.0] * 5])), k_dev=2.0)
    assert [m["name"] for m in s["members"]] == ["t0", "t1"] and s["yardstick"]["state"] == "dominated"
    assert s["pick"]["name"] in ("t0", "t1") and s["growth_per_batch"] == [2]


def test_a_disagreement_point_scales_the_pick_and_gives_the_nash_pick():
    """Scaled by the sampled nadir, one absurd trial (W 100) flattens the W axis and moves the pick; scaled by a
    disagreement point (the default flow's stage) it cannot. A member worse than d on an axis stays a candidate."""
    front = [{"W": 1.0, "u": 3.0}, {"W": 2.0, "u": 1.5}, {"W": 3.0, "u": 1.0}]
    d = {"W": 4.0, "u": 4.0}
    i0, d0 = F.pick(front, {"u": 1.0}, disagreement=d)
    wild = front + [{"W": 100.0, "u": 0.9}]
    assert F.pick(wild, {"u": 1.0})[0] != F.pick(front, {"u": 1.0})[0]              # the sampled nadir moved it
    i1, d1 = F.pick(wild, {"u": 1.0}, disagreement=d)
    assert i1 == i0 == 1 and d1["scale"] == "disagreement point"
    assert d1["scaled"]["W"] == pytest.approx((2.0 - 1.0) / (4.0 - 1.0))            # (f - aspiration) / (d - ideal)
    assert d1["scale_of"]["W"] == "disagreement point - front ideal"
    assert d1["nash"] == 1                                                          # (4-2)(4-1.5) = 5 is the largest
    assert F.pick(front, {"u": 1.0}, disagreement={"W": 0.5, "u": 0.5})[1]["nash"] is None   # nobody improves on d
    assert F.pick(front, {"u": 1.0})[1]["nash"] is None and F.pick(front, {"u": 1.0})[1]["scale"] == "front nadir"


def test_noise_makes_no_ties_and_every_comparison_has_a_confidence():
    """A 1 % better estimate is still the better estimate: it dominates, and confidence says how sure that is (a bit
    over one half at 5 % noise); a 3x difference is near certain."""
    a, b = {"W.stage": 1.00, "u.overshoot": 1.0}, {"W.stage": 1.01, "u.overshoot": 3.0}
    assert F.archive([a, b]) == [0]
    c = F.confidence(a, b, noise={"W.stage": 0.05, "u": 0.08})
    assert 0.5 < c["W.stage"] < 0.6 and c["u.overshoot"] > 0.999
    assert F.confidence(a, a)["W.stage"] == 0.5 and F.confidence({"area.F": 1.0}, {"area.F": 2.0})["area.F"] == 1.0
    with pytest.raises(NotImplementedError):
        F.confidence(a, b, paired=True)
    front = [{"W.stage": 1.0, "u.overshoot": 3.0}, {"W.stage": 2.0, "u.overshoot": 1.5}, {"W.stage": 3.0, "u.overshoot": 1.0}]
    i, d = F.pick(front, {"u.overshoot": 1.0})
    ps = F.p_pick_holds(front, i, [front[j] for j in range(3) if j != i], d["aspiration"], ["W.stage", "u.overshoot"],
                        d["span"])
    assert all(0.5 < p <= 1.0 for p in ps)


def test_the_pick_takes_area_as_one_axis_and_the_archive_keeps_the_layers():
    rec = lambda t, w, f, b: (f"t{t}", dict(terms={"loss.loop": w}, limit_u={"overshoot": 0.5},  # noqa: E731
                                            resources=dict(taken_mm2={"F.Cu": f, "B.Cu": b})))
    s = F.summarize([rec(0, 0.010, 100.0, 5.0), rec(1, 0.010, 95.0, 20.0), rec(2, 0.020, 50.0, 5.0)], k_dev=1.0)
    assert [m["name"] for m in s["members"]] == ["t0", "t1", "t2"]           # t1 is not dominated: less F.Cu
    assert "area.F.Cu" in s["objectives"] and s["pick_objectives"] == ["W", "u.overshoot", "area"]
    assert F.one_area({"W.total": 1.0, "area.F.Cu": 95.0, "area.B.Cu": 20.0}) == {"W.total": 1.0, "area": 115.0}
    assert s["pick"]["vector"]["area"] in (105.0, 55.0) and s["pick"]["name"] != "t1"   # in the pick's space t0 beats t1


def test_commensurable_things_are_one_axis_and_a_limit_is_scaled_by_its_bound():
    """Watts are watts: a microwatt spread of W.rest cannot decide a pick. A limit's scale is its bound: T_j 0.55 vs
    0.65 is a tenth of a bound, overshoot 1.9 vs 1.1 eight tenths, whatever the front's spread of either."""
    a = {"W.stage": 8.0e-3, "W.rest": 2.9e-7, "u.overshoot": 1.1, "u.temp.junction": 0.65, "area.F.Cu": 90.0, "area.B.Cu": 5.0}
    b = {"W.stage": 8.0e-3, "W.rest": 1.5e-7, "u.overshoot": 1.9, "u.temp.junction": 0.55, "area.F.Cu": 90.0, "area.B.Cu": 5.0}
    pa, pb = F.pick_space(a), F.pick_space(b)
    assert set(pa) == {"W", "u.overshoot", "u.temp.junction", "area"} and pa["W"] == pytest.approx(8.00029e-3)
    i, d = F.pick([pa, pb], {"u.overshoot": 1.0, "u.temp.junction": 1.0})
    assert d["flat"] == ["area"] and d["span"]["u.overshoot"] == 1.0 and d["span"]["u.temp.junction"] == 1.0
    # in the full space W.rest (b better by 0.14 uW) and T_j (b better by 0.1) outvote overshoot under range scaling:
    # b. In the pick's space overshoot is 0.8 of a bound against 0.1 of one and W is one axis. W's own span here is
    # that same 0.14 uW (the front has nothing else), so it still counts as a whole range: the weakness that remains
    # without a disagreement point, on fronts whose watts hardly differ
    assert d["scaled"]["u.overshoot"] == pytest.approx(0.1 if i == 0 else 0.9) and i in (0, 1)
    dis = dict(pa, W=2 * pa["W"])
    assert F.pick([pa, pb], {"u.overshoot": 1.0, "u.temp.junction": 1.0}, disagreement=dis)[0] == 0


def test_an_excess_every_member_shares_is_no_reason_to_choose_among_them():
    """Every member is far over its junction limit (2.55-2.65): with the aspiration at the bound that limit was the
    largest term for all and its 0.1 decided, at the price of overshoot 1.9 instead of 1.1. The aspiration is the best
    any member reaches; the shared excess is reported, not weighed."""
    front = [{"W": 0.212, "u.overshoot": 1.1, "u.temp.junction": 2.65}, {"W": 0.212, "u.overshoot": 1.9, "u.temp.junction": 2.55}]
    asp, un = F.limit_aspirations(front, ["W", "u.overshoot", "u.temp.junction"])
    assert asp == {"u.overshoot": 1.1, "u.temp.junction": 2.55} and un == asp
    assert F.pick(front, {"u.overshoot": 1.0, "u.temp.junction": 1.0})[0] == 1          # at the bound: T_j decides
    i, d = F.pick(front, asp)
    assert i == 0 and d["scaled"]["u.temp.junction"] == pytest.approx(0.10)             # 0.10 of a bound against 0.8
    inside = [{"W": 1.0, "u.overshoot": 0.4}, {"W": 2.0, "u.overshoot": 0.9}]
    assert F.limit_aspirations(inside, ["W", "u.overshoot"]) == ({"u.overshoot": 1.0}, {})
