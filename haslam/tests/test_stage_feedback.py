# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Regression cases for iterative, measured copper changes."""

from copy import deepcopy

import pytest
from haslam.stage import feedback, flare
from shapely.geometry import Point, box


def sample():
    path = {
        "net": "out",
        "cell": "switch",
        "state": "nominal",
        "load_A": 1.2,
        "loss_W": 0.005,
        "loss_delta_W": 0.0001,
        "rise_K": 8.0,
        "rise_delta_K": 0.1,
        "max_via_util": 0.5,
        "over_limit": False,
        "meets_full_output": True,
        "port_width_mm": 0.5,
        "full_output_width_mm": 0.49,
    }
    heat = {
        "state": "estimated",
        "load_scope": "board",
        "packages": {"U": {"junction_C": 105.0}},
        "high_parts": [],
        "total_W": 0.3,
        "peak_rise_K": 60.0,
        "excess_K": 50.0,
        "junction_C": 105.0,
        "solved_rails": 1,
        "unresolved_rails": [],
        "unresolved_packages": [],
        "requests": [{"layer": "F.Cu", "gain_K": 14.0}],
    }
    return {
        "output_stress": {"results": [path]},
        "phase_stress": {"results": []},
        "dc_screen": {"results": []},
        "ports": [{"net": "out", "current_A": 0.2}],
        "thermal": heat,
        "quotes": {"switch": {"L_nH": 0.4, "R_mohm": 1.0, "quote_W": 0.01}},
    }


def test_replan_from_latest_accepted_state_and_rollback():
    seen = []

    def evaluate(pair, move, i, row):
        m, path = pair
        seen.append((path, move[3] and move[3]["layer"]))
        trial = deepcopy(m)
        trial["thermal"]["requests"] = [{"layer": "B.Cu", "gain_K": 5.0}]
        trial["thermal"]["peak_rise_K"] -= 3.0
        if i == 1:
            trial["output_stress"]["results"][0]["over_limit"] = True
        return trial, i

    (_, path), log = feedback.search((sample(), -1), evaluate, [], 3, lambda: False)
    assert seen == [(-1, "F.Cu"), (0, "B.Cu"), (0, "B.Cu")]
    assert [r["rejection"] for r in log] == [None, "new overload", None]
    assert path == 2


def test_expiry_and_clearance_retry():
    tried = []

    def evaluate(pair, move, i, row):
        tried.append(move)
        if i == 0:
            row["retry_clearance"] = True
            raise ValueError("DRC")
        return pair

    m = sample()
    result, h = feedback.search((m, 0), evaluate, [], 4, lambda: len(tried) >= 2)
    assert len(h) == 2 and tried[0] == tried[1] and result == (m, 0)
    assert h[1]["rejection"] == "within resolution"


@pytest.mark.parametrize(
    "change",
    [
        lambda a: a["output_stress"]["results"].clear(),
        lambda a: a["thermal"].update(high_parts=["U"]),
        lambda a: a["thermal"].update(state="runaway"),
        lambda a: a["thermal"].update(total_W=0.31),
        lambda a: a["thermal"].update(peak_rise_K=61.0),
        lambda a: a["thermal"].update(solved_rails=0),
        lambda a: a["quotes"]["switch"].update(L_nH=0.5),
        lambda a: a["ports"][0].update(current_A=None),
        lambda a: a["output_stress"]["results"][0].update(load_A=1.1),
        lambda a: a["output_stress"]["results"][0].update(max_via_util=1.2),
        lambda a: a["output_stress"]["results"][0].update(meets_full_output=False),
    ],
)
def test_gain_cannot_hide_regressions(change):
    m = sample()
    a = deepcopy(m)
    a["output_stress"]["results"][0]["loss_W"] *= 0.5
    assert feedback.compare(m, a) is None
    change(a)
    assert feedback.compare(m, a)


def test_mesh_noise_does_not_win():
    a = sample()
    a["output_stress"]["results"][0]["loss_W"] -= 0.00019
    assert feedback.compare(sample(), a) == "within resolution"


def test_variable_width_launch_through_slot_and_requested_exit_side():
    land = box(-0.25, -0.16, 0.25, 0.16)
    outline = box(-6, -6, 6, 6)
    body = box(-1, -1, 1, 1)
    blocks = box(-1, 0.2, 0.8, 1).union(box(-1, -1, 0.8, -0.2))
    path = flare.route(land, outline, blocks, body, (1, 0), 0.15, 0.8)
    assert path and path[-1][0] == 0.8 and path[-1][2][0] > 1
    assert min(w for w, x, y in path) >= 0.15 and path[0][0] < 0.4
    assert land.contains(Point(path[0][1]))
    assert land.distance(Point(path[-1][2])) > 0.4
    assert not flare.route(land, outline, blocks, body, (1, 0), 0.45, 0.8)


def test_blocked_spreader_replans_inside_copper_envelope():
    def evaluate(pair, move, i, row):
        if i == 0:
            row["blocked"] = ["signal"]
            raise ValueError("failed access")
        assert move[0] == "infill"
        trial = deepcopy(pair[0])
        trial["thermal"]["total_W"] *= 0.9
        return trial, i

    def confirm(*args):
        return "fine-grid regression"

    seed = (sample(), -1)
    winner, log = feedback.search(seed, evaluate, [], 2, lambda: False, confirm)
    assert winner == seed
    assert log[-1]["rejection"] == "fine-grid regression"


