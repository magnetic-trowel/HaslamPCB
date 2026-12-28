#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""What the evaluator's corners say of parts nobody identified, against a large Monte Carlo of the parts they could be.

    PYTHONPATH=haslam/src python tools/parts/generic_corners.py [--seeds 60] [--draws 40000] [--ks 1,2,5,20]

k FETs known by voltage, current and body, all of one text or each of its own, enter a harm by their on-resistance and output capacitance.
Truth: every text is one record drawn by its weight, every piece of it off by the makers' own typical-to-maximum spread. Printed over the seeds, median (5 % .. 95 %):
    robust   the mean of the worst fifth of the points (harm.robust) over the mean of the true worst fifth
    worst    the largest point over the true 95 % point, and the share of parts that do more harm than it
for `ends` (every parameter its own draw and at its own end in the vertices, the rule for stated tolerances) and `parts` (beliefs.Parts).
`holds`: of a temperature-like limit with an unknown ambient and cooling, the share of possible parts said to keep it against the true one."""
import argparse
from dataclasses import replace
import math
import sys

import numpy as np

sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parent))
import _haslam  # noqa: E402,F401
from haslam.excite import harm as HA  # noqa: E402
from haslam.excite.beliefs import Param, Parts, Unknown, corners  # noqa: E402
from haslam.parts import generic, generic_joint  # noqa: E402

NAMES = (('R_on_ohm', 'rds_on_mohm', 1e-3), ('C_sw_F', 'coss_pF', 1e-12))
HARMS = dict(sum=lambda u: u.sum(-1), price=lambda u: HA_phi(.7 * u.mean(-1)), hottest=lambda u: u.max(-1), parallel=lambda u: 1 / (1 / u).mean(-1))


def HA_phi(u):
    return np.where(u <= 1, u, u + 4 * (np.maximum(u, 1) - 1) ** 2)


def fets():
    """[(population, {quantity: Estimate})] of N-channel FETs by voltage, current and body."""
    out = []
    for v in (30, 40, 60):
        for i, a in ((5, 9), (10, 30), (20, 30), (40, 30)):
            known = dict(vds_max_V=v, id_A=i, area_mm2=a)
            pop = generic_joint.draws('mosfet', known, tuple(q for _, q, _ in NAMES), 'N-channel')
            est = {q: generic.estimate('mosfet', q, known, 'N-channel') for _, q, _ in NAMES}
            if pop and all(est.values()):
                out.append((pop, est))
    return out


def params(known, k, one):
    out = []
    for i in range(k):
        pop, est = known[0 if one else (3 * i + 1) % len(known)]
        text = 'FET' if one else f'FET {i}'
        out += [Param(f'c{i}', n, est[q].typ * s, est[q].low * s, est[q].high * s, '', 'prior', '', Unknown(pop, q, s, text, f'Q{i}')) for n, q, s in NAMES]
    return out


def truth(ps, k, one, draws, rng):
    """(draws, k, 2) values."""
    out = np.empty((draws, k, 2))
    for i in range(k):
        pop = ps[2 * i].unknown.population.complete()
        if i == 0 or not one:
            row = rng.choice(len(pop.weights), draws, p=pop.weights)
        unit = np.nan_to_num(pop.unit)
        out[:, i] = pop.vectors[row] * [s for *_, s in NAMES] * np.exp(unit * rng.uniform(-1, 1, (draws, 2)))
    return out


def study(known, k, one, share, harm, seeds, draws, rng):
    ps = params(known, k, one)
    typ = np.array([p.typ for p in ps]).reshape(k, 2)
    H = lambda V: harm((V / typ) @ [share, 1 - share])
    at = lambda pts: H(np.array([[p[x.subject, x.name] for x in ps] for p in pts]).reshape(len(pts), k, 2))
    t = H(truth(ps, k, one, draws, rng))
    cvar, q95 = np.sort(t)[-math.ceil(HA.WORST_SHARE * draws):].mean(), np.quantile(t, .95)
    score = lambda pt: float(at([pt])[0])
    known_ps = [replace(p, unknown=None) for p in ps]
    row = {}
    for name in ('ends', 'parts'):
        got = [at(corners(known_ps if name == 'ends' else ps, seed=s, score=score)) for s in range(seeds)]
        r, w = np.array([HA.robust(list(g))[0] for g in got]) / cvar, np.array([g.max() for g in got])
        row[name] = np.quantile(r, (.5, .05, .95)), np.quantile(w / q95, (.5, .05, .95)), float((t > np.median(w)).mean())
    return row


def holds(known, seeds, rng, n=16):
    """[(said, true)] shares of the possible parts that keep T_amb + theta W <= limit with the ambient and cooling typical."""
    out = []
    for s in range(seeds):
        ps = params(known[s % len(known):], 1, True)
        amb, th = Param('heat', 'T_amb_C', 25, 25, 50, '', 'prior', ''), Param('heat', 'theta', 60, 40, 90, '', 'prior', '')
        W = lambda pt: pt['c0', 'R_on_ohm'] / ps[0].typ * .5 + pt['c0', 'C_sw_F'] / ps[1].typ * .3
        parts = Parts(ps, n, s, W)
        a, b = corners(ps, n, s, parts=parts), corners([amb, th], n, s + 2)
        lim = rng.uniform(75, 140)
        u = [(y['heat', 'T_amb_C'] + y['heat', 'theta'] * W(x)) / lim for x, y in zip(a, b)]
        pop = ps[0].unknown.population.complete()
        w = pop.vectors * [z for *_, z in NAMES] / [p.typ for p in ps] @ [.5, .3]
        said = parts.holds(u)
        out.append((said and said['holds'], float(pop.weights[25 + 60 * w <= lim].sum()), max(u) > 1))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--seeds', type=int, default=60)
    ap.add_argument('--draws', type=int, default=40000)
    ap.add_argument('--ks', default='1,2,5,20')
    a = ap.parse_args()
    known, rng = fets(), np.random.default_rng(1)
    f = lambda q: f'{q[0]:.2f} ({q[1]:.2f} .. {q[2]:.2f})'
    for name, harm in HARMS.items():
        for share in (1., .5):
            for one in (False, True):
                for k in map(int, a.ks.split(',')):
                    if one and k == 1:
                        continue
                    row = study(known, k, one, share, harm, a.seeds, a.draws, rng)
                    print(f"{name:9s} R {share:g}, {'one text  ' if one else 'own texts '} k={k:<3d}" + ' | '.join(
                        f'{n}: robust {f(r)}, worst {f(w)}, beyond {p:.1%}' for n, (r, w, p) in row.items()), flush=True)
    got = [x for x in holds(known, 10 * a.seeds, rng) if x[2]]
    said = np.array([x[:2] for x in got if x[0] is not None])
    unsaid = np.array([x[1] for x in got if x[0] is None])
    if len(said):
        err = np.abs(said[:, 0] - said[:, 1])
        print(f'holds: said in {len(said)} of {len(got)} cases with a violation; error of the share median {np.median(err):.2f}, 90 % {np.quantile(err, .9):.2f}; '
              f'said none holds where some do {np.mean((said[:, 0] == 0) & (said[:, 1] > .05)):.1%}')
    if len(unsaid):
        print(f'       true share where nothing is said: median {np.median(unsaid):.2f}, {np.min(unsaid):.2f} .. {np.max(unsaid):.2f}')


if __name__ == '__main__':
    main()
