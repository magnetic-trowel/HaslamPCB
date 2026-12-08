# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""EXPERIMENTAL, opt-in (SPEC `sheet[=EVERY]`): the conducting-sheet ground model (haslam.elastic.ground) as a price.

At the start of every EVERY-th plan (default 1) the previous plan is solved as a conducting sheet (ground.solve) and
its price field and keep-outs replace the last ones (`ground_field`, `ground_keep`). The model's islands agree with
KiCad's, but the field's scale (ground.BASE_*, K_*) is a first guess: uncalibrated, so this is not part of 'auto'.
"""
from __future__ import annotations


class Sheet:
    name = "sheet"

    def __init__(self, design, value, opts):
        self.every = max(1, int(float(value))) if value else 1
        self.state, self.n = None, 0

    def setup(self, design):
        return dict(every=self.every)

    def update(self, design, prev):
        self.n += 1
        if prev is None or (self.n - 1) % self.every:
            return
        from .. import ground
        try:
            self.state = ground.solve(design, prev)
        except Exception as e:      # noqa: BLE001 - a price, never a failure
            self.error = f"{type(e).__name__}: {e}"

    def field(self, layer, xs, ys):
        return None if self.state is None or not self.state.fills else self.state.field(layer, xs, ys)

    def keep(self, design):
        return [] if self.state is None else list(self.state.keep)

    def report(self, design):
        if self.state is None:
            return dict(solved=False, error=getattr(self, "error", None))
        r = self.state.report()
        return dict(islands=r["islands"]["count"], breaks=r["breaks"]["count"], bridges=r["bridges"]["count"])


def make(design, name, value, opts):
    return Sheet(design, value, opts)
