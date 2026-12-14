# SPDX-License-Identifier: GPL-3.0-or-later
from copy import deepcopy

import pytest
from haslam.stage import source_veto as sv


def evidence(pitch, category="probe"):
    mesh = {
        "mesh": "board",
        "patterns": [],
        "isolated": False,
        "rail": "vin",
        "ground": "gnd",
        "buck": True,
        "rail_ids": {},
        "active_nodes": {"vin": 40, "gnd": int(12 / pitch)},
        "requested_pitch_mm": pitch,
    }
    return {
        "mesh": mesh,
        "requested": {
            "omitted_cell_caps": ["b"],
            "cases": [
                {
                    "name": "bypass",
                    "category": category,
                    "converged": True,
                    "state": "within_source_limit",
                    "witness_section_state": "over_limit",
                    "witness_peak_utilization": [1.2, 1.21],
                }
            ],
        },
    }


def test_partial_bank_and_stalled_mesh_do_not_disappear():
    report = sv.review(evidence(0.2), evidence(0.1))
    assert not report["required_vetoes"]
    assert not report["verified"] and not report["thermal_rebalanced"]
    assert report["mesh"]["stalled"] == ["vin"]
    assert len(report["probe_alerts"]) == 2
    assert "omitted capacitors: b" in report["incomplete"]


def test_required_overload_at_edge_is_distinct_from_operating_demand():
    a, b = evidence(0.2, "required"), evidence(0.1, "required")
    b["thermal_edge"] = deepcopy(b["requested"])
    b["thermal_edge"]["cases"][0].update(
        state="over_limit", witness_section_state="screened"
    )
    r = sv.review(a, b)
    assert not r["probe_alerts"]
    assert len(r["required_vetoes"]) == 3
    assert r["required_vetoes"][-1]["point"] == "fine/thermal_edge/bypass"


def test_mismatched_extraction_is_unresolved():
    a, b = evidence(0.2), evidence(0.1)
    b["mesh"]["mesh"] = "other"
    assert sv.review(a, b)["incomplete"][0].startswith("mesh comparison unavailable")
    assert (
        "missing requested point" in sv.review(a, {"error": "no supply"})["incomplete"]
    )


@pytest.mark.parametrize("buck", [False, True])
def test_bind_balanced_point_before_each_replay(buck):
    values = {"resistance_ohm": [], "inductance_H": [], "capacitance_F": []}
    request = {"r": {"case": values}}
    point = {"input_A": 1.0, "output_A": 3.0, "ripple_pp_A": 0.4}
    result = sv.scenarios(request, point, buck, 1000.0)["r"]["case"]
    assert result["winding_A"] == (3 if buck else 1)
    assert result["port_A"] == (1 if buck else 3)
    assert result["frequency_Hz"] == 1000.0
    assert "winding_A" not in values
    values["winding_A"] = 10.0
    with pytest.raises(ValueError):
        sv.scenarios(request, point, buck, 1000.0)


def test_standalone_mesh_controls(monkeypatch, capsys):
    import sys

    from haslam.stage import operating_limits as limits

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "limits",
            "board",
            "--sheet-pitch-mm",
            ".65",
            "--thermal-budget",
            "13000",
            "--thermal-pitch-mm",
            ".35",
        ],
    )

    def run(board, **kw):
        assert board == "board"
        assert kw["pitch"] == 0.35 and kw["sheet_pitch"] == 0.65
        assert kw["budget"] == 13000
        return {}

    monkeypatch.setattr(limits, "run", run)
    limits.main()
    assert capsys.readouterr().out.strip() == "{}"
