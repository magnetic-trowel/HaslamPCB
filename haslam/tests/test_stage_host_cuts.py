# SPDX-License-Identifier: GPL-3.0-or-later
import numpy as np
import pytest
from haslam.stage.host_cuts import bound, screen


def test_separate_corner_failures_do_not_imply_infeasibility():
    assert bound([[1.5, 0], [0, 1.5]], [1, 1])["lower_util"] == pytest.approx(0.75)
    assert bound([[2, -2]], [1])["lower_util"] == 0
    assert not bound([[1, 1]], [1])["reject"]


def test_joint_bottleneck_without_shared_overloaded_row():
    a = np.array([[3, 0, 1.5], [0, -3, -1.5]])
    r = bound(a, [1, 1])
    assert r["reject"] and not r["verified"]
    assert np.linalg.norm(r["weights"], 1) <= 1 + 1e-12
    assert min(r["weights"] @ a) == pytest.approx(1.5)
    assert bound(a[::-1, ::-1], [1, 1])["lower_util"] == pytest.approx(1.5)


def test_physical_units_and_failures():
    assert bound([[1.2, 1.2]], [0.975])["reject"]
    for v in [0, -1, np.nan, np.inf, 1j]:
        with pytest.raises(ValueError):
            bound([[1]], [v])
    with pytest.raises(ValueError):
        bound([[1, np.nan]], [1])
    with pytest.raises(ValueError, match="basis"):
        screen(
            None,
            None,
            "n",
            [{"a": 1}, {"a": 2}],
            inputs=lambda *a: (0, 0, 0, 0, [0], [a[-1]], 0),
            bundle_flows=None,
        )


def test_dual_agrees_with_independent_minimax_over_splits():
    from scipy.optimize import linprog

    rng = np.random.default_rng(317)
    for n in (1, 3, 9):
        for m in (1, 2, 5):
            for _ in range(4):
                a = rng.integers(-3, 4, size=(n, m))
                c = rng.uniform(0.2, 2.0, size=n)
                primal = linprog(
                    np.r_[np.zeros(m), 1.0],
                    A_ub=np.vstack((np.c_[a, -c], np.c_[-a, -c])),
                    b_ub=np.zeros(2 * n),
                    A_eq=[np.r_[np.ones(m), 0.0]],
                    b_eq=[1.0],
                )
                assert primal.success
                r = bound(a, c)
                assert r["lower_util"] == pytest.approx(primal.fun, abs=1e-8)
                assert not r["reject"] or primal.fun > 1


def test_no_cut_is_unknown():
    r = screen(
        None,
        None,
        "n",
        [{}],
        inputs=lambda *a: (0, 0, 0, 0, [0], [], 0),
        bundle_flows=lambda *_: {},
    )
    assert not r["reject"] and not r["verified"] and "lower_util" not in r
