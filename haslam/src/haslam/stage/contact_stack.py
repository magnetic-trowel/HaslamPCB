# SPDX-License-Identifier: GPL-3.0-or-later
"""Explicit plated interconnects on finite-contact DC sheets."""

from dataclasses import dataclass

import numpy as np
import shapely as sh
from scipy.sparse import coo_matrix

from haslam import materials

from .contact_sheet import ContactSheet, Result, _Foil


@dataclass(frozen=True)
class Barrel:
    key: str
    xy: tuple[float, float]
    drill_mm: float
    plating_mm: float
    span_mm: float
    start: str
    end: str
    # Mean temperature of each half, in start-to-end order. These are
    # prescribed material conditions, not temperatures inferred from pads.
    half_mean_C: tuple[float, float] = (materials.T_REF_C, materials.T_REF_C)


@dataclass(frozen=True)
class StackResult(Result):
    barrel_A: np.ndarray
    barrel_W: np.ndarray
    span_keys: tuple

    @property
    def spans(self):
        """Per state, signed positive from start to end. Power is unsigned."""
        return {
            key: (self.barrel_A[:, i], self.barrel_W[:, i])
            for i, key in enumerate(self.span_keys)
        }

    @property
    def board_W(self):
        return super().board_W + self.barrel_W.sum(1)


def _remap(matrix, index, size):
    c = matrix.tocoo()
    return coo_matrix(
        (c.data, (index[c.row], index[c.col])), shape=(size, size)
    ).tocsc()


