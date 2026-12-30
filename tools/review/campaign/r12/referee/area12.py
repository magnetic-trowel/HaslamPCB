# SPDX-License-Identifier: GPL-3.0-or-later
"""Supplementary cut-cell thermal balance. Never replaces a primary receipt.

Geometry is in mm. G in W/K. The outside faces lose heat by the declared film.
Plated holes use the same full-cell dielectric and barrel convention as v32.
"""
from __future__ import annotations

import math
import numpy as np
from scipy import sparse
from scipy.sparse import linalg as sla
import shapely as sh
from haslam.board import transform
from haslam.place.legalize import hole_shape
from haslam.em import thermal as th


def laminate(board):
    holes = [transform.place_geom(hole_shape(p), fp.x, fp.y, fp.rot, fp.side)
             for fp in board.footprints for p in fp.pads
             if p.kind == "np_thru_hole" and p.drill]
    shape = sh.union_all(board.outline)
    if holes:
        shape = shape.difference(sh.union_all(holes))
    if not shape.is_valid or not shape.area:
        raise ValueError("empty or invalid substrate")
    return shape


def _cells_near(m, domain):
    # Every edge is sampled at intervals <= half a pitch. Including all eight
    # neighbors of each sample therefore includes every intersected rectangle.
    jmax, imax = m.lab.shape[1:]
    picked = np.zeros((jmax, imax), bool)
    for polygon in sh.get_parts(domain):
        for ring in sh.get_rings(polygon):
            coords = sh.get_coordinates(ring)
            a, v = coords[:-1], np.diff(coords, axis=0)
            n = np.maximum(1, np.ceil(2 * np.max(abs(v), axis=1) / m.pitch).astype(int))
            k = np.repeat(np.arange(len(a)), n)
            s = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)
            q = a[k] + v[k] * (s / n[k])[:, None]
            i, j = np.floor((q - (m.x0, m.y0)) / m.pitch).astype(int).T
            for dj in (-1, 0, 1):
                for di in (-1, 0, 1):
                    picked[np.clip(j + dj, 0, jmax - 1), np.clip(i + di, 0, imax - 1)] = True
    return picked


class Geometry:
    """Exact clipped cell areas and shared face lengths, including interior holes."""
    def __init__(self, m, domain):
        self.domain = domain
        self.ny, self.nx = m.lab.shape[1:]
        self.pitch = m.pitch
        self.x = m.x0 + np.arange(self.nx + 1) * m.pitch
        self.y = m.y0 + np.arange(self.ny + 1) * m.pitch
        if sh.get_num_geometries(domain) < 1 or not sh.box(
                self.x[0], self.y[0], self.x[-1], self.y[-1]).covers(domain):
            raise ValueError("mesh window clips substrate")
        xc, yc = self.x[:-1] + m.pitch/2, self.y[:-1] + m.pitch/2
        sh.prepare(domain)
        self.area = sh.contains_xy(domain, xc[None, :], yc[:, None]) * m.pitch**2
        self.border = _cells_near(m, domain)
        j, i = np.where(self.border)
        pieces = sh.intersection(self.rectangles(j, i), domain)
        # Do not join two disconnected physical pieces through one thermal DOF.
        for g in pieces[sh.get_num_geometries(pieces) > 1]:
            if (sh.area(sh.get_parts(g)) > 0).sum() > 1:
                raise ValueError("cell would join disconnected substrate")
        self.area[j, i] = sh.area(pieces)
        self.active = self.area > 0
        self.error = float(abs(math.fsum(self.area.ravel()) - domain.area) / domain.area)
        if self.error > 1e-6:
            raise ArithmeticError("substrate area did not balance")

    def rectangles(self, j, i):
        return sh.box(self.x[i], self.y[j], self.x[i+1], self.y[j+1])

    def faces(self, axis):
        x = axis == "x"
        sa, sb = ((np.s_[:, :-1], np.s_[:, 1:]) if x else
                  (np.s_[:-1, :], np.s_[1:, :]))
        common = self.active[sa] & self.active[sb]
        j, i = np.where(common & (self.border[sa] | self.border[sb]))
        lengths = common.astype(float) * self.pitch
        if len(i):
            start = np.column_stack((self.x[i + int(x)], self.y[j + int(not x)]))
            end = np.column_stack((self.x[i + 1], self.y[j + 1]))
            line = sh.linestrings(np.stack((start, end), axis=1))
            lengths[j, i] = sh.length(sh.intersection(line, self.domain))
        return sa, sb, lengths

    def contact(self, layer_labels, polygon, net):
        cropped = polygon.intersection(self.domain)
        if not cropped.area:
            return np.array([], int), np.array([], int), np.array([], float)
        x, y, xmax, ymax = cropped.bounds
        jj, ii = np.mgrid[max(0, self.y.searchsorted(y)-1):min(self.ny, self.y.searchsorted(ymax)),
                          max(0, self.x.searchsorted(x)-1):min(self.nx, self.x.searchsorted(xmax))]
        ok = layer_labels >= 0 if net is None else layer_labels == net
        j, i = jj[ok[jj, ii]], ii[ok[jj, ii]]
        a = sh.area(sh.intersection(self.rectangles(j, i), cropped))
        good = a > 0
        return j[good], i[good], a[good]


