# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bug (latent, fixed: the model now holds the silk clearance in its reach, so both columns print 0): ExactModel's neighbour envelope leaves out the silkscreen clearance.

`ExactModel.reach` (exact.py, __init__) is the largest of the copper, edge, hole, pad-local, mask and
feedback distances + 0.05 mm; `silk_findings` finds the other parts through `neighbours(A["env"])` and then
tests `distance < silk_clearance`. Two parts whose boxes are more than reach_i + reach_j apart are never
paired, so a silk gap between that and the board's silk_clearance is not reported.

With the fixture's rules (reach 0.35 mm, so pairs up to 0.7 mm between boxes) the miss needs a
silk_clearance above ~0.7 mm; KiCad's default is 0 and boards use 0-0.2 mm, where 2 x reach always covers
it. Prints, per silk_clearance, the poses where the silk is closer than the rule and the model is silent.

Run from the repo root: PYTHONPATH=haslam/src python tools/research/math-audit-2612/nc_exact_silk_reach.py
"""
from pathlib import Path

import numpy as np

from haslam.board.kicad_file import load
from haslam.place import exact
from haslam.place.problem import Problem
from haslam.place.state import State

FIXTURE = Path(__file__).resolve().parents[3] / "haslam" / "tests" / "data" / "board" / "fixture.kicad_pcb"


def sweep(clr, widen=False):
    B = load(FIXTURE)
    P = Problem.build(B)
    st = State(P)
    P.severity = dict(P.severity or {}, silk_overlap="error", silk_over_copper="error")
    B.rules.silk_clearance = clr
    E = exact.ExactModel(P, st)
    if widen:       # the proposed fix: the silk clearance is one of the distances the envelope must reach
        E.reach = max(E.reach, E.silk_clr + 0.05)
        E.reach_of = {p.i: max(E.reach, E.net_reach.get(p.i, 0.0) + 0.05) for p in P.parts}
    a, b = 0, 1     # U1, U2: front parts with silk
    for q in P.parts:
        E.sh[q.i] = E._shapes(q.i, (1000 + 50 * q.i, 1000, 0.0, q.side))
        E.env[q.i] = E.sh[q.i]["env"]
    A = E._shapes(a, (0, 0, 0.0, "F"))
    E.sh[a], E.env[a] = A, A["env"]
    sa = E._silk_targets(a, A, 0)["silk"]
    miss, n_true = [], 0
    for dx in np.arange(0, 12, 0.05):
        Bs = E._shapes(b, (float(dx), 0, 0.0, "F"))
        E.sh[b], E.env[b] = Bs, Bs["env"]
        d = sa.distance(E._silk_targets(b, Bs, 0)["silk"])
        true = d < clr - 1e-6
        got = any(v["type"] == "silk_overlap" and b in v["parts"] for v in E.silk_findings(a))
        n_true += true
        if true and not got:
            miss.append(d)
    return E.reach, n_true, miss


if __name__ == "__main__":
    for clr in (0.15, 0.5, 1.0, 3.0):
        reach, n, miss = sweep(clr)
        _, _, fixed = sweep(clr, widen=True)
        rng = f"silk {min(miss):.3f}-{max(miss):.3f} mm apart" if miss else ""
        print(f"silk_clearance {clr:4.2f} mm, reach {reach:.2f} mm: {n:3d} poses inside the rule, "
              f"{len(miss):2d} not reported {rng}; with silk_clearance in the reach: {len(fixed)} not reported")
