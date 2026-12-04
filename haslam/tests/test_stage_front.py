# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.stage.front: archives of objective vectors, the reference-point pick, the knee, the trades."""
import pytest

from haslam.stage import front as F


def test_only_dominance_prunes_and_a_limit_above_one_is_not_a_gate():
    pts = [{"W": 1.0, "u.overshoot": 1.4}, {"W": 2.0, "u.overshoot": 0.9}, {"W": 2.5, "u.overshoot": 1.0},
           {"W": 1.0, "u.overshoot": 1.4, "u.pickup": 0.2}]
    assert F.archive(pts) == [0, 1]                      # 2 is dominated by 1; 3 has a harm 0 does not (0 counts as none)
    # within the judge's resolution a difference is no reason to drop a candidate
    assert F.archive([{"W.stage": 1.00, "u": 0.5}, {"W.stage": 1.01, "u": 0.5}], resolution={"W": 0.05}) == [0, 1]
    assert F.archive([{"W.stage": 1.00, "u": 0.5}, {"W.stage": 1.10, "u": 0.5}], resolution={"W": 0.05}) == [0]


def test_reference_point_pick_reaches_a_non_convex_member_and_states_why():
    # a concave front: a weighted sum of W and u would only ever pick an end; the middle member is closest to the
    # aspiration (u at its bound, W at the front's ideal) in the front's own scale
    front = [{"W": 1.0, "u.overshoot": 3.0}, {"W": 2.2, "u.overshoot": 2.2}, {"W": 3.0, "u.overshoot": 1.0}]
    for w in (0.01, 0.5, 0.99):
        assert min(range(3), key=lambda i: w * front[i]["W"] / 2 + (1 - w) * front[i]["u.overshoot"] / 2) in (0, 2)
    i, d = F.pick(front, {"u.overshoot": 1.0})
    assert i == 1 and d["aspiration"] == {"W": 1.0, "u.overshoot": 1.0}
    assert d["ideal"]["W"] == 1.0 and d["nadir"]["u.overshoot"] == 3.0 and d["binding"] in ("W", "u.overshoot")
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
    assert d1["nash"] == 1                                                          # (4-2)(4-1.5) = 5 is the largest
    assert F.pick(front, {"u": 1.0}, disagreement={"W": 0.5, "u": 0.5})[1]["nash"] is None   # nobody improves on d
    assert F.pick(front, {"u": 1.0})[1]["nash"] is None and F.pick(front, {"u": 1.0})[1]["scale"] == "front nadir"


def test_an_axis_the_judge_cannot_resolve_takes_no_part_in_the_pick():
    """W.rest differs by 1 % across the front (inside the judge's 2.5 %): scaled by its own span it would count like a
    3x difference in overshoot and decide the pick."""
    front = [{"W.rest": 1.000, "u.overshoot": 3.0}, {"W.rest": 1.010, "u.overshoot": 1.0}]
    assert F.pick(front, {"u.overshoot": 1.0})[1]["flat"] == []
    i, d = F.pick(front, {"u.overshoot": 1.0}, resolution={"W.rest": 0.025})
    assert i == 1 and d["flat"] == ["W.rest"] and d["binding"] == "u.overshoot"
