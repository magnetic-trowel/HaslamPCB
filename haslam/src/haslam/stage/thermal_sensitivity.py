# SPDX-License-Identifier: GPL-3.0-or-later
"""Signed cooling derivatives for stage and routed-board thermal scenes."""

from dataclasses import dataclass

import numpy as np

from haslam import materials as mat

from . import thermal
from .thermal_opportunity import rooted


@dataclass(frozen=True)
class Field:
    layers: tuple[str, ...]
    origin_mm: tuple[float, float]
    pitch_mm: float
    target: str
    target_C: float
    rise_K: np.ndarray
    copper_K_mm2: np.ndarray
    barrel_K: np.ndarray
    occupied: np.ndarray
    finite: tuple[np.ndarray, np.ndarray, np.ndarray] | None = None

    def additions(self):
        """Empty substrate only. Positive means cooling. No clearance check."""
        return np.where(self.occupied, np.nan, self.copper_K_mm2)


def sensitivity(scene, *, ref=None, drill_mm=0.3, finite=False):
    """Differentiate a named junction or the current board peak at fixed DC flow.

    A tie at the peak uses equal weights (one subgradient). The signed copper
    derivative is per mm² of fractional coverage at the layer's actual thickness.
    With finite=True, finite holds three single-cell estimates in K:
    exact link changes alone, relaxed center, then relaxed five-cell star.
    Barrel sensitivity is per unit fraction of one through barrel, without lands.
    """
    if not np.isfinite(drill_mm) or drill_mm <= 0:
        raise ValueError("expected a positive drill diameter")
    m = scene.grid
    th, T, lam, rise, _, _ = _linearize(scene, ref)
    # Negative objective derivative so positive values mean cooling.
    sheet = -th.sheet_gradient(T, lam) * th.g_cu[:, None, None] / m.pitch**2
    area = mat.barrel_area_mm2(drill_mm, mat.VIA_PLATING_MM)
    conductance = mat.K_CU * area * 1e-3 / np.asarray(m.board.stackup.gaps)
    barrel = np.sum(
        conductance[:, None, None] * np.diff(lam, axis=0) * np.diff(T, axis=0), axis=0
    )
    if not np.isfinite(sheet).all() or not np.isfinite(barrel).all():
        raise ArithmeticError("nonfinite adjoint field")
    finite = _finite(th, T, lam, scene.q) if finite else None
    T[:, ~m.active] = sheet[:, ~m.active] = barrel[~m.active] = np.nan
    return Field(
        tuple(m.names),
        (m.x0, m.y0),
        m.pitch,
        ref if ref is not None else "board_peak",
        float(scene.plan["ambient"] + rise),
        T,
        sheet,
        barrel,
        m.lab >= 0,
        finite,
    )


def frontiers(scene, fills, cells, exits):
    """Yield (net, layer index, mask) near existing return copper for seed selection.

    Preserve each net's room separately. Even a positive frontier value requires
    a connected polygon, KiCad refill, electrical and thermal confirmation.
    """
    m = scene.grid
    for net, k, layer, width, _, room, _ in thermal._rooms(scene, fills, cells, exits):
        old = rooted(m, layer, net)
        if old.is_empty:
            continue
        yield net, k, _frontier(m, k, width, room, old)


def _frontier(m, k, width, room, old):
    band = old.buffer(max(width, m.pitch)).difference(old).intersection(room)
    return m.active & (m.lab[k] < 0) & m.cells_in(band)


def ranked_patches(
    scene, fills, cells, exits, *, ref=None, areas=(4.0, 12.0, 32.0), seeds=2
):
    """Generate connected return patches around separated adjoint maxima.

    Yields (net, layer, target area, polygon, marginal K/mm² at seed). The
    marginal value orders seeds within a layer only. Re-solve each polygon.
    """

    if seeds < 1 or not areas or any(not np.isfinite(a) or a <= 0 for a in areas):
        raise ValueError("positive seed count and patch areas required")
    field = sensitivity(scene, ref=ref)
    yield from _seeds(
        scene,
        fills,
        cells,
        exits,
        areas,
        seeds,
        field.additions(),
        np.sqrt(min(areas) / np.pi),
    )


