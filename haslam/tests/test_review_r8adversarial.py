# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Failures that would change a layout decision despite superficially clean output.

Reproduce the independent signed coupling sweep from the haslam directory with
    python -m pytest -q -s tests/test_review_r8adversarial.py -k closed_form
"""

import pytest

from haslam.review import actions, loops, trade
from haslam.review.dc import Snapshot
from test_review_dc import pad, pcb, track
from test_review_loops import branch, rect


def _barrel(ref, x):
    return pad(ref, x, net="P").replace("smd rect", "thru_hole circle").replace(
        '(layers "F.Cu")', '(drill 0.3)(layers "*.Cu" "*.Mask")'
    )


parametrize = pytest.mark.parametrize


@parametrize("both_barrels", [True, False])
def test_bottom_only_power_leg_uses_its_actual_sheet_endpoint(tmp_path, both_barrels):
    """Equal and opposite missing vertical segments pass a closure-only check."""
    sink = _barrel("Pb", 11) if both_barrels else pad("Pb", 11, layer="B.Cu", net="P")
    power = _barrel("Pa", 0) + sink + track(0, 11, layer="B.Cu", net="P")
    board = Snapshot(pcb(tmp_path, power + branch("G", 3)))
    requests = {}
    for layer in ("F.Cu", "B.Cu"):
        contacts = {"Pa.1": layer}
        if both_barrels:
            contacts["Pb.1"] = layer
        requests[layer] = dict(drive=rect("P", "G"), contact_layers=contacts)

    # Seen from +y, the closed path is exactly an 11 mm x copper-spacing
    # rectangle. The two ideal package links have constant x on each end.
    expected = 11 * (board.z["B.Cu"] - board.z["F.Cu"])
    for row in loops.analyze(board, requests, pitch=.3, refine=True).values():
        assert "error" not in row, row
        for sample in (row, row["refinement"]):
            assert "error" not in sample, sample
            assert sample["drive"]["closure_residual_mm"] < 1e-7
            assert sample["drive"]["area_vector_mm2"][1] == pytest.approx(expected, abs=1e-7)


def _choice(loss, drop, pickup=True):
    samples = {"probe_W": [loss, loss], "max_drop_V": [drop, drop]}
    if pickup:
        samples["mutual_nH/feedback"] = [.1, .1]
    return dict(
        signature="fixture",
        board_sha256="fixture",
        samples=samples,
        missing=[] if pickup else ["mutual_nH/feedback"],
        conditional_nets=[],
        land_warnings=[],
        lands_checked=0,
        issues=[],
    )


def test_unrelated_missing_pickup_never_promotes_a_dominated_choice():
    rows = {
        "base": _choice(10, 10),
        "a_worse": _choice(5, 4),
        "b_better": _choice(5, 2),
        "unknown": _choice(8, 7, pickup=False),
    }
    rank = trade.rank(rows, "base")
    assert rank["recommended"] == "b_better"
    assert "a_worse" not in rank["frontier"]
    assert "unknown" in rank["frontier"] or "unknown" in rank["unresolved"]
    assert "mutual_nH/feedback" in rank["missing"]


def test_mixed_refinement_is_visible_in_the_editors_short_view(tmp_path):
    board = Snapshot(pcb(tmp_path, branch("P", 0) + branch("G", 3)))
    loads = {"P": {"Pa.1": 1., "Pb.1": -1.}}
    checks = {"loops": {"input": {"drive": rect("P", "G"),
              "external_links":[["Pb.1","Gb.1"],["Ga.1","Pa.1"]]}}}
    report = trade.measure(board, loads, checks, .3)
    row = report["checks"]["loops"]["input"]
    fine = row["refinement"]
    # Simulate a large capped plane while the narrower leg still refines.
    fine["drive"]["legs"][1] = row["drive"]["legs"][1]
    fine["same_node_counts"] = False
    fine["unrefined_legs"] = [["drive", "G"]]
    assert "drive_area_mm2/input" in trade.record(report)["missing"]
    view = actions.compact(report, limit=1)
    assert view["findings"][0]["kind"] == "loops"
    assert view["findings"][0]["mesh"]["unrefined_legs"] == [["drive", "G"]]


def _pair(length, offset, distance):
    """Neumann integral in nH for two parallel filaments, all lengths in mm."""
    from math import asinh, hypot

    def primitive(x):
        return x * asinh(x / distance) - hypot(x, distance)

    return .1 * (primitive(length + offset) + primitive(length - offset) - 2 * primitive(offset))


def _filament_rectangles(dx, dy, dz):
    from math import hypot

    def sides(length, width, parallel, across):
        # Oppositely oriented sides have negative weight.
        return sum(
            (2 if index == 0 else -1) * _pair(length, parallel, hypot(across + index * width, dz))
            for index in (-1, 0, 1)
        )

    # Perpendicular sides give zero in the line-current model.
    return sides(10, 4, dx, dy) + sides(4, 10, dy, dx)


@parametrize("dx,dy", [
    (0, 0), (1.8, 2.5), (0, 4.5), (0, 8),
    # The filament null for a 1.545 mm gap, perturbed by 5 and 25 µm.
    *((0, 3.644858 + offset) for offset in (-.025, -.005, 0, .005, .025)),
])
def test_overlapping_loop_direction_against_closed_form(tmp_path, dx, dy):
    def leg(name, x, y, layer):
        lands = pad(name + "a", x, y, layer, name) + pad(name + "b", x + 10, y, layer, name)
        return lands.replace("(size 1 1)", "(size .15 .15)") + track(x, x + 10, .1, y, layer, name)

    power = leg("P", 0, 0, "F.Cu") + leg("G", 0, 4, "F.Cu")
    sense = leg("S", dx, dy, "B.Cu") + leg("T", dx, dy + 4, "B.Cu")
    board = Snapshot(pcb(tmp_path, power + sense))
    a, b = rect("P", "G"), rect("S", "T")
    reverse = [[n, j, i] for n, i, j in reversed(b)]
    requests = {
        "forward": dict(drive=a, receiver=b),
        "reciprocal": dict(drive=b, receiver=a),
        "reverse": dict(drive=a, receiver=reverse),
    }
    target = _filament_rectangles(dx, dy, board.z["B.Cu"] - board.z["F.Cu"])
    # Error tolerances cover the true finite conductor width and the regularizer.
    # At the filament cancellation the expected sign and relative error cease
    # to be useful indicators, so the absolute tolerance is essential.
    tolerances = {0.5: (.04, .012), .25: (.015, .003), .125: (.004, .0015), .0625: (.002, .001)}
    for pitch in (.5, .125):
        rows = loops.analyze(board, requests, pitch=pitch, refine=True)
        for coarse in rows.values():
            assert "error" not in coarse and "error" not in coarse["refinement"]
        for fine in (False, True):
            samples = {k: row["refinement"] if fine else row for k, row in rows.items()}
            actual = samples["forward"]["mutual_nH"]
            reciprocal = samples["reciprocal"]["mutual_nH"]
            reversed_m = samples["reverse"]["mutual_nH"]
            assert reciprocal == pytest.approx(actual, abs=1e-10)
            assert reversed_m == pytest.approx(-actual, abs=1e-10)
            step = samples["forward"]["pitch_mm"]
            rel, absolute = tolerances[step]
            print(f"dx={dx} dy={dy} pitch={step} reference_nH={target:+.8f} measured_nH={actual:+.8f}"
                  f" abs_error_pH={1000 * abs(actual - target):.5f}"
                  f" invariant_error_nH={max(abs(reciprocal - actual), abs(reversed_m + actual)):.3g}")
            assert actual == pytest.approx(target, rel=rel, abs=absolute)


def test_floating_copper_counts_as_projection_only(tmp_path):
    board = Snapshot(pcb(tmp_path, branch("P", 0) + track(0, 11, 1, layer="B.Cu", net="REF")))
    loads = {"P": {"Pa.1": 1., "Pb.1": -1.}}
    checks = {"returns": {"P": {"reference": "REF", "layers": {"F.Cu": "B.Cu"}}}}
    report = trade.measure(board, loads, checks, .25)
    projection = report["checks"]["returns"]["P"]
    assert projection["uncovered_mm"] == 0 and projection["warnings"]
    rankable = trade.record(report)
    assert "uncovered_mm/P" in rankable["missing"]
    assert "uncovered_mm/P" not in rankable["samples"]


def test_opposite_mesh_drift_cannot_create_a_spurious_improvement():
    parent, candidate = _choice(5.2, 2.6), _choice(5, 4)
    for net in ("P", "G"):
        parent["samples"]["loss_W/" + net] = [2.6, 2.6]
        parent["samples"]["drop_V/" + net] = [2.6, 2.6]
        drift = [1., 4.] if net == "P" else [4., 1.]
        candidate["samples"]["loss_W/" + net] = drift
        candidate["samples"]["drop_V/" + net] = drift
    assert trade.interval(candidate, "probe_W") == [2, 8]
    assert trade.interval(candidate, "max_drop_V") == [1, 4]
    rank = trade.rank({"base": parent, "trial": candidate}, "base")
    assert rank["recommended"] == "base"
    assert rank["frontier"] == ["base", "trial"]


def test_equal_magnitude_reversed_coupling_remains_a_trade():
    key = "mutual_nH/feedback"
    parent, candidate = _choice(5, 4), _choice(3, 2)
    parent["signed"] = {key: [.1, .1]}
    candidate["signed"] = {key: [-.1, -.1]}
    rank = trade.rank({"base": parent, "trial": candidate}, "base")
    assert rank["recommended"] == "trial"
    assert rank["frontier"] == ["base", "trial"]
    assert trade.compact(rank)["sign_changes"] == [key]


def test_loss_win_with_newly_unknown_pickup_is_retained_but_not_preferred():
    rank = trade.rank({"base": _choice(5, 4), "trial": _choice(1, 1, pickup=False)}, "base")
    assert rank["recommended"] == "base"
    assert rank["frontier"] == ["base", "trial"]
