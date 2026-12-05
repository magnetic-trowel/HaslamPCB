# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/research/power/m3_compare.py: the M3 gate's watts on the stage, the stage with its own nets' copper, and the
whole board, reported side by side."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "tools", "research", "power"))
import m3_compare as MC  # noqa: E402


def _cell(stage, feed, rest, **kw):
    return dict(cost_W=stage + feed + rest, split_W=dict(stage_W=stage, feed_W=feed, rest_W=rest,
                                                         total_W=stage + feed + rest), limit_u={"overshoot": 0.5}, **kw)


def test_a_better_stage_is_not_hidden_by_the_routers_copper():
    """The arm halves the stage's own loss on both boards while the router's power paths elsewhere get worse: the
    total says worse, the stage metric says better. Reported apart, the reader sees which it is."""
    ctl = {("b1", "0"): {"c": _cell(0.010, 0.004, 0.020)}, ("b2", "0"): {"c": _cell(0.020, 0.002, 0.010)}}
    arm = {("b1", "0"): {"c": _cell(0.005, 0.004, 0.040)}, ("b2", "0"): {"c": _cell(0.010, 0.001, 0.030)}}
    r = MC.watts_ratios(ctl, arm)["metrics"]
    assert r["stage"]["geo"] == pytest.approx(0.5) and r["stage"]["n"] == 2
    assert r["stage+own"]["geo"] == pytest.approx(((0.009 / 0.014) * (0.011 / 0.022)) ** 0.5)
    assert r["total"]["geo"] == pytest.approx(((0.049 / 0.034) * (0.041 / 0.032)) ** 0.5) and r["total"]["geo"] > 1


def test_rows_without_a_split_count_only_in_the_total_and_open_cells_apart():
    old = dict(cost_W=0.03, limit_u={"overshoot": 0.5})                     # scored before the split existed
    ctl = {("b1", "0"): {"c": _cell(0.010, 0.004, 0.020), "d": old, "e": _cell(0.01, 0.0, 0.0)}}
    arm = {("b1", "0"): {"c": dict(_cell(0.010, 0.004, 0.020), limit_u={"overshoot": 0.9}), "d": dict(old, cost_W=0.06),
                         "e": dict(cost_W=None, split_W=dict(stage_W=None, feed_W=None), limit_u={})}}
    r = MC.watts_ratios(ctl, arm)
    assert r["metrics"]["total"]["n"] == 2 and r["metrics"]["stage"]["n"] == 1 and r["metrics"]["stage+own"]["n"] == 1
    assert (r["open_arm"], r["open_control"], r["limits_worse"]) == (1, 0, 1)
    assert MC.metric_W(old, "stage") is None and MC.metric_W(old, "total") == 0.03
    # a split whose copper could not be told by net has a stage figure but no stage+own
    assert MC.metric_W(dict(cost_W=1.0, split_W=dict(stage_W=0.4, feed_W=None)), "stage+own") is None


def test_held_and_dropped_cells_are_two_populations(tmp_path):
    """A run's stage report says which cells' stages it held; on the others the arm is the default flow. Their watts
    are never averaged: the held cells halve their loss here, the dropped one is unchanged."""
    import json
    rep = tmp_path / "b1" / "r0-s0"
    rep.mkdir(parents=True)
    (rep / "report.json").write_text(json.dumps(dict(stage=dict(summary=dict(
        cells=["c", "d", "e"], held=["c", "d"], not_held={"e": dict(why="no legal pose", variants_tried=3)})))))
    ctl = {("b1", "0"): {x: _cell(0.010, 0.002, 0.01) for x in "cde"}, ("b2", "0"): {"c": _cell(0.01, 0.0, 0.0)}}
    arm = {("b1", "0"): {"c": _cell(0.005, 0.001, 0.005), "d": _cell(0.005, 0.001, 0.005), "e": _cell(0.010, 0.002, 0.01)},
           ("b2", "0"): {"c": _cell(0.02, 0.0, 0.0)}}
    held = MC.held_cells(str(tmp_path / "{board}" / "r0-s{attempt}" / "report.json"), list(arm))
    assert held == {("b1", "0"): {"e"}}                                          # b2's run has no report: unknown
    h, n, u = (MC.subset(arm, held, w) for w in (True, False, None))
    assert MC.watts_ratios(ctl, h)["metrics"]["stage"] == dict(geo=pytest.approx(0.5), lo=pytest.approx(0.5),
                                                               hi=pytest.approx(0.5), n=2)
    assert MC.watts_ratios(ctl, n)["metrics"]["total"]["geo"] == pytest.approx(1.0)
    assert MC.watts_ratios(ctl, n)["metrics"]["total"]["n"] == 1 and list(u) == [("b2", "0")]
    assert MC.watts_ratios(ctl, u)["metrics"]["total"]["geo"] == pytest.approx(2.0)