def _seeds(
    scene, fills, cells, exits, areas, seeds, available, spacing, *, vector=False
):
    from shapely.geometry import Point

    from .thermal_opportunity import patches

    m = scene.grid
    for net, k, layer, width, _, room, _ in thermal._rooms(scene, fills, cells, exits):
        old = rooted(m, layer, net)
        if old.is_empty:
            continue
        mask = _frontier(m, k, width, room, old)
        scores = np.where(mask & (available[k] > 0), available[k], 0.0)
        seen = set()
        for _ in range(seeds):
            j, i = np.unravel_index(scores.argmax(), scores.shape)
            score = scores[j, i]
            if not score:
                break
            point = Point(m.x0 + (i + 0.5) * m.pitch, m.y0 + (j + 0.5) * m.pitch)
            scores[m.cells_in(point.buffer(max(m.pitch, spacing)))] = 0
            for kind, goal, shape in patches(room, old, point, width, m.pitch, areas):
                if kind != "peak":
                    continue
                added = m.cells_in(shape) & (m.lab[k] < 0) & m.active
                if not added.any():
                    continue
                key = shape.wkb if vector else added.tobytes()
                if key not in seen:
                    seen.add(key)
                    yield net, layer, goal, shape, float(score)


def _finite(th, temp, lam, q):
    """Single-cell sheet addition in K. Relax center and four neighbors.

    Exact changes in harmonic link conductances form the perturbation D.
    The target reduction is lam' D T - (D lam)' (A + D)^-1 D T, where A
    includes electrothermal feedback. Restrict the inverse to a five-node
    star with fixed exterior, eliminating its four leaves independently.
    """
    g = th.g
    diag = th.A.diagonal()[: th.n_cells]
    diag = th._grid_values(diag, ()) - mat.ALPHA_CU * q
    copper = th.g_cu[:, None, None]
    secant, loss, dt, dl, total, ct, cl, center = [np.zeros_like(g) for _ in range(8)]
    for axis in (1, 2):
        for step in (-1, 1):
            a, b = [slice(None)] * 3, [slice(None)] * 3
            a[axis] = slice(1, None) if step > 0 else slice(None, -1)
            b[axis] = slice(None, -1) if step > 0 else slice(1, None)
            a, b = tuple(a), tuple(b)
            x, y = g[a], g[b]
            old = 2 * x * y / np.where(x + y > 0, x + y, 1.0)
            new = np.where(x > 0, 2 * (x + copper) * y / (x + copper + y), 0.0)
            change = new - old
            u = change * (temp[a] - temp[b])
            v = change * (lam[a] - lam[b])
            secant[a] += u * (lam[a] - lam[b])
            dt[a] += u
            dl[a] += v
            total[a] += change
            leaf = np.where(y > 0, diag[b] + change, 1.0)
            loss[a] += u * v / leaf
            ct[a] += u * (1 - new / leaf)
            cl[a] += v * (1 - new / leaf)
            center[a] += change - new * new / leaf
    valid = (g > 0) & (th.m.lab < 0)

    def relax(error, den):
        return np.where(valid, secant - error / np.where(valid, den, 1.0), np.nan)

    return (
        np.where(valid, secant, np.nan),
        relax(dt * dl, diag + total),
        relax(ct * cl, diag + center) - loss,
    )


def _linearize(scene, ref):
    m = scene.grid
    th = scene._network()
    T, J, Q, P, state = scene._steady(th)
    if not state["converged"] or not all(np.isfinite(a).all() for a in (T, J, Q, P)):
        raise ValueError("no stable thermal solution")
    if not (np.any(Q) or np.any(P)):
        raise ValueError("no thermal excitation")
    cells = np.zeros_like(T)
    parts = np.zeros_like(J)
    if ref is None:
        rise = T[:, m.active].max()
        cells[:, m.active] = np.isclose(T[:, m.active], rise, rtol=0, atol=1e-9)
        cells /= cells.sum()
    else:
        idx = scene.refs.index(ref)
        parts[idx] = 1.0
        rise = J[idx]
    lam, lj = th.solve_shifted(
        cells, parts, d_cells=mat.ALPHA_CU * scene.q, d_j=scene.s
    )
    return th, T, lam, rise, J, lj


