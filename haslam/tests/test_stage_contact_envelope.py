# SPDX-License-Identifier: GPL-3.0-or-later
import numpy as np
import pytest
from haslam.stage.contact_envelope import compare, minimum, response
from haslam.stage.contact_sheet import ContactSheet
from shapely import box


def test_interior_reversal_and_work_limit():
    # Two individually better exits can share a bottleneck when combined.
    q = np.array([[1.0, -2.0], [-2.0, 1.0]])
    assert minimum(q, tolerance_W=1e-8, max_splits=0).lower_W == -2
    row = minimum(q, tolerance_W=1e-8, max_splits=1)
    assert row.lower_W == row.witness_W == -0.5
    assert row.shares == (0.5, 0.5)
    with pytest.raises(ValueError):
        minimum([[1, 2], [3, 1]], tolerance_W=0.01, max_splits=5)


def test_three_terminal_mixture():
    q = np.diag([1.0, 2.0, 3.0])
    row = minimum(q, tolerance_W=1e-7, max_splits=1000)
    assert row.lower_W <= 6 / 11 + 1e-14 and row.witness_W >= 6 / 11 - 1e-14
    assert row.witness_W - row.lower_W <= 1e-7
    assert np.sum(row.shares) == pytest.approx(1)
    assert np.array(row.shares) @ q @ row.shares == pytest.approx(row.witness_W)


def test_response_matches_direct_and_growth():
    pads = [box(0.1, 0.1, 0.6, 0.9), box(3, 0.1, 3.3, 0.9), box(3.5, 0.1, 3.9, 0.9)]

    def make(h, ids):
        return ContactSheet(
            box(0, 0, 4, h), pads, pitch_mm=0.4, thickness_mm=0.035, contact_ids=ids
        )

    a, b = make(1, "ABC"), make(2, "ABC")
    drives = np.array([[1, -1, 0], [1, 0, -1]])
    R = response(a, drives, specific=5e-5)
    mix = np.array([0.2, 0.8])
    assert mix @ R @ mix == pytest.approx(a.solve([mix @ drives], 5e-5).total_W[0])

    def checks(x, y):
        return compare(x, y, drives, specific=5e-5, tolerance_W=1e-8, max_splits=100)

    seq = checks(a, b)
    coarse, fine = next(seq), next(seq)
    assert not coarse.resolved_gain and fine.resolved_gain
    assert all(x < y for x, y in zip(coarse.nodes, fine.nodes))
    with pytest.raises(ValueError, match="identities"):
        next(checks(a, make(1, "ACB")))
