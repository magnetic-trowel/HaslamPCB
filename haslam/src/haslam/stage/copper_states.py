# SPDX-License-Identifier: GPL-3.0-or-later
"""Operating-state DC screening for additive copper on one layer.

An operating state specifies signed terminal currents in A. Positive current
enters copper. Every row is an independent load case, never a heat sum.
"""

from dataclasses import dataclass
from math import ceil, isfinite

import numpy as np
from scipy import ndimage as ndi
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import splu
from shapely.ops import unary_union

from haslam import materials
from haslam.board.model import poly_to_rings

from .copper import _mask_polys, _rasterize, net_clearance


@dataclass
class Response:
    volts: np.ndarray
    watts: np.ndarray
    heat: np.ndarray


def solve_states(mask, contacts, currents, thickness_mm):
    """Contract each ideal metal terminal and factor the grounded sheet once.

    Each binary square shares one conductance t/rho with each face neighbor.
    The first terminal sets the voltage reference. An idle contact remains
    conducting, with zero net injection. Reject disconnected driven copper
    before contraction, so a contact cannot bridge an unresolved gap.
    """
    metal = np.asarray(mask)
    pads = np.asarray(contacts)
    loads = np.asarray(currents, float)
    if (
        metal.ndim != 2
        or metal.dtype != bool
        or pads.dtype != bool
        or pads.ndim != 3
        or pads.shape[1:] != metal.shape
        or len(pads) < 2
        or not np.all(pads.any(axis=(1, 2)))
        or (pads.sum(axis=0) > 1).any()
        or (pads & ~metal).any()
    ):
        raise ValueError("invalid or overlapping terminal masks")
    if (
        loads.ndim != 2
        or not len(loads)
        or loads.shape[1] != len(pads)
        or not np.isfinite(loads).all()
        or not np.all(loads.max(axis=1) > 0)
        or not np.all(abs(loads.sum(axis=1)) <= 1e-10 * np.abs(loads).max(axis=1))
        or not isfinite(thickness_mm)
        or thickness_mm <= 0
    ):
        raise ValueError("invalid or unbalanced operating state")
    labels, _ = ndi.label(metal)
    terminals = pads.any(axis=0)
    live = labels == labels[terminals][0]
    if not live[terminals].all():
        raise ValueError("open path")
    ids = np.full(metal.shape, -1)
    for k, pad in enumerate(pads):
        if ndi.label(pad)[1] != 1:
            raise ValueError("disconnected terminal")
        ids[pad] = k
    free = live & ~terminals
    count = len(pads) + int(free.sum())
    ids[free] = np.arange(len(pads), count)
    pixels = np.arange(metal.size).reshape(metal.shape)
    a, b = np.hstack([(v[:-1].ravel(), v[1:].ravel()) for v in (pixels, pixels.T)])
    u, v = ids.flat[a], ids.flat[b]
    ok = (u >= 0) & (v >= 0) & (u != v)
    u, v, a, b = (x[ok] for x in (u, v, a, b))
    g = thickness_mm / materials.RHO_CU_OHM_MM
    ones = np.full(len(u), g)
    lap = coo_matrix(
        (np.r_[ones, ones, -ones, -ones], (np.r_[u, v, u, v], np.r_[u, v, v, u])),
        shape=(count, count),
    ).tocsc()
    rhs = np.zeros((count, len(loads)))
    rhs[: len(pads)] = loads.T
    potential = np.zeros_like(rhs)
    potential[1:] = splu(lap[1:, 1:]).solve(rhs[1:])
    residual = np.max(abs(lap @ potential - rhs), axis=0)
    if not np.all(residual <= 1e-7 * np.max(abs(loads), axis=1)):
        raise ArithmeticError("current balance")
    half = g / 2 * (potential[u] - potential[v]) ** 2
    maps = np.array(
        [
            np.bincount(np.r_[a, b], np.r_[q, q], minlength=metal.size).reshape(
                metal.shape
            )
            for q in half.T
        ]
    )
    volts = potential[: len(pads)].T
    power = (volts * loads).sum(axis=1)
    if not np.all(power > 0) or not np.allclose(
        maps.sum(axis=(1, 2)), power, rtol=1e-8, atol=0
    ):
        raise ArithmeticError("power balance")
    return Response(volts, power, maps)


