# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import json

import numpy as np
import pytest

from haslam.stage import cycle_band, cycle_energy, cycle_supply


def network(buck=True):
    table = dict(patterns=[{}]*4, rail="p", ground="g", buck=buck,
                 sheets={"p": .004*np.eye(4), "g": .002*np.eye(4)}, omitted_cell_caps=[],
                 sections=[dict(capacity_A=1., response=[0, 0, 0, 1])])
    args = dict(winding_A=3., port_A=1.2, ripple_pp_A=.6, frequency_Hz=180000,
                resistance_ohm=np.diag([0., .005, .01, .05]),
                inductance_H=np.diag([0., 1., 2., 8.])*1e-9,
                capacitance_F=[10e-6, 220e-6])
    return table, args


def shifted(args, delta):
    return args | dict(inductance_H=args["inductance_H"]+np.diag([0., delta, 0., 0.]))


@pytest.mark.parametrize("buck", [True, False])
def test_closed_moments(buck):
    m, a = network(buck)
    rng = np.random.default_rng(9)
    for x in (m["sheets"]["g"], a["inductance_H"]):
        v = rng.normal(size=4)
        x += np.outer(v, v)*x[1, 1]
    p = cycle_energy.partition(m, **a)
    root = np.array(p["states_A"])
    dc = p["mean_A"]
    np.testing.assert_allclose(root.T @ root, p["total_A2"], atol=1e-12)
    np.testing.assert_allclose(root.T @ root-np.outer(dc, dc), p["ac_A2"], atol=1e-12)
    assert np.linalg.norm(root[:, 1:].sum(1))**2 == pytest.approx(.4*9.03)
    assert sum(p["sheet_W"].values())+sum(p["local_esr_W"])+p["external_port_W"] == pytest.approx(p["total_W"])
    check = cycle_supply.replay(m, **a, count=256)
    for x, (lo, hi) in zip(p["rms_A"], check["rms_A"]):
        assert lo-1e-10 <= x <= hi+1e-10
    # Independent time samples of chopped ramps and FFT. Compare the AC
    # voltage of each ideal capacitor, including the phase of mutual terms.
    t = (np.arange(50000)+.5)/50000
    ramp = np.where(t < .4, t/.4-.5, .5-(t-.4)/.6)
    i = 3+(.6 if buck else -.6)*ramp
    drive = np.fft.rfft(np.stack([i, i*(t < .4)], axis=1), axis=0)[1:4097]*np.sqrt(2)/len(t)
    w = 2j*np.pi*180000*np.arange(1, len(drive)+1)[:, None, None]
    z = (sum(m["sheets"].values())+a["resistance_ohm"]+w*a["inductance_H"]
         +np.diag([0, 0, 1/10e-6, 1/220e-6])/w)
    rows = z[:, 2:]-z[:, 1:2]
    cap = np.linalg.solve(rows[:, :, 2:]-rows[:, :, 1:2], -rows[:, :, :2] @ drive[:, :, None])
    volts = cap[:, :, 0]/w[:, 0]/a["capacitance_F"]
    np.testing.assert_allclose(np.linalg.norm(volts, axis=0), p["capacitor_ac_V"], rtol=1e-7)


def test_port_witness_misses_section_overload():
    m, a = network()
    source = cycle_supply.source_band(m, **a, additional_H=499e-9, count=256)
    p = cycle_energy.partition(m, **shifted(a, source["witness_added_H"]))
    assert p["rms_A"][3] < .40
    band = cycle_band.sections(m, **a, additional_H=499e-9, count=256)
    assert band["state"] == "over_limit" and band["converged"]
    assert band["worst_utilization"][0] > 1.15
    assert 100e-9 < band["witness_added_H"] < 150e-9
    # the same band at fewer harmonics stays open by the omitted tail, which doubling them closes
    result, resolution = cycle_supply.converge_harmonics(
        lambda n: cycle_band.sections(m, **a, additional_H=499e-9, count=n), count=1)
    assert resolution["state"] == "converged" and result["state"] == "over_limit"
    assert result["worst_utilization"][1]-result["worst_utilization"][0] <= cycle_band.TOLERANCE


@pytest.mark.parametrize("buck", [True, False])
def test_signed_spans(buck):
    m, a = network(buck)
    rng = np.random.default_rng(31)
    transfer = rng.normal(size=(7, 4))
    m["sections"] = [dict(response=r, capacity_A=1.) for r in transfer]
    a["inductance_H"] += np.ones((4, 4))*3e-9
    band = cycle_band.sections(m, **a, additional_H=499e-9)
    lo, hi = band["worst_utilization"]
    for t in [*rng.uniform(0., 499e-9, 50), band["witness_added_H"]]:
        p = cycle_energy.partition(m, **shifted(a, t))
        peak = np.linalg.norm(transfer @ np.array(p["states_A"]).T, axis=1).max()
        assert peak <= hi+1e-9
    assert peak == pytest.approx(lo)
    point = cycle_band.sections(m, **a, additional_H=0.)
    assert point["worst_utilization"][0] == pytest.approx(point["worst_utilization"][1])


