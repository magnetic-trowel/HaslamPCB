# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verification: PhysRouter._weights (haslam.em.pnr) against finite differences, and the hop bookkeeping.

1. w[(k, s)] is dH/dL_ks of the robust objective H (mean of the worst fifth of the corners' sums of phi(u)):
   central differences of H in each pair's L_ks, both signs of L, pairs below and above the bound (below the
   slope cap PHI_SLOPE_CAP; above it the price is capped by design and differs from the derivative).
2. _route_net's spanning tree: the pads "beyond" each hop are the far side of that tree edge (brute force by
   cutting the edge), for random islands, so a hop's current is the cut's.
3. _dc_per_ohm's terms against the derivative of phi(P_cu / budget) + sum phi(drop / budget) for a series
   resistance R in the hop.

Run: PYTHONPATH=haslam/src python tools/research/math-audit-2612/nc_pnr_weights_fd.py
"""
import math
from types import SimpleNamespace

import numpy as np

from haslam.em.pnr import PhysRouter, phi_prime
from haslam.excite import harm as HA


def router(Ls, bounds, seed=0, ncorner=10):
    rng = np.random.default_rng(seed)
    R = object.__new__(PhysRouter)
    R.w = 2 * math.pi * 10e6
    R.pair_terms, R.policy, R.cap, R.dc_obs, R.log = None, None, None, None, print
    R.psrcs = [SimpleNamespace(name=f"s{j}", kind="cell") for j in range(Ls.shape[1])]
    R.pobs = [SimpleNamespace(name=f"o{i}", kind="bounce", bound=bounds[i], meta={}) for i in range(Ls.shape[0])]
    R.cval = {s.name: [dict(I_A=rng.uniform(0.5, 3), t_i_s=rng.uniform(2e-9, 2e-8), f_sw_Hz=rng.uniform(2e5, 2e6),
                            D=rng.uniform(0.2, 0.8)) for _ in range(ncorner)] for s in R.psrcs}
    # one pad pair per observer; the aggressor's copper potential there is j w L (unit pattern current)
    R.pat = {("o", o.name): {f"P{i}.1": 1.0, f"P{i}.2": -1.0} for i, o in enumerate(R.pobs)}
    R.vid = {("s", s.name): {} for s in R.psrcs}

    def setL(L):
        R.pot_at = {("s", s.name): {f"P{i}.1": 1j * R.w * L[i, j] + 0.3, f"P{i}.2": 0.3 + 0j}
                    for j, s in enumerate(R.psrcs) for i in range(L.shape[0])}
        R.pot_at = {("s", s.name): {q: v for i in range(L.shape[0]) for q, v in
                                    ((f"P{i}.1", 1j * R.w * L[i, j] + 0.3), (f"P{i}.2", 0.3 + 0j))}
                    for j, s in enumerate(R.psrcs)}
        R._weights()
        return R.H
    return R, setL


def main():
    Ls = np.array([[2e-9, -1.2e-9], [0.4e-9, 3e-9], [-0.8e-9, 0.5e-9]])
    R, setL = router(Ls, bounds=[1.0, 2.0, 0.5])
    setL(Ls)
    wts, us = dict(R.wts), dict(R.u_c)
    print("1. dH/dL per pair: _weights vs central difference (harm per nH)")
    worst = 0.0
    for i in range(Ls.shape[0]):
        for j in range(Ls.shape[1]):
            d = np.zeros_like(Ls)
            d[i, j] = 1e-13
            fd = (setL(Ls + d) - setL(Ls - d)) / 2e-13
            w = wts[(("o", f"o{i}"), ("s", f"s{j}"))]
            u = us[(f"o{i}", f"s{j}")]
            capped = max(u[c] for c in R.H_corners) > 1 + (5.0 - 1) / 8
            if not capped:
                worst = max(worst, abs(w / fd - 1))
            print(f"   o{i} <- s{j}: L {Ls[i, j] * 1e9:+.2f} nH, u at the worst corners {min(u[c] for c in R.H_corners):.2f}.."
                  f"{max(u[c] for c in R.H_corners):.2f}: w {w * 1e-9:+10.4f}  FD {fd * 1e-9:+10.4f}"
                  + ("   (slope capped at 5: not the derivative, by design)" if capped else ""))
    print(f"   worst relative difference, uncapped pairs: {worst:.2e}")
    print("   phi_prime vs d(harm.phi)/du:", max(abs(phi_prime(u) - (HA.phi(u + 1e-6) - HA.phi(u - 1e-6)) / 2e-6)
                                                 for u in (0.2, 0.9, 1.1, 1.3, 1.49)))

    print("2. spanning tree: the pads beyond each hop vs the far side of the cut tree edge")
    rng = np.random.default_rng(1)
    bad = tot = 0
    for trial in range(200):
        n = int(rng.integers(2, 9))
        isl = [[f"U{k}.{q}" for q in range(int(rng.integers(1, 4)))] for k in range(n)]
        xy = {q: rng.uniform(0, 30, 2) for g in isl for q in g}
        cen = lambda g: np.mean([xy[q] for q in g], axis=0)
        # the code of PhysRouter._route_net
        order, left_, tree_ = [], isl[1:], [isl[0]]
        while left_:
            a, b_ = min(((a, b_) for a in tree_ for b_ in left_), key=lambda ab: np.linalg.norm(cen(ab[0]) - cen(ab[1])))
            order.append((a, b_))
            tree_.append(b_)
            left_.remove(b_)
        beyond = {id(b_): [b_] for _, b_ in order}
        for a, b_ in reversed(order):
            if id(a) in beyond:
                beyond[id(a)] += beyond[id(b_)]
        for a, b_ in order:                                   # brute force: cut the edge, flood from b_
            far = {id(b_)}
            grew = True
            while grew:
                grew = False
                for x, y in order:
                    if (x, y) == (a, b_) or (x is a and y is b_):
                        continue
                    if (id(x) in far) != (id(y) in far):
                        far |= {id(x), id(y)}
                        grew = True
            want = sorted(q for g in isl if id(g) in far for q in g)
            got = sorted(q for g in beyond[id(b_)] for q in g)
            tot += 1
            bad += want != got
    print(f"   {tot} hops, {bad} differ")

    print("3. _dc_per_ohm vs the derivative of the DC observers in a hop's series resistance")
    R = object.__new__(PhysRouter)
    I, bud_loss, bud_drop, P0, dv0 = [1.5, 2.5], 0.05, 0.1, [0.02, 0.07], [0.04, 0.13]
    R.dc_inj = [{"U1.1": I[0]}, {"U1.1": I[1]}]
    R.H_corners = [0, 1]
    R.dcp = SimpleNamespace(feeds={"VOUT": dict(kind="reg", out=["U9.1"])},
                            loads=[dict(ref="U1", rail="VOUT", sup=["U1.1"])])
    obs = lambda r: [dict(loss=((P0[c] + I[c] ** 2 * r) / bud_loss, P0[c] + I[c] ** 2 * r, bud_loss),
                          drops=[("U1", "VOUT", (dv0[c] + I[c] * r) / bud_drop, dv0[c] + I[c] * r, bud_drop)])
                     for c in range(2)]
    Hd = lambda r: np.mean([HA.phi(o["loss"][0]) + sum(HA.phi(d[2]) for d in o["drops"]) for o in obs(r)])
    R.dc_obs = obs(0.0)
    g, Imax = R._dc_per_ohm("VOUT", ["U1.1"])
    print(f"   dH/dR: code {g:.4f}  FD {(Hd(1e-7) - Hd(-1e-7)) / 2e-7:.4f}   I_max {Imax}")


if __name__ == "__main__":
    main()
