# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from types import SimpleNamespace as NS

import numpy as np
import pytest
from haslam.stage import operating_cases
from haslam.stage.supply_heat import Basis, _combine, _Point, _resistance
from test_stage_cycle_supply import fixture


def basis(n, buck):
    table, case = fixture(n, buck)
    for key in ("winding_A", "port_A", "ripple_pp_A", "frequency_Hz"):
        del case[key]
    e = NS(
        _stamp=0,
        _signature=lambda: 0,
        cell={},
        mesh=None,
        options={"pitch": 0.1, "sheet_pitch": 0.2},
        a={},
        b={},
    )
    fields = np.random.default_rng(123).normal(size=(n, 2, 3, 4)) * 0.01
    maps = {
        (i, j): fields[i] * fields[j] * (1 if i == j else 2)
        for i in range(n)
        for j in range(i, n)
    }
    cells = {str(i): ([0], [0], [i]) for i in range(2, n)}
    return (
        NS(
            export=e,
            table=table,
            maps=maps,
            cells=cells,
            stamp=operating_cases.stamp(table),
        ),
        case,
        fields,
    )


@pytest.mark.parametrize("n", [3, 4])
@pytest.mark.parametrize("buck", [True, False])
def test_signed_moments_and_resolved_esr(n, buck):
    b, case, fields = basis(n, buck)
    scene = NS(refs=[], q=np.zeros_like(fields[0]))
    p = _Point(b, case, 256)
    mean, ac = p._sources(scene, 3.0, 0.4, 0.6, 180000)
    from haslam.stage import cycle_supply, supply_heat

    sol = cycle_supply._solve(b.table, **p.args, count=256)
    supply_heat.cross_check(p.partition, sol.point())
    assert scene.external_ripple_W == pytest.approx(
        p.external - 1.2**2 * p.resistance[1]
    )
    assert 0 < scene.external_ripple_W < p.external
    dc = np.zeros(n)
    dc[:2] = 3.0, 1.2

    def heat(pattern):
        return abs(np.tensordot(pattern, fields, axes=1)) ** 2

    np.testing.assert_allclose(mean, heat(dc), atol=1e-16)
    np.testing.assert_allclose(
        ac + mean, heat(np.array(p.partition["states_A"])).sum(axis=0), atol=1e-16
    )
    p.partition["rms_A"][0] += 1
    with pytest.raises(ArithmeticError, match="harmonic"):
        supply_heat.cross_check(p.partition, sol.point())
    assert scene.bypass_heat.sum() == pytest.approx(sum(p.local.values()))
    assert p.external > 0
    for i in range(2, n):
        lo, hi = sol.point()["rms_A"][i]
        assert (
            lo**2 * p.resistance[i] - 1e-12
            <= p.local[str(i)]
            <= hi**2 * p.resistance[i] + 1e-12
        )
    scene.refs = ["2"]
    with pytest.raises(ValueError, match="duplicate"):
        p._sources(scene, 3.0, 0.4, 0.6, 180000)


def test_invalid_or_mutated_inputs():
    b, case, _ = basis(3, True)
    case["resistance_ohm"][0, 0] = 0.01
    with pytest.raises(ValueError, match="independent"):
        _resistance(case, 3)
    b.table["buck"] = False
    with pytest.raises(ValueError, match="changed"):
        _Point(b, case, 256)
    with pytest.raises(ArithmeticError):
        _combine({(0, 0): np.array([1.0, -1.0])}, np.eye(1))


def test_partial_bank_rejected(monkeypatch):
    monkeypatch.setattr(
        "haslam.stage.supply_heat.cycle_supply.extract",
        lambda *a, **kw: {
            "isolated": False,
            "patterns": [{}] * 3,
            "omitted_cell_caps": ["CX"],
        },
    )
    with pytest.raises(ValueError, match="explicit bypasses"):
        Basis(None, {})


def test_cases_stay_independent_and_probe_cannot_create_requirement():
    from haslam.stage.supply_heat import attach

    review = {"incomplete": [], "required_vetoes": [], "probe_alerts": []}

    def item(category):
        return {
            "name": "x",
            "category": category,
            "added_H": 0.0,
            "output_A": {
                "at_request": {
                    "state": "within_model",
                    "source_state": "over_limit",
                    "section_state": "screened",
                },
                "state": "bracketed",
                "bracket": [0.9, 1.0],
                "edge": {"state": "within_model", "source_state": "unresolved"},
            },
        }

    a = {"fixed_impedance": {"cases": [item("probe")]}}
    b = {"fixed_impedance": {"cases": [item("required")]}}
    attach(review, a, b)
    assert len(review["required_vetoes"]) == len(review["probe_alerts"]) == 1
    assert review["required_vetoes"][0]["point"] == "fine/fixed/x/0.0/at_request"
    assert len(review["incomplete"]) == 2


def test_failed_witness_keeps_original_limits():
    from haslam.stage.supply_heat import sweeps

    r = sweeps(None, None, None, None, {}, {"error": "unsupported"}, 10, None, [])
    assert "error" in r and not r["verified"] and not r["cases"]


def test_sink_changes_are_disposable_and_match_refactorization():
    from haslam.stage import thermal
    from haslam.stage.supply_heat import _trials
    from test_stage_thermal import fixture

    board, plan = fixture()
    net = thermal.Scene(board, {}, plan, pitch=0.5)._network()

    def evaluate(load, p, variant):
        assert load == 2.0
        s = thermal.Scene(board, {}, p, pitch=0.5)
        th = variant(junctions=s.junctions)
        state = s.solve_sources(th)
        assert state["peak_rise_K"] == pytest.approx(s.solve()["peak_rise_K"], rel=1e-6)
        return state

    trials = {
        "ok": {"a": 0.2, "b": 0.1},
        "bad": {"absent": 0.2},
        "negative": {"a": -1},
        "bool": {"a": True},
    }
    rows = _trials(trials, plan, 2.0, evaluate, lambda **kw: net)
    assert rows["ok"]["state"] == "estimated"
    assert all(rows[k]["state"] == "unknown" for k in ("bad", "negative", "bool"))
    assert all(part["sink_G"] == 0 for part in plan["parts"].values())