@dataclass
class Addition:
    parts: tuple
    area_mm2: float
    predicted: Response
    target: tuple[str, str] | None = None
    feature_mm: float | None = None

    def zones(self, board, net, layer, minimum):
        """Yield to other zones. Caller must reserve priority zero first."""
        if (
            not net
            or (self.target is not None and self.target != (net, layer))
            or (self.feature_mm is not None and minimum != self.feature_mm)
            or layer not in board.stackup.copper
            or not isfinite(minimum)
            or minimum <= 0
            or minimum < board.rules.track_min
            or any(not z.priority and layer in (z.layers or []) for z in board.zones)
        ):
            raise ValueError("check layer, minimum and zone priorities")
        return [
            (
                net,
                layer,
                poly_to_rings(p),
                "stage-states",
                0,
                minimum,
                {"clearance": net_clearance(board, net)},
            )
            for p in self.parts
        ]


class StateWindow:
    """One connected conductor and clearance-trimmed design region, in mm.

    Contacts must be distinct physical regions of the fixed conductor.
    Supply explicit currents, including zeros for idle terminals.
    """

    def __init__(
        self, fixed, design, contacts, currents, *, pitch, minimum, thickness_mm
    ):
        if (
            not all(isfinite(x) and x > 0 for x in (pitch, minimum, thickness_mm))
            or fixed.geom_type != "Polygon"
            or fixed.is_empty
            or not fixed.is_valid
            or design.is_empty
            or not design.is_valid
        ):
            raise ValueError("invalid geometry")
        self.target = None
        self.fixed, self.design = fixed, design
        self.pitch, self.minimum, self.thickness = pitch, minimum, thickness_mm
        x, y, r, t = fixed.union(design).bounds
        self.grid = x, y, ceil((r - x) / pitch), ceil((t - y) / pitch), pitch
        if self.grid[2] * self.grid[3] > 100000:
            raise ValueError("reduce window")
        self.base = self.mask(fixed)
        self.allowed = self.mask(design.buffer(-0.71 * pitch - 2e-6))
        self.contacts = [self.mask(p) & self.base for p in contacts]
        self.currents = np.array(currents, float)
        self.baseline = self.solve(self.base)

    @classmethod
    def from_exit_window(cls, window, lands, states):
        """Adapt copper_topology.exit_window with explicit current roles.

        Supply a mapping from pad identities to physical contact polygons.
        None identifies the exit in each signed-current mapping. Require a
        value for every contact, even idle pads. Omit non-electrical lands
        from the contact map entirely while preserving their fixed copper.
        """
        if not window.target or None in lands or not lands:
            raise ValueError("expected bound window and distinct land identities")
        keys = [None, *lands]
        rows = []
        for state in states:
            if set(state) != set(keys):
                raise ValueError("missing or unknown terminal")
            rows.append([state[key] for key in keys])
        obj = cls(
            window.fixed,
            window.design,
            [window.sink, *lands.values()],
            rows,
            pitch=window.pitch,
            minimum=window.minimum,
            thickness_mm=window.thickness_um / 1000,
        )
        obj.target = window.target
        return obj

    def mask(self, g):
        return _rasterize(g, *self.grid)

    def solve(self, mask):
        return solve_states(mask, self.contacts, self.currents, self.thickness)

    def _geometry(self, raw):
        shape = _mask_polys(raw & self.allowed, *self.grid[:2], self.pitch)
        if shape is None:
            return ()
        r = self.minimum / 2
        opened = shape.buffer(-r).buffer(r)
        parts = []
        for p in getattr(opened, "geoms", [opened]):
            simple = p.simplify(self.pitch / 12)
            if (
                self.design.covers(simple)
                and simple.hausdorff_distance(p) <= self.pitch / 12
            ):
                p = simple
            if (
                self.design.covers(p)
                and p.intersection(self.fixed).area > 0
                and p.difference(self.fixed).area > 1e-8
            ):
                parts.append(p)
        return tuple(parts)

    def full_space(self):
        """Return the reachable manufacturing-cleaned design space.

        Operate on the original vector boundaries. A one-micron inset
        accommodates writer rounding. No raster erosion or area target.
        """
        r = self.minimum / 2
        opened = self.design.buffer(-r - 0.001).buffer(r)
        parts = tuple(
            p
            for p in getattr(opened, "geoms", [opened])
            if p.intersection(self.fixed).area > 0 and p.difference(self.fixed).area > 0
        )
        if not parts:
            raise ValueError("no attached manufacturable space")
        shape = unary_union(parts)
        if not self.design.covers(shape):
            raise ValueError("opening crossed a protected boundary")
        return Addition(
            parts,
            shape.difference(self.fixed).area,
            self.solve(self.base | self.mask(shape)),
            self.target,
            self.minimum,
        )

    def trim_trial(self, full, resolution_W):
        """Propose removing low-dissipation regions from a full-space trial.

        Rank pixels by the largest fraction of any state's measured power
        resolution. This is a first-order screen only. Removing material
        redistributes current and changes heat spreading. Compare all
        measured states after refill before accepting a smaller shape.
        """
        limits = np.asarray(resolution_W, float)
        if (
            limits.shape != self.baseline.watts.shape
            or not np.isfinite(limits).all()
            or np.any(limits <= 0)
            or full.target != self.target
        ):
            raise ValueError("missing resolution or mismatched target")
        shape = unary_union(full.parts)
        if not self.design.covers(shape):
            raise ValueError("trial outside allowed space")
        mask = self.mask(shape) | self.base
        fields = self.solve(mask)
        available = np.flatnonzero(mask & ~self.base)
        cost = (fields.heat / limits[:, None, None]).max(axis=0)
        order = available[np.argsort(cost.flat[available], kind="stable")]
        # Sum of per-cell maxima bounds the removed *original* energy
        # for every state, but cannot bound the redistributed loss.
        n = np.searchsorted(np.cumsum(cost.flat[order]), 1.0, side="right")
        if not n:
            raise ValueError("no unresolved region")
        remove = np.zeros_like(mask)
        remove.flat[order[:n]] = True
        cut = _mask_polys(remove, *self.grid[:2], self.pitch)
        r = self.minimum / 2
        trial = shape.difference(cut).buffer(-r).buffer(r).intersection(shape)
        parts = tuple(
            p
            for p in getattr(trial, "geoms", [trial])
            if p.intersection(self.fixed).area > 0 and p.difference(self.fixed).area > 0
        )
        if not parts:
            raise ValueError("trim erased all additions")
        retained = unary_union(parts)
        return Addition(
            parts,
            retained.difference(self.fixed).area,
            self.solve(self.base | self.mask(retained)),
            self.target,
            self.minimum,
        )

    def propose(self, area_mm2=None, method="envelope", steps=8):
        """Use all available space by default. An explicit area budget is for
        controlled comparisons or an actual physical constraint.

        Recompute dissipation after each growth step. Weight each operating
        state's heat by its share of the fourth-power loss objective's
        derivative. The nominal control sees the first state only.
        """
        if area_mm2 is None:
            return self.full_space()
        if (
            method not in ("uniform", "nominal", "envelope")
            or not isfinite(area_mm2)
            or area_mm2 <= 0
            or steps < 1
        ):
            raise ValueError("invalid growth request")
        available = self.allowed & ~self.base
        if not available.any():
            raise ValueError("no design space")
        order = []
        mask = self.base.copy()
        target = min(ceil(area_mm2 / self.pitch**2), int(available.sum()))
        batch = ceil(target / steps)
        # Leave headroom for fixed-cell overlap and losses during opening.
        target = min(ceil(1.6 * target), int(available.sum()))
        while len(order) < target:
            if method == "uniform":
                score = -ndi.distance_transform_edt(~self.base)
            else:
                result = self.solve(mask)
                if method == "nominal":
                    heat = result.heat[0]
                else:
                    weights = (result.watts / result.watts.max()) ** 3
                    heat = np.einsum("i,ijk->jk", weights, result.heat)
                score = ndi.gaussian_filter(
                    heat, max(1.0, self.minimum / self.pitch), mode="constant"
                )
            frontier = np.flatnonzero(ndi.binary_dilation(mask) & available & ~mask)
            if not len(frontier):
                break
            best = frontier[
                np.argsort(-score.flat[frontier], kind="stable")[
                    : min(batch, target - len(order))
                ]
            ]
            mask.flat[best] = True
            order.extend(best)
        # Correct for partial fixed cells and rounding. Each trial is checked
        # against exact area, even if morphology makes the response nonmonotone.
        lo, hi = 0, len(order)
        chosen = None
        while hi > lo:
            n = hi if chosen is None and hi == len(order) else (lo + hi + 1) // 2
            raw = self.base.copy()
            raw.flat[order[:n]] = True
            parts = self._geometry(raw)
            area = sum(p.difference(self.fixed).area for p in parts)
            if area > area_mm2:
                hi = n - 1
            else:
                lo = n
                if parts:
                    chosen = (parts, area)
        if chosen is None:
            raise ValueError("no attached addition within budget")
        parts, area = chosen
        return Addition(
            parts,
            area,
            self.solve(self.base | self.mask(unary_union(parts))),
            self.target,
            self.minimum,
        )


