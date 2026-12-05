# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""PhysRouter._cut_costs (haslam.em.pnr) against exact solves of a cut return pour.

The board of tools/research/physics/em_t1_check.py main_cut: an aggressor trace on F in a ground pour (0.4 mm gap)
over a ground plane; a cutter crosses the F pour at x = 15 from y0 to y1. Exact: the loop's dL from two solves.
The calibration the router states: dL = C(h) X^2, X the pour current crossing the cut, C = 1.92 nH (h/mm)^0.65.
The router's cost of the same cut: the sum over its y-steps of cy (one pattern, weight 1, lam 1).

_cut_costs windows the crossing current over 2 n0 + 1 cells along the cut on the layer's whole sheet current, which
includes the trace's own +1 A: within n0 cells of the trace the window sum takes the trace's sign, the product
with the pour's (opposite) return goes negative and is clamped to 0. Shown also: the same sum with the window
restricted to the pour's cells (the proposed fix).

Run: PYTHONPATH=haslam/src python tools/research/math-audit-2612/nc_pnr_cut_costs.py
"""
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "physics"))
import em_t1_check as C  # noqa: E402
from haslam.em import solve as ES  # noqa: E402
from haslam.em import t1 as T1  # noqa: E402
from haslam.em.pnr import PhysRouter  # noqa: E402

INF = float("inf")


def main(pitch=0.2, h=0.2):
    m0 = C.board_cut(pitch, h=h)
    v, info = ES.potentials(m0, {"as": 1.0, "ag": -1.0}, INF)
    L0 = (v["as"] - v["ag"]).imag
    R = object.__new__(PhysRouter)
    R.mesh, R.ref_ids = m0, {m0.nets.index("GND")}
    key = ("s", "loop")
    R.K = {key: R._sheet_currents(info["net"], info["I"])}
    R.wts = {(key, key): 1.0}
    sel = np.ix_(np.arange(m0.ny), np.arange(m0.nx))
    cx, cy = R._cut_costs(0, "CUTTER", {}, sel, (m0.ny, m0.nx))
    # the same with the window over the pour's own current only
    pour = np.isin(m0.lab[0], list(R.ref_ids))
    hh = T1.references(m0, 0, R.ref_ids)[3]
    Cc = R.CUT_C * np.power(np.where(np.isfinite(hh), hh, 1.6), R.CUT_B)
    n0 = max(1, int(round(max(1.0, 1.3 * float(np.median(hh[np.isfinite(hh)]))) / pitch)))
    Kx = np.where(pour, R.K[key][0][0], 0.0)
    cy_fix = np.where(pour, np.maximum(Cc * Kx * ndimage.uniform_filter1d(Kx, 2 * n0 + 1, axis=0) * (2 * n0 + 1), 0.0), 0.0)
    X, Y = m0.centres()
    print(f"h = {h} mm, window {2 * n0 + 1} cells; C(h) = {R.CUT_C * h ** R.CUT_B * 1e9:.3f} nH/A^2")
    print("   cut x = 15, y0..y1     dL exact   C X^2    router sum cy   with the window on the pour only   (pH)")
    for cut in ((15.0, 10.7, 12.0), (15.0, 10.7, 14.0), (15.0, 10.7, 18.0), (15.0, 12.0, 26.0), (15.0, 2.0, 9.3)):
        m = C.board_cut(pitch, cut, h=h)
        vv, _ = ES.potentials(m, {"as": 1.0, "ag": -1.0}, INF)
        dL = (vv["as"] - vv["ag"]).imag - L0
        col = int(np.argmin(abs(X[0] - cut[0])))
        rows = np.nonzero((Y[:, 0] > cut[1]) & (Y[:, 0] < cut[2]))[0]
        Xc = R.K[key][0][0][rows, col].sum()
        print(f"   {cut[1]:5.1f}..{cut[2]:5.1f}      {dL * 1e12:9.2f} {R.CUT_C * h ** R.CUT_B * Xc ** 2 * 1e12:8.2f} "
              f"{cy[rows, col].sum() * 1e12:12.2f} {cy_fix[rows, col].sum() * 1e12:18.2f}")


if __name__ == "__main__":
    main()
    main(h=1.5)