def test_envelope():
    m, a = network()
    s = dict(category="required", evidence="synthetic", additional_H=499e-9, case=a)
    cases = dict(held=s, light=s | dict(additional_H=0.),
                 trial=s | dict(category="probe", branch_limits_A={"1": .5}))
    ans = cycle_band.envelope(m, cases, count=1)
    assert ans["groups"]["required"]["contenders"] == ["held"]
    assert ans["groups"]["required"]["margin"][1] < 0
    assert ans["cases"][2]["control"] == dict(branch=1)
    json.dumps(ans, allow_nan=False)
    m["omitted_cell_caps"] = ["unknown"]
    cases["missing"] = s | dict(branch_limits_A={1: 0.})
    groups = cycle_band.envelope(m, cases)["groups"]
    assert groups["required"]["state"] == "incomplete"
    assert groups["required"]["violations"] == ["held"]
    assert groups["probe"]["state"] == "partial_bank"


def test_invalid_models():
    m, a = network()
    for bad in [dict(inductance_H=np.zeros((4, 4))), dict(resistance_ohm=np.ones((4, 4))),
                dict(capacitance_F=np.array([1j, 1.])), dict(ripple_pp_A=7)]:
        with pytest.raises(ValueError):
            cycle_energy.partition(m, **(a | bad))
    m["sections"][0]["response"] = np.ones(4, complex)
    with pytest.raises(ValueError):
        cycle_band.sections(m, **a, additional_H=1e-9)


@pytest.mark.parametrize("buck", [True, False])
def test_simultaneous_board_watts(buck):
    m, a = network(buck)
    m["sections"] = []
    m["sheets"]["p"] += np.outer([1, -2, 3, 2], [1, -2, 3, 2])*.001
    a["resistance_ohm"][0, 0] = 1.  # winding heat is outside this scope
    b, _ = cycle_supply.converge_harmonics(lambda n: cycle_band.board_loss(m, additional_H=499e-9, count=n, **a))
    lo, hi = b["worst_board_W"]
    assert hi-lo <= cycle_band.TOLERANCE_W
    for t in [*np.linspace(0., 499e-9, 41), b["witness_added_H"]]:
        p = cycle_energy.partition(m, **shifted(a, t))
        watts = p["total_W"]-p["winding_boundary_W"]-p["external_port_W"]
        assert watts <= hi+1e-10
    assert watts == pytest.approx(lo)


def test_existing_source_request_is_respected():
    m, a = network()
    s = dict(category="required", evidence="synthetic", additional_H=0., case=a, source_limit_A=.5)
    cases = dict(held=s, dup=s | dict(branch_limits_A={"1": .5}), typo=s | dict(limit=.8))
    r = cycle_band.envelope(m, cases)
    assert r["cases"][0]["control"] == {"branch": 1}
    assert r["groups"]["required"]["violations"] == ["held"]
    assert [x["state"] for x in r["cases"][1:]] == ["unsupported"]*2


def test_ideal_terminal_pair_parallel_barrels_without_free_sheet():
    from shapely.geometry import box
    from haslam.board.model import Via
    from haslam.physics import copper_sheet

    faces = ["F.Cu", "B.Cu"]
    land = box(-1., -.5, 1., .5)
    vias = [Via(str(i), "n", x, 0., .5, .25, faces) for i, x in enumerate([-.5, .5])]
    pads = [(key, land, [layer]) for key, layer in zip("ab", faces)]
    args = ("n", [], vias, pads, dict.fromkeys(faces, [land]), {"a": 1., "b": -1.},
            dict.fromkeys(faces, .035), 1.6, dict.fromkeys(faces, 0.))
    with pytest.raises(copper_sheet.Unsupported):
        copper_sheet.evaluate(*args, electrical_only=True)
    r = copper_sheet.evaluate(*args, electrical_only=True, terminal_model=True)
    volts = dict(r["terminal_V"])
    assert volts["a"]-volts["b"] == pytest.approx(r["power"])
    assert [span[-1] for span in r["dc_sections"]] == pytest.approx([.5, .5])


def test_freeze_thermal_challenges():
    m, a = network()
    s = dict(case=a, category="probe", evidence="synthetic", additional_H=499e-9, source_limit_A=2.)
    report = cycle_band.thermal_cases(m, {"a": s})
    cases = report["supply_cases"]
    assert not report["incomplete"]
    assert cases["a"]["additional_H"] == s["additional_H"]
    assert cases["a/spans"]["case"]["inductance_H"][1][1] > 100e-9
    assert cases["a/spans"]["additional_H"] == 0.
    assert cases["a/spans"]["category"] == "probe"
    assert a["inductance_H"][1, 1] == 1e-9
    assert {t for v in report["challenges"].values() for t in v["targets"]} == {"loss", "spans"}
    json.dumps(report, allow_nan=False)
    with pytest.raises(KeyError):
        cycle_band.thermal_cases(m, {"a": s, "a/spans": s})
    m["sections"] = []
    assert cycle_band.thermal_cases(m, {"a": s})["incomplete"][0]["target"] == "spans"
    m["omitted_cell_caps"] = ["x"]
    with pytest.raises(ValueError):
        cycle_band.thermal_cases(m, {"a": s})