class ContactStack(ContactSheet):
    """Connected metal polygons keyed by unique sheet ID.

    sheets maps ID to (undrilled polygon, thickness_mm). contacts maps
    physical ID to (sheet ID, wetting polygon), in solver order.
    Each barrel joins exactly two sheets, with ideal conducting rims.
    """

    def __init__(self, sheets, contacts, barrels, *, pitch_mm, levels=0):
        self.barrels = tuple(barrels)
        self._rebuild = (
            (dict(sheets), dict(contacts), self.barrels),
            {"pitch_mm": pitch_mm, "levels": levels},
        )
        if (
            len(sheets) < 2
            or len(contacts) < 2
            or not self.barrels
            or not all(
                isinstance(i, str) and i
                for i in [*contacts, *sheets, *[b.key for b in self.barrels]]
            )
        ):
            raise ValueError("invalid stack IDs")
        self.tags = [(layer, key) for key, (layer, _) in contacts.items()]
        if any(layer not in sheets for layer, _ in self.tags):
            raise ValueError("unknown sheet")
        holes = {k: {} for k in sheets}
        graph = {k: set() for k in sheets}
        paths = {}
        areas = []
        for b in self.barrels:
            if (
                b.start == b.end
                or b.start not in sheets
                or b.end not in sheets
                or len(b.xy) != 2
                or not np.isfinite(b.xy).all()
                or not all(
                    0 < x < np.inf for x in (b.span_mm, b.drill_mm, b.plating_mm)
                )
            ):
                raise ValueError("invalid via")
            # Repeated UUIDs must describe consecutive spans of one hole.
            path = paths.setdefault(b.key, [b.start])
            if path[-1] != b.start or b.end in path:
                raise ValueError("inconsistent barrel path")
            path.append(b.end)
            hole = sh.Point(b.xy).buffer(b.drill_mm / 2, quad_segs=16)
            for layer in (b.start, b.end):
                if b.key in holes[layer]:
                    if not hole.equals_exact(holes[layer][b.key], 0):
                        raise ValueError("inconsistent barrel geometry")
                    continue
                if not sh.contains_properly(sheets[layer][0], hole) or any(
                    hole.intersects(q) for q in holes[layer].values()
                ):
                    raise ValueError("missing or overlapping rim")
                holes[layer][b.key] = hole
            graph[b.start].add(b.end)
            graph[b.end].add(b.start)
            areas.append(materials.barrel_area_mm2(b.drill_mm, b.plating_mm))
        reached = set()
        todo = [next(iter(graph))]
        while todo:
            layer = todo.pop()
            reached.add(layer)
            todo.extend(graph[layer] - reached)
        if len(reached) != len(graph):
            raise ValueError("disconnected sheets")
        self.rho = materials.RHO_CU_OHM_MM
        self.cross_mm2 = np.array(areas)
        self.resistance = (
            self.rho * np.array([b.span_mm for b in self.barrels]) / self.cross_mm2
        )
        temperature = np.asarray([b.half_mean_C for b in self.barrels], dtype=float)
        scale = 1 + materials.ALPHA_CU * (temperature - materials.T_REF_C)
        if scale.shape != (len(self.barrels), 2) or not np.all(
            np.isfinite(scale) & (scale > 0)
        ):
            raise ValueError("invalid half-barrel temperatures")
        self.half_ohm = self.resistance[:, None] * (scale / 2)
        self.resistance = self.half_ohm.sum(axis=1)
        if not np.all(np.isfinite(self.resistance) & (self.resistance > 0)):
            raise ValueError("invalid span resistance")
        self.n = 0
        self.faces = []
        parts = []
        rims = {}
        offset = 0
        for layer, (poly, t) in sheets.items():
            metal = poly - sh.union_all(list(holes[layer].values()))
            active = [i for i, (name, _) in enumerate(self.tags) if name == layer]
            pads = [contacts[self.tags[i][1]][1] for i in active]
            part = _Foil(metal, pads, pitch_mm=pitch_mm, thickness_mm=t, levels=levels)
            idx = np.arange(part.n)
            claimed = np.zeros(part.n, bool)
            ring_nodes = {}
            for name, hole in holes[layer].items():
                mask = sh.dwithin(sh.points(part.points), hole.boundary, 2e-7)
                if mask.sum() < 64 or np.any(claimed[mask]):
                    raise ValueError("unresolved rim")
                claimed[mask] = True
                ring_nodes[name] = np.flatnonzero(mask)[0]
                idx[mask] = ring_nodes[name]
            idx = np.unique(idx, return_inverse=True)[1] + self.n
            for name, hole in holes[layer].items():
                rims[layer, name] = idx[ring_nodes[name]]
            self.n = int(idx.max() + 1)
            parts.append((part, idx, active))
            self.faces.append((layer, slice(offset, offset + len(part.ids))))
            offset += len(part.ids)
        self.ends = np.array(
            [[rims[b.start, b.key], rims[b.end, b.key]] for b in self.barrels]
        )
        i, j = self.ends.T
        y = 1 / self.resistance
        size = self.n + len(contacts)
        self.matrix = coo_matrix(
            (np.r_[y, y, -y, -y], (np.r_[i, j, i, j], np.r_[i, j, j, i])),
            shape=(size, size),
        ).tocsc()
        self.links = [None] * len(contacts)
        self.samples = [None] * len(contacts)
        self.sizes = [None] * len(contacts)
        for part, idx, active in parts:
            index = np.r_[idx, self.n + np.array(active, dtype=int)]
            self.matrix += _remap(part.matrix, index, size)
            for j, t in enumerate(active):
                self.links[t] = _remap(part.links[j], index, size)
                vertices, *rest = part.samples[j]
                self.samples[t] = (index[vertices], *rest)
                self.sizes[t] = part.sizes[j]
        self.ids = np.concatenate([idx[p.ids] for p, idx, _ in parts])
        for name in ("grad", "factor", "centroids"):
            setattr(self, name, np.concatenate([getattr(p, name) for p, _, _ in parts]))

    def _barrels(self, out, v):
        i, j = self.ends.T
        current = (v[i] - v[j]).T / self.resistance
        heat = current**2 * self.resistance
        balance = {layer: np.zeros(len(out.volts)) for layer, _ in self.faces}
        for (layer, _), amps in zip(self.tags, out.contact_A.T):
            balance[layer] += amps
        for b, amps in zip(self.barrels, current.T):
            balance[b.start] -= amps
            balance[b.end] += amps
        if not np.allclose(list(balance.values()), 0, atol=1e-7):
            raise ArithmeticError("sheet current imbalance")
        keys = tuple((b.key, b.start, b.end) for b in self.barrels)
        packets = [
            (
                layer,
                keys[k],
                np.array([b.xy]),
                current[:, k : k + 1].T ** 2 * self.half_ohm[k, side],
            )
            for k, b in enumerate(self.barrels)
            for side, layer in enumerate((b.start, b.end))
        ]
        return StackResult(
            **vars(out), barrel_A=current, barrel_W=heat, span_keys=keys
        ), packets