class PatchModel:
    """Fixed-source snapshot for one mesh and operating point. Rebuild after edits."""

    def __init__(self, scene, *, ref=None, response=None):
        from scipy.sparse import diags

        th, T, lam, rise, J, lj = _linearize(scene, ref)
        if response is not None:
            # Frozen operating-point slope: account for current rebalancing
            # without extrapolating the marginal sheet derivative to a pour.
            if (
                not np.isfinite(response.residual_slope_V)
                or response.residual_slope_V <= 0
            ):
                raise ValueError("invalid power-balance slope")
            scale = response.target_slope_K_A / response.residual_slope_V
            if not (
                np.isfinite(scale)
                and response.residual_slope_V > 0
                and np.isclose(
                    scene.plan["ambient"] + rise, response.target_C, atol=1e-6, rtol=0
                )
            ):
                raise ValueError("unmatched converter response")
            d = mat.ALPHA_CU * scene.q
            l, j = th.solve_shifted(d, scene.s, d_cells=d, d_j=scene.s)
            extra = (
                -th.sheet_gradient(T, scale * l)
                * th.g_cu[:, None, None]
                / scene.grid.pitch**2
            )
            supplied = response.extra_sheet_K_mm2
            if supplied.shape != extra.shape or not np.allclose(
                supplied[:, scene.grid.active],
                extra[:, scene.grid.active],
                rtol=1e-6,
                atol=1e-9,
            ):
                raise ValueError("unmatched response field")
            lam = lam + scale * l
            lj = lj + scale * j
        self.grid = scene.grid
        self.target_C = float(scene.plan["ambient"] + rise)
        self.g = th.g
        self.copper = th.g_cu
        self.idx = th.idx
        self.temp = np.r_[th._cell_values(T), J]
        self.adjoint = np.r_[th._cell_values(lam), lj]
        self.packages = np.arange(th.n_cells, th.n)
        self.matrix = (
            th.A - diags(np.r_[mat.ALPHA_CU * th._cell_values(scene.q), scene.s])
        ).tocsr()

        self.marginal = -th.sheet_gradient(T, lam) * th.g_cu[:, None, None]
        self.star = _finite(th, T, lam, scene.q)[-1]
        self.basis = np.column_stack((self.temp, self.adjoint, np.ones_like(self.temp)))
        self.action = self.matrix @ self.basis
        self.gram = self.basis.T @ self.action

    def gain(self, layer, polygon, *, removed=None, rings=8, coarse=True):
        """K for one layer. Include any lost copper in a boundary exchange.

        Pass the complete new and old all-net copper
        unions as polygon and removed. Rasterize before differencing.
        A change of net alone still demands an electrical re-solve.

        The exact finite conductance delta D gives gain lambda' D (T + u),
        where (A + D) u = -D T. Solve for u only near the patch. The
        adjoint still transmits its effect to the original target. This
        ignores changes in DC distribution, peak location and refill.
        """
        from scipy.ndimage import binary_dilation
        from scipy.sparse import coo_matrix
        from scipy.sparse.linalg import spsolve

        if not isinstance(rings, int) or rings < 1:
            raise ValueError("positive integer rings required")
        m = self.grid
        k = m.names.index(layer)
        incoming = (
            m.cells_in(polygon) if not polygon.is_empty else np.zeros_like(m.active)
        )
        added = m.active & (m.lab[k] < 0) & incoming
        lost = np.zeros_like(added)
        if removed is not None and not removed.is_empty:
            lost = m.active & (m.lab[k] >= 0) & m.cells_in(removed) & ~incoming
        changed = added | lost
        if not changed.any():
            return 0.0
        # Include all layers locally for dielectric coupling and plated holes.
        region = binary_dilation(changed, iterations=rings) & m.active
        ids = np.r_[self.idx[:, region].ravel(), self.packages]
        local = np.full(region.shape, -1, dtype=int)
        local[region] = np.arange(region.sum()) + k * region.sum()
        old = self.g[k]
        new = old + self.copper[k] * (added.astype(float) - lost)
        edges = []
        for axis in (0, 1):
            a, b = (
                (np.s_[:-1, :], np.s_[1:, :])
                if axis == 0
                else (np.s_[:, :-1], np.s_[:, 1:])
            )
            take = (changed[a] | changed[b]) & m.active[a] & m.active[b]

            def conductance(g, a=a, b=b, take=take):
                x, y = g[a][take], g[b][take]
                return 2 * x * y / (x + y)

            edges.append(
                (local[a][take], local[b][take], conductance(new) - conductance(old))
            )
        i, j, w = (np.concatenate(x) for x in zip(*edges))
        D = coo_matrix(
            (np.r_[w, w, -w, -w], (np.r_[i, j, i, j], np.r_[i, j, j, i])),
            shape=(len(ids), len(ids)),
        ).tocsr()
        t = self.temp[ids]
        M = self.matrix[ids][:, ids] + D
        rhs = -(D @ t)
        if coarse:
            # Extend local corrections by board-wide modes (temperature,
            # adjoint and uniform rise). Eliminate the local unknowns first.
            X = self.basis[ids]
            F = self.action[ids] + D @ X
            G = self.gram + X.T @ (D @ X)
            sol = spsolve(M, np.column_stack((rhs, F)))
            z, Y = sol[:, 0], sol[:, 1:]
            c = np.linalg.lstsq(G - F.T @ Y, X.T @ rhs - F.T @ z, rcond=1e-10)[0]
            u = z + (X - Y) @ c
        else:
            u = spsolve(M, rhs)
        gain = self.adjoint[ids] @ (D @ (t + u))
        if not np.isfinite(gain):
            raise ArithmeticError("nonfinite patch response")
        return float(gain)