def test_rejects_changed_fine_grid_and_new_overheating():
    base = {
        "pitch_mm": 0.175,
        "state": "estimated",
        "high_parts": [],
        "peak_rise_K": 51.0,
        "junction_C": 110.0,
        "total_W": 0.8,
    }
    assert feedback.fine_check(base, dict(base, junction_C=105.0)) is None
    for change in (
        {"pitch_mm": 0.3},
        {"peak_rise_K": float("nan")},
        {"high_parts": ["U"]},
        {"total_W": 0.9},
        {"state": "runaway"},
    ):
        assert feedback.fine_check(base, dict(base, **change))


def test_rejection_on_one_layer_prioritizes_another():
    seed = sample()
    seed["thermal"]["requests"].append({"layer": "B.Cu", "gain_K": 9.0})

    def evaluate(pair, move, i, row):
        a = deepcopy(seed)
        a["quotes"]["switch"]["quote_W"] *= 2
        return a, i

    pair, h = feedback.search((seed, 0), evaluate, [], 3, lambda: False)
    assert [r["spread"] for r in h] == ["F.Cu", None, "B.Cu"]
    assert pair == (seed, 0)


def test_finite_results_required():
    candidate = sample()
    candidate["thermal"].update(total_W=float("nan"), peak_rise_K=48.0)
    assert feedback.compare(sample(), candidate) == "nonfinite thermal result"


def test_displaced_tree_protection_then_individual_proposals():
    m = sample()
    m["thermal"]["requests"] = []
    m["output_stress"]["results"][0]["over_limit"] = True
    m["output_stress"]["results"].append(
        dict(m["output_stress"]["results"][0], net="second")
    )
    seen = []

    def evaluate(pair, move, i, row):
        seen.append(move[:2])
        if i == 0:
            row["retry_protected"] = True
        raise ValueError("unroutable")

    winner, _ = feedback.search((m, 0), evaluate, [], 4, lambda: False)
    assert winner == (m, 0)
    assert seen == [("flare", ("out", "second"))] * 2 + [
        ("launch", ("out",)),
        ("launch", ("second",)),
    ]


def test_cache_invalidation(tmp_path, monkeypatch):
    from haslam.elastic import stages
    from haslam.stage import build as SB

    monkeypatch.setattr(SB, "SYNTH", tmp_path / "stage_synth.py")
    board = tmp_path / "board.kicad_pcb"
    before = stages._key(board, {"feedback_steps": 6}, tmp_path)
    assert before != stages._key(board, {"feedback_steps": 0}, tmp_path)
    (tmp_path / "stage_feedback.py").write_text("# change")
    assert before != stages._key(board, {"feedback_steps": 6}, tmp_path)


@pytest.mark.parametrize("passed", [True, False])
def test_capacity_repair_reenters_feedback_once(passed):
    seed = ({}, "board")
    repair = ({}, "repaired")
    edited = ({"path_screen": {"state": "estimated"}}, "trial")
    calls = []

    def refine(pair, i):
        calls.append((pair, i))
        return edited

    selected = feedback.refine_repairs(
        [seed], [seed, repair], refine, lambda pair, i: passed
    )
    assert selected == [seed, edited if passed else repair]
    assert calls == [(repair, 1)]


def test_drop_only_fully_covered_top_priority_growth():
    from haslam.board.model import Zone, poly_to_rings

    land = box(-1, -1, 1, 1)
    proposed = [
        ("out", "F.Cu", poly_to_rings(land), "stage-branch", 3, 0, {"clearance": 0.15})
    ]
    z = Zone(
        "branch",
        "stage-branch",
        "out",
        ["F.Cu"],
        land,
        priority=2,
        clearance=0.15,
        min_thickness=0.1,
        connect="solid",
    )
    assert feedback.redundant_growth([z], proposed)
    competing = Zone("plane", "other", "gnd", ["F.Cu"], land, priority=2)
    assert not feedback.redundant_growth([z, competing], proposed)
    z.outline = land.buffer(-0.001)
    assert not feedback.redundant_growth([z], proposed)
    z.outline = land
    z.clearance = 0.20
    assert not feedback.redundant_growth([z], proposed)


def test_model_failures_are_rejections_and_bugs_propagate():
    from haslam.route.drc import DrcError

    for failure in (ValueError("walled"), ZeroDivisionError(), DrcError("refill failed")):
        def evaluate(pair, move, i, row, failure=failure):
            raise failure

        _, log = feedback.search((sample(), -1), evaluate, [], 1, lambda: False)
        assert log[0]["rejection"].startswith(type(failure).__name__)
    for bug in (KeyError("thermal"), TypeError(), RuntimeError("bare")):
        def evaluate(pair, move, i, row, bug=bug):
            raise bug

        with pytest.raises(type(bug)):
            feedback.search((sample(), -1), evaluate, [], 1, lambda: False)
