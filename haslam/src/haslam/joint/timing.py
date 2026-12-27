# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep the first routed board checkable under a final-copper reservation."""
from contextlib import contextmanager
import math

from haslam import budget


class FinalCopper:
    """The optional final pass needs a checked incumbent before it can run."""

    def __init__(self, need):
        self.need = need
        self.cap = math.inf

    def __call__(self):
        return min(self.cap, self.need())


def _check_seconds(c, board):
    """Account for KiCad on this run, including open-net canonicalization.

    The routed file may have fewer zones than the placement checks. On
    rule-heavy boards a size-only estimate can be below even the observed
    mean of one DRC. Apply the same fitted safety factor as drc.need_s.
    """
    from haslam.route import drc
    means = {}
    for path, row in list(c.ledger.items()):
        kind = path.rsplit("/", 1)[-1]
        if kind in ("kicad-drc", "pcbnew:copper-items") and row["n"]:
            means[kind] = max(means.get(kind, 0.), row["wall"] / row["n"])
    measured = sum(means.values()) * drc.DRC_NEED_Q
    return max(drc.wall_need_s(board), measured)


@contextmanager
def initial_checks(board, phase, checks, *, following=0):
    """Reallocate enough of the final-copper reserve for a bounded DRC gate.

    A fixed wall end, never a moving allowance. Preserve every other keep,
    charged work and the run's wall limits. Restore the reservation before
    any optional search. A real timeout still fails the check.
    """
    c = budget.clock()
    owner = next((k for k in reversed(c.keeps) if isinstance(k, FinalCopper)), None)
    if owner is None or c.mode != "work" or board is None:
        yield
        return
    room = budget.room()
    need = owner()
    if not math.isfinite(room) or room <= 0 or need <= 0:
        yield
        return
    one = _check_seconds(c, board)
    # The optional spread comparison must not borrow the evaluation and
    # checkpoint allowance when even the final reserve is nearly gone.
    allowance = min(checks * one, max(0., room - following * one))
    if allowance <= 0:
        yield
        return
    cap = max(0., room - allowance)
    previous = owner.cap
    owner.cap = min(previous, cap)
    c.refresh_keeps()
    try:
        if need > cap:
            c.event("initial_check_reserve", phase=phase, requested_s=round(allowance, 3),
                    available_s=round(max(0., c.kept_room()), 3), copper_keep_s=round(cap, 3))
        yield
    finally:
        owner.cap = previous
        c.refresh_keeps()
