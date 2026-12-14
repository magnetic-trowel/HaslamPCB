# SPDX-License-Identifier: GPL-3.0-or-later
import json

import numpy as np
import pytest

from haslam.stage import cycle_energy, cycle_sharing as sh


def graph(edges, loads, resistances):
    # Independent nodal KCL with the last vertex grounded.
    incidence = (np.eye(6)[edges[:, 0]]-np.eye(6)[edges[:, 1]])[:, :-1]
    laplace = incidence.T @ (incidence/resistances[:, None])
    voltage = np.linalg.solve(laplace, loads)
    factors = (incidence @ voltage)/np.sqrt(resistances[:, None])
    return loads.T @ voltage, factors


def case(buck, n=4):
    model = dict(rail="p", ground="g", patterns=[{}]*n, buck=buck,
                 sheets={"p": np.eye(n)*.004, "g": np.eye(n)*.002})
    request = dict(winding_A=3., port_A=1.2, ripple_pp_A=.6, frequency_Hz=180000,
                   resistance_ohm=np.diag([0., .005, .01, .05][:n]),
                   inductance_H=np.diag([0., 67., 2., 8.][:n])*1e-9,
                   capacitance_F=[10e-6, 220e-6][:n-2])
    return model, request


@pytest.mark.parametrize("buck", [True, False])
@pytest.mark.parametrize("n", [3, 4])
def test_two_independent_graphs(buck, n):
    rng = np.random.default_rng(74512)
    edges = np.array([(i, (i+1) % 6) for i in range(6)]+[(0, 3), (1, 4), (2, 5)])
    for _ in range(12):
        model, args = case(buck, n)
        args["inductance_H"][1, 1] = rng.uniform(1, 500)*1e-9
        mutual = rng.normal(size=n)
        args["inductance_H"] += np.outer(mutual, mutual)*1e-9
        actual, changes, portions = {}, {}, {}
        for net in model["sheets"]:
            loads = rng.normal(size=(5, n))
            loads[:, 0] = 0  # singular terminal matrix is valid
            r = rng.uniform(.001, .015, len(edges))
            f = rng.uniform(.8, 1.6, len(edges))
            base, fields = graph(edges, loads, r)
            model["sheets"][net] = base
            actual[net], portions[net] = graph(edges, loads, r*f)
            changes[net] = sh.project(base, [
                sh.Field(str(i), x[None, None, :], scale)
                for i, (x, scale) in enumerate(zip(fields, f))
            ])
            assert np.linalg.eigvalsh(actual[net]-changes[net].lower)[0] >= -1e-12
            assert np.linalg.eigvalsh(changes[net].upper-actual[net])[0] >= -1e-12
        coarse = sh.enclose(model, changes, **args)
        out = sh.enclose(model, changes, harmonics=64, **args)
        for (a, b), (c, d) in zip(coarse["rms_A"], out["rms_A"]):
            assert a-1e-10 <= c <= d <= b+1e-10
        direct = cycle_energy.partition(model | dict(sheets=actual), **args)
        json.dumps(out, allow_nan=False)
        assert not out["verified"]
        for v, (lo, hi) in zip(direct["rms_A"], out["rms_A"]):
            assert lo-1e-10 <= v <= hi+1e-10
        for net in actual:
            lo, hi = out["sheet_W"][net]
            assert lo <= direct["sheet_W"][net] <= hi
            for i, row in enumerate(portions[net]):
                lo, hi = out["owner_W"][net][str(i)]
                assert lo <= row @ direct["total_A2"] @ row <= hi


def test_uniform_and_stale():
    m, a = case(True)
    r = m["sheets"]["p"]
    f = np.sqrt(r)[:, None, :]
    p = sh.project(r, [sh.Field("all", f, 1.4)])
    np.testing.assert_allclose(p.lower, p.upper, atol=1e-14)
    np.testing.assert_allclose(p.lower, 1.4*r)
    assert sh.enclose(m, {"p": p}, **a)["omitted_cell_caps"] is None
    m["sheets"]["p"] *= 2
    with pytest.raises(ValueError):
        sh.enclose(m, {"p": p}, **a)


@pytest.mark.parametrize("scale", [0, -1, 1j, np.nan, np.inf])
def test_invalid_fields(scale):
    m, a = case(False)
    r = m["sheets"]["p"]
    f = np.sqrt(r)[:, None, :]
    with pytest.raises(ValueError):
        sh.project(r, [sh.Field("foil", f, scale)])
    with pytest.raises(ValueError):
        sh.project(r, [sh.Field("foil", f[:-1], 1.)])
    with pytest.raises(ValueError):
        sh.enclose(m, {}, **a)


