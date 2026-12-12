# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Part-attached ground vias (SPEC `vias[=auto|all|plane]`): one mechanism, io.add_ground_slots.

Each surface-mount pad of a pour net that needs a way to another layer gets a via slot on its own body: a via
(Copper on every layer) and a strap from the pad, in the body's local frame, so the via moves and turns with the part
and other parts keep their courtyards off it (the outline grows). An exposed pad takes its via inside unless the power policy sets via_in_pad false
or prices it; a pin within
reach of a same-net pin's via shares it through its own strap. io.write writes them as a real via and tracks.

Which pads (the value): 'plane' (the default when a `plane` scheme is in the SPEC: every such pad off the plane
layer), 'all' (every such pad), 'auto' (the default otherwise: pads off their net's pour, and the ground pads of
ICs and of the brief's decoupling and hot-loop capacitors).

Served rule (`ground_served`): a pad with a slot counts as served (no stub, no band) only while its via lands
inside its net's pour on a layer the pad is not on; elsewhere (a partial pour: bme280-array pours a quarter of
B.Cu) the pad joins its net like any other pin. A pad sharing a via follows the same rule through that via.
"""
from __future__ import annotations

import shapely
from shapely.geometry import Point

from .. import io as iomod


class Vias:
    name = "vias"

    def __init__(self, design, value, opts):
        names = {t[0] for t in getattr(design, "ground_terms", ())}
        self.mode = value or ("plane" if "plane" in names else "auto")
        self.opts = opts
        self.by_pad = {}             # (body, pad) -> slot
        self.areas = {}              # (net, layer) -> prepared pour union

    def setup(self, design):
        from . import plane_layer
        mode, skip = self.mode, ()
        if mode == "plane":
            skip, mode = (plane_layer(design),), "all"
        before = len(getattr(design, "ground_slots", None) or [])
        slots = iomod.add_ground_slots(design, mode, skip_layers=skip)
        for s in slots:
            self.by_pad[(s["body"], s["pad"])] = s
            for pi, _w in s.get("shares") or []:
                self.by_pad[(s["body"], pi)] = s
        for n, L, g in getattr(design, "pours", None) or []:
            self.areas.setdefault((n, L), []).append(g)
        for k, gs in self.areas.items():
            u = shapely.union_all(gs)
            shapely.prepare(u)
            self.areas[k] = u
        return dict(mode=self.mode, skip_layers=list(skip), slots=len(slots) - before,
                    shared=sum(len(s.get("shares") or []) for s in slots),
                    pads=len(self.by_pad))

    def served(self, design, bi, pi):
        s = self.by_pad.get((bi, pi))
        if s is None:
            return None
        b = design.bodies[bi]
        pad = b.pads[pi]
        (vx, vy), = b.to_board([s["via"]])
        on = set(design.pad_layers(b, pad))
        pt = Point(float(vx), float(vy))
        for L in design.layers:
            if L in on:
                continue
            a = self.areas.get((pad.net, L))
            if a is not None and a.contains(pt):
                return "served"
        return None           # the via lands off the pour: the pad joins like any pin

    def report(self, design):
        n = sum(1 for (bi, pi) in self.by_pad if self.served(design, bi, pi) == "served")
        return dict(mode=self.mode, pads_with_via=len(self.by_pad), served_now=n)


def make(design, name, value, opts):
    return Vias(design, value, opts)
