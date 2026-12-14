# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare refills over every convex mix of a fixed set of physical drives."""

import heapq
from dataclasses import dataclass
from typing import NamedTuple

import numpy as np


@dataclass(frozen=True)
class Minimum:
    lower_W: float
    witness_W: float
    shares: tuple
    splits: int


def minimum(matrix, *, tolerance_W, max_splits):
    """Bracket min x'Qx for nonnegative x summing to one, even for indefinite Q.

    All entries bound the quadratic from below in the sense that their
    minimum is a lower bound. Bisect the edge with the lowest cross term.
    The work limit returns the remaining gap, never a convergence claim.
    """
    q = np.asarray(matrix)
    if (
        q.ndim != 2
        or not len(q)
        or q.shape[0] != q.shape[1]
        or not np.isrealobj(q)
        or not np.isfinite(q).all()
        or not np.allclose(q, q.T, atol=1e-12, rtol=1e-9)
        or not 0 < tolerance_W < np.inf
        or type(max_splits) is not int
        or max_splits < 0
    ):
        raise ValueError("invalid mixture")
    q = q.astype(float) * 0.5 + q.T.astype(float) * 0.5
    vertices = np.eye(len(q))
    best = vertices[np.argmin(q.diagonal())]
    value = q.diagonal().min()
    queue = [(q.min(), 0, vertices, q)]
    count = 0
    while queue and value - queue[0][0] > tolerance_W and count < max_splits:
        _, _, v, m = heapq.heappop(queue)
        i, j = np.unravel_index(m.argmin(), m.shape)
        mid = (v[i] + v[j]) * 0.5
        score = mid @ q @ mid
        if score < value:
            best, value = mid, score
        count += 1
        for side, k in enumerate((i, j)):
            child = v.copy()
            child[k] = mid
            gram = m.copy()
            gram[k] = gram[:, k] = child @ (q @ mid)
            gram[k, k] = score
            if gram.min() < value:
                heapq.heappush(queue, (gram.min(), count * 2 + side, child, gram))
    return Minimum(
        float(min(value, queue[0][0]) if queue else value),
        float(value),
        tuple(map(float, best)),
        count,
    )


def response(model, drives, *, specific, groups=None, leads=0.0):
    """Reciprocal loss matrix in W including all interfaces, leads and barrels."""
    a = np.asarray(drives)
    if a.ndim != 2 or not np.isrealobj(a) or not len(a) or not np.isfinite(a).all():
        raise ValueError("invalid physical drives")
    z = model.solve(a, specific, groups=groups, lead_ohm=leads)
    q = z.volts @ a.T
    if (
        not np.isfinite(q).all()
        or not np.allclose(q, q.T, rtol=1e-7, atol=1e-11)
        or not np.allclose(q.diagonal(), z.total_W, rtol=1e-7, atol=1e-11)
    ):
        raise ArithmeticError("invalid reciprocal response")
    return (q + q.T) * 0.5


class Comparison(NamedTuple):
    nodes: tuple
    saving: Minimum
    spread_W: float | None

    @property
    def resolved_gain(self):
        """The worst gain exceeds observed drift across the whole simplex."""
        return self.spread_W is not None and self.saving.lower_W > self.spread_W


def compare(
    control, trial, drives, *, specific, groups=None, leads=0.0, tolerance_W, max_splits
):
    """Yield matched nested results until the caller stops refining.

    Terminal order, physical contact identity and loads must match. The
    empirical mesh spread is not an upper bound on continuum error.
    """
    if [k for _, k in control.tags] != [k for _, k in trial.tags]:
        raise ValueError("unmatched contact identities")
    previous = None
    while True:
        pair = np.stack(
            [
                response(m, drives, specific=specific, groups=groups, leads=leads)
                for m in (control, trial)
            ]
        )
        delta = pair[0] - pair[1]
        row = minimum(delta, tolerance_W=tolerance_W, max_splits=max_splits)
        spread = None
        if previous is not None:
            diff = pair - previous
            # Under fixed current, refinement of a conforming Galerkin
            # space cannot lower the effective resistance in any direction.
            if np.linalg.eigvalsh(diff).min() < -1e-11 - 1e-7 * np.max(abs(pair)):
                raise ArithmeticError("nonmonotone nested resistance")
            spread = float(np.max(abs(diff[0] - diff[1])))
        yield Comparison((control.n, trial.n), row, spread)
        previous = pair
        old = control.n, trial.n
        control, trial = control.refined(), trial.refined()
        if control.n <= old[0] or trial.n <= old[1]:
            raise ValueError("unrefined response")


def heat(basis, second):
    """Per-sample W for signed factors and an uncentered real second moment.

    Row order must match the drives used for solve. For unit drives the
    second moment is in A². Do not average again or add a second DC term.
    """
    f, m = np.asarray(basis), np.asarray(second)
    if (
        f.ndim != 3
        or not f.size
        or m.shape != (f.shape[2],) * 2
        or not np.isrealobj(m)
        or not np.isrealobj(f)
        or not np.isfinite(f).all()
        or not np.isfinite(m).all()
        or not np.allclose(m, m.T, rtol=1e-10, atol=1e-14)
    ):
        raise ValueError("invalid signed heat inputs")
    eigen, axes = np.linalg.eigh((m.astype(float) + m.T) * 0.5)
    if eigen.min() < -1e-10 * max(abs(eigen)):
        raise ValueError("indefinite current moment")
    result = np.sum((f @ (axes * np.sqrt(np.maximum(eigen, 0)))) ** 2, axis=(1, 2))
    if not np.isfinite(result).all():
        raise ArithmeticError("invalid heat")
    return result
