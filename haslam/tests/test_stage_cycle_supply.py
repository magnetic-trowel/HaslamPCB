# SPDX-License-Identifier: GPL-3.0-or-later
import json
import numpy as np
import pytest

from haslam.stage import cycle_supply as cs


def fixture(n=3, buck=True):
    table = dict(patterns=[{} for _ in range(n)], rail="p", ground="g", buck=buck,
                 sheets={"p": np.zeros((n,n)), "g": np.zeros((n,n))},
                 sections=[dict(capacity_A=2., response=np.eye(n)[1].tolist(), net="p")])
    args = dict(winding_A=3., port_A=1.2, ripple_pp_A=.6, frequency_Hz=180000,
                resistance_ohm=np.diag([0., .015, .005, .25][:n]),
                inductance_H=np.diag([0., 1., 2., 8.][:n])*1e-9,
                capacitance_F=[10e-6, 220e-6][:n-2])
    return table, args


@pytest.mark.parametrize("buck", [True, False])
@pytest.mark.parametrize("n", [3, 4])
def test_interval_against_direct_terminal_solve(buck, n):
    model, args = fixture(n, buck)
    # Correlated copper losses and shared return, with mutual L.
    for name in ("g", "p"):
        a = np.random.default_rng(ord(name)).normal(size=(n, n))
        model["sheets"][name] = a.T @ a * .002
    args["inductance_H"] += model["sheets"]["g"]*1e-7
    args["inductance_H"][1, 1] += 32e-9
    result = cs.replay(model, **args, count=32)
    u, v = cs.cycle_barrels.coefficients(3., .4, .6, buck, 4096)
    w = 2*np.pi*np.arange(1, len(u)+1)[:, None, None]*180000
    z = (sum(model["sheets"].values())+args["resistance_ohm"]+1j*w*args["inductance_H"]
         + np.diag([0., 0., *np.reciprocal(args["capacitance_F"])])/(1j*w))
    # Independent constrained solve. The winding and the sum of supply
    # currents are fixed, the voltage across all supply loops is common.
    z[:, 1:, 0] *= -u[:, None]
    a = np.zeros((len(w), n, n), complex)
    a[:, :-1, :-1] = z[:, 1:, 1:]
    a[:, :-1, -1] = -1.
    a[:, -1, :-1] = 1.
    y = np.linalg.solve(a, np.column_stack([z[:, 1:, 0], v])[:, :, None])
    current = np.column_stack([u, y[:, :-1, 0]])
    dc = np.r_[3., 1.2, np.zeros(n-2)]
    moment = np.outer(dc, dc)+(current.conj().T @ current).real
    for i, (lo, hi) in enumerate(result["rms_A"]):
        assert lo**2-1e-4 <= moment[i, i] <= hi**2+1e-10
    for name, (lo, hi) in result["reference_W"].items():
        assert lo-2e-6 <= np.sum(moment*model["sheets"][name]) <= hi+1e-10
    json.dumps(result, allow_nan=False)


def test_resonance_exceeds_both_endpoint_controls():
    model, args = fixture()
    band = cs.source_band(model, **args, additional_H=499e-9, count=256)
    assert band["converged"]
    lo, hi = band["worst_rms_A"]
    assert hi-lo <= .001 and lo > 2.
    assert 0 < band["witness_added_H"] < 499e-9
    assert np.sqrt(.4*(9+.6**2/12)) < 2.
    for delta in [0., band["witness_added_H"], 499e-9]:
        point = cs.replay(model, **dict(args, inductance_H=args["inductance_H"] +
                                        np.diag([0., delta, 0.])), count=512)
        assert point["rms_A"][1][0] <= hi
        assert point["state"] == ("over_limit" if 0 < delta < 499e-9 else "screened")


def test_budget_and_evidence():
    model, args = fixture(4)
    assert not cs.source_band(model, **args, additional_H=499e-9, budget=1)["converged"]
    for bad in [dict(inductance_H=np.zeros((4,4))), dict(port_A=3.),
                dict(resistance_ohm=-np.eye(4)), dict(capacitance_F=[1e-6]),
                dict(count=0), dict(frequency_Hz=np.nan)]:
        with pytest.raises(ValueError):
            cs.replay(model, **(args | bad))
    del model["sheets"]["g"]
    with pytest.raises(ValueError):
        cs.replay(model, **args)


def test_evidence_and_missing_conditions_remain_separate():
    m, args = fixture()
    row = dict(category="probe", evidence="synthetic", additional_H=499e-9, case=args)
    ledger = cs.envelope(m, {"p": row, "bad": dict(row, category="required", case={})})
    assert ledger["groups"]["required"] == {"state": "incomplete"}
    assert ledger["groups"]["probe"]["contenders"] == ["p"]
    assert ledger["cases"][0]["state"] == "unknown_limit"
    assert ledger["cases"][0]["witness_section_state"] == "over_limit"
    assert not ledger["verified"]
    with pytest.raises(ValueError):
        cs.envelope(m, {"p": dict(row, evidence="")})


