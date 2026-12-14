# SPDX-License-Identifier: GPL-3.0-or-later
import numpy as np
import pytest
from haslam.stage import interface
from haslam.stage.copper_exchange import compare_records, exchange, preserve_ports
from haslam.stage.copper_pair import Corridor
from shapely.geometry import box


def fills(h):
    return {
        "A": {"F": [box(0, 0, 6, h)]},
        "B": {"F": [box(0, h + 0.5, 6, 6)]},
        "R": {"B": [box(0, 0, 6, 6)]},
    }


def audit(trial, **kw):
    return exchange(
        fills(2),
        trial,
        nets=("A", "B"),
        layer="F",
        minimum=0.2,
        clearance=0.35,
        required={"A": box(0.2, 0.2, 5.8, 1.5), "B": box(0.2, 4.5, 5.8, 5.8)},
        room=kw.get("room", box(0, 0, 6, 6)),
    )


def test_exchange():
    d = audit(fills(2.01))
    assert d["F", "A"].added.area == pytest.approx(0.06)
    assert d["F", "B"].removed.area == pytest.approx(0.06)
    assert d["F", "B"].before.area > d["F", "B"].after.area
    with pytest.raises(ValueError, match="return"):
        audit(fills(4.3))
    with pytest.raises(ValueError, match="outside"):
        audit(fills(3), room=box(0, 0, 2, 2))
    r = fills(3)
    r["R"]["B"] = []
    with pytest.raises(ValueError, match="neighbor"):
        audit(r)
    r = fills(3)
    r["A"]["F"].append(box(1, 2, 1.05, 3.1))
    with pytest.raises(ValueError, match="sliver"):
        audit(r)
    r = fills(3)
    r["A"]["F"].append(box(1, 2, 2, 3.3))
    with pytest.raises(ValueError, match="clearance"):
        audit(r)


def test_access_fallback(monkeypatch):
    def verify(path, ports, *, fills):
        if any(p.bounds[2] > 8 for p in fills["A"]["F"]):
            raise interface.WalledPorts(["X"])

    monkeypatch.setattr(interface, "_verify_ports", verify)
    bad, good = box(5, 0, 9, 1), box(5, 0, 7, 1)
    a = fills(2)
    assert preserve_ports(
        None, a, [{}], "A", "F", [bad, good], score=lambda g: g.area
    ) == ((good,), (bad,))
    assert len(a["A"]["F"]) == 1


def record(p):
    return {
        "errors": 0,
        "unconnected": 0,
        "terminals": {"A": {"1": [1], "2": [-1]}, "B": {"3": [2], "4": [-2]}},
        "rows": [
            {
                "state": 0,
                "pitch": h,
                "thermal_pitch": 2 * h,
                "rails": [[p, 1, 2], [2, 1, 2]],
                "K": 5,
            }
            for h in (0.1, 0.2)
        ],
    }


def test_contract():
    def compare(r):
        return compare_records(record(5), r, nets=("A", "B"), path_limit_K=10)

    assert compare(record(4)) == "advance"
    r = record(4)
    r["rows"][0]["rails"][1][0] = 2.1
    assert compare(r) == "individual regression"
    r = record(4)
    r["rows"][0]["thermal_pitch"] = 0.3
    with pytest.raises(ValueError):
        compare(r)
    r = record(4)
    r["terminals"]["A"]["2"] = [None]
    with pytest.raises(ValueError):
        compare(r)
    r = record(4)
    r["rows"].append(r["rows"][0])
    with pytest.raises(ValueError):
        compare(r)


@pytest.mark.parametrize("goal", ["rails", "pareto", "balanced", "drop"])
def test_objectives(goal):
    c = Corridor(
        np.linspace(0, 12, 5),
        8,
        1,
        [[(0, 1), (5, 6), (11, 12)]] * 2,
        [[[3, -3, 0], [1, 1, -2]], [[0, -3, 3], [2, 0, -2]]],
        pitch=0.4,
        thickness=0.035,
        minimum=0.2,
        gap=0.4,
        clearance=0.27,
    )
    a = c.optimize(True)
    b = c.optimize(reference=a, objective=goal)
    assert c.evaluate(b)[0].max() <= c.evaluate(a)[0].max() + 1e-8
    assert c.drops(b)[0].max() <= c.drops(a)[0].max() + 1e-8
    if goal == "pareto":
        for r, x, y in zip(c.rails, [a, c.total - a], [b, c.total - b]):
            assert np.all(r.solve(y)[0] <= r.solve(x)[0] + 1e-9)
        assert np.all(c.drops(b)[0] <= c.drops(a)[0] + 1e-9)
