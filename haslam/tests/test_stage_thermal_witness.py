# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from copy import deepcopy

import pytest
from haslam.stage import cycle_supply, thermal_witness
from test_stage_cycle_energy import network


@pytest.mark.parametrize("buck", [True, False])
@pytest.mark.parametrize("category", ["probe", "required"])
def test_periodic_peaks_and_independent_span(buck, category):
    table, args = network(buck)
    cases = {
        "loaded": {
            "category": category,
            "evidence": "synthetic",
            "case": args,
            "additional_H": 499e-9,
            "branch_limits_A": {"2": 0.01},
        }
    }
    control = deepcopy(args["inductance_H"])
    response = cycle_supply.envelope(table, cases)
    thermal_witness.enrich(table, cases, response)
    row = response["cases"][0]
    assert row["rating_band"]["control"] == {"branch": 2}
    assert row["span_band"]["control"] == {"section": 0}
    assert row["loss_band"]["worst_board_W"][0] > 0
    record = {"requested": response, "thermal_edge": response}
    items = thermal_witness.distinct(record)
    assert len(items) >= 2
    assert len(items) == len({x["witness_added_H"] for x in items})
    assert sum(len(x["drivers"]) for x in items) == 8
    assert (control == args["inductance_H"]).all()
    review = {"required_vetoes": [], "probe_alerts": [], "incomplete": []}
    thermal_witness.review_bands(review, "fine", record)
    assert len(review["fixed_drive_bands"]) == 2
    assert bool(review["required_vetoes"]) == (category == "required")
    assert bool(review["probe_alerts"]) == (category == "probe")


def test_same_increment_does_not_merge_scenarios_or_hide_missing_bands():
    row = {"name": "one", "category": "probe", "witness_added_H": 0.0, "harmonics": 64}
    record = {"requested": {"cases": [row, dict(row, name="two")]}}
    assert len(thermal_witness.distinct(record)) == 2
    review = {"incomplete": []}
    thermal_witness.review_bands(review, "coarse", record)
    assert len(review["incomplete"]) == 4
    assert all(x["reference_board_W"] is None for x in review["fixed_drive_bands"])


def test_unresolved_branch_limits():
    assert thermal_witness.branches(
        [[0.1, 0.3], [0.2, 0.3], [0.3, 0.5]], {"0": 0.2, "1": 0.1, "2": 0.5}
    ) == {"0": "unresolved", "1": "over_limit", "2": "screened"}
    for bad in ({"1": False}, {"-1": 0.1}, {"01": 0.1}, {"0": -1}):
        with pytest.raises(ValueError):
            thermal_witness.branches([[0.1, 0.2], [0.1, 0.2]], bad)


def test_hottest_probe_does_not_rewrite_demand():
    rows = [
        {
            "category": "required",
            "point": "cold",
            "requested_rise_K": 4.0,
            "drivers": ["requested/external"],
            "thermal_bracket_A": [1.0, 1.1],
        }
    ]
    rows.extend(
        [
            dict(rows[0], point="hot", requested_rise_K=7.0),
            dict(rows[0], point="probe", category="probe", requested_rise_K=18.0),
        ]
    )
    r = thermal_witness.hottest(rows)
    assert r["required"]["point"] == "hot"
    assert r["probe"]["requested_rise_K"] == 18.0


def test_common_jobs_merge_exact_matches_and_preserve_grid_specific_witnesses():
    def case(delta):
        return {
            "requested": {
                "cases": [
                    {
                        "name": "bank",
                        "category": "probe",
                        "witness_added_H": delta,
                        "harmonics": 64,
                    }
                ]
            }
        }

    left, right = case(1e-9), case(2e-9)
    extra = {
        "challenges": {
            "bank/spans": {"parent": "bank", "added_H": 1e-9, "targets": ["spans"]},
            "bank/loss": {"parent": "bank", "added_H": 3e-9, "targets": ["loss"]},
        }
    }
    common = thermal_witness.common(left, right, extra)
    assert [x["witness_added_H"] for x in common] == [1e-9, 2e-9, 3e-9]
    assert common[0]["drivers"] == ["coarse/requested/external", "matched/spans"]
    assert [x["harmonics"] for x in common] == [512, 64, 512]


def test_failed_matching_does_not_drop_local_challenges(monkeypatch):
    from haslam.stage import supply_heat

    captured = []

    def sweep(*, selected):
        captured.append(deepcopy(selected))
        return {"cases": []}

    monkeypatch.setattr(supply_heat, "sweeps", sweep)
    grids = [
        {"supply": {"error": "missing basis"}},
        {
            "supply": {
                "requested": {
                    "cases": [
                        {
                            "name": "a",
                            "category": "probe",
                            "harmonics": 64,
                            "witness_added_H": 1e-9,
                        }
                    ]
                }
            }
        },
    ]
    review = {"incomplete": []}
    thermal_witness.matched([{}, {}], grids, review)
    assert review["incomplete"] and captured[0] == captured[1] and len(captured[0]) == 1
