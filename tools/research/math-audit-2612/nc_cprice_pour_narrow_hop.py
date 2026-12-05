# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.em.cprice.CapPrices.after_hop paints nothing for a narrow hop laid over another net's pour.

The module prices a hop over a pour by the charge of the cells it takes ((wq + clearance) Sig per mm in cost()), and
after_hop is meant to paint the hop and clear the refill's band. A track narrower than 3 pitches is painted with
Mesh.paint_line, which never takes a cell another net owns, so over a pour no cell changes: the predicted and the
"solved" change of C_m are both 0, the fields the next hops are priced on do not hold the copper, and the log reads
"predicted +0.000, solved +0.000". Shown: an 8 mm victim hop (w 0.25, pitch 0.25) through a ground pour beside the
aggressor: what the search paid, what after_hop reports, and a fresh solve of the raster as the refill leaves it
(the row's cells the victim's, the pour's cells within the clearance cleared).
"""
import copy

from haslam.em import cprice as CP
from haslam.em import static as ST
from haslam.em.mesh import Layer, Mesh

if __name__ == "__main__":
    h, er, pitch = 0.2, 4.5, 0.25
    m = Mesh.over(0, 0, 20, 12, pitch, [Layer("F", h, 0.035, 1), Layer("B", 0, 0.035, 1)])
    m.rect(1, "GND", 0, 0, 20, 12)
    m.rect(0, "A", 3, 5.5, 17, 6.5)
    m.rect(0, "GND", 2, 7.25, 18, 11)
    m.rect(0, "V", 18.5, 1, 19.5, 2)
    es = ST.Electrostatic(m, ST.Stack([0.0, h * 1e-3], [er]), [h * 1e-3, 0.0])
    cp = CP.CapPrices.bare([dict(obs="k", src="s", a="A", n="V", bound=1e-3, R=3e4, Cc=5e-12, V0=5.0)],
                           {"s": [{"V_V": 5.0, "t_v_s": 1e-9}]}, es, ["F", "B"], tol=1e-7)
    cp.pours = {"GND"}
    F = CP.Fields(m)
    cp._drive(es, F, ["A", "V"])
    cp._pairs(F)
    cp.set_weights(F, [0], lambda u: 1.0)
    key = ("k", "A", "V")
    kV, kG = F.nets.index("V"), F.nets.index("GND")
    for y in (7.375, 7.625, 8.125):
        G, r = cp.after_hop(F, "V", [("F", (6.0, y), (14.0, y))], [], 0.25, 0.6, ["F", "B"])
        p, s = r[key]
        j, i0 = m.cell(6.0, y)
        i1 = m.cell(14.0, y)[1]
        paid = float(cp.cost(F, "V", 0.25, 0, (slice(None), slice(None)))[j, i0:i1 + 1].sum()) * pitch / F.W[key]
        mm = copy.copy(m)
        mm.lab = F.lab.copy()
        blk = mm.lab[0, j - 1:j + 2, i0 - 1:i1 + 2]
        blk[blk == kG] = -1
        mm.lab[0, j, i0:i1 + 1] = kV
        T = CP.Fields(mm, mm.lab, list(F.nets))
        cp._drive(es, T, ["A", "V"])
        cp._pairs(T)
        print(f"hop at y {y} ({y - 7.25:.3f} mm inside the pour): search paid {paid * 1e15:.3f} fF; after_hop predicted "
              f"{p * 1e15:.3f}, solved {s * 1e15:.3f}, cells painted {int(((G.lab == kV) & (F.lab != kV)).sum())}; "
              f"fresh solve of the refilled raster {(T.Cm[key] - F.Cm[key]) * 1e15:.3f} fF")
