# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.em.cprice.cprime between two planes: the sum of two microstrip capacitances is not a stripline's.

cprime() adds strip_C_per_mm(w, h) of the nearest copper above and of the nearest below ("capacitances to both sides
add"). Each of those is a whole microstrip: both faces of the strip and both fringes going to one plane. Between two
planes each face goes to its own plane, so the sum counts the fringe twice: 1.3-1.7 x Cohn's exact stripline
C' = 4 eps K(k') / K(k), k = sech(pi w / 4 h). Shown: the closed forms, then a victim hop on the inner layer beside
an aggressor, predicted (after_hop) against the re-solved change of C_m, with two planes (wrong) and with the upper
plane removed (the microstrip case, right). The search cost of such a hop (cost()) carries the same factor.
"""
import math

from scipy.special import ellipk

from haslam.em import cprice as CP
from haslam.em import static as ST
from haslam.em.mesh import Layer, Mesh

C0 = 299792458.0


def setup(h, planes, er=4.5, pitch=0.25):
    m = Mesh.over(0, 0, 20, 12, pitch, [Layer("T", 2 * h, 0.035, 1), Layer("I", h, 0.035, 1), Layer("B", 0, 0.035, 1)])
    m.rect(2, "GND", 0, 0, 20, 12)
    if planes == 2:
        m.rect(0, "GND", 0, 0, 20, 12)
    m.rect(1, "A", 3, 5.5, 17, 6.5)
    m.rect(1, "V", 18, 1, 19, 2)
    es = ST.Electrostatic(m, ST.Stack([0.0, h * 1e-3, 2 * h * 1e-3], [er, er]), [2 * h * 1e-3, h * 1e-3, 0.0])
    cp = CP.CapPrices.bare([dict(obs="k", src="s", a="A", n="V", bound=1e-3, R=3e4, Cc=5e-12, V0=5.0)],
                           {"s": [{"V_V": 5.0, "t_v_s": 1e-9}]}, es, ["T", "I", "B"], tol=1e-7)
    F = CP.Fields(m)
    cp._drive(es, F, ["A", "V"])
    cp._pairs(F)
    return cp, F


if __name__ == "__main__":
    er = 4.5
    for w, h in ((0.25, 0.2), (0.25, 0.5), (1.0, 0.2)):
        two = 2 * float(CP.strip_C_per_mm(w, h, er, False)) * 1e3
        k, kp = 1 / math.cosh(math.pi * w / (4 * h)), math.tanh(math.pi * w / (4 * h))
        cohn = 4 * CP.EPS0 * er * ellipk(kp * kp) / ellipk(k * k)
        print(f"w {w} h {h} each side: 2 x strip_C_per_mm {two * 1e12:.1f} pF/m, stripline (Cohn) {cohn * 1e12:.1f} pF/m, "
              f"ratio {two / cohn:.3f}")
    key = ("k", "A", "V")
    for planes in (2, 1):
        for h in (0.2, 0.5):
            cp, F = setup(h, planes)
            for d in (0.25, 1.0):
                y = 6.5 + d + 0.125
                G, r = cp.after_hop(F, "V", [("I", (6.0, y), (14.0, y))], [], 0.25, 0.6, ["T", "I", "B"])
                p, s = r[key]
                print(f"inner-layer hop, {planes} plane(s), h {h}, gap {d}: predicted {p * 1e15:.3f} fF, solved {s * 1e15:.3f} fF, "
                      f"ratio {p / s:.3f}")