def screen_gain(reference, candidate, *, rise_limit_K):
    """Compare independently verified sheet measurements on matched meshes.

    Input maps (pitch_mm -> {state_id: {mW, mV, rise_K}}) must describe
    the same loads and contacts. Return a reason to keep the reference,
    or None for a relative improvement worth full stage qualification.
    The mesh spread is a sensitivity check, not a rigorous error bound.
    """
    if not isfinite(rise_limit_K) or rise_limit_K <= 0:
        raise ValueError("invalid rise limit")
    if not reference or len(reference) < 2 or reference.keys() != candidate.keys():
        return "unmatched meshes"
    states = next(iter(reference.values())).keys()
    if not states:
        return "missing states"
    gains = []
    for pitch, old in reference.items():
        new = candidate[pitch]
        if (
            not isfinite(pitch)
            or pitch <= 0
            or states != old.keys()
            or states != new.keys()
        ):
            return "unmatched states"
        for key in ("mW", "mV", "rise_K"):
            values = [[row.get(key) for row in data.values()] for data in (old, new)]
            if any(
                v is None or not isfinite(v) or v <= 0
                for group in values
                for v in group
            ):
                return "missing or invalid measurement"
            before, after = map(max, values)
            if key == "mW":
                gains.append(before - after)
            elif after > before * (1 + 1e-9):
                return f"worse peak {key}"
        if any(old[k]["rise_K"] <= rise_limit_K < new[k]["rise_K"] for k in states):
            return "new thermal violation"
    if min(gains) <= 0:
        return "loss did not improve on every mesh"
    if min(gains) <= max(gains) - min(gains):
        return "mesh sensitive"
    return None


def unresolved_change(full, smaller, *, rise_limit_K):
    """Is the full-space advantage below mesh sensitivity in every state?

    Require independently refilled measurements with unchanged terminals.
    Never trade a passing state for a new thermal violation. Numerical
    agreement says nothing about model bias or manufacturing tolerances.
    """
    if not isfinite(rise_limit_K) or rise_limit_K <= 0:
        raise ValueError("invalid rise limit")
    if len(full) < 2 or full.keys() != smaller.keys():
        return False
    states = next(iter(full.values())).keys()
    if not states or any(
        not isfinite(h)
        or h <= 0
        or full[h].keys() != states
        or smaller[h].keys() != states
        for h in full
    ):
        return False
    for state in states:
        for key in ("mW", "mV", "rise_K"):
            ref = np.array([full[h][state].get(key) for h in full], float)
            trial = np.array([smaller[h][state].get(key) for h in full], float)
            if (
                not np.all(np.isfinite([ref, trial]))
                or np.any(ref <= 0)
                or np.any(trial <= 0)
                or np.max(trial - ref) > np.ptp(ref)
            ):
                return False
            if key == "rise_K" and np.any(
                (ref <= rise_limit_K) & (trial > rise_limit_K)
            ):
                return False
    return True
