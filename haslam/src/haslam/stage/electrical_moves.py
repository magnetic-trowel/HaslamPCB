# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional fixed-excitation screens. Deltas are proposed minus present.

No screen authorizes an edit. Refill, check connectivity and solve the actual
candidate before accepting it. Rebuild the screen on each new incumbent.
"""
from dataclasses import dataclass

import numpy as np
from scipy import ndimage

from . import adjoint

UNITS = {"loss": "W", "R_loop": "ohm", "L_loop": "H", "C_sw": "F",
         "sheet": "W", "drop": "V", "edge_W": "W", "resistive_W": "W",
         "inductive_W": "W", "capacitive_W": "W"}


@dataclass(frozen=True)
class Prediction:
    delta: dict
    gained_mm2: float
    lost_mm2: float
    reasons: tuple = ()

    @property
    def units(self):
        return {k: UNITS[k] for k in self.delta}

    @property
    def valid(self):
        return bool(self.delta) and not self.reasons

    @property
    def confidence(self):
        return "screen only" if self.valid else "direct solve required"


def sheet_change(watts, relative_conductance, *, current_A=None):
    """First variation -sum(P_e dg_e/g_e) on existing sheet elements.

    Use edge or triangle power at actual load, excluding via heat. Only
    supply current_A for a fixed two-terminal load (P=IV). New paths and
    zero conductance require a fresh solve, even if their old loss was zero.
    """
    power, change = (np.asarray(x, float) for x in (watts, relative_conductance))
    if power.shape != change.shape or not power.size:
        raise ValueError("expected aligned nonempty elements")
    if (not np.isfinite(power).all() or not np.isfinite(change).all()
            or (power < 0).any() or (change <= -1).any()):
        return Prediction({}, 0, 0, ("unsupported sheet or topology change",))
    delta = {"sheet": -float(np.sum(power * change))}
    if current_A is not None:
        if not np.isfinite(current_A) or current_A <= 0:
            raise ValueError("need positive two-terminal current")
        delta["drop"] = delta["sheet"] / current_A
    return Prediction(delta, 0, 0)


def sheet_bounds(watts, relative_conductance):
    """Bound the finite change in loss (W) at fixed current injections.

    For passive elements scaled by 1+f, testing the new voltage variational
    problem with the old potentials gives the first variation as a lower
    bound. The old flows remain feasible and give the upper bound by
    Thomson's principle. Include each changed element exactly once.
    These bounds do not cover geometry changes or a new terminal model.
    """
    tangent = sheet_change(watts, relative_conductance)
    if not tangent.valid:
        raise ValueError("invalid sheet conductance change")
    f = np.asarray(relative_conductance, float)
    upper = -float(np.sum(np.asarray(watts, float) * (f / (1 + f))))
    lower = tangent.delta["sheet"]
    if not np.isfinite([lower, upper]).all():
        raise ValueError("nonfinite loss bounds")
    return lower, max(lower, upper)


class LoopScreen:
    """Snapshot of one analysed window. Pixel coordinates are (layer, row, column)."""

    def __init__(self, window, analysis):
        m = window.m
        self.origin_mm = m.x0, m.y0
        self.layers = tuple(layer.name for layer in m.layers)
        self.pitch_mm = m.pitch
        self.load = dict(window.op_point)
        self.lab = m.lab.copy()
        self.add = adjoint.add_net(m)
        self.editable = adjoint.editable(m)
        self.maps = {k: v.copy() for k, v in analysis["maps"].items()}
        if not self.maps or any(g.shape != self.lab.shape for g in self.maps.values()):
            raise ValueError("missing or misaligned sensitivities")

    def pixel(self, layer, x_mm, y_mm):
        i, j = np.floor((np.array([x_mm, y_mm]) - self.origin_mm) / self.pitch_mm)
        c = self.layers.index(layer), int(j), int(i)
        np.ravel_multi_index(c, self.lab.shape)
        return c

    def score(self, edits, *, changed=()):
        """edits maps pixels to new net indices (-1 for empty).

        Pass terminal, via, source, exit or other non-raster changes as
        reasons in changed. Never infer a net from a distant attachment.
        """
        reasons = list(changed)
        plus, minus = [], []
        for c, net in edits.items():
            np.ravel_multi_index(c, self.lab.shape)
            old = self.lab[c]
            if net == old:
                continue
            if not self.editable[c]:
                reasons.append("protected pixel")
            if not isinstance(net, (int, np.integer)) or net < -1:
                raise ValueError("expected integer net ID or -1")
            if old >= 0:
                minus.append(c)
            if net >= 0:
                plus.append(c)
                if net != self.add[c]:
                    reasons.append("unsupported attachment or net change")
        area = self.pitch_mm ** 2
        if not plus and not minus:
            reasons.append("no copper change")
        # A local alternative path is sufficient to prove a deletion safe
        # in the four-neighbour sheet. Exclude *all* removals together.
        removed = set(minus)
        for l, j, i in minus:
            patch = np.zeros((3, 3), bool)
            for y, x in np.ndindex(3, 3):
                c = l, j+y-1, i+x-1
                if (0 <= c[1] < self.lab.shape[1] and 0 <= c[2] < self.lab.shape[2]
                        and c not in removed and self.lab[c] == self.lab[l, j, i]):
                    patch[y, x] = True
            labels, _ = ndimage.label(patch)
            if len(set(labels[[0, 1, 1, 2], [1, 0, 2, 1]]) - {0}) != 1:
                reasons.append("possible cut or island")
        added = set(plus)
        for l, j, i in plus:
            neighbours = [(l, j+dy, i+dx) for dy, dx in ((0, 1), (1, 0), (-1, 0), (0, -1))]
            if any(n in added and edits[n] != edits[l, j, i] for n in neighbours):
                reasons.append("adjacent additions on different nets")
            if any(n in removed for n in neighbours):
                reasons.append("attachment changed")
        # Conservatively require new paths to attach to one connected
        # component of the original same-layer copper. Via-only links
        # cannot be inferred from the raster.
        for l, net in {(c[0], edits[c]) for c in plus}:
            before = self.lab[l] == net
            after = before.copy()
            for c in removed | added:
                if c[0] == l:
                    after[c[1:]] = edits[c] == net
            if ndimage.label(before)[1] != ndimage.label(after)[1]:
                reasons.append("component count changed")
        delta = {}
        for key, grid in self.maps.items():
            value = sum(float(grid[c]) for c in plus) - sum(float(grid[c]) for c in minus)
            if not np.isfinite(value):
                reasons.append(f"undefined {key}")
            else:
                delta[key] = value
        return Prediction({} if reasons else delta, area*len(plus), area*len(minus),
                          tuple(dict.fromkeys(reasons)))


def order(options, predict, objective, *, seed=0, policy="sensitivity"):
    """Stable order for (opaque move, distance, local loss) tuples.

    Supply a calibrated predictor when available. Unsupported moves
    retain their relative order at the end, available for direct validation.
    """
    options = list(options)
    if policy == "uniform":
        np.random.default_rng(seed).shuffle(options)
    elif policy == "distance":
        options.sort(key=lambda r: r[1])
    elif policy == "loss":
        options.sort(key=lambda r: -r[2])
    elif policy == "sensitivity":
        def key(row):
            p = predict(row[0])
            return p.delta.get(objective, np.inf) if p.valid else np.inf
        options.sort(key=key)
    else:
        raise ValueError(policy)
    return [r[0] for r in options]


def fit_scales(samples, floor_W):
    """Robust zero-intercept calibration on development (kind, predicted, solved) W.

    An absent or sign-inverting stratum is unsupported. Fit separately for
    additions and removals, never on the holdout set.
    """
    if not np.isfinite(floor_W) or floor_W <= 0:
        raise ValueError("need a positive resolution")
    ratios = {"add": [], "remove": []}
    for kind, predicted, solved in samples:
        if np.isfinite([predicted, solved]).all() and abs(predicted) > floor_W:
            ratios[kind].append(solved / predicted)
    return {k: float(np.median(v)) for k, v in ratios.items()
            if len(v) >= 2 and np.median(v) > 0}


def calibrated_loss(screen, edits, scales, *, changed=()):
    """Calibrate signed components separately. Keep raw L, R and C independent."""
    raw = screen.score(edits, changed=changed)
    if not raw.valid or "loss" not in raw.delta:
        return Prediction({}, raw.gained_mm2, raw.lost_mm2, raw.reasons or ("missing loss",))
    value = 0.0
    for c, net in edits.items():
        if net == screen.lab[c]:
            continue
        factor = scales.get("add" if net >= 0 else "remove")
        if factor is None or not np.isfinite(factor) or factor <= 0:
            return Prediction({}, raw.gained_mm2, raw.lost_mm2, ("missing calibration",))
        value += (1 if net >= 0 else -1) * factor * screen.maps["loss"][c]
    return Prediction({"loss": float(value)}, raw.gained_mm2, raw.lost_mm2)


def loop_priority(delta_W, floor_W):
    """Stable sort key. Unresolved edits stay in DC order between gains and losses."""
    if not np.isfinite(floor_W) or floor_W < 0:
        raise ValueError("need a nonnegative resolution")
    if delta_W is None or not np.isfinite(delta_W) or abs(delta_W) <= floor_W:
        return 0
    return delta_W
