# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A synthetic 4-layer window: a trace on top over GND (L2), a power pour (L3), GND (L4), GND stitched every 2 mm.

    mksyn4.py LENGTH WIDTH PITCH F OUT.pkl"""
import pickle, sys, numpy as np
from haslam.em.mesh import Mesh, Layer, Network
L, W, p = float(sys.argv[1]), float(sys.argv[2]), float(sys.argv[3])
m = Mesh.over(0, -W/2, L, W/2, p, [Layer("T", 1.4, 0.035, 2), Layer("G1", 1.2, 0.035, 2), Layer("P", 0.2, 0.035, 2),
                                   Layer("G2", 0, 0.035, 2)])
m.rect(1, "GND", 0, -W/2, L, W/2)
m.rect(2, "PWR", 0, -W/2, L, W/2)
m.rect(3, "GND", 0, -W/2, L, W/2)
m.rect(0, "S", 1, -0.25, L-1, 0.25)
for x in np.arange(2, L - 1, 2.0):
    for y in np.arange(-W/2 + 1, W/2 - 0.5, 2.0):
        if abs(y) > 1:
            m.via(x, y, (1, 3), "GND")
X, Y = m.centres()
near = (X < 1.25) & (X > 1) & (abs(Y) < 0.25)
far = (X > L-1.25) & (X < L-1) & (abs(Y) < 0.25)
for name, layer, mask in (("s", 0, near), ("g", 1, near), ("se", 0, far), ("ge", 1, far)):
    m.terminal(name, layer, mask=mask)
m.part("se", "ge", R=0.01, L=0.5e-9)
net = Network(m)
pickle.dump(dict(cell="syn4", pitch=p, win=None, f=float(sys.argv[4]), inj={"s": 1.0, "g": -1.0}, leak=0.05, net=net,
                 nonzf_L=np.array([0.5e-9]), I=None, iters=None, t_factor=None, seconds=0.0), open(sys.argv[5], "wb"))
print(net.stats())
