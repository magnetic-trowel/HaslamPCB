# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from haslam.stage.cycle_envelope import compare


def report(loss, hot):
    points = []
    for name, rise in [("nominal", 2.), ("hot", hot)]:
        for pitch in (.35, .175):
            points.append(dict(case=name, dcr_factor=1., requested_pitch_mm=pitch, pitch_mm=pitch,
                               sheet_pitch_mm=.125, state="conditional", ambient_C=25., h_W_m2K=10.,
                               input_A=.6, output_A=1., energy_residual_W=0., total_W=1., copper_W=loss,
                               peak_rise_K=rise, shortfalls=[],
                               packages=dict(a=dict(junction_C=40., limit_C=125.)),
                               widths={n: dict(narrow=False, actual_mm=.5, required_mm=.2) for n in "abc"}))
    return dict(contract="same", cell="test", operating_point=dict(I=1., V_in=10., V_out=5.),
                model={}, points=points, drc=dict(errors=0, unconnected=0))


def test_nominal_win_hot_loss_and_unresolved_drift():
    a, b = report(.1, 8.), report(.09, 11.)
    r = compare(a, b)
    assert r["state"] == "blocked" and r["ranking_reversed"]
    assert r["worst_gain_K"]["fine"] == -3.
    assert r["worst_gain_K"]["resolved"]
    b["points"][2]["peak_rise_K"] = 7.
    assert not compare(a, b)["worst_gain_K"]["resolved"]


@pytest.mark.parametrize("state", ["runaway", "nonconverged", "possible DCM", "unresolved"])
def test_failure_is_not_a_free_win(state):
    a, b = report(.1, 8.), report(.09, 6.)
    assert compare(a, b)["state"] == "conditional"
    b["points"][-1]["state"] = state
    assert compare(a, b)["state"] == "incomplete"
    b["points"].pop()
    assert compare(a, b)["state"] == "incomplete"


def test_no_silent_change_of_contract_or_missing_case():
    a, b = report(.1, 8.), report(.09, 6.)
    b["case_names"] = ["nominal", "hot", "extra"]
    assert compare(a, b)["state"] == "incomplete"
    del b["case_names"]
    b["points"][-1]["input_A"] = .5
    assert compare(a, b)["state"] == "incomplete"
    b["points"][-1]["input_A"] = .6
    b["points"][-1]["widths"]["b"]["actual_mm"] = .1
    assert compare(a, b)["state"] == "blocked"
    b["contract"] = "changed"
    with pytest.raises(ValueError, match="source"):
        compare(a, b)


def test_third_mesh_reverses_order_and_missing_finalist_fails():
    a, b = report(.1, 8.), report(.09, 7.)
    for d in (a, b):
        d["levels"] = [.35, .175, .0875]
    assert compare(a, b)["state"] == "incomplete"
    for d in (a, b):
        for row in d["points"][:]:
            if row["pitch_mm"] == .175:
                d["points"].append(dict(row, pitch_mm=.0875, requested_pitch_mm=.0875))
    b["points"][-1]["peak_rise_K"] = 8.2
    result = compare(a, b)
    assert result["worst_gain_K"]["reversal"]
    assert not result["worst_gain_K"]["resolved"]


def test_parent_current_is_never_inferred_from_the_cycle():
    from haslam.stage.cycle_envelope import winding_audit
    point = dict(state="conditional", mean_injection={"L.1": .7, "L.2": -.7, "IC.1": .7})
    model = dict(ind="L")
    plan = dict(injection={"L.1": .1})
    assert winding_audit(point, model, plan)["state"] == "unresolved"
    plan["injection"]["L.2"] = -.1
    assert winding_audit(point, model, plan)["state"] == "different mean"
    assert plan["injection"]["L.2"] == -.1
    plan["injection"] = point["mean_injection"].copy()
    assert winding_audit(point, model, plan)["state"] == "matched mean"


def test_host_probe_isolated_from_parent_sources():
    from copy import deepcopy
    from test_stage_thermal import fixture
    from haslam.stage.cycle_envelope import package_probe
    from haslam.stage import thermal
    b, plan = fixture()
    for part in plan["parts"].values():
        part.update(source="model", loss_W=part["W"])
    original = deepcopy(plan)
    model = dict(ctrl="a", ind="b", rect=None)
    point = dict(state="conditional", ambient_C=plan["ambient"], h_W_m2K=plan["h"],
                 packages=deepcopy(plan["parts"]), mean_injection={})
    point["packages"]["b"]["W"] *= 3.
    module = dict(name="test", cells=["stage"], parts=["a", "b"], ports=[dict(net="return")])
    terminal = dict(stage="test", required=1, changed_pads=False, missing=[],
                    missing_or_narrow_tracks=[], unknown_current=[])
    final = dict(stages=[terminal], status="connected_after_refill", errors={}, invalid=[],
                 unconnected=0, unauthorized_vias=0, capacity_verified=False)
    stages = dict(placed=[dict(module, variant=0)], final=final)
    kwargs = dict(report=dict(stages=stages), module=module, variant=0)
    result = package_probe(b, {}, plan, point, model, **kwargs)
    assert result["winding"]["state"] == "unresolved"
    assert result["peak_rise_K"] > thermal.Scene(b, {}, plan).solve()["peak_rise_K"]
    assert not result["verified"] and plan == original
    point["packages"]["b"]["source"] = "specified"
    with pytest.raises(ValueError, match="replace"):
        package_probe(b, {}, plan, point, model, **kwargs)
    stages["placed"][0]["variant"] = 1
    with pytest.raises(ValueError, match="variant"):
        package_probe(b, {}, plan, point, model, **kwargs)
    stages.update(placed=[], pick=[dict(stage="test", chosen=0)])
    with pytest.raises(ValueError, match="released"):
        package_probe(b, {}, plan, point, model, **kwargs)
