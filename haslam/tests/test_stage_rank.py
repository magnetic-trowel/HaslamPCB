# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from haslam.rank import board_rank, physics_board_rank


def test_physics_rank_orders_hard_before_clean():
    clean_but_overrated = physics_board_rank(0, 0, hard=1, watts=0.01)
    open_but_safe = physics_board_rank(2, 0, hard=0, watts=0.5)
    assert open_but_safe < clean_but_overrated


def test_physics_rank_watts_break_equal_routing():
    a = physics_board_rank(0, 0, watts=0.02)
    b = physics_board_rank(0, 0, watts=0.03)
    assert a < b
    assert board_rank(0, 0) == board_rank(0, 0)


def test_physics_rank_open_loops_before_watts():
    assert physics_board_rank(0, 0, open_cells=0, watts=1.0) < physics_board_rank(0, 0, open_cells=1, watts=0.0)
