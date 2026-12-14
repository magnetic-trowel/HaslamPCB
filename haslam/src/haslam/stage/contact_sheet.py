# SPDX-License-Identifier: GPL-3.0-or-later
"""Finite specific contact resistance on a single continuous DC sheet."""

from dataclasses import dataclass

import numpy as np
import shapely as sh
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import splu

from haslam import materials

from .contact_mesh import nested_mesh


@dataclass(frozen=True)
class Result:
    volts: np.ndarray
    copper_W: np.ndarray
    interface_W: np.ndarray
    peak_sheet_A_mm2: np.ndarray
    rms_contact_A_mm2: np.ndarray
    contact_A: np.ndarray
    lead_W: np.ndarray
    nodes: int

    @property
    def total_W(self):
        return self.board_W + self.lead_W.sum(1)

    @property
    def board_W(self):
        return self.copper_W + self.interface_W.sum(1)


class _Foil:
    """One connected mesh, possibly without external terminals."""

    def __init__(self, metal, contacts, *, pitch_mm, thickness_mm, levels=0):
        if (
            metal.geom_type != "Polygon"
            or not metal.is_valid
            or metal.is_empty
            or not all(0 < x < np.inf for x in (pitch_mm, thickness_mm))
        ):
            raise ValueError("invalid sheet")
        tri, points, ids = nested_mesh(metal, pitch_mm, levels)
        self.points = points
        self.ids = ids.reshape(-1, 3)
        self.n = len(points)
        edges = tri[:, 1:] - tri[:, :1]
        self.area = abs(np.linalg.det(edges)) / 2
        if np.any(self.area <= 0) or not np.isclose(
            self.area.sum(), metal.area, rtol=1e-6, atol=1e-10
        ):
            raise ValueError("degenerate mesh")
        # Row k of grad maps triangle potentials to dV/dx or dV/dy.
        self.grad = np.linalg.inv(edges) @ np.array([[-1, 1, 0], [-1, 0, 1]])
        self.rho = materials.RHO_CU_OHM_MM
        self.factor = self.area * thickness_mm / self.rho
        k = (self.grad.transpose(0, 2, 1) @ self.grad) * self.factor[:, None, None]
        i, j = np.broadcast_arrays(self.ids[:, :, None], self.ids[:, None, :])
        self.matrix = coo_matrix(
            (k.ravel(), (i.ravel(), j.ravel())), shape=(self.n + len(contacts),) * 2
        ).tocsc()
        self.centroids = tri.mean(1)
        self.samples = []
        self.links = []
        self.sizes = []
        polys = sh.polygons(tri)
        for t, pad in enumerate(contacts):
            if (
                not pad.is_valid
                or pad.area <= 0
                or not metal.covers(pad)
                or any(pad.intersection(q).area > 0 for q in contacts[:t])
            ):
                raise ValueError("contact outside copper or overlapping")
            # On each clipped subtriangle the three edge midpoints
            # integrate quadratic products of linear basis functions exactly.
            idx = np.flatnonzero(sh.intersects(polys, pad))
            clip = sh.intersection(polys[idx], pad)
            parts, parent = sh.get_parts(
                sh.constrained_delaunay_triangles(clip), return_index=True
            )
            sub = sh.get_coordinates(parts).reshape(-1, 4, 2)
            a = sh.area(parts)
            if not len(a) or not np.isclose(a.sum(), pad.area, rtol=1e-5, atol=1e-12):
                raise ValueError("unresolved contact")
            cells = idx[parent]
            center = (sub[:, 1:] + sub[:, :-1]) / 2
            w = (center - tri[cells, :1]) @ self.grad[cells]
            w[:, :, 0] += 1
            diff = np.concatenate((w, -np.ones((*w.shape[:2], 1))), axis=2)
            mass = (diff.transpose(0, 2, 1) @ diff) * a[:, None, None] / 3
            vertices = np.column_stack((self.ids[cells], np.full(len(a), self.n + t)))
            i, j = np.broadcast_arrays(vertices[:, :, None], vertices[:, None, :])
            self.links.append(
                coo_matrix(
                    (mass.ravel(), (i.ravel(), j.ravel())), shape=self.matrix.shape
                ).tocsc()
            )
            self.samples.append((vertices, diff, a / 3, center))
            self.sizes.append(pad.area)


