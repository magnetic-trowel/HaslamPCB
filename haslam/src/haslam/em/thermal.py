# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Steady heat conduction on the raster of a Mesh (haslam.em.mesh): the temperature rise of every cell of
every copper layer above ambient, for heat injected anywhere.

    in plane     each layer's sheet conductance k t: copper where the cell has copper, plus an equal
                 share of the laminate's own (k_fr4_in times the board's dielectric thickness)
    between      layer l and l + 1 through their dielectric gap: k_fr4 p^2 / gap per cell, plus every
                 via's plated barrel, k_cu pi (d + t) t / gap (haslam.materials.barrel_area_mm2)
    to the air   both outer layers: h p^2 per cell (natural convection and radiation)
    reliefs      optional (cut, links): a thermal relief's gap cells carry no copper in plane (their raster
                 labels the pad's or pour's copper), and each spoke is a lumped link k_cu t w / gap between
                 the pad and the pour
    to a sink    optional (sinks): extra conductance per cell to a body at its own temperature (a cold
                 plate or enclosure under the board, a fan's stronger cooling over a region)
    junctions    optional (junctions): one node per part, its die (or a passive's winding), joined to the cells under
                 its pads (a package's own junction-to-pads resistance, split equally over those cells: the package
                 bottom an isothermal face, as JESD51-14 measures theta_JC(bottom)) and, where the part has a second way
                 out (a heat sink on it, a module's own board), to the ambient. Heat put into a junction finds its own
                 way into the board: a pad whose copper cannot take heat away (a signal pin on a thin trace) takes
                 little, an exposed pad on vias takes most

Neighbouring cells join through their half-cells in series. The system is symmetric positive
definite; one sparse factorization serves every heat pattern.
"""
from __future__ import annotations

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as sla

from haslam import budget
from haslam import materials as MAT

from . import ordering as OR

K_CU = MAT.K_CU                 # W/(m K)
K_FR4 = MAT.K_FR4_THROUGH       # W/(m K) through the laminate (haslam.materials: measured 0.29-0.4)
K_FR4_IN = MAT.K_FR4_IN         # W/(m K) along it (measured 0.81-1.06: the glass weave)
H_AIR = MAT.H_AIR               # W/(m^2 K): still-air convection plus radiation per face (TI SNVA419: 10)
T_PLATING = MAT.VIA_PLATING_MM * 1e-3   # m, via barrel plating (IPC-6012 class 2 average)


ND_LAYERS = 4           # layers from which the factor is ordered by nested dissection (haslam.em.ordering), not MMD

SPOKE_SPREAD = 1.25     # a spoke's resistance over its bar's, w / (k t gap): the spreading where it meets pad and
                        # pour, from the resolved geometry (tests: 0.25-0.5 mm gaps, 0.25-0.5 mm spokes at 0.05 mm)


def spoke_links(m, layer, w, a, z, gap, k_cu=K_CU):
    """A thermal-relief spoke as lumped links for Thermal(links=...): k_cu t w / (gap SPOKE_SPREAD) in all,
    across the spoke's width (one link per cell of it, side by side between its two ends a and z, (x, y) mm),
    so the heat enters pad and pour along the spoke's width as it does in copper, not through one cell. A raster
    at the evaluator's pitch cannot resolve a relief: painted, a 0.25-0.3 mm gap reads the same whatever its
    spokes' width."""
    n = max(1, int(round(w / m.pitch)))
    dx, dy = z[0] - a[0], z[1] - a[1]
    L = max(np.hypot(dx, dy), 1e-9)
    tx, ty = -dy / L, dx / L
    G = k_cu * m.layers[layer].t * 1e-3 * w / gap / SPOKE_SPREAD / n
    out = []
    for k in range(n):
        o = (k - (n - 1) / 2) * m.pitch
        out.append(((layer, *m.cell(a[0] + tx * o, a[1] + ty * o)), (layer, *m.cell(z[0] + tx * o, z[1] + ty * o)), G))
    return out


class Thermal:
    """The conduction network of a mesh. gaps: dielectric thickness (mm) between consecutive layers.
    sinks: [(layer index, G)] with G an (ny, nx) array of W/K per cell from that layer's cells to a sink
    (solve() takes each sink's temperature rise above ambient; 0 = at ambient). k_fr4 is the laminate
    through its thickness, k_fr4_in along it (None: K_FR4_IN, or k_fr4 when that is given)."""

    def __init__(self, m, gaps, h=H_AIR, k_fr4=K_FR4, k_cu=K_CU, sinks=(), cut=(), links=(), k_fr4_in=None,
                 junctions=(), sheet=None, substrate=None):
        """junctions: [(cells, G, G_air)]: cells [(layer, j, i)] under the part's pads, G (W/K) the junction to all of
        them (split equally), G_air (W/K) the junction to the ambient (0: none). solve_j() puts heat into them.
        sheet: (L, ny, nx) sheet conductances (W/K per square) in place of the raster's (a what-if, a derivative check).
        substrate: (ny, nx) mask of board material. With no mask the whole window is laminate."""
        self.m = m
        L, ny, nx = m.lab.shape
        self.shape = (L, ny, nx)
        self.substrate = active = np.ones((ny, nx), bool) if substrate is None else np.asarray(substrate, bool)
        self.sinks = [(int(l), np.where(active, G, 0.0)) for l, G in sinks]
        p = m.pitch * 1e-3
        self.n_cells = n_cells = L * int(active.sum())
        self.full_grid = n_cells == L * ny * nx
        self.junctions = [(list(dict.fromkeys(tuple(c) for c in cells)), float(G), float(Ga)) for cells, G, Ga in junctions]
        n = n_cells + len(self.junctions)
        if self.full_grid:
            idx = np.arange(n_cells).reshape(L, ny, nx)
        else:
            idx = np.full((L, ny, nx), -1, dtype=np.int64)
            idx[:, active] = np.arange(n_cells).reshape(L, -1)
        if k_fr4_in is None:
            k_fr4_in = K_FR4_IN if k_fr4 == K_FR4 else k_fr4
        lam = k_fr4_in * sum(gaps) * 1e-3 / L                      # each layer's share of the laminate
        g = np.where(m.lab >= 0, k_cu * np.array([l.t for l in m.layers])[:, None, None] * 1e-3, 0.0) + lam
        for l, mask in cut:                                        # relief gaps: laminate only
            g[l] = np.where(mask, lam, g[l])
        if sheet is not None:
            g = np.asarray(sheet, float)
        self.g = g = np.where(active, g, 0.0) if substrate is not None else g
        self.g_cu = k_cu * np.array([l.t for l in m.layers]) * 1e-3   # a layer's copper alone (W/K per square)
        rows, cols, vals = [], [], []

        def link(a, b, G):
            if substrate is not None:
                keep = G != 0
                a, b, G = a[keep], b[keep], G[keep]
            rows.extend([a, b, a, b]), cols.extend([a, b, b, a]), vals.extend([G, G, -G, -G])
        # in plane: half-cells in series (a square: the sheet conductance itself)
        for (sa, sb) in ((np.s_[:, :, :-1], np.s_[:, :, 1:]), (np.s_[:, :-1, :], np.s_[:, 1:, :])):
            with np.errstate(divide="ignore"):                    # a cell without copper or laminate joins nothing
                G = 2.0 / (1.0 / g[sa] + 1.0 / g[sb])
            link(idx[sa].ravel(), idx[sb].ravel(), G.ravel())
        # between layers: the dielectric under each cell, and the vias' barrels
        for l in range(L - 1):
            gap = gaps[l] * 1e-3
            link(idx[l].ravel(), idx[l + 1].ravel(), active.ravel() * (k_fr4 * p * p / gap))
        self.gaps, self.k_cu = list(gaps), k_cu
        for (la, j, i), (lb, _, _), G in self._barrels(m.vias, active):
            link(np.array([idx[la, j, i]]), np.array([idx[lb, j, i]]), np.array([G]))
        for (la, ja, ia), (lb, jb, ib), G in links:                # relief spokes and other lumped paths
            if 0 <= ja < ny and 0 <= ia < nx and 0 <= jb < ny and 0 <= ib < nx and active[ja, ia] and active[jb, ib]:
                link(np.array([idx[la, ja, ia]]), np.array([idx[lb, jb, ib]]), np.array([float(G)]))
        self.jlinks = []                   # per junction: (its node, the cells' nodes)
        for k, (cells, G, Ga) in enumerate(self.junctions):
            node = n_cells + k
            cs = np.array([idx[l, j, i] for l, j, i in cells if 0 <= j < ny and 0 <= i < nx and active[j, i]], np.int64)
            self.jlinks.append((node, cs))
            if len(cs):
                link(np.full(len(cs), node), cs, np.full(len(cs), G / len(cs)))
        rows = np.concatenate([np.atleast_1d(r) for r in rows])
        cols = np.concatenate([np.atleast_1d(c) for c in cols])
        vals = np.concatenate([np.atleast_1d(v) for v in vals])
        diag = np.zeros(n)
        for k, (cells, G, Ga) in enumerate(self.junctions):
            diag[n_cells + k] += Ga + (0.0 if len(self.jlinks[k][1]) else max(G, 1e-12))   # padless: a floor, never singular
        self.faces = idx[[0, L - 1]][:, active]
        for face in self.faces:
            diag[face] += h * p * p
        for l, G in self.sinks:
            diag[idx[l, active]] += G[active]
        A = sp.csc_matrix((vals, (rows, cols)), shape=(n, n)) + sp.diags(diag)
        self.A, self.diag, self.h, self.p2, self.idx = A.tocsc(), diag, h, p * p, idx
        # four layers or more: the cells' raster positions order the factor (haslam.em.ordering; a junction sits at its
        # cells' mean). Measured on such rasters (240k-6.8M cells) it fills 1-23 % less than MMD_AT_PLUS_A, factors up to
        # 2.3x faster and peaks up to 2x lower; on one or two layers MMD fills 13-15 % less and solves as fast or faster
        self.perm = None
        if L >= ND_LAYERS:
            xy = np.full((n, 2), np.nan)
            j, i = np.nonzero(active)
            xy[:n_cells] = np.tile(np.column_stack((i, j)), (L, 1))
            self.perm = OR.nested_dissection(self.A, xy)
        self._lu = self._nnz = None      # factored at the first solve (lu): a copper variant never needs this one
        self.delta = None                # a variant's change (cooling, junction links), solved by CG on this factor
        self.n = n

    @property
    def lu(self):
        if self._lu is None:
            self._lu = self._factor(self.A)
            self._nnz = OR.fill(self._lu)
            budget.charge("em_factor", self._nnz)        # units: nonzeros of the thermal network's LU factor
        return self._lu

    @property
    def nnz(self):
        self.lu
        return self._nnz

    def _factor(self, A):
        """A sparse LU of A (this network or a variant of it, the same structure): in the nested-dissection order
        when there is one, else SuperLU's MMD_AT_PLUS_A."""
        if self.perm is None:
            return sla.splu(A, permc_spec="MMD_AT_PLUS_A", options=dict(SymmetricMode=True))
        return OR.OrderedLU(A, self.perm, dict(SymmetricMode=True))

    def _barrels(self, vias, active):
        """((layer, j, i), (layer, j, i), G W/K) of each via barrel between consecutive meshed layers it joins."""
        m, (L, ny, nx) = self.m, self.shape
        for v in vias:
            j, i = m.cell(v.x, v.y)
            if not (0 <= j < ny and 0 <= i < nx and active[j, i]):
                continue
            ls = sorted(v.layers)
            for la, lb in zip(ls[:-1], ls[1:]):
                dz = sum(self.gaps[la:lb]) * 1e-3
                if dz <= 0:                                   # not two meshed layers apart: no barrel to model
                    continue
                yield ((la, j, i), (lb, j, i),
                       self.k_cu * MAT.barrel_area_mm2(v.drill, getattr(v, "plating", T_PLATING) * 1e3) * 1e-6 / dz)

    def variant(self, h=None, sinks=None, junctions=None, sheet=None, vias=()):
        """The same network with other surface cooling h, other sink conductances (the same sinks' layers and cells,
        other G), other junction conductances (junctions: [(G, G_air)] per junction, the same cells) and other sheet
        conductances (sheet: (L, ny, nx) W/K per square, as __init__'s). Cooling and junction changes are small and
        symmetric, so their solves reuse this factorization as the preconditioner of a conjugate-gradient solve (a few
        iterations) instead of factoring again. A sheet change or vias (barrels added: objects with x, y, drill,
        layers, as the mesh's vias; their pads' copper goes in sheet) are factored once, in this factor's ordering."""
        v = object.__new__(Thermal)
        v.__dict__.update(self.__dict__)
        d = np.zeros_like(self.diag)
        if h is not None and h != self.h:
            for face in self.faces:
                d[face] += (h - self.h) * self.p2
        new = [(int(l), np.where(self.substrate, G, 0.0)) for l, G in sinks] if sinks is not None else self.sinks
        for (l, G0), (_, G1) in zip(self.sinks, new):
            d[self.idx[l, self.substrate]] += G1[self.substrate] - G0[self.substrate]
        rows, cols, vals = [], [], []
        jn = list(self.junctions)
        for k, (G1, Ga1) in enumerate(junctions or ()):
            cells, G0, Ga0 = self.junctions[k]
            node, cs = self.jlinks[k]
            d[node] += Ga1 - Ga0
            if len(cs) and G1 != G0:
                g = (G1 - G0) / len(cs)
                d[node] += g * len(cs)
                d[cs] += g
                rows += [np.full(len(cs), node), cs]
                cols += [cs, np.full(len(cs), node)]
                vals += [np.full(len(cs), -g)] * 2
            jn[k] = (cells, float(G1), float(Ga1))
        geometry = bool(vias)
        if sheet is not None:
            g1 = np.asarray(sheet, float)
            g1 = np.where(self.substrate, g1, 0.0)
            changed = g1 != self.g
            geometry |= bool(changed.any())
            if changed.any():
                idx = self.idx
                for (sa, sb) in ((np.s_[:, :, :-1], np.s_[:, :, 1:]), (np.s_[:, :-1, :], np.s_[:, 1:, :])):
                    near = changed[sa] | changed[sb]
                    with np.errstate(divide="ignore"):
                        G0 = 2.0 / (1.0 / self.g[sa][near] + 1.0 / self.g[sb][near])
                        G1 = 2.0 / (1.0 / g1[sa][near] + 1.0 / g1[sb][near])
                    a, b, dG = idx[sa][near], idx[sb][near], G1 - G0
                    keep = (dG != 0) & (a >= 0) & (b >= 0)
                    a, b, dG = a[keep], b[keep], dG[keep]
                    np.add.at(d, a, dG), np.add.at(d, b, dG)
                    rows += [a, b]
                    cols += [b, a]
                    vals += [-dG, -dG]
            v.g = g1
        for (la, j, i), (lb, _, _), G in self._barrels(vias, self.substrate):
            a, b = self.idx[la, j, i], self.idx[lb, j, i]
            d[a] += G
            d[b] += G
            rows += [np.array([a]), np.array([b])]
            cols += [np.array([b]), np.array([a])]
            vals += [np.array([-G]), np.array([-G])]
        v.sinks, v.h, v.junctions = new, (h if h is not None else self.h), jn
        D = sp.diags(d)
        if rows:
            D = D + sp.csc_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=self.A.shape)
        v.delta = D if (np.any(d) or rows) else None
        v.Av = (self.A + D).tocsr() if v.delta is not None else None
        if v.delta is not None and geometry:
            # added copper or barrels change conductance by orders of magnitude over many cells: CG on the base factor
            # then needs tens of iterations per solve, and the electro-thermal loop solves several times, so the
            # variant has a factor of its own (measured on a stage synthesis: 107 s a probe with CG, 55 s factored),
            # made at its first solve; the base is never factored for it (two factors at once outgrew memory)
            v.A, v.diag = v.Av.tocsc(), self.diag + d
            v._lu = v._nnz = None
            v.delta = v.Av = None
        elif v.delta is not None:
            v._lu, v._nnz = self.lu, self._nnz          # shared: CG on the base factor
        return v

    def solve_shifted(self, rhs_cells, rhs_j=None, d_cells=None, d_j=None):
        """x for (A - diag(d)) x = rhs: the network linearised about a steady state whose heat grows with temperature
        (d: W/K per cell node, per junction node: the copper's TCR, a switch's R_on(T)). Symmetric, so it is also the
        adjoint solve. Preconditioned CG on this factor; (cells (L, ny, nx), junctions (nj,))."""
        nj = len(self.junctions)
        b = np.zeros(self.n)
        b[:self.n_cells] = self._cell_values(rhs_cells)
        if rhs_j is not None and nj:
            b[self.n_cells:] = np.asarray(rhs_j, float)
        d = np.zeros(self.n)
        if d_cells is not None:
            d[:self.n_cells] = self._cell_values(d_cells)
        if d_j is not None and nj:
            d[self.n_cells:] = np.asarray(d_j, float)
        A = self.A if self.delta is None else self.A + self.delta
        if np.any(d):
            A = (A - sp.diags(d)).tocsr()
            M = sla.LinearOperator(A.shape, matvec=lambda r: self.lu.solve(np.asarray(r, float)), dtype=float)
            x, info = sla.cg(A, b, x0=self.lu.solve(b), rtol=1e-10, atol=0.0, M=M, maxiter=400)
            if info != 0:
                x = self._factor(A.tocsc()).solve(b)
        else:
            x = self._solve(b[:, None])[:, 0]
        budget.charge("em_thermal_solve", self.nnz)
        return self._grid_values(x[:self.n_cells], ()), x[self.n_cells:]

    def _cell_values(self, grid):
        grid = np.asarray(grid, dtype=float)
        trailing = grid.shape[3:]
        if not self.full_grid:
            grid = grid[:, self.substrate]
        return grid.reshape((self.n_cells,) + trailing)

    def _grid_values(self, cells, trailing):
        if self.full_grid:
            return cells.reshape(self.shape + trailing)
        grid = np.zeros(self.shape + trailing)
        grid[:, self.substrate] = cells.reshape((self.shape[0], self.n_cells // self.shape[0]) + trailing)
        return grid

    def sheet_gradient(self, T, lam):
        """dJ/dg per cell, (L, ny, nx) in J-units per (W/K per square): the change of an objective J with a cell's sheet
        conductance g, from the steady rise T (cells) and the adjoint lam of J (solve_shifted with dJ/dT). Each in-plane
        link of two half-cells in series, G = 2 g_a g_b / (g_a + g_b), changes by 2 g_b^2 / (g_a + g_b)^2 per unit g_a:
        dJ/dg_a = -sum over its links of that times (lam_a - lam_b)(T_a - T_b)."""
        g = self.g
        out = np.zeros(self.shape)
        for ax in (1, 2):
            sa = [slice(None)] * 3
            sb = [slice(None)] * 3
            sa[ax], sb[ax] = slice(None, -1), slice(1, None)
            sa, sb = tuple(sa), tuple(sb)
            ga, gb = g[sa], g[sb]
            with np.errstate(divide="ignore", invalid="ignore"):
                den = (ga + gb) ** 2
                da = np.where(den > 0, 2 * gb ** 2 / den, 0.0)
                db = np.where(den > 0, 2 * ga ** 2 / den, 0.0)
            f = (lam[sa] - lam[sb]) * (T[sa] - T[sb])
            out[sa] -= da * f
            out[sb] -= db * f
        out[:, ~self.substrate] = 0.0
        return out

    def solve(self, Q, t_sinks=None):
        """Temperature rise (K) of every cell, (L, ny, nx), for heat Q (W) per cell, same shape; Q may
        carry a trailing axis of patterns. t_sinks: each sink's temperature rise above ambient (K)."""
        return self.solve_j(Q, None, t_sinks)[0]

    def solve_j(self, Q, Pj=None, t_sinks=None):
        """(cells' rise (L, ny, nx), junctions' rise (n_junctions,)) in K for heat Q (W) per cell and Pj (W) per
        junction (None: none). Q may carry a trailing axis of patterns (Pj then (n_junctions, patterns))."""
        Q = np.array(Q, float)
        for (l, G), t in zip(self.sinks, t_sinks or ()):
            if t:
                Q[l] += (G * t).reshape(G.shape + (1,) * (Q.ndim - 3))
        k = 1 if Q.ndim == 3 else Q.shape[-1]
        flat = np.zeros((self.n, k))
        flat[:self.n_cells] = self._cell_values(Q).reshape(self.n_cells, k)
        if Pj is not None and len(self.junctions):
            flat[self.n_cells:] = np.asarray(Pj, float).reshape(len(self.junctions), k)
        X = self._solve(flat)
        nj = len(self.junctions)
        TJ = X[self.n_cells:].reshape((nj,) + Q.shape[3:]) if nj else np.zeros((0,) + Q.shape[3:])
        return self._grid_values(X[:self.n_cells], Q.shape[3:]), TJ

    def _solve(self, flat):
        X = self.lu.solve(flat)
        if self.delta is None:
            budget.charge("em_thermal_solve", self.nnz * flat.shape[1])   # units: factor nonzeros applied
            return X
        # a variant: A + delta, symmetric positive definite; the base factor preconditions CG
        A = self.Av
        M = sla.LinearOperator(A.shape, matvec=lambda r: self.lu.solve(np.asarray(r, float)), dtype=float)
        its = [0]

        def count(_x):
            its[0] += 1
        for k in range(flat.shape[1]):
            x, info = sla.cg(A, flat[:, k], x0=X[:, k], rtol=1e-9, atol=0.0, M=M, maxiter=200, callback=count)
            if info != 0:                # not converged: factor this variant exactly (never seen in tests)
                budget.charge("em_thermal_solve", self.nnz * (flat.shape[1] + its[0]))
                lu = self._factor(A.tocsc())
                budget.charge("em_factor", OR.fill(lu))
                return lu.solve(flat)
            X[:, k] = x
        budget.charge("em_thermal_solve", self.nnz * (flat.shape[1] + its[0]))   # units: factor nonzeros applied
        return X