def finite_patches(
    scene, fills, cells, exits, *, ref=None, area=4.0, seeds=4, rings=8, response=None
):
    """Rank alternative connected pours by finite K, without approving geometry.

    Call anew on each placed, refilled and re-excited scene. The original
    adjoint and relaxed map both seed proposals. Keep distinct vector shapes
    even when they rasterize identically, as refill and finer grids may differ.
    """
    if not np.isfinite(area) or area <= 0 or not isinstance(seeds, int) or seeds < 1:
        raise ValueError("positive area and seed count required")
    model = PatchModel(scene, ref=ref, response=response)
    spacing = 0.275 * np.sqrt(area)
    proposals = []
    seen = set()
    for scores in (model.marginal, model.star):
        for net, layer, goal, shape, _ in _seeds(
            scene, fills, cells, exits, (area,), seeds, scores, spacing, vector=True
        ):
            key = net, layer, shape.wkb
            if key in seen:
                continue
            seen.add(key)
            gain = model.gain(layer, shape, rings=rings)
            if gain > 0:
                proposals.append((net, layer, goal, shape, gain))
    return sorted(proposals, key=lambda row: -row[-1])


def mesh_evidence(pairs, *, ref=None, tolerance_K=1e-6):
    """Diagnose ranking reversals for a single externally matched operating point.

    Supply (incumbent, challenger) summaries in order of decreasing pitch.
    This reports thermal ordering only. The caller must verify identical load
    provenance, DRC, exits, assembly, loss and all other package constraints.
    """
    from .thermal_opportunity import check_gain

    if not np.isfinite(tolerance_K) or tolerance_K < 0:
        raise ValueError("invalid temperature tolerance")
    gains = []
    pitches = []
    incomplete = False
    previous = None
    for before, after in pairs:
        check_gain({"gain_K": 0.0}, before, after)
        pitch = before["pitch_mm"]
        if not np.isfinite(pitch) or pitch <= 0 or (pitches and pitch >= pitches[-1]):
            raise ValueError("expected progressively finer grids")
        signature = (
            before["scope"],
            before["ambient_C"],
            before["h_W_m2K"],
            set(before["packages"]),
        )
        if previous and signature != previous:
            raise ValueError("unmatched scenarios")
        previous = signature
        for summary in (before, after):
            incomplete |= any(
                bool(summary.get(k))
                for k in (
                    "shortfalls",
                    "unresolved_rails",
                    "unresolved_packages",
                    "missing_networks",
                    "bridge_unallocated_W",
                )
            )

        def target(row, ref=ref):
            return (
                row["peak_rise_K"]
                if ref is None
                else row["packages"][ref]["junction_C"]
            )

        gain = target(before) - target(after)
        if not np.isfinite(gain):
            raise ValueError("nonfinite target")
        gains.append(gain)
        pitches.append(pitch)
    if len(gains) < 2:
        raise ValueError("need independent finer evidence")
    positive = max(gains) > tolerance_K
    negative = min(gains) < -tolerance_K
    if positive and negative:
        order = "reversal"
    elif min(gains) > tolerance_K:
        order = "challenger_cooler"
    elif max(gains) < -tolerance_K:
        order = "incumbent_cooler"
    else:
        order = "unresolved"
    return {
        "order": order,
        "gain_K": gains,
        "pitch_mm": pitches,
        "incomplete_inputs": incomplete,
        "verified": False,
    }
