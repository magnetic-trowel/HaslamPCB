# SPDX-License-Identifier: GPL-3.0-or-later
"""First-order electrothermal feedback at a balanced converter operating point."""
from dataclasses import dataclass

import numpy as np

from haslam import materials as mat
from .operating_cases import stamp


@dataclass(frozen=True)
class Response:
    """Extra cooling at fixed delivered power beyond a fixed-current adjoint."""
    target_C: float
    residual_slope_V: float
    target_slope_K_A: float
    extra_sheet_K_mm2: np.ndarray
    extra_barrel_K: np.ndarray


def correction(scene, network, derivative, *, vin, ref=None, drill_mm=.3):
    """For Cycle.solve(observe=...). Match the target and drill used by Stage 04.

    At constant output, F = Vin*I - Pout - loss(I, T) = 0.
    A conductance edit that cools at fixed I also changes the balancing
    current by (loss_T · dT_fixed)/F_I. F_I includes thermal feedback.
    This is a local derivative for unchanged sheet currents at each I.
    """
    if not all(np.isfinite(v) and v > 0 for v in (vin, drill_mm)):
        raise ValueError("invalid voltage or drill")
    grid = scene.grid
    point = Finite(scene, network, derivative, vin=vin)
    t, j, dt, dj = point.t, point.j, point.dt, point.dj
    d, slope = point.d, point.slope
    if ref is None:
        target = t[:, grid.active].max()
        peak = np.isclose(t, target, rtol=0, atol=1e-9) & grid.active
        tangent = dt[peak].mean()
    else:
        index = scene.refs.index(ref)
        target, tangent = j[index], dj[index]
    # The extra adjoint has a distributed objective equal to loss_T.
    lam, _ = network.solve_shifted(d, scene.s, d_cells=d, d_j=scene.s)
    lam *= tangent/slope
    sheet = -network.sheet_gradient(t, lam)*network.g_cu[:, None, None]/grid.pitch**2
    g = mat.K_CU*mat.barrel_area_mm2(drill_mm, mat.VIA_PLATING_MM)*1e-3
    gaps = np.asarray(grid.board.stackup.gaps)
    barrel = ((g/gaps)[:, None, None]*np.diff(t, axis=0)*np.diff(lam, axis=0)).sum(axis=0)
    if not np.isfinite(sheet).all() or not np.isfinite(barrel).all():
        raise ArithmeticError("nonfinite feedback correction")
    sheet[:, ~grid.active] = barrel[~grid.active] = np.nan
    return Response(float(target + scene.plan["ambient"]), float(slope), float(tangent), sheet, barrel)


