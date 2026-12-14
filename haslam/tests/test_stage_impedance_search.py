# SPDX-License-Identifier: GPL-3.0-or-later
import pytest
from haslam.stage.impedance_search import challenge
from haslam.stage.host_repair import plans
from haslam.route.critical_physics import via_current


def test_intermediate_veto_and_rollback():
    scores = {
        "root": [1, 1],
        "a": [0.7, 1.1],
        "b": [1.2, 0.8],
        "ab": [0.8, 0.8],
        "bad": [0.5, 0.5],
        "unknown": [0.4, 0.4],
    }

    def measure(k, c):
        return dict(peak_ohm=scores[k][c], section=0.9, worst_W=1)

    def confirm(k, record):
        if k == "unknown":
            raise ValueError("missing evidence")
        return k != "bad"

    def run(**kw):
        return challenge(
            "root", list(scores)[1:], [0, 1], measure, confirm=confirm, **kw
        )

    a = run(budget=12)
    b = run(budget=12, exhaustive=True)
    assert a["candidate"] == b["candidate"] == "ab" and a["ratio"] == 0.8
    assert a["checks"][-1]["error"] == "missing evidence"
    assert not run(budget=4)["complete"]
    assert run(budget=12, expired=lambda: True)["candidate"] is None
    assert not a["verified"]


def test_loss_rms_and_unknown_gate():
    def measure(k, c):
        return dict(
            peak_ohm=1 if not k else 0.9,
            section=1.01 if k == 1 else 0.9,
            worst_W=float("nan") if k == 2 else 1 + (k == 3),
        )

    assert challenge(0, [1, 2, 3], [0], measure, budget=4)["candidate"] is None


def test_tied_upgrades_and_superset_after_rms_veto():
    group = dict(
        spans=[[("a", "F", "B"), ("b", "F", "B")]],
        transfer_A=[[1.63]],
        rise_K=10,
        capacity_A=[2 * via_current(0.3)],
        original_mm=dict(a=0.3, b=0.3),
    )
    options = {k: (0.3, [(0.4, 1)]) for k in "ab"}
    for amps in (1.63, 1.5):
        group["transfer_A"] = [[amps]]
        rows = list(plans(group, options, mode="all", limit=4, escalate=True))
        assert [r["cost"] for r in rows] == [1, 1, 2]
        assert len({tuple(r["drills"]) for r in rows}) == 3


def test_lossless_mode_and_direct_voltage():
    import numpy as np
    from types import SimpleNamespace
    from haslam.stage.impedance_search import tones, with_modes

    series = [(0.0001, 50e-9, None), (0.0001, 2e-9, 10e-6)]
    f = with_modes([1e4, 1e6], series)
    assert f[1] == pytest.approx(1 / (2 * np.pi * np.sqrt(52e-9 * 10e-6)))

    def impedance(h, s):
        w = 2j * np.pi * h
        return np.stack(
            [r + w * l + (1 / (w * c) if c else 0) for r, l, c in s], axis=1
        )

    def solve(r, dc, pulse, z, fixed):
        y = 1 / z
        return SimpleNamespace(
            amps=np.vstack([dc, pulse[:, None] * y / y.sum(1)[:, None]])
        )

    data = dict(
        matrix=np.zeros((2, 2)),
        pairs=[1, 2],
        signed=np.eye(2),
        limits=np.ones(2),
        exact_pitch=True,
    )

    def probe(h):
        return tones(
            SimpleNamespace(impedances=impedance, solve=solve),
            SimpleNamespace(net="p", **data),
            SimpleNamespace(net="g", **data),
            series,
            h,
            rms_A=0.1,
            dc_A=0.2,
        )

    assert probe(f)["peak_ohm"] > 100 * probe(f[[0, 2]])["peak_ohm"]
    assert probe(f)["section"] > 1


def test_escalation_budget_and_default_fallback():
    data = dict(
        spans=[[("a", "F", "B"), ("b", "F", "B")]],
        transfer_A=[[1.63]],
        rise_K=10,
        capacity_A=[2 * via_current(0.3)],
        original_mm=dict(a=0.3, b=0.3),
    )
    options = {k: (0.3, [(0.4, 1)]) for k in "ab"}
    assert len(list(plans(data, options, mode="all", limit=2, escalate=True))) == 2
    assert len(list(plans(data, options, mode="all", limit=5))) == 2


def test_counterexample_order_preserves_exhaustive_choice():
    import numpy as np

    rng = np.random.default_rng(5)
    for _ in range(30):
        table = rng.uniform(0.4, 1.2, size=(20, 8))
        table[0, :] = 1.0

        def measure(k, c):
            return dict(peak_ohm=float(table[k, c]), section=0.9, worst_W=1.0)

        args = (0, range(1, 20), range(8), measure)
        a = challenge(*args, budget=160)
        b = challenge(*args, budget=160, exhaustive=True)
        assert a["candidate"] == b["candidate"] and a["ratio"] == b["ratio"]
        assert len(a["rows"]) <= len(b["rows"])


def test_neighborhood_before_compounds_with_rollback():
    values = {0: 1.0, 1: 0.8, 2: 0.9, 3: 0.7, 4: 0.6}

    def measure(k, c):
        return dict(peak_ohm=values[k], section=0.0, worst_W=1.0)

    def run(n):
        return challenge(
            0,
            [1, 2, 4, 3],
            [0],
            measure,
            budget=n,
            neighbors=lambda k: {0: [1, 2], 1: [3]}.get(k, []),
        )

    assert run(4)["candidate"] == 3 and not run(4)["complete"]
    assert run(5)["candidate"] == 4
    assert [r["key"] for r in run(5)["rows"]] == [0, 1, 2, 3, 4]
