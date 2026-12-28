# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A copper solve at other values of its lumped parts, without another field solve.

The copper with its lumped parts is a linear network. Putting the admittance dy beside part k (its new value less its old one) draws the
current dy V_k out of one pad into the other. With the response of the whole network to a unit current through each changed part's pads (one
right-hand side a part, on the factorization at hand), the voltages at the new values are a dense solve of the size of the changed parts:

    V = (1 + W dy)^-1 V0,    v = v0 - sum_k r_k dy_k V_k          (W: the responses r_k at the parts' own pads)

Exact, for any size of change. A changed circuit also shifts what the parts outside the copper (chips) inject: each such shift is one more
response, taken once for every direction in which the shifts of all draws lie.

Nothing in the evaluator uses it yet: there the passives are typical at every corner. tools/parts/generic_passives.py measures what that leaves
out (on two boards of 57 and 49 observers up to 15 times a supply or victim pair's typical harm, by the ESL and the bias loss of the 100 nF
capacitors). What a use in `evaluate` needs, so that one passive is the same part in every result:

    draws      the texts of the passives join beliefs.Parts, so that points 1 .. n carry whole records. An impedance between two capacitors has
               a resonance, so a passive has no harmful end: its order of harm is the board's own total over its members, a dense solve each.
    pairs      supply, victim, cable and overshoot rows of `transfer` at each point's own impedances (Ports.at), in both bands.
    loops      stored energy (L of a loop) and copper loss are quadratic in the branch currents. The currents at any draw are a combination of
               the m = 1 + parts + shifts solutions at hand, so one m x m Gram matrix of the branch currents a source and band serves them all.
    ripple     _ripple_observations at 1, 3 and 5 times f_sw: a Ports for each of those frequencies.
    cells      hotloop.cell_rows solves windows at a finer pitch: a Ports for each window, with the parts in it.
    DC, heat   the winding resistance enters net_dc and winding_R: one response a winding there, and winding_R by the point."""
from __future__ import annotations

import numpy as np

RANK_TOL = 1e-9          # shifts of the injections below this share of the unit source current are the solver's own error


class Ports:
    """The network `net` (haslam.em.solve) at frequency f, its lumped parts `names` free to change. extra: shifts {pad: A} of the injections of
    patterns whose largest entry is `size` A; leak: the share of it by which an island may be out of balance (haslam.em.solve.potentials_many).
    Both one number, or one for each of `extra` where the patterns are of sources that the evaluator holds to different shares: the responses are
    solved to the loosest of them, and `at` holds each shift to its own.
    A small shift is held to that share of the pattern, not of itself: 1e-6 A that a pattern of 1 A leaves on an island is no open loop."""

    def __init__(self, mesh, net, op, f, names, extra=(), leak=1e-3, size=1.0):
        from haslam.em import solve as ES
        self.w = 2 * np.pi * f
        part = {q.name: q for q in mesh.lumped if not q.short}
        self.parts = [part[n] for n in names if n in part and net.term_node[part[n].a] != net.term_node[part[n].b]]
        self.names = [q.name for q in self.parts]
        self.basis, amps, self.pads = _basis(extra)
        limits = [(k, s) for k, s in np.broadcast(leak, size)]
        self.leak, self.size = max(limits, key=lambda x: x[0] * x[1])
        at = [net.comp[net.term_node[p]] for p in self.pads]
        self.islands = np.array([[c == k for c in at] for k in sorted(set(at))], float).reshape(len(set(at)), len(at))
        injs = [{q.a: 1.0, q.b: -1.0} for q in self.parts] + [dict(zip(self.pads, b)) for b in self.basis]
        leaks = [min(k for k, _ in limits)] * len(self.parts) + [max(k * max(1.0, s / (a * abs(b).max())) for k, s in limits) for a, b in zip(amps, self.basis)]
        res = ES.potentials_many(mesh, injs, f, net=net, op=op, light=True, leak=leaks) if injs else []
        bad = [i for i, (v, info) in enumerate(res) if v is None or not info.get("converged", True)]
        if bad:
            loose = [i for i in bad if res[i][0] is None]
            raise ValueError(f"{len(bad)} of {len(injs)} port responses not solved at {f:g} Hz: {len(loose)} leave an island out of balance, "
                             f"{len(bad) - len(loose)} did not converge")
        self.v = [v for v, _ in res]
        self.iters = [info["iters"] for _, info in res]
        self.y0 = np.array([1 / q.z(self.w) for q in self.parts], complex)
        self.W = np.array([[v[q.a] - v[q.b] for v in self.v[:len(self.parts)]] for q in self.parts], complex).reshape(len(self.parts), -1)

    def at(self, v0, z, shift=None, leak=None, size=None):
        """{terminal: V} at the parts' impedances z ({name: ohm}; the others as they were), from the solution v0 of a pattern; shift: what
        the pattern itself changed by ({pad: A}, in the span of `extra`), of which `leak` and `size` are its source's (else those of the class). ValueError where that leaves an island out of balance: directions that
        each stay below the leak can add up to more."""
        n = len(self.parts)
        out = dict(v0)
        if shift:
            amps = np.array([shift.get(p, 0.0) for p in self.pads], complex)
            left = abs(self.islands @ amps).max(initial=0.0)
            if left > (leak or self.leak) * max(size or self.size, abs(amps).max(initial=0.0)):
                raise ValueError(f"the shift leaves an island out of balance by {left:.3g} A")
            c = self.basis.conj() @ amps if len(self.basis) else np.zeros(0)
            for ck, v in zip(c, self.v[n:]):
                out = {t: x + ck * v[t] for t, x in out.items()}
        dy = np.array([1 / z[q.name] if q.name in z else y for q, y in zip(self.parts, self.y0)], complex) - self.y0
        V = np.linalg.solve(np.eye(n) + self.W * dy, np.array([out[q.a] - out[q.b] for q in self.parts], complex)) if n else []
        for q, d, Vk, r in zip(self.parts, dy, V, self.v):
            if d:
                out = {t: x - d * Vk * r[t] for t, x in out.items()}
        return out


def _basis(shifts):
    """(orthonormal rows, the most of each in any pattern (A), pads) spanning some injection patterns {pad: A}."""
    pads = sorted({p for s in shifts for p in s})
    if not pads:
        return np.zeros((0, 0), complex), np.zeros(0), pads
    A = np.array([[s.get(p, 0.0) for p in pads] for s in shifts], complex)
    _, s, Vh = np.linalg.svd(A, full_matrices=False)
    return Vh[s > RANK_TOL], s[s > RANK_TOL], pads
