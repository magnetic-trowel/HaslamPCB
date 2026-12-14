# SPDX-License-Identifier: GPL-3.0-or-later
"""Opt-in DC shape optimization for two rails sharing a rectangular corridor.

Local mm coordinates. Rail 0 touches y=0, rail 1 touches y=height.
Each contact is an (x0,x1) interval extending depth mm from its outer edge.
Rows of the two current matrices are synchronized operating states in A.
"""

import itertools

import numpy as np
from scipy.optimize import minimize
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import splu
from shapely.geometry import Polygon

from haslam import materials


class _Strip:
    """Moving triangular mesh with a fixed outer band of ideal contacts."""

    def __init__(self, knots, height, depth, contacts, loads, pitch, thickness):
        self.loads = np.asarray(loads, float)
        if (
            len(contacts) < 2
            or self.loads.ndim != 2
            or self.loads.shape[1] != len(contacts)
            or not len(self.loads)
            or not np.isfinite(self.loads).all()
            or np.any(abs(self.loads.sum(1)) > 1e-10)
        ):
            raise ValueError("expected balanced terminal currents")
        edges = np.unique(np.r_[knots, np.ravel(contacts)])
        if edges[0] != 0 or edges[-1] != knots[-1]:
            raise ValueError("contact outside corridor")
        xs = np.r_[
            np.concatenate(
                [
                    np.linspace(a, b, int(np.ceil((b - a) / pitch)), endpoint=False)
                    for a, b in itertools.pairwise(edges)
                ]
            ),
            edges[-1],
        ]
        k = int(np.ceil(depth / pitch))
        frac = np.r_[
            np.zeros(k),
            np.linspace(0, 1, int(np.ceil((height / 2 - depth) / pitch)) + 1),
        ]
        self.base = np.r_[
            np.linspace(0, depth, k, endpoint=False), depth * (1 - frac[k:])
        ]
        self.base = np.tile(self.base, len(xs))
        x = np.repeat(xs, len(frac))
        self.move = (
            np.stack([np.interp(x, knots, row) for row in np.eye(len(knots))], axis=1)
            * np.tile(frac, len(xs))[:, None]
        )
        ids = np.full(len(x), -1)
        for i, (a, b) in enumerate(contacts):
            region = (x >= a) & (x <= b) & (np.tile(frac, len(xs)) == 0)
            if not b > a or (ids[region] >= 0).any():
                raise ValueError("overlapping or invalid pad")
            ids[region] = i
        free = ids < 0
        ids[free] = np.arange(free.sum()) + len(contacts)
        a = np.arange(len(x)).reshape(len(xs), -1)[:-1, :-1].ravel()
        b = a + len(frac)
        self.tri = np.vstack([np.c_[a, b, b + 1], np.c_[a, b + 1, a + 1]])
        self.nodes = ids[self.tri]
        self.dx = self.diff(x)
        self.g = thickness / materials.RHO_CU_OHM_MM
        self.rhs = np.zeros((ids.max() + 1, len(self.loads)))
        self.rhs[: len(contacts)] = self.loads.T

    def diff(self, v):
        t = v[self.tri]
        return np.roll(t, -1, axis=1) - np.roll(t, 1, axis=1)

    def solve(self, width, drops=False):
        y = self.base + self.move @ width
        dy = self.diff(y)
        area = (self.dx[:, 0] * dy[:, 1] - self.dx[:, 1] * dy[:, 0])[:, None]
        if np.any(area <= 0):
            raise ValueError("folded mesh")
        gx, gy = dy / area, -self.dx / area
        scale = self.g * area / 2
        stiffness = (
            gx[:, :, None] * gx[:, None, :] + gy[:, :, None] * gy[:, None, :]
        ) * scale[:, :, None]
        i, j = np.broadcast_arrays(self.nodes[:, :, None], self.nodes[:, None, :])
        mat = coo_matrix(
            (stiffness.ravel(), (i.ravel(), j.ravel())), shape=(len(self.rhs),) * 2
        ).tocsc()
        v = np.zeros_like(self.rhs)
        lu = splu(mat[1:, 1:])
        v[1:] = lu.solve(self.rhs[1:])
        if not np.allclose(mat @ v, self.rhs, atol=1e-8):
            raise ValueError("current imbalance")
        ex, ey = [np.einsum("ij,ijk->ik", z, v[self.nodes]) for z in (gx, gy)]
        # At fixed currents dP = -v.T dK v. Vertical mesh motion changes
        # both the triangle area and the two components of the field.
        if drops:
            # Reciprocity. The adjoint for a port voltage is a unit test
            # current through that same port, on the same factorization.
            ports = [
                (k, i, j)
                for k, row in enumerate(self.loads)
                for i in np.flatnonzero(row > 0)
                for j in np.flatnonzero(row < 0)
            ]
            adj = np.zeros((len(v), len(ports)))
            fields = []
            for col, (k, i, j) in enumerate(ports):
                adj[i, col], adj[j, col] = 1.0, -1.0
                fields.append(k)
            value = (v[:, fields] * adj).sum(0)
            if not ports:
                return value, np.zeros((0, len(width)))
            adj[0] = 0.0  # Ground is a voltage reference after forming the port RHS.
            adj[1:] = lu.solve(adj[1:])
            ax, ay = [np.einsum("ij,ijk->ik", z, adj[self.nodes]) for z in (gx, gy)]
            ex, ey = ex[:, fields], ey[:, fields]
        else:
            value = (v * self.rhs).sum(0)
            ax, ay = ex, ey
        stress_x = scale * (ax * ey + ay * ex)
        stress_y = scale * (ay * ey - ax * ex)
        force = np.zeros((len(y), len(value)))
        np.add.at(
            force,
            self.tri,
            gx[:, :, None] * stress_x[:, None, :]
            + gy[:, :, None] * stress_y[:, None, :],
        )
        return value, force.T @ self.move