def test_signed_stack_against_independent_resistance_changes():
    stack = pytest.importorskip("haslam.stage.contact_stack")
    from shapely.geometry import box
    from haslam import materials
    from haslam.stage import contact_temperature as ct

    contacts = {"source": ("A", box(0, 0.5, 1, 1.5)), "load": ("B", box(3, 0.5, 4, 1.5))}
    def make(a, b):
        sheets = {"A": (box(0, 0, 4, 2), .035/a), "B": (box(0, 0, 4, 2), .035/b)}
        barrel = stack.Barrel("v", (2, 1), .3, .02, 1.5*(a+b)/2, "A", "B")
        return stack.ContactStack(sheets, contacts, [barrel], pitch_mm=.25)

    def temp(layer, xy):
        return 105. if layer == "A" else 45.

    a, b = (1+materials.ALPHA_CU*(temp(k, None)-materials.T_REF_C) for k in "AB")
    model = make(1., 1.)
    drives = np.array([[0., 0.], [1., -1.], [-1., 1.]])
    fields = []
    cold = model.solve(drives, 5e-5, signed=ct.collector(fields, temp))
    projection = sh.project(cold.volts @ drives.T, fields)
    matrix, spans, packets = ct.resolve(model, temp, drives, 5e-5)
    ref = make(a, b).solve(drives, 5e-5)
    np.testing.assert_allclose(matrix, ref.volts @ drives.T, atol=1e-11)
    np.testing.assert_allclose(spans["v", "A", "B"][0], drives[:, 0], atol=1e-8)
    halves = [np.sum(f**2) for kind, *_, f in packets if kind == "barrel"]
    assert halves[0]/halves[1] == pytest.approx(a/b)
    assert projection.lower[1, 1] <= matrix[1, 1] <= projection.upper[1, 1]
    np.testing.assert_allclose(cold.volts, model.solve(drives, 5e-5).volts)
    if hasattr(model, "half_ohm"):
        from dataclasses import replace
        np.testing.assert_allclose(model.half_ohm[:, 0], model.half_ohm[:, 1])
        warm = replace(model.barrels[0], half_mean_C=(105., 45.))
        supplied = stack.ContactStack(
            {k: (box(0, 0, 4, 2), .035) for k in "AB"}, contacts, [warm], pitch_mm=.25)
        with pytest.raises(ValueError, match="preheated"):
            ct.resolve(supplied, temp, drives, 5e-5)
    with pytest.raises(ValueError):
        ct.resolve(model, lambda *_: np.nan, drives, 5e-5)


def test_interior_currents_need_not_follow_monotone_losses():
    # Slower shunt damping can increase circulating current. Do not infer
    # RMS extrema from the two terminal resistance endpoints alone.
    m, a = case(True)
    rng = np.random.default_rng(4204)
    f = np.sqrt(m["sheets"]["p"])[:, None, :]
    field = sh.Field("foil", f, .9)
    p = sh.project_box(m["sheets"]["p"], [field], [1.5])
    bounds = sh.enclose(m, {"p": p}, harmonics=128, **a)
    assert not bounds["owner_W"]["p"]
    for ratio in rng.uniform(.9, 1.5, (64, 4)):
        hot = m | dict(sheets=m["sheets"] | {"p": m["sheets"]["p"]*ratio})
        current = cycle_energy.partition(hot, **a)
        for v, (lo, hi) in zip(current["rms_A"], bounds["rms_A"]):
            assert lo-1e-10 <= v <= hi+1e-10
        lo, hi = bounds["sheet_W"]["p"]
        assert lo <= current["sheet_W"]["p"] <= hi
    for bad in ([], [.8], [np.inf]):
        with pytest.raises(ValueError):
            sh.project_box(m["sheets"]["p"], [field], bad)


def test_signed_spatial_transfer_and_off_board_guard():
    from types import SimpleNamespace
    from haslam.stage import rail_feedback as rf

    grid = SimpleNamespace(x0=0., y0=0., pitch=.5, names=["F.Cu", "B.Cu"], nx=2, ny=1,
                           active=np.array([[True, False]]), lab=np.zeros((2, 1, 2)))
    xy = np.array([[.1, .2], [.2, .1]])
    f = np.array([[[1., -2.]], [[0., 1.]]])
    keys = [(0, 0), (0, 1), (1, 1)]
    packet = ("foil", "B.Cu:1", None, xy, f)
    maps, parts = rf._maps(grid, [packet], keys)
    assert maps[0, 1][1, 0, 0] == -4.
    assert sum(x.sum() for x in maps.values()) == parts["foil"].sum() == 2.
    with pytest.raises(ValueError):
        rf._maps(grid, [("lead", "B.Cu", None, None, f)], keys)
    for x in (-1., .55, 1.1):
        xy[0, 0] = x
        with pytest.raises(ValueError):
            rf._maps(grid, [packet], keys)


def test_thermal_span_identity_signed_current_and_end_watts():
    from haslam.stage.rail_feedback import span_table

    key = ("via-a", "F.Cu:2", "B.Cu:0")
    f = np.array([[[0., -1.]]])
    packets = [("barrel", key[1], key, None, f), ("barrel", key[2], key, None, f*2)]
    row = dict(via_uuid=key[0], start=key[1], end=key[2], net="p",
               capacity_A=2., response=[0., -1.], rms_A=[4.99, 5.01])
    point = dict(mean_A=[0., 3.], states_A=[[0., 3.], [0., 4.]])
    s, = span_table("p", [row], packets, point)
    assert s["key"] == ["via-a", "F.Cu", "B.Cu"]
    assert s["end_W"] == {"F.Cu": 25., "B.Cu": 100.}
    assert s["mean_A"] == -3. and s["rms_A"] == 5. and s["utilization"] == 2.5
    with pytest.raises(ValueError):
        span_table("p", [row], packets[:1], point)
    with pytest.raises(ArithmeticError):
        span_table("p", [row | dict(rms_A=[1., 2.])], packets, point)