def contacts(bm, geom, part_w):
    """Area apportioned on the actual exposed pad intersections. Also test equal cells."""
    m = bm.m
    q = np.zeros((2, *m.lab.shape))
    support = {}
    for ref, watts in part_w.items():
        if not watts:
            continue
        if watts < 0:
            raise ValueError("negative heater")
        by_layer = {}
        for token, pads in bm.pads.items():
            if bm.fp_of[token].ref != ref:
                continue
            for name, poly, pad in pads:
                key = (bm.li[name], m.nets.index(pad.net) if pad.net else None)
                by_layer.setdefault(key, []).append(poly)
        area = np.zeros_like(q[0])
        for (layer, net), shapes in by_layer.items():
            j, i, a = geom.contact(m.lab[layer], sh.union_all(shapes), net)
            area[layer, j, i] += a
        if area.sum() <= 0:
            raise ValueError("no clipped copper for heater")
        support[ref] = float(area.sum())
        q[0] += area * (watts / area.sum())
        q[1] += (area > 0) * (watts / np.count_nonzero(area))
    return q, support


def dissipate(geom, mapping, power):
    """Two conservative deposits on the same branch ends. Never drop source power."""
    a, b = mapping.a, mapping.b
    aa, bb = geom.area[a[1:]], geom.area[b[1:]]
    off = (aa + bb == 0) & (power > 0)
    if off.any():
        raise ArithmeticError("positive branch power has no incident substrate")
    q = np.zeros((2, *mapping.n.m.lab.shape))
    for k, (u, v) in enumerate(((aa, bb), ((aa > 0)*1., (bb > 0)*1.))):
        split = np.divide(u, u + v, out=np.zeros_like(u), where=u + v > 0)
        np.add.at(q[k], a, power * split)
        np.add.at(q[k], b, power * (1 - split))
    assert not np.any(q[:, :, ~geom.active])
    assert np.allclose(q.sum(axis=(1, 2, 3)), power.sum(), rtol=1e-11, atol=0)
    return q


