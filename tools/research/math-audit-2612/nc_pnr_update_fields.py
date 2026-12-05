# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""PhysRouter._update_fields and _sheet_currents (haslam.em.pnr) against re-solves of the copper.

A trace over a ground plane with an unrouted piece (a field-free short), tools/research/physics/em_t1_check.py's
board_hop. The hop is then laid as copper (a 2 mm dogleg):
1. _update_fields adds the hop's own flux (unit current, with its image return in the plane) to the pattern's
   price fields Px, Py. Shown beside the hop: the field before, after a full re-solve with the hop in copper, and
   after the update. What the update adds (the hop and its image) matches the field beside the existing trace
   (same current, same height): sign and size are right. What it leaves in place is the field of the return
   that the unrouted connection spread in the plane before (the "before" column), which the re-solve removes:
   until the next refresh the price beside a new hop is the re-solved one plus about that stale field.
   The added part itself falls to half the existing trace's field beyond a few h (0.43 against 0.85 pH at 2.1 mm):
   the hop's return is laid as one bar under it, not spread in the plane.
2. Orientation: a leg running +y adds positive Py beside it, a leg running -y negative, as the re-solve.
3. _sheet_currents: the plane's current crossing any x = const line under the trace is -1 A per unit loop
   current, the trace's +1 A (Kirchhoff).

Run: PYTHONPATH=haslam/src python tools/research/math-audit-2612/nc_pnr_update_fields.py
"""
import copy
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "physics"))
import em_t1_check as C  # noqa: E402
from haslam.em import solve as ES  # noqa: E402
from haslam.em import t1 as T1  # noqa: E402
from haslam.em.pnr import PhysRouter  # noqa: E402

INF = float("inf")


def solved(m):
    v, info = ES.potentials(m, {"as": 1.0, "ag": -1.0}, INF)
    gnd = {m.nets.index("GND")}
    cp = T1.cell_potentials(info["sys"], info["x"])
    pr = {l: T1.price(m, info["op"], info["I"], cp, None, l, w=1.0, ref_ids=gnd) for l in (0, 1)}
    return v, info, pr, gnd


def main(pitch=0.2):
    key = ("s", "loop")

    def run(pts, rects):
        m0 = C.board_hop(pitch, None)
        v0, info0, pr0, gnd = solved(m0)
        R = object.__new__(PhysRouter)
        R.spec, R.plain, R.op, R.mesh, R.ref_ids = None, False, info0["op"], m0, gnd
        R.layer_names = [l.name for l in m0.layers]
        R.prices = {key: copy.deepcopy(pr0)}
        R._update_fields(SimpleNamespace(segs=[("F", a, b) for a, b in zip(pts[:-1], pts[1:])]), {key: 1.0})
        m1 = C.board_hop(pitch, rects)
        v1, info1, pr1, _ = solved(m1)
        return m0, pr0[0], pr1[0], R.prices[key][0], R, info1

    m, p0, p1, pu, R, info1 = run([(15.0, 10.0), (20.0, 10.0)], [(15, 9.75, 20, 10.25)])
    c_hop, c_tr = int(17.5 / pitch), int(10.0 / pitch)
    print("straight hop x 15..20 at y = 10; Px (pH per cell step) at x = 17.5, d mm beside the hop's centre line")
    print("     d    before  re-solved   updated | update adds   existing trace's field at x = 10 (re-solved)")
    for d in (0.5, 0.9, 1.5, 2.1, 3.1, 4.1):
        j = int((10.0 + d) / pitch)
        print(f"   {d:3.1f} {p0.Px[j, c_hop] * 1e12:9.3f} {p1.Px[j, c_hop] * 1e12:10.3f} {pu.Px[j, c_hop] * 1e12:9.3f} | "
              f"{(pu.Px - p0.Px)[j, c_hop] * 1e12:11.3f}   {p1.Px[j, c_tr] * 1e12:9.3f}")
    # the update's return is one bar under each hop bar; the plane's true return is spread, K(d) = h / (pi (h^2 + d^2)):
    # read as Phi(track layer) - Phi(plane), the single bar gives half the true far field ((mu0/2pi) ln(1 + h^2/d^2)
    # against (mu0/4pi) ln(1 + 4 h^2/d^2)). The same bars with the return spread over the plane's cells:
    from haslam.em import fields as EF
    h = abs((m.layers[0].z + m.layers[0].t / 2) - (m.layers[1].z + m.layers[1].t / 2))
    j0, bars = int(10.0 / pitch), []
    for i in range(int(15 / pitch), int(20 / pitch)):
        bars.append((0, "x", j0, i, 1.0))
        for dj in range(-60, 61):
            wgt = (np.arctan((dj + 0.5) * pitch / h) - np.arctan((dj - 0.5) * pitch / h)) / np.pi
            bars.append((1, "x", j0 + dj, i, -wgt))
    fl = EF.flux_of_cells(R.op, bars)
    sp = fl[(0, "x")] - fl[(1, "x")]
    print("     d   update adds   with the return spread (proposed)   existing trace's field")
    for d in (0.9, 1.5, 2.1, 3.1, 4.1):
        j = int((10.0 + d) / pitch)
        print(f"   {d:3.1f} {(pu.Px - p0.Px)[j, c_hop] * 1e12:11.3f} {sp[j, c_hop] * 1e12:14.3f} {p1.Px[j, c_tr] * 1e12:32.3f}")
    K = R._sheet_currents(info1["net"], info1["I"])
    for x in (8.0, 17.5, 27.0):
        col = int((x - m.x0) / pitch)
        print(f"   sheet currents crossing x = {x}: trace layer {K[0][0][:, col].sum():+.5f} A, plane "
              f"{K[1][0][:, col].sum():+.5f} A (expect +1, -1)")
    X, Y = m.centres()
    for name, pts, rects in (
            ("dogleg +y", [(15.0, 10.0), (15.0, 12.0), (20.0, 12.0), (20.0, 10.0)],
             [(14.75, 9.75, 15.25, 12.25), (14.75, 11.75, 20.25, 12.25), (19.75, 9.75, 20.25, 12.25)]),
            ("dogleg -y", [(15.0, 10.0), (15.0, 8.0), (20.0, 8.0), (20.0, 10.0)],
             [(14.75, 7.75, 15.25, 10.25), (14.75, 7.75, 20.25, 8.25), (19.75, 7.75, 20.25, 10.25)])):
        m, p0, p1, pu, R, _ = run(pts, rects)
        for what, x in (("first leg", 14.1), ("last leg", 20.9)):
            sel = (abs(X - x) < pitch / 2) & (Y > 5) & (Y < 15) & (abs(Y - 10) > 1)
            print(f"   {name}, Py summed on x = {x} ({what}, 0.9 mm outside it): re-solve change "
                  f"{(p1.Py - p0.Py)[sel].sum() * 1e12:+8.2f} pH, update {(pu.Py - p0.Py)[sel].sum() * 1e12:+8.2f} pH")


if __name__ == "__main__":
    main()
