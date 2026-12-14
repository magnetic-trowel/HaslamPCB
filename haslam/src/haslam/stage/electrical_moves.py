# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional fixed-excitation screens. Deltas are proposed minus present.

No screen authorizes an edit. Refill, check connectivity and solve the actual
candidate before accepting it. Rebuild the screen on each new incumbent.
"""
from dataclasses import dataclass

import numpy as np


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