class Finite:
    """Small thermal edits on one observation. Recreate for every point.

    Exact network update at fixed sources and linearized current feedback.
    No changed electrical paths, package contacts, outline or sink conditions.
    """

    def __init__(self, scene, network, derivative, *, vin):
        self.derivative = derivative
        self.stamp = self._signature(scene)
        self.scene = scene
        self.network = network
        self.t, self.j, _, _, state = scene._steady(network)
        if not state["converged"] or not np.isfinite(vin) or vin <= 0:
            raise ValueError("invalid expansion point")
        dq, dp, ds = derivative
        rhs = dq * (1 + mat.ALPHA_CU*(scene.plan["ambient"] + self.t - mat.T_REF_C))
        rhs_j = dp + self.j*ds
        self.d = mat.ALPHA_CU*scene.q
        self.s = scene.s.copy()
        self.dt, self.dj = network.solve_shifted(rhs, rhs_j, d_cells=self.d, d_j=self.s)
        self.vin = vin
        self.slope = vin - rhs.sum() - rhs_j.sum() - self.loss(self.dt, self.dj)
        if not np.isfinite(self.slope) or self.slope <= 1e-6*vin:
            raise ValueError("nonpositive or singular power-balance slope")

    @staticmethod
    def _signature(scene):
        return stamp(scene.q, scene.p, scene.s, scene.temps, scene.junctions,
                     scene.plan["h"], scene.plan["ambient"], scene.sinks, scene.grid.lab,
                     scene.refs, scene.grid.active)

    def loss(self, cells, parts):
        return (self.d*cells).sum() + self.s @ parts

    def copper(self, sites, *, ref=None):
        """Add up to eight empty raster sites. Return cooling in K, positive for improvement."""
        net = self.network
        grid = self.scene.grid
        if self._signature(self.scene) != self.stamp:
            raise ValueError("operating point changed")
        sites = set(sites)
        if not 1 <= len(sites) <= 8:
            raise ValueError("need a small local edit")
        for k, y, x in sites:
            if not (0 <= k < len(grid.names) and 0 <= y < grid.ny and 0 <= x < grid.nx
                    and grid.active[y, x] and grid.lab[k, y, x] < 0):
                raise ValueError("need empty substrate")
        edges = []
        for a in sorted(sites):
            k, y, x = a
            for i, j in ((y-1, x), (y+1, x), (y, x-1), (y, x+1)):
                b = k, i, j
                if not (0 <= i < grid.ny and 0 <= j < grid.nx and grid.active[i, j]):
                    continue
                if b in sites and b < a:
                    continue
                u, v = net.g[a], net.g[b]
                U, V = u + net.g_cu[k], v + (net.g_cu[k] if b in sites else 0.)
                edges.append((a, b, 2*U*V/(U+V) - 2*u*v/(u+v)))
        if not edges:
            raise ValueError("no links")

        def jumps(values):
            return np.array([values[a]-values[b] for a, b, _ in edges])

        # Each changed link is a rank-one update. A unit dipole gives a
        # column of the old shifted inverse times the link incidence matrix.
        columns = []
        for a, b, _ in edges:
            source = np.zeros_like(self.t)
            source[a], source[b] = 1., -1.
            columns.append(net.solve_shifted(source, d_cells=self.d, d_j=self.s))
        matrix = np.diag([1/g for _, _, g in edges]) + np.column_stack([jumps(c) for c, _ in columns])
        change, tangent = np.linalg.solve(matrix, np.column_stack([jumps(self.t), jumps(self.dt)])).T

        def project(weights):
            return tuple(sum(w*c for w, c in zip(weights, fields)) for fields in zip(*columns))

        cool, part = project(change)
        ct, cj = project(tangent)
        slope = self.slope + self.loss(ct, cj)
        if not np.isfinite(slope) or slope <= 1e-6*self.vin:
            raise ValueError("singular updated power balance")
        reduction = self.loss(cool, part)/slope
        linear_reduction = reduction
        # One defect correction. At the linearly rebalanced current the
        # nonlinear forcing is source curvature plus the change of loss
        # slopes times the predicted temperature change.
        shift, shift_j = np.zeros_like(self.t), np.zeros_like(self.j)
        if hasattr(self.derivative, "second"):
            dq, _, ds = self.derivative
            q2, p2, s2 = self.derivative.second
            cu = mat.ALPHA_CU
            factor = 1 + cu*(self.scene.plan["ambient"] + self.t - mat.T_REF_C)
            half = .5*reduction**2
            rise = -cool - (self.dt-ct)*reduction
            junction = -part - (self.dj-cj)*reduction
            qerr = half*q2*factor + cu*(half*q2-reduction*dq)*rise
            perr = half*(p2+s2*self.j) + (half*s2-reduction*ds)*junction
            a, b = net.solve_shifted(qerr, perr, d_cells=self.d, d_j=self.s)
            u, v = project(np.linalg.solve(matrix, jumps(a)))
            shift, shift_j = a-u, b-v
            reduction -= (qerr.sum()+perr.sum()+self.loss(shift, shift_j))/slope
        if hasattr(self.derivative, "supports") and not all(
            self.derivative.supports(self.derivative.input_A - v) for v in (linear_reduction, reduction)
        ):
            raise ValueError("current correction outside continuous conduction")
        if ref is None:
            def peak(a):
                return a[:, grid.active].max()
            fixed = peak(self.t)-peak(self.t-cool)
            linear = peak(self.t)-peak(self.t-cool-(self.dt-ct)*linear_reduction)
            balanced = peak(self.t)-peak(self.t-cool-(self.dt-ct)*reduction+shift)
        else:
            n = self.scene.refs.index(ref)
            fixed = part[n]
            linear = fixed + (self.dj[n]-cj[n])*linear_reduction
            balanced = fixed + (self.dj[n]-cj[n])*reduction - shift_j[n]
        if not np.isfinite([fixed, balanced, reduction, linear]).all():
            raise ArithmeticError("invalid finite update")
        return dict(linear_K=float(linear), fixed_K=float(fixed), balanced_K=float(balanced),
                    input_reduction_A=float(reduction), verified=False)
