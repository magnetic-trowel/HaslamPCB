# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare absolute ampere derivatives to independent nonlinear re-solves."""

import numpy as np
import pytest
from haslam.stage import current_field, thermal
from scipy.optimize import root
from test_stage_thermal import fixture

from haslam import materials as mat


@pytest.mark.parametrize("ref", [None, "a", "b"])
def test_implicit_limits_on_hot_host(ref):
    board, plan = fixture()
    plan["h"] = 25.0
    scene = thermal.Scene(board, {}, plan, pitch=0.5)
    m = scene.grid
    base = scene.q.copy()
    esr = np.zeros_like(base)
    esr[0, 8, 7] = 0.003
    gaps = board.stackup.gaps
    vout = 5.0
    vin = 12.0
    x0, y0 = 0.42, 1.0
    scene.temps = [0.0]

    def excite(x, y):
        scene.q = base * (x + y) ** 2
        scene.external_ripple_W = 0.05 * (y - x) ** 2
        scene.bypass_heat = esr * (y - x) ** 2
        scene.p = np.array([0.02 * y * y + 0.01 * x, 0.017])
        scene.s = np.array([0.00006 * y * y, 0.00005])
        return ()

    def network(*, sheet=None, links=(), sink=None, junctions=None):
        return thermal.Thermal(
            m,
            gaps,
            h=plan["h"],
            sheet=sheet,
            links=links,
            substrate=m.active,
            sinks=[(0, np.zeros_like(m.active, float) if sink is None else sink)],
            junctions=junctions or scene.junctions,
        )

    baseline = network()

    def state(th, x, y):
        excite(x, y)
        t, j, q, p, status = scene._steady(th)
        assert status["converged"]
        return (
            vin * x
            - vout * y
            - q.sum()
            - p[0]
            - scene.bypass_heat.sum()
            - scene.external_ripple_W,
            t.max() if ref is None else j[scene.refs.index(ref)],
        )

    x0 = root(lambda z: state(baseline, z[0], y0)[0], [x0]).x[0]
    err, target = state(baseline, x0, y0)
    assert abs(err) < 1e-9
    result = scene.solve_sources(baseline)
    assert abs(result["energy_residual_W"]) < 1e-7
    assert result["total_W"] == pytest.approx(
        result["copper_W"] + result["package_W"] + result["bypass_W"]
    )
    f = current_field.field(scene, baseline, excite, x0, y0, {"a"}, vin, vout, ref=ref)

    def limit(th):
        def residual(z):
            err, rise = state(th, *z)
            return err, rise - target

        out = root(residual, [x0, y0], tol=1e-11)
        assert np.linalg.norm(out.fun) < 1e-9
        return out.x[1]

    def check(change, expected, h):
        actual = (limit(change(h)) - limit(change(-h))) / (2 * h)
        assert actual == pytest.approx(expected, rel=3e-4, abs=2e-7)

    def package(h):
        pins, g, s = scene.junctions[0]
        return network(junctions=[(pins, g, s + h), scene.junctions[1]])

    check(package, f["package_A_per_W_K"]["a"], 1e-8)
    side = f["sink_A_per_W_K"][0]
    idx = np.unravel_index(np.nanargmax(side), side.shape)
    sink = np.zeros_like(side)
    sink[idx] = 1.0
    check(lambda h: network(sink=sink * h), side[idx], 1e-8)
    sheet = f["sheet_A_mm2"]
    idx = np.unravel_index(np.nanargmax(sheet), sheet.shape)
    delta = np.zeros_like(sheet)
    delta[idx] = baseline.g_cu[idx[0]]
    check(
        lambda h: network(sheet=baseline.g + h * delta), sheet[idx] * m.pitch**2, 1e-6
    )
    barrel = f["barrel_A"]
    idx = np.unravel_index(np.nanargmax(barrel), barrel.shape)
    g = mat.K_CU * mat.barrel_area_mm2(0.3, mat.VIA_PLATING_MM) * 1e-3 / gaps[0]
    check(lambda h: network(links=[((0, *idx), (1, *idx), g * h)]), barrel[idx], 1e-6)
    assert current_field.summary(f)["thermal_only"]


def test_unstable_balance_is_not_an_ampere_map():
    x = (np.ones(1), np.ones(1))
    with pytest.raises(ValueError, match="unstable"):
        current_field._weights(x, x, (*x, 0.0), (*x, 0.0), np.array([True]), 1.0, 5.0)


def test_incremental_replay_keeps_existing_land_heat():
    from haslam.stage.heat_headroom import headroom

    board, plan = fixture()
    scene = thermal.Scene(board, {}, plan, pitch=0.5)
    addition = np.zeros_like(scene.q)
    addition[0, 4, 5] = 0.001
    zero = np.zeros_like(scene.p)
    reference = headroom(scene, addition, zero, rise=60.0)["additional_W"]
    scene.bypass_heat = addition.copy()
    reduced = headroom(scene, addition, zero, rise=60.0)["additional_W"]
    assert reduced == pytest.approx(reference - 0.001, abs=1e-7)


def test_common_site_requires_shared_area_and_separated_package_lead():
    def sample(pitch, x, g):
        return {
            "target": "board_peak",
            "pitch_mm": pitch,
            "package_A_per_W_K": {"a": g, "b": 1.0},
            "thermal_only": {"sheet_A_mm2": {"layer": "F.Cu", "xy_mm": [x, 1.0]}},
        }

    a = sample(0.5, 1.0, 2.0)
    b = sample(0.25, 1.125, 3.0)
    report = current_field.agreement([a, b])
    assert report["sites"]["sheet_A_mm2"]["state"] == "common_cell_area"
    assert report["package_lead"]["ref"] == "a"
    assert current_field.agreement([a, a])["state"] == "no_refinement"
    b = sample(0.25, 1.375, 0.5)
    report = current_field.agreement([a, b])
    assert report["sites"]["sheet_A_mm2"]["state"] == "disjoint"
    assert "package_lead" not in report
    assert current_field.agreement([a, None])["state"] == "missing_field"
    assert (
        current_field.agreement([a, dict(b, target="b")])["state"] == "different_limits"
    )