def test_terminal_model_reciprocity_and_unexcited_contact():
    from shapely.geometry import box
    from haslam.physics import copper_sheet

    pads = [(str(i), box(x, .3, x+.25, 1.7), ["F"]) for i, x in enumerate([.2, 1.5, 3.55])]
    drives = np.array([[1., -1., 0.], [0., -1., 1.], [2., -3., 1.]])
    results = []
    for drive in drives:
        results.append(copper_sheet.evaluate(
            "p", [], [], pads, {"F": [box(0, 0, 4, 2)]},
            dict(zip(["0", "1", "2"], drive)), {"F": .035}, 1.6, {"F": 0.},
            electrical_only=True, terminal_model=True))
    matrix = np.array([[dict(r["terminal_V"])[str(i)] for i in range(3)]
                       for r in results]) @ drives.T
    matrix[2] *= 3
    np.testing.assert_allclose(matrix, matrix.T, atol=1e-10)
    np.testing.assert_allclose(matrix[2], 2*matrix[0]+matrix[1], atol=1e-10)
    assert matrix[2, 2] == pytest.approx(results[2]["power"]*9)


def test_plated_stack_preserves_signed_response_and_return():
    from types import SimpleNamespace as NS
    model, _ = fixture()
    model.update(active_nodes={"p": 2, "g": 5}, isolated=False, rail_ids={"in": "a", "load": "b", "cap": "c"},
                 patterns=[{}, {"in": 1, "load": -1}, {"cap": 1, "load": -1}])
    tags = [("a", "F"), ("b", "B"), ("c", "B")]

    def solve(x, specific, **kw):
        return NS(nodes=4, volts=x*.001, board_W=np.sum(x*x, axis=1)*.001,
                  spans={("v", "F", "B"): (x[:, 0], np.zeros(3))})
    stack = NS(tags=[(layer, pin+"@"+layer) for pin, layer in tags], solve=solve)
    args = dict(pad_ids=model["rail_ids"], limits={"v": 1.}, specific=1e-5)
    out = cs.plated(model, stack, tags, **args)
    assert out["active_nodes"] == {"p": 4, "g": 5}
    assert out["sections"][0]["response"] == [0., 1., 0.]
    assert out["sheets"]["p"][1][2] == .001
    np.testing.assert_equal(out["sheets"]["g"], model["sheets"]["g"])
    with pytest.raises(ValueError):
        cs.plated(model, stack, tags, **(args | {"limits": {}}))
    with pytest.raises(ValueError):
        cs.plated(model, stack, tags, **(args | {"pad_ids": {"in": "c", "load": "b", "cap": "a"}}))


def test_cap_inventory_and_stale_mesh(monkeypatch):
    from types import SimpleNamespace as NS
    def part(ref):
        return NS(ref=ref, uuid=ref, pads=[NS(number=str(i), net=net, uuid=ref+str(i))
                                          for i, net in enumerate(["p", "g"])])
    board = NS(footprints=[part(ref) for ref in ("c", "d", "src", "chip")])
    export = NS(options={"sheet_pitch": .25}, mesh=cs.operating_cases.Mesh(board, {}), ports=None, _stamp=b"ok",
                _signature=lambda: b"ok", cell={"class": "buck", "vin": "p",
                                                "gnd": "g", "caps": ["c", "d"]},
                a={"chip.1": -1, "src.1": 1}, b={"src.0": 1, "chip.0": -1, "chip.1": 1, "src.1": -1},
                c={"c.0": 1, "chip.0": -1, "chip.1": 1, "c.1": -1},
                terminals={"feed": {"src.0": 1, "src.1": 1}})
    monkeypatch.setattr(cs, "_transfer", lambda *a: ({}, [], {}))
    assert cs.extract(export)["omitted_cell_caps"] == ["d"]
    m = cs.extract(export, extra=[("d.0", "d.1")])
    assert m["omitted_cell_caps"] == []
    assert m["patterns"][-1] == {"chip.0": -1, "chip.1": 1, "d.0": 1, "d.1": -1}
    with pytest.raises(ValueError):
        cs.extract(export, extra=[("d.1", "d.0")])
    board.footprints.pop()
    with pytest.raises(ValueError, match="changed host"):
        cs.extract(export)


def test_incomplete_bank_does_not_report_full_coverage():
    model, args = fixture()
    model["omitted_cell_caps"] = ["other"]
    entry = dict(category="required", evidence="synthetic", additional_H=1e-8,
                 case=args, source_limit_A=.5)
    report = cs.envelope(model, {"run": entry}, counts=(1, 128))
    assert report["cases"][0]["harmonics"] == 128
    assert report["cases"][0]["state"] == "over_limit"
    assert report["groups"]["required"]["state"] == "partial_bank"


@pytest.mark.parametrize("n", [3, 4])
def test_band_contains_independent_dense_witnesses(n):
    model, args = fixture(n)
    m = np.random.default_rng(n).normal(size=(n, n))
    args["inductance_H"] += m.T @ m * 1e-9
    band = cs.source_band(model, **args, additional_H=200e-9, count=128)
    for t in np.linspace(0., 200e-9, 17):
        l = args["inductance_H"].copy()
        l[1, 1] += t
        ray = cs.replay(model, **(args | {"inductance_H": l}), count=512)
        assert ray["rms_A"][1][0] <= band["worst_rms_A"][1]+1e-12


def test_pitch_request_with_no_node_growth_is_flagged():
    a = dict(mesh="same", patterns=[{}], isolated=False, rail="r", ground="g", buck=True,
             rail_ids={}, requested_pitch_mm=.2, active_nodes={"r": 15, "g": 100})
    b = dict(a, requested_pitch_mm=.1, active_nodes={"r": 30, "g": 100})
    assert cs.mesh_comparison(a, b)["stalled"] == ["g"]
    with pytest.raises(ValueError):
        cs.mesh_comparison(a, dict(b, mesh="changed"))
