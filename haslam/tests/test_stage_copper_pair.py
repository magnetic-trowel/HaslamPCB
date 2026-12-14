# SPDX-License-Identifier: GPL-3.0-or-later
import numpy as np
import pytest
from haslam.stage.copper_pair import Corridor, review


def case(**kw):
    options = {
        "knots": np.linspace(0, 12, 5),
        "height": 8,
        "depth": 1,
        "contacts": [[(0, 1), (5, 6), (11, 12)]] * 2,
        "loads": [[[3, -3, 0], [1, 1, -2]], [[0, -3, 3], [2, 0, -2]]],
        "pitch": 0.4,
        "thickness": 0.035,
        "minimum": 0.2,
        "gap": 0.4,
        "clearance": 0.27,
    }
    return Corridor(**{**options, **kw})


def test_virtual_work():
    c = case()
    w = np.array([3.0, 3.4, 4.0, 5.0, 4.0])
    p, g = c.evaluate(w)
    for i, d in enumerate(np.eye(len(w)) * 1e-4):
        np.testing.assert_allclose(
            g[:, i],
            (c.evaluate(w + d)[0] - c.evaluate(w - d)[0]) / 2e-4,
            rtol=1e-5,
            atol=1e-10,
        )
    np.testing.assert_allclose(case(thickness=0.07).evaluate(w)[0] * 2, p)
    np.testing.assert_allclose(
        case(loads=[2 * r.loads for r in c.rails]).evaluate(w)[0], 4 * p
    )


def test_exchange():
    c = case()
    w = c.optimize()
    other = case(loads=[r.loads for r in reversed(c.rails)])
    np.testing.assert_allclose(other.optimize(), c.total - w, atol=1e-5)
    a, b = c.polygons(w)
    assert a.distance(b) >= c.clearance - 1e-8
    assert a.area + b.area == pytest.approx(c.x[-1] * c.total)
    assert c.evaluate(w)[0].max() < c.evaluate(c.optimize(True))[0].max()


def test_matched():
    c = case(loads=[[[1, -2, 1]]] * 2)
    np.testing.assert_allclose(c.optimize(), c.total / 2)


@pytest.mark.parametrize(
    "invalid",
    [
        {"gap": 0.1},
        {"knots": [0, 2, 1]},
        {"height": 2},
        {"thickness": 0},
        {"contacts": [[(0, 1), (1, 2), (3, 4)]] * 2},
        {"loads": [[[1, -2, 0]]] * 2},
        {"loads": [[[1, -1, 0]], [[1, 0, -1], [1, -1, 0]]]},
    ],
)
def test_reject(invalid):
    with pytest.raises(ValueError):
        case(**invalid)


def test_boundary():
    with pytest.raises(ValueError):
        case().polygons([1.2, 6.4, 2, 2, 2])


def test_review():
    def sample(a, b, k=4, r=2):
        return {(h, 0): ([[p, 1, r], [1, 2, 1]], k) for h, p in [(0.25, a), (0.125, b)]}

    def check(x):
        return review(sample(5, 5), x, path_limit_K=10)

    assert check(sample(4, 4)) == "advance"
    assert check(sample(4, 4.9)) == "unresolved loss"
    assert check(sample(4, 4, 5)) == "hotter board"
    assert check(sample(4, 4, r=3)) == "worse peak drop or path rise"
    assert check(sample(4, 4, r=11)) == "path limit"
    with pytest.raises(ValueError):
        check(sample(float("nan"), 4))
    with pytest.raises(ValueError):
        check({})


def test_voltage_adjoint_and_constrained_solution():
    c = case()
    w = np.array([3.0, 3.4, 4.0, 5.0, 4.0])
    _, g = c.drops(w)
    for i, d in enumerate(np.eye(len(w)) * 1e-4):
        np.testing.assert_allclose(
            g[:, i],
            (c.drops(w + d)[0] - c.drops(w - d)[0]) / 2e-4,
            rtol=1e-5,
            atol=1e-10,
        )
    trial = c.optimize(preserve_drop=True)
    mid = np.full(len(w), c.total / 2)
    assert c.drops(trial)[0].max() <= c.drops(mid)[0].max() + 1e-10
    assert c.evaluate(trial)[0].max() <= c.evaluate(mid)[0].max() + 1e-10


def test_portfolio():
    from haslam.stage.copper_pair import select

    def sample(p, k):
        return {(h, 0): ([[p, 1, 1], [1, 2, 1]], k) for h in (0.25, 0.125)}

    base = sample(5, 6)
    trials = {
        "hot": sample(1, 7),
        "tie": base,
        "first": sample(4, 5),
        "best": sample(3, 5),
    }
    key, reasons = select(base, trials, path_limit_K=10)
    assert key == "best" and reasons["hot"] == "hotter board"
    assert select(base, trials, path_limit_K=10, board_limit_K=4)[0] is None