class Corridor:
    def __init__(
        self,
        knots,
        height,
        depth,
        contacts,
        loads,
        *,
        thickness,
        pitch,
        gap,
        clearance,
        minimum,
    ):
        x = np.asarray(knots, float)
        if (
            x.ndim != 1
            or len(x) < 2
            or x[0] != 0
            or not np.all(np.diff(x) > 0)
            or not np.isfinite(x).all()
            or len(contacts) != 2
            or len(loads) != 2
            or not all(
                np.isfinite(a) and a > 0
                for a in (height, depth, thickness, pitch, gap, clearance, minimum)
            )
            or gap <= clearance
            or height - gap <= 2 * (depth + minimum)
        ):
            raise ValueError("invalid corridor")
        self.x, self.height, self.gap = x, height, gap
        self.total = height - gap
        self.minimum = minimum
        self.clearance = clearance
        self.low = depth + minimum
        self.slew = np.diff(x) * np.sqrt((gap / clearance) ** 2 - 1)
        self.rails = [
            _Strip(x, height, depth, c, l, pitch, thickness)
            for c, l in zip(contacts, loads)
        ]
        if len(self.rails[0].loads) != len(self.rails[1].loads):
            raise ValueError("unmatched operating states")

    def evaluate(self, w):
        """Total loss in W by state and derivative in W/mm by knot."""
        w = np.asarray(w, float)
        if w.shape != self.x.shape or not np.isfinite(w).all():
            raise ValueError("invalid widths")
        a, da = self.rails[0].solve(w)
        b, db = self.rails[1].solve(self.total - np.asarray(w))
        return a + b, da - db

    def polygons(self, w):
        w = np.asarray(w, float)
        if (
            w.shape != self.x.shape
            or not np.isfinite(w).all()
            or np.any(abs(np.diff(w)) > self.slew + 1e-8)
            or np.min(np.minimum(w, self.total - w)) < self.low - 1e-8
        ):
            raise ValueError("unsafe boundary")
        return tuple(
            Polygon([(0, h), *zip(self.x, u), (self.x[-1], h)])
            for h, u in [(0, w), (self.height, w + self.gap)]
        )

    def drops(self, w):
        """All active source-to-sink drops in volts and their shape gradients."""
        a, da = self.rails[0].solve(w, True)
        b, db = self.rails[1].solve(self.total - np.asarray(w), True)
        return np.r_[a, b], np.vstack([da, -db])

    def optimize(
        self, straight=False, *, preserve_drop=False, objective="loss", reference=None
    ):
        """Minimize worst simultaneous loss via a smooth epigraph formulation."""
        n = 1 if straight else len(self.x)
        basis = np.ones((len(self.x), 1)) if straight else np.eye(n)
        mid = np.full(n, self.total / 2)
        if objective not in ("loss", "drop", "balanced", "rails", "pareto") or (
            preserve_drop and objective != "loss"
        ):
            raise ValueError("invalid objective")
        if reference is not None:
            self.polygons(reference)
            mid = np.array(reference, float)
            if straight:
                if np.ptp(mid) > 0:
                    raise ValueError("straight reference required")
                mid = mid[:1]
        origin = basis @ mid
        scale = self.evaluate(origin)[0].max()
        if scale <= 0:
            raise ValueError("no driven state")
        cache = {}
        limit = (
            self.drops(origin)[0].max()
            if preserve_drop or objective != "loss"
            else None
        )

        if objective == "rails":
            # Per-rail voltage envelopes prevent the higher-drop rail from
            # hiding regression in the lower-drop one.
            limits = []
            for rail, u in zip(self.rails, (origin, self.total - origin)):
                v = rail.solve(u, True)[0]
                if not len(v) or max(v) <= 0:
                    raise ValueError("need a driven state on each rail")
                limits.extend([max(v)] * len(v))
            limit = np.array(limits)

        if objective == "pareto":

            def individual(w):
                a, da = self.rails[0].solve(w)
                b, db = self.rails[1].solve(self.total - w)
                v, dv = self.drops(w)
                return np.r_[a, b, v], np.vstack([da, -db, dv])

            limits = individual(origin)[0]
            if np.any(limits < 0):
                raise ValueError("nonpositive port reference")
            live = limits > 0

        def constraint(z):
            key = z[:-1].tobytes()
            if key not in cache:
                cache.clear()
                w = basis @ z[:-1]
                if objective == "pareto":
                    y, dy = individual(w)
                    cache[key] = (
                        (
                            y[live] / limits[live] * scale,
                            dy[live] / limits[live, None] * scale,
                        ),
                        None,
                    )
                else:
                    cache[key] = (
                        self.evaluate(w),
                        self.drops(w) if limit is not None else None,
                    )
            (p, g), ports = cache[key]
            slope = np.diff(basis, axis=0)
            d = slope @ z[:-1]
            values, jac = (
                np.r_[z[-1] - p / scale, self.slew - d, self.slew + d],
                np.block(
                    [
                        [-g @ basis / scale, np.ones((len(p), 1))],
                        [-slope, np.zeros((len(d), 1))],
                        [slope, np.zeros((len(d), 1))],
                    ]
                ),
            )

            if ports is not None:
                volts, dv = ports
                # Epigraph of the worst normalized performance. A drop-only
                # trial keeps simultaneous losses below the equal split ceiling.
                if objective == "drop":
                    values[: len(p)] += 1 - z[-1]
                    jac[: len(p), -1] = 0
                values = np.r_[values, (1 if preserve_drop else z[-1]) - volts / limit]
                jac = np.vstack(
                    [
                        jac,
                        np.c_[
                            -dv @ basis / np.asarray(limit).reshape(-1, 1),
                            np.full(len(volts), float(not preserve_drop)),
                        ],
                    ]
                )
            return values, jac

        result = minimize(
            lambda z: z[-1],
            np.r_[mid, 1.0],
            jac=lambda z: np.r_[np.zeros(n), 1.0],
            method="SLSQP",
            bounds=[(self.low, self.total - self.low)] * n + [(0, None)],
            constraints={
                "type": "ineq",
                "fun": lambda z: constraint(z)[0],
                "jac": lambda z: constraint(z)[1],
            },
            options={"ftol": 1e-9, "maxiter": 200},
        )
        if (
            not result.success
            or constraint(result.x)[0].min() < -1e-7
            or result.fun > 1 + 1e-7
        ):
            raise ValueError("no converged solution: " + result.message)
        w = basis @ result.x[:-1]
        self.polygons(w)
        return w

    def zones(self, board, nets, layer, origin, w, *, clearance):
        """Translate into a caller-reserved, obstacle-free rectangle."""
        from shapely.affinity import translate

        from haslam.board.model import poly_to_rings

        from .copper import net_clearance

        if (
            len(nets) != 2
            or len(set(nets)) != 2
            or not all(nets)
            or layer not in board.stackup.copper
            or self.minimum < board.rules.track_min
            or any(not z.priority and layer in z.layers for z in board.zones)
            or not 0 < clearance < self.clearance
            or any(net_clearance(board, n) > clearance for n in nets)
            or len(origin) != 2
            or not np.isfinite(origin).all()
        ):
            raise ValueError("check net, layer, manufacturing rules and priority")
        return [
            (
                net,
                layer,
                poly_to_rings(translate(p, *origin)),
                "sharing",
                0,
                self.minimum,
                {"clearance": clearance},
            )
            for net, p in zip(nets, self.polygons(w))
        ]


