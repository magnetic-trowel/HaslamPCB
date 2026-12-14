# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic contracts for joint placement, route repairs and host release."""

import pytest

from haslam.stage import exploration as ex, host_probe
from test_stage_exploration import fine, run, stage


def test_displaced_pose_rebuild_retries_from_original():
    seed = stage()
    parents = []

    def planner(pair):
        pair[0]["copper"].append("planner scribble")
        yield "pose", ("out",), 1, {"proposal": "slide"}

    def evaluate(pair, move, i, record):
        m, path = pair
        parents.append(path)
        assert not m["copper"]
        m["copper"].append(i)
        if not i:
            record.update(obligations=["return"], retry_inside_hull=True)
            raise ValueError("larger copper envelope")
        assert move[3]["bound_tree"]
        m["thermal"]["peak_rise_K"] -= 3
        return m, 1

    best, rows = ex.search(
        (seed, 0),
        evaluate,
        [],
        2,
        lambda: False,
        fine,
        config=ex.Config(),
        context="fixed",
        options_for=planner,
    )
    assert parents == [0, 0]
    assert rows[0]["frontier"] == [] and rows[0]["obligations"] == ["return"]
    assert not seed["copper"] and best[1] == 1


def test_covered_infill_is_not_solved_again():
    q = {"layer": "F.Cu"}

    def planner(pair):
        yield "grow", ("out",), 1, q
        yield "spread", (), 1, q

    def evaluate(pair, move, i, row):
        if move[0] != "infill":
            row["blocked"] = ["out"]
        raise ValueError("blocked")

    _, rows = run(evaluate, options_for=planner, config=ex.Config(residual=True))
    assert [s["kind"] for s in rows] == ["grow", "infill", "spread"]
    assert rows[-1]["skipped_duplicate_infill"]


def test_only_crossings_prefer_bounded_return():
    m = stage()
    m["thermal"]["high_parts"] = ["U"]
    moves = [("spread", (), 1, {"layer": "In1.Cu"})]
    for kind, expected in (("fanout", "spread"), ("crossing", "infill")):
        parent = ex.snapshot(1, (m, 1), ((kind, (), 1, None),))
        assert ex.prioritize(parent, moves)[0][0] == expected


def test_load_disappearing_invalidates_geometry():
    m = stage()
    key = ex.evidence(m)
    m["ports"][0]["design_current_A"] = 1.2
    assert ex.evidence(m) != key


@pytest.mark.parametrize("field", ["violations", "unrouted", "stage_violations"])
def test_host_veto_rejects_unresolved_placements(field):
    score = dict(violations=0, stage_violations=0, unrouted=0)
    r = dict(stage="module", chosen=0, scores=[(0, score)])
    assert host_probe.rejection([r], "module") is None
    for v in [None, float("nan"), -1, 1]:
        score[field] = v
        assert host_probe.rejection([r], "module")


def test_host_releases_isolated_winner_and_preserves_root():
    called = []

    def check(pair, record):
        called.append(pair[1])
        pair[0].update(name="module", alternatives=[{}])

        def pick(board, specs, **kw):
            assert "alternatives" not in specs[0]
            return [], [
                dict(stage="module", chosen=0, joint_release=dict(released=True))
            ]

        return host_probe.probe("board", pair, record, pick=pick)

    result, rows = run(host_check=check)
    assert result == (stage(), 0)
    assert called == [2]
    assert rows[1]["rejection"] == "host released stage"


def test_expiry_during_planning_does_not_start_solve():
    t = [0]

    def planner(pair):
        t[0] = 10
        yield "pose", (), 1, None

    result, rows = run(
        options_for=planner, clock=lambda: t[0], config=ex.Config(seconds=1)
    )
    assert result == (stage(), 0) and not rows


def test_host_cannot_pass_silently_or_replace_the_trial():
    result, steps = run(host_check=lambda pair, record: None)
    assert result[1] == 0
    assert steps[1]["rejection"] == "missing host evidence"

    def check(pair, record):
        pair[0]["copper"].clear()
        record["retained"] = True

    result, _ = run(host_check=check)
    assert result[1] == 2 and len(result[0]["copper"]) == 2


def test_neck_retry_stays_with_same_parent():
    def planner(pair):
        yield "neck", ("out",), 1.2, {"layer": "F.Cu"}

    def evaluate(pair, move, i, row):
        if i == 0:
            row["retry_profile"] = (*move[:3], dict(move[3], margin_mm=0.05))
            raise ValueError("foreign displacement")
        assert move[3]["margin_mm"] == 0.05
        raise ValueError("unresolved")

    result, steps = run(evaluate, options_for=planner)
    assert [s["parent"] for s in steps] == [0, 0]
    assert result == (stage(), 0)


@pytest.mark.parametrize("fine_gain", [0, 0.01, 0.5, -1.0])
def test_unresolved_thermal_tie_keeps_incumbent(fine_gain):
    m, n = stage(), stage()
    n["thermal"]["peak_rise_K"] -= 1
    record = {
        "fine_before": {"peak_rise_K": 60},
        "fine_after": {"peak_rise_K": 60 - fine_gain, "high_parts": []},
    }
    assert ex.thermal_margin(m, n, record) == "unresolved thermal gain"
    record["fine_after"]["peak_rise_K"] = 59.2
    assert ex.thermal_margin(m, n, record) is None
    record["fine_after"]["high_parts"] = ["U"]
    assert ex.thermal_margin(m, n, record) == "hot package on finer grid"


def test_keep_specialist_before_crossing():
    m = stage()
    rows = m["output_stress"]["results"]
    rows[0]["over_limit"] = True
    rows.append(dict(rows[0], net="other"))
    moves = [(k, ("out",), 1, None) for k in ("neck", "neck", "crossing")]
    ordered = ex.prioritize(ex.snapshot(0, (m, 0), ()), moves)
    assert [a[0] for a in ordered] == ["neck", "crossing", "neck"]


def test_failed_planning_does_not_erase_verified_parent():
    def planner(pair):
        if pair[1]:
            raise ValueError("no map")
        yield "grow", ("out",), 1.2, None

    def evaluate(pair, move, i, row):
        m, _ = pair
        m["thermal"]["peak_rise_K"] -= 10
        m["copper"].append(i)
        return m, 1

    result, rows = run(evaluate, options_for=planner)
    assert result[1] == 1
    assert rows[-1]["solves"] == 1 and "no map" in rows[-1]["rejection"]


def test_reference_infill_recomputed_on_separate_copy():
    m = stage()

    def heat(pairs):
        ((parent, path),) = pairs
        assert path == 5 and not parent["copper"]
        parent["thermal"]["requests"] = [{"layer": "In1.Cu", "gain_K": 3.0}]

    def specialist(pair):
        pair[0]["copper"].append("edit")
        yield "spread", (), 1, {"exclusive_group": 0, "layer": "F.Cu"}

    plan = ex.with_reference_infill(specialist, heat, [])
    assert [(k, q["layer"]) for k, _, _, q in plan((m, 5))] == [
        ("infill", "In1.Cu"),
        ("spread", "F.Cu"),
    ]
    assert m == stage()
