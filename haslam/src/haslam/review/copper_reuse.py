# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded reuse of exact geometric operations within one immutable review."""
from contextvars import ContextVar
from contextlib import contextmanager
from functools import lru_cache

import shapely as sh

_context = ContextVar("copper_geometry",default=None)


@contextmanager
def session():
    state = {}
    token = _context.set(state)
    try:
        yield
    finally:
        _context.reset(token)
        for cached in state.values():
            cached.cache_clear()


def cached(op,*args,limit=256):
    """Use ordered immutable arguments, including geometry precision.

    A Shapely geometry's equality tests its coordinates and order but
    ignores the GEOS precision grid. A different grid must be a miss.
    """
    state = _context.get()
    if state is None:
        return op(*args)
    f = state.get(op)
    if f is None:
        f = state[op] = lru_cache(maxsize=limit)(op)
    return f(*args)


def measured(geometry):
    return float(sh.get_precision(geometry))


def _intersection(a,b,precision):
    return a.intersection(b)


def intersection(a,b):
    return cached(_intersection,a,b,(measured(a),measured(b)))


def _difference(a,b,precision):
    return a.difference(b)


def difference(a,b):
    return cached(_difference,a,b,(measured(a),measured(b)))


class ContactScreen:
    """Exact local broad phase for placement, never a nearest-clearance report.

    The full checks still use the original board rules, drill tolerances
    and shape distances. A bounding-box query keeps every possible blocker
    and same-net contact. Rebuild after any change to the reserved copper.
    """
    def __init__(self, view):
        from copy import copy
        from .probe import _clearance
        # A private query view preserves holes, outline and the full rule set.
        self.view = copy(view)
        self.pads = [row for pads in view.pads.values() for row in pads]
        self.pad_tree = sh.STRtree([g for _,g,_ in self.pads])
        self.index = {l:(rows,sh.STRtree([g for _,g,_ in rows])) for l,rows in view._shapes.items()}
        self.plated = {l:(rows,sh.STRtree([g for _,g in rows])) for l,rows in view._plated.items()}
        b = view.board
        nets = {n for items in view._shapes.values() for n,_,_ in items}
        self.margin = max(b.rules.hole_clearance,b.rules.hole_to_hole,0.,
                          *view._local_gap.values(),*(_clearance(b,n) for n in nets))

    def contacts(self,via):
        from .edits import _via_screen
        from .probe import _clearance
        margin = max(self.margin,_clearance(self.view.board,via.net))
        # One editor grid step beyond the worst annulus or drill clearance.
        r = via.size/2 + margin + 1.e-6
        window = sh.box(via.x-r,via.y-r,via.x+r,via.y+r)
        self.view.pads = {"":[self.pads[i] for i in self.pad_tree.query(window)]}
        self.view._shapes = {l:[rows[i] for i in tree.query(window)]
                             for l,(rows,tree) in self.index.items() if l in via.layers}
        self.view._plated = {l:[rows[i] for i in tree.query(window)]
                             for l,(rows,tree) in self.plated.items() if l in via.layers}
        result = _via_screen(self.view,via,require_contacts=False)
        return None if isinstance(result,str) else result["contacted_layers"]