def matrix(m, geom, gaps, h):
    """Finite volumes in exact substrate area. Film and dielectric use actual mm².
    In-plane copper uses the solver's connecting bars, capped by the wetted face.
    Connection distances retain the base pitch, as for full cells.
    """
    L = m.lab.shape[0]
    if L < 2 or h <= 0 or len(gaps) != L-1 or min(gaps) <= 0:
        raise ValueError("invalid stack or film")
    keep = geom.active
    n = int(keep.sum())
    idx = np.full(m.lab.shape, -1, int)
    idx[:, keep] = np.arange(n*L).reshape(L, n)
    rows, cols, values = [], [], []
    def add(a, b, conductance):
        if not np.isfinite(conductance).all() or (conductance < 0).any():
            raise ArithmeticError("invalid thermal edge")
        use = conductance > 0
        a, b, conductance = a[use], b[use], conductance[use]
        if (a < 0).any() or (b < 0).any():
            raise ArithmeticError("link to absent material")
        rows.extend((a, b))
        cols.extend((b, a))
        values.extend((-conductance, -conductance))
    lam = th.K_FR4_IN * sum(gaps) * 1e-3 / L
    for axis in ("x", "y"):
        sa, sb, width = geom.faces(axis)
        for layer in range(L):
            w, scale = m.bars(layer, axis)
            connected = (m.lab[layer][sa] >= 0) & (m.lab[layer][sb] >= 0)
            cu = th.K_CU * m.layers[layer].t * 1e-3
            G = lam * width / m.pitch + cu * np.minimum(w, width) / (m.pitch * scale) * connected
            add(idx[layer][sa], idx[layer][sb], G)
    a = geom.area[keep] * 1e-6
    for layer, gap in enumerate(gaps):
        add(idx[layer, keep], idx[layer+1, keep], th.K_FR4 * a / (gap*1e-3))
    vias = []
    for via in m.vias:
        j, i = m.cell(via.x, via.y)
        if not (0 <= j < m.ny and 0 <= i < m.nx and keep[j, i]):
            raise ValueError("via center cell has no substrate")
        stack = sorted(via.layers)
        for la, lb in zip(stack, stack[1:]):
            depth = sum(gaps[la:lb]) * 1e-3
            metal = th.MAT.barrel_area_mm2(via.drill, getattr(via, "plating", th.T_PLATING)*1e3)
            vias.append((idx[la,j,i], idx[lb,j,i], th.K_CU * metal * 1e-6 / depth))
    if vias:
        x, y, z = zip(*vias)
        add(np.array(x), np.array(y), np.array(z))
    off = sparse.coo_matrix((np.concatenate(values), (np.concatenate(rows), np.concatenate(cols))),
                            shape=(L*n, L*n)).tocsc()
    film = np.zeros(n*L)
    for layer in (0, L-1):
        film[idx[layer, keep]] += h * a
    A = (off + sparse.diags(film - np.asarray(off.sum(axis=1)).ravel())).tocsc()
    return A, film, idx


def solve(m, geom, gaps, h, q):
    q = np.asarray(q)
    if not np.isfinite(q).all() or (q < 0).any() or np.any(q[:, :, ~geom.active]):
        raise ValueError("heat has no supported cells")
    A, film, idx = matrix(m, geom, gaps, h)
    y, x = np.where(geom.active)
    if len(m.layers) >= th.ND_LAYERS:
        coords = np.tile(np.column_stack((x, y)), (len(m.layers), 1))
        perm = th.OR.nested_dissection(A, coords)
        lu = th.OR.OrderedLU(A, perm, dict(SymmetricMode=True))
    else:
        lu = sla.splu(A, permc_spec="MMD_AT_PLUS_A", options=dict(SymmetricMode=True))
    answers = []
    for source in q:
        b = source[:, geom.active].ravel()
        rise = lu.solve(b)
        energy = float(b.sum())
        air = float(film @ rise)
        if not energy or not np.isfinite(rise).all() or rise.min() < 0:
            raise ArithmeticError("invalid thermal solution")
        balance = abs(air - energy) / energy
        residual = float(np.linalg.norm(A @ rise - b) / np.linalg.norm(b))
        if max(balance, residual) > 1e-6:
            raise ArithmeticError("thermal residual or energy imbalance")
        l, k = divmod(int(rise.argmax()), len(x))
        answers.append(dict(rise_K=float(rise.max()), input_W=energy, released_W=air,
            relative_energy=balance, residual=residual, layer=m.layers[l].name,
            at_mm=[m.x0+(x[k]+.5)*m.pitch, m.y0+(y[k]+.5)*m.pitch]))
    return answers