def review(before, after, *, path_limit_K, board_limit_K=None):
    """Compare matched refill measurements after independent geometric checks.

    Rows keyed by (electrical pitch, operating state). Each value is a pair
    of [loss mW, drop mV, path rise K] triples and simultaneous board rise K.
    Callers must use the same board mesh and physical inputs for each key.
    """
    if (
        not before
        or before.keys() != after.keys()
        or not np.isfinite(path_limit_K)
        or path_limit_K <= 0
        or (board_limit_K is not None and not 0 < board_limit_K < np.inf)
    ):
        raise ValueError("missing measurements or invalid limits")
    pitches = sorted({h for h, _ in before})
    states = sorted({i for _, i in before})
    if (
        len(pitches) < 2
        or len(before) != len(pitches) * len(states)
        or not all(0 < h < np.inf for h in pitches)
    ):
        raise ValueError("need two or more complete verification grids")

    def collect(data):
        a = np.array([[data[h, i][0] for i in states] for h in pitches], float)
        k = np.array([[data[h, i][1] for i in states] for h in pitches], float)
        if (
            a.shape != (len(pitches), len(states), 2, 3)
            or k.shape != a.shape[:2]
            or not np.isfinite(a).all()
            or not np.isfinite(k).all()
            or np.any(a < 0)
            or np.any(k <= 0)
            or np.any(a[:, :, :, 0].sum(2) <= 0)
        ):
            raise ValueError("invalid physical result")
        return a, k

    a, t = collect(before)
    b, u = collect(after)
    if np.any(b[:, :, :, 2] > path_limit_K):
        return "path limit"
    if board_limit_K is not None and np.any(u > board_limit_K):
        return "board limit"
    gain = a[:, :, :, 0].sum(2).max(1) - b[:, :, :, 0].sum(2).max(1)
    if gain.min() <= np.ptp(gain):
        return "unresolved loss"
    if np.any(u.max(1) > t.max(1)):
        return "hotter board"
    if np.any(b[:, :, :, 1:].max((1, 2)) > a[:, :, :, 1:].max((1, 2))):
        return "worse peak drop or path rise"
    return "advance"


def select(reference, candidates, *, path_limit_K, board_limit_K=None):
    """Choose among pre-validated alternatives or retain the reference (None).

    Supply only designs already cleared for each net's own specifications.
    Rank passing alternatives by worst loss over states and verification grids.
    """
    decisions = {}
    scores = {}
    for name, rows in candidates.items():
        if name is None:
            raise ValueError("None denotes the fallback")
        decisions[name] = review(
            reference, rows, path_limit_K=path_limit_K, board_limit_K=board_limit_K
        )
        if decisions[name] == "advance":
            scores[name] = max(sum(r[0] for r in rails) for rails, _ in rows.values())
    return min(scores, key=scores.get, default=None), decisions
