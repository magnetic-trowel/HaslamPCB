# SPDX-License-Identifier: GPL-3.0-or-later
from itertools import product

import pytest

from haslam.stage import exploration as ex, host_frontier as front
from test_stage_exploration import stage, run


def root():
    a = stage()
    a.update(name="stage:A", parts={"A": [0, 0]}, alternatives=["unused"])
    return (a, "original")


def test_archive_has_no_rejected_or_mutable_entries():
    entries = []
    winner, history = run(promotions=entries)
    assert [(n.step, n.pair[1]) for n in entries] == [(2, 2)]
    winner[0].clear()
    assert entries[0].pair[0]["copper"] == [0, 1]
    rejected = []
    assert run(host_check=lambda *a: "failed", promotions=rejected)[0][1] == 0
    assert not rejected


def test_alias_and_identity():
    m, p = root()
    n = ex.snapshot(3, (dict(m, copper=[1]), "confirmed"), ())
    arms, aliases = front.siblings((m, p), [("a", [n]), ("b", [n])], "context")
    assert aliases == {"b/3": "a/3"}
    assert arms["a/3"][1] == "confirmed"
    n.pair[0]["parts"].clear()
    assert arms["a/3"][0]["parts"]
    with pytest.raises(ValueError):
        front.siblings((m, p), [("a", [n])], "context")


def test_direction_proposals_do_not_replace_fixed_constraints():
    m, _ = root()
    m["output_stress"]["results"][0]["over_limit"] = True
    fixed = {"out": (1, 0)}
    assert list(front.directions(m, fixed)) == [("ordinary", fixed)]
    assert len(list(front.directions(m, {}))) == 5


def score(m, failed=False):
    return dict(
        held=int(bool(m)),
        held_names=[m["name"]] if m else [],
        violations=0,
        stage_violations=0,
        unrouted=int(failed),
        overflow_mm=0.0,
    )


def test_quorum_matches_exhaustive_over_all_outcomes():
    arms = dict(root=root(), release=None, trial=(dict(root()[0], trial=True), "trial"))
    for failures in product([True, False], repeat=4):

        def probe(m, s):
            assert not m or "alternatives" not in m
            return score(m, m is not None and m.get("trial", False) and failures[s])

        for k in range(1, 5):
            a = front.shortlist(arms, range(4), probe, required=k)
            b = front.shortlist(arms, range(4), probe, required=k, exhaustive=True)
            assert a["shortlist"] == b["shortlist"]
            assert len(a["rows"]) <= len(b["rows"])
            assert a["shortlist"].get("trial", []) == (
                [i for i, w in enumerate(failures) if not w][:k]
                if failures.count(False) >= k
                else []
            )
    assert "alternatives" in arms["root"][0]


def test_missing_control_wrong_holder_and_deadline():
    arms = dict(root=root(), release=None, trial=root())
    assert not front.shortlist(arms, [0], lambda m, s: score(m) if m else {})[
        "shortlist"
    ]
    assert not front.shortlist(
        arms, [0], lambda m, s: dict(score(m), held_names=["wrong"])
    )["shortlist"]
    assert not front.shortlist(arms, [0], lambda m, s: score(m), expired=lambda: True)[
        "complete"
    ]
    with pytest.raises(ValueError):
        front.shortlist(arms, [0, 0], lambda m, s: score(m))


def test_control_failure_does_not_count_as_clean_release():
    def broken(m, s):
        if m:
            raise ValueError("stage unavailable")
        return score(m)

    assert not front.shortlist(dict(root=root(), release=None), [1], broken)[
        "shortlist"
    ]


def test_stop_generation_after_success_and_skip_unmatched_seeds():
    visited = []

    def generate():
        for label in ("first", "second", "extra"):
            visited.append(label)
            yield label, (dict(root()[0], label=label), "trial")

    def evaluate(m, s):
        if s == 0 and m is None:
            return {}
        return score(m, m is not None and m.get("label") == "first")

    result = front.shortlist(
        dict(root=root(), release=None),
        [0, 1, 2],
        evaluate,
        candidates=generate(),
        required=2,
        first_only=True,
    )
    assert visited == ["first", "second"]
    assert result["shortlist"] == {"root": [1, 2], "release": [1, 2], "second": [1, 2]}
    assert len(result["rows"]) == 9


def test_clipped_thermal_sibling_only_changes_first_move(monkeypatch):
    request = dict(layer="F.Cu")
    choices = [("grow", ("out",), 1.6, request), ("spread", (), 1.0, request)]
    monkeypatch.setattr(front.feedback, "proposals", lambda *_: choices)
    plan = front.first_move("infill", "a", [])
    assert plan(({}, "a")) == [("infill", (), 1.0, request)]
    assert plan(({}, "b")) == choices


def test_policy_is_checked_on_realized_design(monkeypatch):
    from types import SimpleNamespace
    from haslam.elastic import stages

    d = SimpleNamespace(bodies=[])
    monkeypatch.setattr(stages, "_board_trial", lambda *a: (d, score(None)))
    with pytest.raises(ValueError, match="assembly"):
        front.placement("unused", None, 0)
    d.stage_pad_permissions = False
    with pytest.raises(ValueError, match="margins"):
        front.placement("unused", None, 0)
    d.margin_walls = []
    assert front.placement("unused", None, 0)["project_margins"]
    with pytest.raises(ValueError, match="compaction"):
        front.placement("unused", {}, 0)


def test_invalid_extra_metric_does_not_poison_log():
    import json

    result = front.shortlist(
        dict(root=root(), release=None),
        [0],
        lambda m, s: dict(score(m), loss=float("nan")),
    )
    assert result["matched"] == []
    assert all("error" in r for r in result["rows"])
    json.dumps(result, allow_nan=False)


def test_reserve_is_one_routing_experiment_only():
    arms = dict(root=root(), release=None, trial=(dict(root()[0], trial=True), "trial"))

    def evaluate(m, s):
        if m and m.get("trial"):
            return dict(
                score(m), overflow_mm=[0.3, 0, 0.1, 0.01][s], unrouted=int(s == 3)
            )
        return score(m)

    report = front.shortlist(arms, range(4), evaluate, required=2, exhaustive=True)
    report.update(required=2)
    assert front.reserve(report) == dict(
        arm="trial", seed=2, overflow_mm=0.1, clean=[1]
    )
    assert "trial" not in report["shortlist"]
    assert front.reserve(dict(report, required=3)) is None
    assert front.reserve(dict(report, complete=False)) is None
    assert front.reserve(dict(report, matched=[1, 3])) is None


def test_heat_rank_reversal_missing_balance_and_changed_conditions():
    def estimate(pitch, rise):
        return dict(
            scope="routed_board",
            state="estimated",
            ambient_C=25,
            h_W_m2K=10,
            spread_goal_K=10,
            pitch_mm=pitch,
            packages={},
            peak_rise_K=rise,
        )

    def point(result, goal):
        return dict(state="exceeds", peak_rise_K=result["peak_rise_K"])

    a = [estimate(1, 20), estimate(0.5, 18)]
    b = [estimate(1, 16), estimate(0.5, 19)]
    report = front.compare_heat(a, b, point)
    assert report["observed_delta_K"] == [-4, 1]
    assert not report["qualified"] and not report["cooler_on_all_meshes"]
    with pytest.raises(ValueError, match="balance"):
        front.compare_heat(a, b, lambda *_: dict(state="unknown"))
    b[1]["ambient_C"] = 35
    with pytest.raises(ValueError, match="unmatched"):
        front.compare_heat(a, b, point)
