# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A changed upstream hold can force an exhaustive downstream pose search."""
import pytest
from shapely.geometry import box

from haslam.stage import integrate as si
from haslam.stage.pose_pool import PosePool


class Grid:
    generated = priced = checked = 0

    def poses(self):
        for i in range(4096):
            self.generated += 1
            yield i, 0, 0, i

    def feed(self, pose, mode):
        self.priced += 1
        return pose[0]

    def room_floor(self, pose):
        return 0.

    def legal(self, pose):
        self.checked += 1
        return False


@ pytest.mark.parametrize("phase", ["generated", "priced", "checked"])
def test_deadline_can_interrupt_each_sweep_within_one_feed_mode(phase):
    grid = Grid()
    with pytest.raises(si.OutOfTime):
        si.pose_front(grid, stop=lambda: getattr(grid, phase) >= 4)
    assert 4 <= getattr(grid, phase) < 4096


def test_polling_keeps_completed_walk_and_is_amortized():
    polls = []
    grid = Grid()
    assert si.pose_front(grid, stop=lambda: polls.append(True)) == si.pose_front(Grid())
    assert grid.generated == grid.priced == grid.checked == 4096
    assert 3 < len(polls) < grid.generated


def test_interrupted_neighbor_reservation_preserves_completed_pose_pool(monkeypatch):
    expired = False
    pool = PosePool(None, (), {}, ("track",), None, lambda: expired, None)
    candidate = dict(cell="A", path="a", pose=(0., 0., 0.))

    def fake_front(*_, blocked, stop, **kw):
        nonlocal expired
        if blocked is not None:
            expired = True
            si.pose_front(Grid(), stop=stop)
        return {"A": dict(candidates=[candidate], front=[candidate])}

    monkeypatch.setattr(si, "front", fake_front)
    pool.front("A", [], None)
    pool.reject(candidate)
    with pytest.raises(si.OutOfTime):
        pool.front("A", [], box(0, 0, 1, 1))
    assert pool.failed(candidate) and len(pool.entries) == 1
    with pytest.raises(si.OutOfTime):
        pool.front("A", [], None)
