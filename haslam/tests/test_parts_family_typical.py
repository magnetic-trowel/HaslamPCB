# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""What a board's text that names a family of parts, not one, gives the evaluator (haslam.parts.board.lookup)."""
from math import prod, sqrt

import pytest

from haslam.excite.beliefs import lookup
from haslam.parts import board, library


@pytest.mark.parametrize("text, fact", [("CSD17577", "r_on_ohm"), ("LMR33620", "f_sw_Hz"), ("CSD17579", "c_sw_F"), ("SSM3J", "I_d_max_A"), ("BAT46W", "cj_F")])
def test_a_familys_typical_value_is_the_mean_of_its_members_own(text, fact):
    """It was the middle of the joint range, which one member's wide limit moves away from all of the typical ones."""
    own = [board.facts(library.load(p))[fact] for p in board.full(text)[0]]
    typical = [v if not isinstance(v, list) else v[1] if len(v) == 3 else sqrt(v[0] * v[1]) for v in own]
    assert len(set(typical)) > 1 and lookup(text)[fact][0] == pytest.approx(prod(typical) ** (1 / len(typical)))
