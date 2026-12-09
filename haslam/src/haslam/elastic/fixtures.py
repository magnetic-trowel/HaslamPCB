# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic designs for tests: no KiCad, no board file. `toy()` is the shared fixture of the package's tests."""
from __future__ import annotations

import math
import random

from shapely.geometry import Point, box

from .model import ALL, Body, Design, NetSpec, PadShape


def _two_pad(name, w=1.6, h=0.8):
    pw = 0.5
    pads = [PadShape(name, "1", "", box(-w / 2, -h / 2, -w / 2 + pw, h / 2), ("F.Cu",)),
            PadShape(name, "2", "", box(w / 2 - pw, -h / 2, w / 2, h / 2), ("F.Cu",))]
    return Body(name, (name,), pads, box(-w / 2 - 0.25, -h / 2 - 0.25, w / 2 + 0.25, h / 2 + 0.25),
                part_poses={name: (0.0, 0.0, 0.0, "F")})


def _ic(name, n_side=4, pitch=1.27, span=5.4):
    pads = []
    k = 1
    y0 = -(n_side - 1) * pitch / 2
    for i in range(n_side):
        y = y0 + i * pitch
        pads.append(PadShape(name, str(k), "", box(-span / 2 - 0.75, y - 0.3, -span / 2 + 0.75, y + 0.3), ("F.Cu",)))
        k += 1
    for i in range(n_side):
        y = -y0 - i * pitch
        pads.append(PadShape(name, str(k), "", box(span / 2 - 0.75, y - 0.3, span / 2 + 0.75, y + 0.3), ("F.Cu",)))
        k += 1
    hh = n_side * pitch / 2 + 0.5
    return Body(name, (name,), pads, box(-span / 2 - 1.0, -hh, span / 2 + 1.0, hh), part_poses={name: (0.0, 0.0, 0.0, "F")})


def _header(name, n=4, pitch=2.54):
    pads = [PadShape(name, str(i + 1), "", Point(i * pitch - (n - 1) * pitch / 2, 0).buffer(0.85, 8), (ALL,), drill=1.0)
            for i in range(n)]
    hw = n * pitch / 2 + 0.3
    return Body(name, (name,), pads, box(-hw, -1.6, hw, 1.6), part_poses={name: (0.0, 0.0, 0.0, "F")}, both_sides=True)


def toy(n_passives=10, n_ics=2, seed=0, layers=("F.Cu", "B.Cu"), plane=False, wide=True, fill=0.3):
    """A small random design: ICs, two-pad parts, one through-hole header fixed on the left edge.

    Every pad gets a net; nets have 2-4 pins; one net is wide (1.0 mm) when `wide`; with `plane`, net GND is a pour
    on the last layer and takes one pad of about a third of the parts. Movable bodies start stacked at the board
    centre (relax.seed spreads them). `fill`: sum of body outline areas over board area."""
    rng = random.Random(seed)
    bodies = [_header("J1")]
    bodies += [_ic(f"U{i + 1}", n_side=rng.choice([4, 4, 7])) for i in range(n_ics)]
    bodies += [_two_pad(f"{rng.choice('RC')}{i + 1}") for i in range(n_passives)]
    area = sum(b.outline.area for b in bodies)
    side = math.sqrt(area / fill)
    W, H = round(side * 1.25, 1), round(side / 1.25, 1)
    outline = box(0, 0, W, H)
    bodies[0].fixed = True
    bodies[0].x, bodies[0].y, bodies[0].theta = 2.2, H / 2, 90.0
    for b in bodies[1:]:
        b.x, b.y = W / 2, H / 2
    slots = [(bi, pi) for bi, b in enumerate(bodies) for pi in range(len(b.pads))]
    rng.shuffle(slots)
    nets = {}
    if plane:
        gnd = NetSpec("GND", 0.25, 0.2, 0.2, tension=0.2, plane=True)
        seen = set()
        for s in list(slots):
            if s[0] not in seen and rng.random() < 0.35:
                seen.add(s[0])
                gnd.pins.append(s)
                slots.remove(s)
        nets["GND"] = gnd
    k = 0
    while slots:
        n = min(len(slots), rng.choice([2, 2, 2, 3, 4]))
        pins, used = [], set()
        for s in list(slots):
            if s[0] not in used:      # one pad per body on a net
                pins.append(s)
                used.add(s[0])
                slots.remove(s)
                if len(pins) == n:
                    break
        if len(pins) < 2:
            break
        k += 1
        w = 1.0 if (wide and k == 1) else 0.2
        nets[f"N{k}"] = NetSpec(f"N{k}", w, 0.2, 0.2, tension=3.0 if k == 2 else 1.0, pins=pins,
                                current=2.0 if w > 0.5 else 0.0)
    for n in nets.values():
        for bi, pi in n.pins:
            bodies[bi].pads[pi].net = n.name
    return Design(bodies=bodies, nets=nets, outline=outline, layers=list(layers),
                  plane_layers={layers[-1]: "GND"} if plane else {}, edge_clearance=0.3, min_clearance=0.2,
                  min_width=0.2)
