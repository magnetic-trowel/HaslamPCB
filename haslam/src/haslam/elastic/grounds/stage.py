# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage modules and ground (SPEC `stage`; installed by itself whenever the design holds a stage module).

A converter's power stage (haslam.elastic.stages) brings its own power ground: copper on the stage's layer and its own
vias into the return layer. It joins the rest of ground at those vias and at its ground port only. Hooks:

  ground_keep     each stage's keep areas (the return layer under every hot loop it holds) at the module's current
                  pose: other nets may not enter (plan); they ride with the body because they are rebuilt from its pose
                  at every plan (ground_update);
  ground_served   a stage's real ground pads are 'skip': its copper and vias serve them (io.load already leaves them
                  out of the net's pins; this keeps a scheme that walks pads from giving them a stub).

Other schemes leave stages alone: io.add_ground_slots skips module bodies (no part-attached via on a stage pad),
grounds/local.py skips commutation cells held by a stage.
"""
from __future__ import annotations


class Stage:
    name = "stage"

    def __init__(self, design, value, opts):
        self.n = 0

    def setup(self, design):
        from ..stages import stage_bodies
        bs = stage_bodies(design)
        self.n = len(bs)
        return dict(stages=[design.bodies[i].name for i in bs],
                    keep_areas=sum(len(getattr(design.bodies[i], "keep_areas", ()) or ()) for i in bs))

    def keep(self, design):
        from ..stages import keep_board
        return [(L, g) for L, g, _nets in keep_board(design)]

    def served(self, design, bi, pi):
        b = design.bodies[bi]
        if getattr(b, "stage", None) is None:
            return None
        return "skip" if pi in (getattr(b, "port_closed", None) or ()) else None

    def report(self, design):
        from ..stages import report
        return dict(stages=report(design))


def make(design, name, value, opts):
    return Stage(design, value, opts)
