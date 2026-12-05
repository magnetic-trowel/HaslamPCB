# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Suspect (two statements in the repo disagree; KiCad was not run): the courtyard deflation of the exact check.

`haslam.board.transform.courtyard` says KiCad's DRC tests courtyards deflated by a fixed 5 um
(FOOTPRINT::BuildCourtyardCaches, "measured on pcbnew 10 with board max_error 0.005 and 0.01") and
exports KICAD_COURTYARD_DEFLATE = 0.005. `ExactModel.__init__` deflates by the board's own max_error
(`self.deflate = P.max_error + cy_shrink`; legalize.py's module docstring: "deflated by max_error, as KiCad
does"). The two agree only at the default max_error of 0.005 mm.

Prints, for two 0-degree parts whose courtyards overlap by a given depth, what the model reports at
several board max_error values against the fixed 5 um rule. If the transform docstring is right, a board
with max_error 0.02 passes overlaps up to 0.04 mm that KiCad reports, and a board with max_error 0.001
reports touching-to-0.008 mm overlaps that KiCad passes.

Run from the repo root: PYTHONPATH=haslam/src python tools/research/math-audit-2612/nc_exact_courtyard_deflate.py
"""
from pathlib import Path

from haslam.board import transform
from haslam.board.kicad_file import load
from haslam.place import exact
from haslam.place.problem import Problem
from haslam.place.state import State

FIXTURE = Path(__file__).resolve().parents[3] / "haslam" / "tests" / "data" / "board" / "fixture.kicad_pcb"


def reported(max_error, depth):
    P = Problem.build(load(FIXTURE))
    st = State(P)
    P.max_error = max_error
    E = exact.ExactModel(P, st)
    a, b = 0, 1            # U1, U2: same footprint, front
    fa, fb = P.parts[a].fp, P.parts[b].fp
    ca = transform.courtyard(fa, 0, 0, 0.0, "F")[0].bounds
    cb = transform.courtyard(fb, 0, 0, 0.0, "F")[0].bounds
    dx = ca[2] - cb[0] - depth                     # b's courtyard enters a's by `depth` along x
    A, Bs = E._shapes(a, (0, 0, 0.0, "F")), E._shapes(b, (dx, 0, 0.0, "F"))
    out = []
    E._pair(a, A, b, Bs, lambda kind, idx, detail="": out.append(kind))
    model = "courtyards_overlap" in out
    ka = transform.courtyard(fa, 0, 0, 0.0, "F", deflate=transform.KICAD_COURTYARD_DEFLATE)
    kb = transform.courtyard(fb, dx, 0, 0.0, "F", deflate=transform.KICAD_COURTYARD_DEFLATE)
    fixed = any(p.intersection(q).area > exact.AREA_EPS for p in ka for q in kb)
    return model, fixed


if __name__ == "__main__":
    print("max_error  overlap depth  ExactModel reports  fixed 5 um deflation reports")
    for me in (0.005, 0.01, 0.02, 0.001):
        for depth in (0.004, 0.008, 0.015, 0.03, 0.05):
            m, k = reported(me, depth)
            print(f"  {me:5.3f}      {depth:5.3f} mm        {str(m):5s}              {str(k):5s}" + ("   <- differ" if m != k else ""))
