# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.em.strips wells: Peaceman's r_e = 0.198 P is the equivalent radius of a well that sits ON a grid node.

`Network.well` links a landing to the four surrounding tile nodes with bilinear weights w_k (R_w / w_k each) and
takes R_w = (R_s / 2 pi) ln(0.198 P / r) wherever the point is. Spreading the injection over several nodes makes the
grid's own equivalent radius larger (up to 0.72 P at a cell corner), so the well reads too little resistance between
nodes. With the square lattice's Green function (G(0) - G(1,0) = R_s / 4, G(0) - G(1,1) = R_s / pi, and
G(0) - G(n) -> (R_s / 2 pi) ln(|n| / 0.1985)) the exact well resistance of a weighted landing is

    R_w = (R_s / 2 pi) ln(0.1985 P / r) + R_s sum_{k != l} w_k w_l g_kl,   g = 1/4 (adjacent), 1/pi (diagonal).

Shown: the DC resistance between two landings of radius r on a 12 x 8 mm 1 oz sheet (insulated edges), against the
analytic value (method of images), for the code and for the corrected R_w. Not fixed by the correction: landings wider
than the grid's radius (the floor and the "disk" branch), which read up to 1.21 x.
"""
import math

import numpy as np
from shapely.geometry import box

from haslam.em import strips as ST
from haslam.em.mesh import Layer

T = 0.035
RS = 1 / (ST.SIGMA * T * 1e-3)
W, H = 12.0, 8.0


def analytic(p1, p2, r, N=40):
    m = np.arange(-N, N + 1)
    M, Nn = np.meshgrid(m, m)

    def phi(x, y):
        s = 0.0
        for sx in (1, -1):
            for sy in (1, -1):
                for (px, py), q in ((p1, 1), (p2, -1)):
                    s += np.sum(-q * RS / (4 * math.pi) * np.log((x - 2 * M * W - sx * px) ** 2 + (y - 2 * Nn * H - sy * py) ** 2))
        return s
    return phi(p1[0] + r, p1[1]) - phi(p2[0] - r, p2[1])


def model(p1, p2, r, P, fix):
    net = ST.Network([Layer("B", 0, T)], origin=(0, 0), pitch=P)
    pl = net.plane(box(0, 0, W, H), "B", "gnd", P)
    ij = {n: k for k, n in pl["nodes"].items()}
    a, b = net.node("a"), net.node("b")
    for n, p in ((a, p1), (b, p2)):
        k0 = len(net.lumps)
        net.well(n, *p, "B", "gnd", r=r)
        links = net.lumps[k0:]
        if fix and len(links) <= 4:
            Rw = 1 / sum(1 / q.z(0).real for q in links)
            w = [Rw / q.z(0).real for q in links]
            c = [ij[q.nb] for q in links]
            extra = sum(w[x] * w[y] * (0.25 if abs(c[x][0] - c[y][0]) + abs(c[x][1] - c[y][1]) == 1 else 1 / math.pi)
                        for x in range(len(c)) for y in range(len(c)) if x != y) * RS
            Rn = max(RS / (2 * math.pi) * math.log(0.1985 * P / r) + extra, ST.WELL_FLOOR * RS / (2 * math.pi))
            for q, wk in zip(links, w):
                q.zf = ST._const(Rn / wk)
    S = ST.System(net, np.zeros((net.n_bars, net.n_bars)), 0.0)
    return S.dissipation_R(S.solve(inj={a: 1.0, b: -1.0}))


if __name__ == "__main__":
    print("landings                      r     P    analytic  code (ratio)     corrected (ratio)   [mohm]")
    for name, p1, p2 in (("on nodes at P = 1", (3.5, 4.5), (8.5, 4.5)), ("cell corners", (3.0, 4.0), (9.0, 4.0)),
                         ("general", (3.13, 4.21), (8.87, 3.67))):
        for r in ((0.15,) if name == "general" else (0.15, 0.3)):
            Ra = analytic(p1, p2, r)
            for P in (1.0, 0.5):
                c, f = model(p1, p2, r, P, False), model(p1, p2, r, P, True)
                print(f"{name:18s} {str(p1):12s} {r:4.2f} {P:4.2f}  {Ra * 1e3:7.4f}  {c * 1e3:7.4f} ({c / Ra:5.3f})  "
                      f"{f * 1e3:7.4f} ({f / Ra:5.3f})")
