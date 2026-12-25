# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.place.seed: a part that cannot be floorplanned is held out; the others still get their floorplan."""
from types import SimpleNamespace as NS

import numpy as np
import pytest

from haslam.place import cpsat, seed
from haslam.place.problem import Obstacle, sat

pytestmark = pytest.mark.usefixtures("work_budget")


def _problem(size, parts, obstacles=()):
    """A board of size (w, h) cells, parts [(ref, w, h)] and fixed rectangles on the front."""
    def part(i, ref, w, h):
        r = NS(g_own=(0, w, 0, h), g_own_rects=((0, w, 0, h),), g_opp=(), g_board=(0, w, 0, h), g_boards=((0, w, 0, h),),
               g_thru=(), pins=np.zeros((0, 2)))
        return NS(i=i, ref=ref, movable=True, area=float(w * h), s=1.0, rots=[r], n_ortho=1)
    P = NS(g=1.0, ox=0.0, oy=0.0, ncx=size[0], ncy=size[1], nets=[], cover=[(0, size[0], 0, size[1])],
           parts=[part(i, *p) for i, p in enumerate(parts)], mov=list(range(len(parts))),
           obstacles=[Obstacle(side=0, rect=None, g=g, why="fixed") for g in obstacles])
    P.sat_out = sat(np.zeros(size, dtype=bool))
    return P


def _items(P):
    return [cpsat.single(P, i, 0, 0) for i in P.mov]


def _solve(P, items):
    return seed.floorplan(P, items, 5.0, workers=1, w_wl=0.0, w_disp=1.0)


def _clear(P, items, sol, refs):
    rs = [(X, X + P.parts[i].rots[0].g_own[1], Y, Y + P.parts[i].rots[0].g_own[3])
          for it, (X, Y, _) in zip(items, sol) for i in it.members if P.parts[i].ref in refs] + [o.g for o in P.obstacles]
    return not any(a[0] < b[1] and b[0] < a[1] and a[2] < b[3] and b[2] < a[3] for n, a in enumerate(rs) for b in rs[n + 1:])


def test_one_part_the_fixed_parts_leave_no_spot_does_not_cost_the_floorplan():
    """atx12vo: an inductor and a diode fit inside the outline but nowhere beside the locked parts. As model items they
    made the floorplan of every other part infeasible."""
    P = _problem((20, 10), [("BIG", 9, 9), ("A", 4, 4), ("B", 4, 4)], obstacles=[(8, 12, 0, 10)])
    assert _solve(P, _items(P))[1].status == "INFEASIBLE"
    items = seed.hold_blocked(P, _items(P), lambda i: cpsat.single(P, i, 0, 0))
    sol, model = _solve(P, items)
    assert sol is not None and model.infeasible_items == ["BIG"]
    assert _clear(P, items, sol, {"A", "B"})


def test_a_blocked_macro_is_split_and_the_rest_keeps_its_macros():
    P = _problem((20, 10), [("A", 5, 5), ("B", 5, 5), ("C", 3, 3), ("D", 3, 3)], obstacles=[(8, 12, 0, 10)])
    wide = cpsat.Item(members=[0, 1], variants=[{0: (0, 0, 0), 1: (5, 0, 0)}], name="M_A")
    pair = cpsat.Item(members=[2, 3], variants=[{2: (0, 0, 0), 3: (3, 0, 0)}], name="M_C")
    items = seed.hold_blocked(P, [wide, pair], lambda i: cpsat.single(P, i, 0, 0))
    assert [it.name for it in items] == ["A", "B", "M_C"] and not any(it.held for it in items)
    assert _solve(P, items)[0] is not None


def test_nothing_changes_when_every_item_has_a_spot():
    P = _problem((20, 10), [("A", 4, 4), ("B", 4, 4)], obstacles=[(8, 12, 0, 10)])
    items = _items(P)
    out = seed.hold_blocked(P, items, lambda i: cpsat.single(P, i, 0, 0))
    assert all(a is b for a, b in zip(items, out)) and not any(it.held for it in out)


def test_parts_that_do_not_all_fit_leave_out_the_least_area():
    P = _problem((10, 10), [("A", 6, 10), ("B", 5, 10), ("C", 3, 10)])
    items = _items(P)
    assert _solve(P, items)[1].status == "INFEASIBLE"
    assert seed.hold_least(P, items, 5.0, workers=1)
    assert [it.name for it in items if it.held] == ["B"]
    sol, _ = _solve(P, items)
    assert sol is not None and _clear(P, items, sol, {"A", "C"})
