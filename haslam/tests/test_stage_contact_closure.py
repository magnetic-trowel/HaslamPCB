# SPDX-License-Identifier: GPL-3.0-or-later
import numpy as np
import pytest
from haslam.board.model import Via
from haslam.stage.contact_closure import Samples, contact_point, fixed_drive
from haslam.stage.thermal import Scene
from shapely import box
from test_stage_thermal import fixture


def host():
    board, plan = fixture()
    plan["injection"] = {}
    plan["parts"]["a"]["W"] = 0.25
    plan["parts"]["b"]["sink_G"] = 0.03
    board.footprints[1].side = "B"
    board.footprints[1].pads[0].layers = ["B.Cu"]
    board.tracks = []
    layers = board.stackup.copper
    board.vias = [
        Via(str(i), "return", x, 5.0, 0.65, 0.3, layers)
        for i, x in enumerate([4.0, 8.0])
    ]
    return Scene(
        board,
        {"return": {k: [box(0.25, 1, 11.75, 9)] for k in layers}},
        plan,
        pitch=0.5,
    )


def sample():
    s = Samples(host(), {"x": "a"}, board_fraction=0.25)
    for kind, key in [("foil", None), ("interface", "x"), ("lead", "x")]:
        s(
            kind,
            "F.Cu",
            key,
            None if kind == "lead" else [[3.0, 5.0]],
            np.ones((1, 1, 1)),
        )
    for layer in s.scene.grid.names:
        s("barrel", layer, ("0", "F.Cu", "B.Cu"), [[4.0, 5.0]], np.ones((1, 1, 1)))
    return s


def test_redistribution_and_ownership():
    s = sample()

    def respond(ratios):
        values = {k: np.array([0.001]) for k in ratios}
        return values, sum(float(x[0]) * 0.001 for x in ratios.values())

    original = s.scene.p.copy()
    from haslam.stage.barrel_opportunity import BarrelMap

    captured = []
    r = s.solve(respond, on_converged=lambda scene: captured.append(BarrelMap(scene)))
    assert len(captured) == 1
    assert captured[0].before["peak_rise_K"] == pytest.approx(r["peak_rise_K"])
    with pytest.raises(ValueError):
        captured[0].evaluate([(4.0, 5.0, 0.3)])
    assert not r["verified"] and r["state"] == "conditional"
    assert r["land_package_W"]["a"] == pytest.approx(0.00175)
    assert r["fixed_board_W"] == pytest.approx(0.00025)
    a, b = r["barrel_ends"]
    assert a["hot_W"] != b["hot_W"]
    assert a["hot_W"] / b["hot_W"] == pytest.approx(
        a["resistance_ratio"] / b["resistance_ratio"]
    )
    assert abs(r["energy_residual_W"]) < 1.0e-8
    np.testing.assert_array_equal(original, s.scene.p)
    assert not s.scene.q.any()
    assert s.solve(respond, steps=1)["state"] == "nonconverged"
    with pytest.raises(ArithmeticError):
        s.solve(lambda ratios: (respond(ratios)[0], 0.0))


def test_invalid_evidence():
    s = sample()
    with pytest.raises(ValueError, match="misses"):
        s("interface", "B.Cu", "x", [[3.0, 5.0]], np.ones((1, 1, 1)))
    with pytest.raises(ValueError, match="outside"):
        s("foil", "B.Cu", None, [[-0.1, 0.5]], np.ones((1, 1, 1)))
    with pytest.raises(ValueError, match="identity"):
        s.deposit({})
    vals = {k: np.array([0.001]) for k in s.index}
    vals[list(vals)[-1]] *= 2
    with pytest.raises(ArithmeticError):
        s.deposit(vals)
    s("lead", "B.Cu", "x", None, np.ones((1, 1, 1)))
    with pytest.raises(ValueError, match="physical"):
        s.validate()
    s = sample()
    s.scene.q.fill(0.001)
    with pytest.raises(ValueError, match="already"):
        s.solve(None)
    s = sample()
    s.factors.popitem()
    s.index.popitem()
    with pytest.raises(ValueError, match="unpaired"):
        s.validate()


@pytest.mark.parametrize("reverse", [False, True])
def test_real_signed_stack(reverse):
    mod = pytest.importorskip("haslam.stage.contact_stack")
    s = host()
    if reverse:
        s.plan["parts"]["a"]["sink_G"] = 0.03
        s.plan["parts"]["b"]["sink_G"] = 0.0
        s.plan["parts"]["a"]["W"] = 0.025
        s.plan["parts"]["b"]["W"] = 0.25
        s = Scene(
            s.grid.board,
            {"return": {k: [box(0.25, 1, 11.75, 9)] for k in s.grid.names}},
            s.plan,
            pitch=0.5,
        )
    m = mod.ContactStack(
        {
            k: (box(0.25, 1, 11.75, 9), t)
            for k, t in zip(
                s.grid.names, s.grid.board.stackup.cu_thickness, strict=True
            )
        },
        {
            "src": ("F.Cu", box(2.5, 4.5, 3.5, 5.5)),
            "dst": ("B.Cu", box(8.5, 4.5, 9.5, 5.5)),
        },
        [
            mod.Barrel(str(i), (x, 5), 0.3, 0.02, 1.547, *s.grid.names)
            for i, x in enumerate([4.0, 8.0])
        ],
        pitch_mm=0.45,
    )

    def solve(flag, scale=1.0):
        return fixed_drive(
            s,
            m,
            [[1, -1], [-1, 1]],
            np.array([[4.0, -2.0], [-2.0, 1.0]]) * scale**2,
            {"src": "a", "dst": "b"},
            specific=5e-5,
            lead_ohm=0.001,
            board_fraction=0.5,
            redistribute=flag,
        )

    cold = solve(False)
    hot = solve(True)
    ends = hot["barrel_ends"]
    assert sum(x["rms_A"] for x in ends) == pytest.approx(6.0)
    assert (ends[0]["rms_A"] > ends[0]["cold_rms_A"]) == reverse
    assert abs(hot["history"][-1][1]) < 1.0e-8
    assert hot["terminal_W"] < cold["terminal_W"]
    limits = {x["span"]: 2.0 for x in ends}
    assert contact_point(cold, 100, limits)["state"] == "unknown"
    with pytest.raises(ValueError):
        contact_point(hot, 100, {})
    assert contact_point(hot, 100, limits)["state"] == "within_model"
    for key in limits:
        limits[key] = 1.4
    assert "via_rms" in contact_point(hot, 100, limits)["failures"]
    if not reverse:
        from haslam.route.critical_physics import via_current

        limits = dict.fromkeys(limits, via_current(0.3, dT=10))
        for _ in range(2):
            point = contact_point(solve(True, 1.4783 / 3), 40.0, limits)
            assert point["failures"] == ["via_rms"]
            assert point["cold_rms_A"] < point["span_limit_A"] < point["rms_A"]
            m = m.refined()
    original = m
    if hasattr(m, "half_ohm"):
        from dataclasses import replace

        args, options = m._rebuild
        m = mod.ContactStack(
            *args[:2],
            [replace(b, half_mean_C=(70.0, 70.0)) for b in m.barrels],
            **options,
        )
        with pytest.raises(ValueError, match="reference"):
            solve(True)
    m = original
    s.grid.vias.clear()
    with pytest.raises(ValueError, match="geometry"):
        solve(True)
