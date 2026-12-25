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

Boards of equal rank go to their routed physics (best_scored on haslam.excite.rankscore's score; the joint loop:
scorecard.accept): at equal open connections only, since missing copper reads as good copper.
"""
import math


def board_rank(unconnected, new_errors, illegal=0):
    """Rank key of a board: see the module docstring. `illegal` counts its placement problems
    (parts outside the outline, overlaps, KiCad's placement-type errors); `new_errors` its DRC
    errors beyond the input's own."""
    clean = illegal == 0 and new_errors == 0 and unconnected == 0
    return (1 if illegal else 0, 0 if clean else 1, int(unconnected), int(new_errors), int(illegal))


def best_scored(scores, margin, logs=None):
    """The index of the board to keep among boards of equal rank, from their rank scores (haslam.excite.rankscore: lists, lower
    better, the first element first; None: not scored). For each element in turn: the boards that lack a value another one
    has are out (what was not measured cannot win on a later element), then those worse than the best value of all that are
    left by more than `margin` of the larger magnitude (at least 1e-9). The first of what remains is kept, so callers pass
    the boards in an order of their own (seeds), not in the order they ended: compared pair by pair, steps within the
    margin added up and the winner changed with the order.
    An element flagged in `logs` (the score file's "log" list) is a sum of logarithms, so its difference is already
    a log ratio and is compared with ln(1 + margin): a relative margin on a log would depend on the units
    and on how many terms are summed."""
    alive = list(range(len(scores)))
    for e in range(max((len(s or ()) for s in scores), default=0)):
        val = {i: scores[i][e] for i in alive if e < len(scores[i] or ()) and scores[i][e] is not None}
        if not val:
            continue
        best = min(val.values())
        log = bool(logs and e < len(logs) and logs[e])
        alive = [i for i, v in val.items()
                 if v - best <= (math.log1p(margin) if log else margin * max(abs(v), abs(best), 1e-9))]
    return alive[0] if alive else 0


FIELDS = ("illegal", "not clean", "unconnected", "new DRC errors", "placement problems")


def physics_board_rank(unconnected, new_errors, illegal=0, hard=0, open_cells=0, watts=0.0):
    """PST5 (docs/topics/architecture/power-stage-synthesis.md): board_rank with the converter stages' physics in the
    key: legal first; then no hard-physics violation (a part beyond its rating, haslam.stage.rankstage); then clean;
    fewer open connections; fewer open hot loops; lower stage layout watts; fewer new DRC errors. Not used by default
    (board_rank stays the benchmark's order); a caller opts in."""
    clean = illegal == 0 and new_errors == 0 and unconnected == 0
    return (1 if illegal else 0, int(hard), 0 if clean else 1, int(unconnected), int(open_cells), float(watts),
            int(new_errors), int(illegal))
