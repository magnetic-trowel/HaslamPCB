# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.em.cprice.CapPrices.predict counts a wide track's capacitance once per raster row.

predict() adds C'(w) phi_other pitch over every empty cell the hop paints. C' is the capacitance per length of the
whole track, so the sum is right for the one-cell chain of a track narrower than 3 pitches, and w / pitch times too
large for a wider one (painted w / pitch cells across). Shown: an 8 mm victim hop 0.5 mm beside a 1 mm aggressor
(0.2 mm over a plane, pitch 0.25): predicted against the re-solved change of C_m, and the prediction divided by the
rows across (pitch / wq), which is what the search itself pays (cost() is per mm of path).
"""
from haslam.em import cprice as CP
from haslam.em import static as ST
from haslam.em.mesh import Layer, Mesh


def setup(h=0.2, er=4.5, pitch=0.25):
    m = Mesh.over(0, 0, 20, 12, pitch, [Layer("F", h, 0.035, 1), Layer("B", 0, 0.035, 1)])
    m.rect(1, "GND", 0, 0, 20, 12)
    m.rect(0, "A", 3, 5.5, 17, 6.5)
    m.rect(0, "V", 18, 1, 19, 2)
    es = ST.Electrostatic(m, ST.Stack([0.0, h * 1e-3], [er]), [h * 1e-3, 0.0])
    cp = CP.CapPrices.bare([dict(obs="k", src="s", a="A", n="V", bound=1e-3, R=3e4, Cc=5e-12, V0=5.0)],
                           {"s": [{"V_V": 5.0, "t_v_s": 1e-9}]}, es, ["F", "B"], tol=1e-7)
    F = CP.Fields(m)
    cp._drive(es, F, ["A", "V"])
    cp._pairs(F)
    return cp, F


if __name__ == "__main__":
    cp, F = setup()
    key = ("k", "A", "V")
    print("   w   predicted    solved   ratio   predicted x pitch / wq   ratio   (fF)")
    for w in (0.25, 0.5, 0.75, 1.0, 1.5, 2.0):
        y = 6.5 + 0.5 + w / 2
        G, r = cp.after_hop(F, "V", [("F", (6.0, y), (14.0, y))], [], w, 0.6, ["F", "B"])
        p, s = r[key]
        fx = p * F.pitch / cp.wq(w, F.pitch)
        print(f"{w:5.2f} {p * 1e15:10.3f} {s * 1e15:9.3f} {p / s:7.3f} {fx * 1e15:16.3f} {fx / s:15.3f}")
