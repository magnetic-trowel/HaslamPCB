# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Spacing widened power copper keeps from its neighbours, from what the two couple (haslam.route.power_copper).

The pass kept 2 mm from every switch node and twice the clearance or the signal's width from every signal, whatever the
voltages. Here the gap is the smallest at which the coupled voltage stays inside the neighbour's budget:

- **A signal beside a rail.** A working rail stays inside its supply tolerance (haslam.excite.observe.TOL), so its swing
  is at most that share of its voltage. The signal picks up at most swing x C_m / (C_m + C_g) through the capacitance
  (the limit of haslam.em.cprice.edge_gain for a fast edge into a node of any resistance) and swing x M' / L' through the
  inductance (the rail's own L dI/dt is that swing). Budget: the logic margin (haslam.excite.receivers.LOGIC_MARGIN) of
  the lowest rail voltage on the board: a signal's own supply is not looked up.
- **A rail beside a switch node.** The node's edge drives C_m V / t through the inductance of the whole rail track, with
  no credit for the rail's capacitors; the edge's rise time is t, so the voltage is L C_m V / t^2. Budget: the same
  supply tolerance. V and t are the evaluator's for that cell (haslam.em.cprice.swing).
- **Ground copper** has no swing; beside a signal, a switch node or a sensitive net the board's clearance is enough.

None (keep the pass's set gap) where a fact is missing or an effect is not modelled: copper beside a clock or high-speed
net changes its impedance, beside a crystal or RF net its tuning, and what a rail puts on a sensitive analog net depends
on its ripple there, which nothing states.

The strips' C and L per length come from a 2-D charge solve over a plane; a neighbour on the next layer is taken as fully
overlapped. The pass never goes below the board's own clearance and voltage spacing (power_copper._constraints).
"""
from __future__ import annotations

import math
from functools import lru_cache

import numpy as np

from haslam.em.cprice import EPS0, strip_C_per_mm
from haslam.em.pnr import strip_L_per_mm
from haslam.excite.observe import TOL
from haslam.excite.receivers import LOGIC_MARGIN

GRID = (0.1, 0.13, 0.16, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 4.0, 6.0, 8.0, 12.0, 16.0,
        24.0)           # mm: the gaps tried; the first one also answers "no gap beyond the board's"
UNMODELLED = ("clock", "high_speed", "rf")


@lru_cache(None)
def pair(wa, wv, h, er, gap):
    """(C_m, C_g of the second strip, M' / L' of the first) of two surface strips of widths wa and wv (mm) at edge gap
    `gap`, h over a plane, on a board of permittivity er; C in F/mm. Point matching on cosine-spaced cells with the
    slab's image series; L from the same solve in air."""
    def cells(w, x0):
        n = max(6, min(60, math.ceil(w / min(0.05, h / 4))))
        e = x0 + w * (1 - np.cos(np.linspace(0, math.pi, n + 1))) / 2
        return (e[1:] + e[:-1]) / 2, np.diff(e)
    xa, da = cells(wa, 0.0)
    xv, dv = cells(wv, wa + gap)
    x, d = np.r_[xa, xv], np.r_[da, dv]
    r2 = np.abs(x[:, None] - x[None])
    r2[np.diag_indices(len(x))] = d * math.exp(-1.5)            # a cell's own mean log distance
    r2 = r2 ** 2
    na = len(xa)

    def cap(e):
        k = (e - 1) / (e + 1)
        s = sum((-k) ** n * np.log((r2 + (2 * (n + 1) * h) ** 2) / (r2 + (2 * n * h) ** 2))
                for n in range(60 if k else 1))
        q = np.linalg.inv(s / ((e + 1) * 2 * math.pi * EPS0 * 1e-3))
        return q[:na, :na].sum(), q[na:, na:].sum(), -q[:na, na:].sum()
    _, cv, cm = cap(er)
    _, av, am = cap(1.0)
    return float(cm), float(cv - cm), float(am / av)            # L ~ C_air^-1: M' / L'_first = C_m / C_second


class SoftGaps:
    """gap(net, neighbour, neighbour width, h) in mm for one board; all inputs are facts of the board and its brief."""

    def __init__(self, volts, ground, switch, victims, roles, keep, swings, rail_mm, switch_mm, width, er):
        self.volts, self.ground, self.switch, self.victims = volts, ground, switch, victims
        self.roles, self.keep, self.swings = roles, keep, swings
        self.rail_mm, self.switch_mm, self.width, self.er = rail_mm, switch_mm, width, er
        self.logic_v = min(volts.values(), default=None)
        self._memo = {}

    def gap(self, net, other, other_w, h, overlap=False):
        """Edge gap (mm) grown copper of `net` needs from copper `other_w` wide of net `other` beyond the board's own
        rules (0.0: none), or None: keep the set gap. overlap: `other` is on the next layer, h away."""
        key = (net, other, round(max(other_w, 0.1), 1), round(h, 2), overlap)
        if key not in self._memo:
            self._memo[key] = self._gap(*key)
        return self._memo[key]

    def _gap(self, net, other, wv, h, overlap):
        if other in self.keep or self.roles.get(other) in UNMODELLED:
            return None
        if net in self.ground:
            return 0.0 if other not in self.victims or self.roles.get(other) else None
        volts = self.volts.get(net)
        if other in self.victims or not volts:
            return None
        swing = TOL["supply_digital"][0] * volts
        if other in self.switch:
            if other not in self.swings:
                return None
            v, t = self.swings[other]
            z = float(strip_L_per_mm(self.width, h, t=1e-6)) * self.rail_mm.get(net, 0.0) * v / t ** 2 / swing
            z *= self.switch_mm.get(other, 0.0)                 # volts over the budget per F/mm of C_m
            if overlap:                                         # the whole width over the rail, fringes included
                return 0.0 if z * float(strip_C_per_mm(wv, h, self.er, False)) <= 1 else None

            def over(g):
                return z * pair(self.width, wv, h, self.er, g)[0]
        else:
            if overlap:
                return None

            def over(g):
                cm, cg, kl = pair(self.width, wv, h, self.er, g)
                return swing * (cm / (cm + cg) + kl) / (LOGIC_MARGIN[0] * self.logic_v)
        if over(GRID[0]) <= 1:
            return 0.0
        return next((g for g in GRID[1:] if over(g) <= 1), GRID[-1])


def of(pc):
    """The SoftGaps of a PowerCopper pass (its board, brief and the DC plan's cells)."""
    from haslam.circuit.edges import ER_DEFAULT
    from .copper_opt import rail_volts

    keep = {n for s in pc.brief.get("structures") or [] if s.get("kind") == "crystal" for n in s.get("nets") or []}
    swings = dict(pc.swings)
    for s in pc.brief.get("structures") or []:                  # a bridge's other legs switch as its first does
        if s.get("kind") == "commutation_cell" and s.get("sw") in pc.swings:
            swings.update({n: swings.get(n, pc.swings[s["sw"]]) for n in s.get("sw_nets") or []})
    rail_mm, switch_mm = {}, {}
    for t in pc.board.tracks:
        d = rail_mm if t.net in pc.power else switch_mm if t.net in pc.switch else None
        if d is not None:
            d[t.net] = d.get(t.net, 0.0) + math.dist(t.start, t.end)

    def longest(g):
        x0, y0, x1, y1 = g.bounds
        return max(x1 - x0, y1 - y0)
    for layer in pc.sp.cu:                                      # a switch node is mostly pads and pours
        for it in pc.sp.items[layer]:
            if it.kind == "pad" and it.net in pc.switch:
                switch_mm[it.net] = switch_mm.get(it.net, 0.0) + longest(it.geom)
    for n in pc.switch:
        for polys in (pc.fills.get(n) or {}).values():
            switch_mm[n] = switch_mm.get(n, 0.0) + sum(longest(g) for g in polys)
    ers = [e for e in getattr(pc.board.stackup, "er", None) or [] if e]
    roles = {n: (r or {}).get("role") for n, r in (pc.brief.get("nets") or {}).items()}
    return SoftGaps(rail_volts(pc), pc.ground, pc.switch, pc.victims, roles, keep, swings, rail_mm, switch_mm,
                    float(pc.o["max_width"]), max(ers) if ers else ER_DEFAULT)
