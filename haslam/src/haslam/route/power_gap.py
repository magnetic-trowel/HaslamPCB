# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Spacing widened power copper keeps from its neighbours, from what the two couple (haslam.route.power_copper).

The pass keeps 2 mm from every switch node and twice the clearance or the signal's width from every signal, whatever
the voltages. This module says where less is safe: the smallest gap at which the coupled voltage stays inside the
neighbour's budget, the evaluator's own for it (haslam.excite.receivers, haslam.excite.observe).

- **A signal beside a rail.** A working rail stays inside its supply tolerance (observe.TOL), so its swing is at most
  that share of its voltage. The signal picks up at most swing x C_m / (C_m + C_g) through the capacitance (the limit
  of haslam.em.cprice.edge_gain for a fast edge into a node of any resistance) and swing x M' / L' through the
  inductance (the rail's own L dI/dt is that swing). Budget: receivers.logic_margin.
- **A rail beside a switch node.** The node's edge drives C_m V / t through the inductance of the whole rail track, with
  no credit for the rail's capacitors; the edge's rise time is t, so the voltage is L C_m V / t^2. V and t are the
  evaluator's for that cell, at the ends of their ranges that couple most. Budget: observe.rail_budget.
- **Ground copper** has no swing; beside a signal, a switch node or an analog net the board's clearance is enough.

A budget covers all that couples into the net: it is divided evenly over the rails and switch nodes near it, and each
is taken on both sides of it along its whole length. The estimate is an upper bound, so it can show that a closer gap
is safe, never that a wider one is needed: the pass's set gap stands where it is the smaller.

None (keep the set gap) where a fact is missing or an effect is not modelled: a net not known to be logic, a rail whose
pins do not say what it feeds, a voltage neither stated nor bounded by the parts; copper beside a clock or high-speed
net changes its impedance, beside a crystal or RF net its tuning, and what a rail puts on an analog net depends on its
ripple there, which nothing states. Copper the router already laid closer than the gap stays (power_copper._constraints).

The strips' C and L per length come from a 2-D charge solve over a plane; a neighbour on the next layer is taken as fully
overlapped. The pass never goes below the board's own clearance.
"""
from __future__ import annotations

import math
from functools import lru_cache

import numpy as np

from haslam.em.cprice import EPS0, strip_C_per_mm
from haslam.em.pnr import strip_L_per_mm
from haslam.excite.observe import TOL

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


SIDES = 2                # a neighbour may run along both sides of a net


class SoftGaps:
    """gap(net, neighbour, neighbour width, h) in mm for one board. volts: {rail: (lo, hi)} known or bounded by the
    parts; budgets: {signal or rail: V} it may see in all; near: {net: how many rails and switch nodes are near it};
    swings: {switch node: (V, edge s)}; keep: nets whose set gap stands; far: the pass's set gap (mm) to a switch node."""

    def __init__(self, volts, budgets, near, ground, switch, victims, roles, keep, swings, rail_mm, switch_mm, width, er,
                 far=2.0, layers=1):
        self.volts, self.budgets, self.near = volts, budgets, near
        self.ground, self.switch, self.victims = ground, switch, victims
        self.roles, self.keep, self.swings = roles, keep, swings
        self.rail_mm, self.switch_mm, self.width, self.er = rail_mm, switch_mm, width, er
        self.far, self.layers = far, layers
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
        if other in self.victims or net not in self.volts:
            return None
        victim = net if other in self.switch else other
        budget = self.budgets.get(victim)
        if not budget:
            return None
        budget /= max(1, self.near.get(victim, 1))
        if other in self.switch:
            if other not in self.swings or not self.rail_mm.get(net):
                return None
            v, t = self.swings[other]
            z = float(strip_L_per_mm(self.width, h, t=1e-6)) * self.rail_mm[net] * v / t ** 2 / budget
            z *= self.switch_mm.get(other, 0.0)                 # volts over the budget per F/mm of C_m
            # the next layers: the whole width over the rail, fringes included, or the set gap away
            over = float(strip_C_per_mm(wv, h, self.er, False))
            fits = z * self.layers * over <= 1
            if overlap:
                return 0.0 if fits else None
            if not fits:
                over = pair(self.width, wv, h, self.er, self.far)[0]

            def used(g):
                return z * (SIDES * pair(self.width, wv, h, self.er, g)[0] + self.layers * over)
        else:
            if overlap:
                return None
            swing = TOL["supply_digital"][0] * self.volts[net][1]

            def used(g):
                cm, cg, kl = pair(self.width, wv, h, self.er, g)
                return SIDES * swing * (cm / (cm + cg) + kl) / budget
        if used(GRID[0]) <= 1:
            return 0.0
        return next((g for g in GRID[1:] if used(g) <= 1), None)


def known_volts(brief):
    """{rail: (lo, hi)} of the rails whose voltage is stated (facts, names, regulators, dividers), or, where the brief
    assumed it, bounded by the parts on it. Magnitudes."""
    out = {}
    for n, d in (brief.get("nets") or {}).items():
        a, v = d.get("volts_assumed"), d.get("volts")
        if d.get("role") != "rail" or v is None or a and not a.get("by_parts"):
            continue
        lo, hi = sorted(abs(x) for x in (a or d.get("volts_belief") or {}).get("interval") or (v, v))
        if hi:
            out[n] = (float(lo), float(hi))
    return out


def _swings(board, brief, intent):
    """{switch node: (V, edge s)} of the board's cells from the evaluator's ledger: the highest voltage and the fastest
    voltage edge of their ranges. A bridge's other legs switch as its first does."""
    from haslam.excite import models, sources
    from haslam.excite.evaluate import ledger_for
    bd = models.build(board, brief)
    srcs = sources.add_all(bd, brief, intent=intent)
    P, _ = ledger_for(bd, brief, srcs, intent)
    legs = {s.get("sw"): s.get("sw_nets") or [] for s in brief.get("structures") or [] if s.get("kind") == "commutation_cell"}
    out = {}
    for s in srcs:
        p = P.get(s.name) or {}
        if s.kind == "cell" and s.meta.get("sw") and "V" in p and "t_v" in p:
            for n in {s.meta["sw"], *legs.get(s.meta["sw"], [])}:
                v, t = max(abs(p["V"].lo), abs(p["V"].hi)), p["t_v"].lo
                out[n] = (max(v, out[n][0]), min(t, out[n][1])) if n in out else (v, t)
    return out


def _near(pc, reach):
    """{net: number of rails and switch nodes (other than itself) with copper within `reach` mm of its own}: on its
    layer, and for a rail's switch nodes on the next layers too."""
    import shapely
    out = {}
    for layer in pc.sp.cu:
        for l2 in [layer] + list(pc.adj[layer]):
            agg = [it for it in pc.sp.items[l2] if it.kind in ("track", "via", "pad")
                   and (it.net in pc.switch or l2 == layer and it.net in pc.power)]
            own = [it for it in pc.sp.items[layer] if it.kind in ("track", "via", "pad") and it.net and it.net not in pc.ground
                   and (l2 == layer or it.net in pc.power)]
            if not agg or not own:
                continue
            tree = shapely.STRtree([it.geom for it in agg])
            r = max(it.r for it in agg)
            i, j = tree.query([it.geom for it in own], predicate="dwithin", distance=reach + r + max(it.r for it in own))
            for a, b in zip(i.tolist(), j.tolist()):
                if own[a].net != agg[b].net and (own[a].net not in pc.power or agg[b].net in pc.switch):
                    out.setdefault(own[a].net, set()).add(agg[b].net)
    return {n: len(s) for n, s in out.items()}


def of(pc):
    """The SoftGaps of a PowerCopper pass, or None (every set gap stands) when the evaluator's circuit of the board
    cannot be built."""
    from haslam.board.kicad_file import load
    from haslam.circuit import brief as B
    from haslam.circuit.edges import ER_DEFAULT
    from haslam.excite import models
    from haslam.excite.beliefs import board_facts
    from haslam.excite.observe import rail_budget
    from haslam.excite.receivers import XTAL_FN, clean_fn, logic_margin

    try:
        intent = board_facts(pc.op, str(pc.path))
        brief = B.build(pc.board, facts=intent) if intent or "parts" not in pc.brief else pc.brief
        bd = models.build(pc.board, brief)
        swings = _swings(load(pc.path), brief, intent)
    except Exception as e:      # noqa: BLE001 - no circuit: the set gaps, never a failed pass
        pc.log(f"[power-copper] set gaps only: no circuit model ({type(e).__name__}: {e})")
        return None
    volts = known_volts(brief)
    budgets = {n: rail_budget(bd, n, v[0]) for n, v in volts.items() if n in pc.power}
    for n in set(bd.pads_of) - pc.power - pc.ground - pc.switch - pc.victims:
        budgets[n] = logic_margin(bd, brief, n, volts, intent)
    keep = {n for s in brief.get("structures") or [] if s.get("kind") == "crystal" for n in s.get("nets") or []}
    keep |= {n for n, toks in bd.pads_of.items() if any(XTAL_FN.search(clean_fn(bd.pin_fn.get(t, ""))) for t in toks)}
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
    roles = {n: (r or {}).get("role") for n, r in (brief.get("nets") or {}).items()}
    far = pc.o["victim_gap_max"]
    return SoftGaps(volts, budgets, _near(pc, far + pc.o["max_width"] / 2), pc.ground, pc.switch, pc.victims, roles, keep,
                    swings, rail_mm, switch_mm, float(pc.o["max_width"]), max(ers) if ers else ER_DEFAULT, far,
                    max(len(a) for a in pc.adj.values()))