class ContactSheet(_Foil):
    """Full copper polygon including lands. Contacts are physical wetting regions.

    Contact order defines terminal order. Each terminal is an equipotential
    above a resistive interface. The underlying foil remains continuous.
    """

    def __init__(
        self,
        metal,
        contacts,
        *,
        pitch_mm,
        thickness_mm,
        layer=None,
        contact_ids=None,
        levels=0,
    ):
        if len(contacts) < 2:
            raise ValueError("invalid sheet")
        super().__init__(
            metal, contacts, pitch_mm=pitch_mm, thickness_mm=thickness_mm, levels=levels
        )
        labels = tuple(range(len(contacts)) if contact_ids is None else contact_ids)
        if len(labels) != len(contacts) or len(set(labels)) != len(labels):
            raise ValueError("missing or duplicate contact identities")
        self._rebuild = (
            (metal, tuple(contacts)),
            {
                "pitch_mm": pitch_mm,
                "thickness_mm": thickness_mm,
                "layer": layer,
                "contact_ids": labels,
                "levels": levels,
            },
        )
        self.faces = [(layer, slice(None))]
        self.tags = [(layer, i) for i in labels]

    def refined(self):
        """Construct the next nested resolution on this same physical geometry."""
        args, kw = self._rebuild
        return type(self)(*args, **dict(kw, levels=kw["levels"] + 1))

    def _barrels(self, out, v):
        return out, []

    def solve(
        self,
        amps,
        specific_ohm_mm2,
        *,
        groups=None,
        lead_ohm=0.0,
        deposit=None,
        tagged=None,
        signed=None,
    ):
        """Balanced state by terminal currents and positive specific resistance.

        groups maps physical contacts to zero-based ideal package nodes.
        Each current column and voltage column refers to a node. Physical
        contact currents, interface power and RMS remain in contact order.
        lead_ohm is a scalar or per-contact star resistance to the node.
        Lead heat is reported separately and excluded from board_W.
        Optional deposit(xy_mm, watts) receives positions (N,2) and
        nonnegative local heat (N,states), including the full interface.
        Alternatively tagged(kind, layer, physical_id, xy_mm, watts)
        identifies foil, interface and barrel contributions. Never sum both.
        signed(kind, layer, key, xy_mm, basis) receives signed energy
        factors (samples, components, drives) in sqrt(W), including leads.
        Lead xy is None. Contract once with the full current second moment.
        Discard all callbacks if the solve fails.
        """
        a = np.asarray(amps, float)
        r = np.broadcast_to(np.asarray(specific_ohm_mm2, float), (len(self.links),))
        g = np.arange(len(r)) if groups is None else np.asarray(groups)
        if (
            g.shape != r.shape
            or g.dtype.kind not in "iu"
            or not np.array_equal(np.unique(g), np.arange(len(np.unique(g))))
        ):
            raise ValueError("invalid contact grouping")
        count = len(np.unique(g))
        leads = np.broadcast_to(np.asarray(lead_ohm, float), r.shape)
        if not np.isfinite(leads).all() or np.any(leads < 0):
            raise ValueError("invalid lead resistance")
        if (
            a.ndim != 2
            or not len(a)
            or a.shape[1] != count
            or not np.isfinite(a).all()
            or np.any(abs(a.sum(1)) > 1e-10)
            or not np.isfinite(r).all()
            or np.any(r <= 0)
        ):
            raise ValueError("invalid loading or interface")
        k = self.matrix
        for link, resistance in zip(self.links, r):
            k = k + link / resistance
        # Contract ideal ties. Give each lossy lead a separate land node
        # between the package group and the distributed interface.
        lossy = np.flatnonzero(leads > 0)
        first = self.n + len(lossy)
        pin = first + g.astype(int)
        land = pin.copy()
        land[lossy] = self.n + np.arange(len(lossy))
        lift = np.r_[np.arange(self.n), land]
        if groups is not None or len(lossy):
            projection = coo_matrix(
                (np.ones(len(lift)), (np.arange(len(lift)), lift)),
                shape=(len(lift), first + count),
            ).tocsc()
            k = projection.T @ k @ projection
        if len(lossy):
            i, j = pin[lossy], land[lossy]
            y = 1 / leads[lossy]
            k = (
                k
                + coo_matrix(
                    (np.r_[y, y, -y, -y], (np.r_[i, j, i, j], np.r_[i, j, j, i])),
                    shape=k.shape,
                ).tocsc()
            )
        rhs = np.zeros((k.shape[0], len(a)))
        rhs[first:] = a.T
        v = np.zeros_like(rhs)
        factor = splu(k[:-1, :-1].tocsc())
        v[:-1] = factor.solve(rhs[:-1])
        if not np.allclose(k @ v, rhs, atol=1e-8):
            # On long thin meshes avoid cancellation of a large diagonal
            # against its neighbors. All elements conserve charge, so each
            # matrix row sums to zero. Reuse the LU for iterative refinement.
            edges = k.tocoo()
            v = v.astype(np.longdouble)
            previous = np.inf
            while True:
                flow = np.zeros_like(v)
                for state in range(len(a)):
                    delta = v[edges.col, state] - v[edges.row, state]
                    np.add.at(flow[:, state], edges.row, edges.data * delta)
                if np.allclose(flow, rhs, atol=1e-8):
                    break
                residual = rhs - flow
                norm = np.max(abs(residual))
                if norm >= previous or not np.isfinite(norm):
                    raise ArithmeticError("current imbalance")
                previous = norm
                v[:-1] += factor.solve(residual[:-1].astype(float))
            v = v.astype(float)
        volts = v[first:].T
        lead_drop = (v[pin] - v[land]).T
        v = v[lift]
        currents = []
        field = self.grad @ v[self.ids]
        e2 = (field**2).sum(1)
        copper = self.factor @ e2
        chunks = []
        samples = []
        films = []
        for (vertices, diff, area, center), resistance in zip(self.samples, r):
            drop = diff @ v[vertices]
            currents.append(-area @ drop.sum(1) / resistance)
            local = drop**2 * (area / resistance)[:, None, None]
            chunks.append(local.sum(axis=(0, 1)))
            if signed is not None:
                films.append(
                    (
                        center.reshape(-1, 2),
                        (drop * np.sqrt(area / resistance)[:, None, None]).reshape(
                            -1, 1, len(a)
                        ),
                    )
                )
            if deposit is not None or tagged is not None:
                samples.append((center.reshape(-1, 2), local.reshape(-1, len(a))))
        power = np.stack(chunks, axis=1)
        physical = np.stack(currents, axis=1)
        check = np.zeros_like(a)
        np.add.at(check.T, g, physical.T)
        if not np.allclose(check, a, rtol=1e-7, atol=1e-8):
            raise ArithmeticError("contact imbalance")
        if not np.allclose(physical * leads, lead_drop, rtol=1e-7, atol=1e-11):
            raise ArithmeticError("lead imbalance")
        out = Result(
            volts,
            copper,
            power,
            np.sqrt(e2.max(0)) / self.rho,
            np.sqrt(power / (r * self.sizes)),
            physical,
            physical**2 * leads,
            self.n,
        )
        out, packets = self._barrels(out, v)
        if not np.allclose(out.total_W, (a * out.volts).sum(1), rtol=1e-7, atol=1e-12):
            raise ArithmeticError("energy imbalance")
        if signed is not None:
            for layer, section in self.faces:
                signed(
                    "foil",
                    layer,
                    None,
                    self.centroids[section].copy(),
                    field[section] * np.sqrt(self.factor[section])[:, None, None],
                )
            for j, ((layer, key), (xy, factors)) in enumerate(
                zip(self.tags, films, strict=True)
            ):
                signed("interface", layer, key, xy.copy(), factors)
                signed(
                    "lead",
                    layer,
                    key,
                    None,
                    (physical[:, j] * np.sqrt(leads[j]))[None, None, :],
                )
            if packets:
                for j, barrel in enumerate(self.barrels):
                    for side, layer in enumerate((barrel.start, barrel.end)):
                        values = out.barrel_A[:, j] * np.sqrt(self.half_ohm[j, side])
                        signed(
                            "barrel",
                            layer,
                            out.span_keys[j],
                            np.array([barrel.xy]),
                            values[None, None, :].copy(),
                        )
        if deposit is not None:
            deposit(self.centroids.copy(), self.factor[:, None] * e2)
            for xy, heat in samples:
                deposit(xy.copy(), heat)
            for layer, key, xy, heat in packets:
                deposit(xy.copy(), heat.copy())
        if tagged is not None:
            for layer, section in self.faces:
                tagged(
                    "foil",
                    layer,
                    None,
                    self.centroids[section].copy(),
                    self.factor[section, None] * e2[section],
                )
            for (layer, key), (xy, heat) in zip(self.tags, samples):
                tagged("interface", layer, key, xy.copy(), heat)
            for layer, key, xy, heat in packets:
                tagged("barrel", layer, key, xy, heat)
        return out
