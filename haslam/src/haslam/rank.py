# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The one ranking of routed boards, in the benchmark's order (lower is better).

    board_rank(unconnected, new_errors, illegal=0)
        -> (illegal?, not clean?, unconnected, new_errors, illegal)

1. legal (no placement problem) before illegal;
2. clean (legal, nothing open, no new DRC error) before not clean;
3. fewer open connections;
4. fewer new DRC errors;
5. fewer placement problems.

Fewer open connections win whatever they cost in DRC errors. The restart wrapper
(tools/haslamres/restart.py) chooses the delivered board with it, and the joint loop
(haslam.joint.scorecard.accept) keeps or reverts each step with it (user decision, 2026-11-17),
so one rule judges every board haslam keeps. Stdlib only: restart.py loads this file by path.

Boards of equal rank go to their routed physics (score_decides on haslam.excite.rankscore's score; the joint loop:
scorecard.accept): at equal open connections only, since missing copper reads as good copper.
"""
import math


def board_rank(unconnected, new_errors, illegal=0):
    """Rank key of a board: see the module docstring. `illegal` counts its placement problems
    (parts outside the outline, overlaps, KiCad's placement-type errors); `new_errors` its DRC
    errors beyond the input's own."""
    clean = illegal == 0 and new_errors == 0 and unconnected == 0
    return (1 if illegal else 0, 0 if clean else 1, int(unconnected), int(new_errors), int(illegal))


def score_decides(sb, sn, margin, logs=None):
    """(decided, new wins) of two rank-score lists (haslam.excite.rankscore): the first element both measured that differs by more than
    `margin` of the larger magnitude (at least 1e-9) decides; a null element is skipped; none decides: (False, False).
    An element flagged in `logs` (the score file's "log" list) is a sum of logarithms, so its difference is already
    a log ratio and decides when it exceeds ln(1 + margin): a relative margin on a log would depend on the units
    and on how many terms are summed."""
    for i, (b, n) in enumerate(zip(sb or (), sn or ())):
        if b is None or n is None:
            continue
        if logs and i < len(logs) and logs[i]:
            if abs(n - b) > math.log1p(margin):
                return True, n < b
        elif abs(n - b) > margin * max(abs(b), abs(n), 1e-9):
            return True, n < b
    return False, False


FIELDS = ("illegal", "not clean", "unconnected", "new DRC errors", "placement problems")


def physics_board_rank(unconnected, new_errors, illegal=0, hard=0, open_cells=0, watts=0.0):
    """PST5 (docs/topics/architecture/power-stage-synthesis.md): board_rank with the converter stages' physics in the
    key: legal first; then no hard-physics violation (a part beyond its rating, haslam.stage.rankstage); then clean;
    fewer open connections; fewer open hot loops; lower stage layout watts; fewer new DRC errors. Not used by default
    (board_rank stays the benchmark's order); a caller opts in."""
    clean = illegal == 0 and new_errors == 0 and unconnected == 0
    return (1 if illegal else 0, int(hard), 0 if clean else 1, int(unconnected), int(open_cells), float(watts),
            int(new_errors), int(illegal))
