# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Near-field correction of the raster's thin tracks: their true strips instead of the cells that carry them.

A track narrower than a few cells is a chain of x and y bars (Mesh.paint_line). The FFT operator couples every bar as
a full p x p cell on the grid, so a chain couples to itself and to the copper around it as a staircase a cell wide:
its loop inductance read 18-29 % high along the grid and 26-30 % low at 45 degrees. This is the near step of a
precorrected FFT (Phillips and White, IEEE Trans. CAD 16(10), 1997): within NEAR_CELLS cells the raster's mutual of a
pair is replaced by the mutual of the copper the two bars stand for; beyond, the raster's is kept.

What a chain's bar stands for: over one straight segment of the track the chain has nx x-bars and ny y-bars. The x
component of the segment's current couples only to x-directed current, so it is given to the x-bars alone, each
holding 1/nx of the segment: a strip of the track's own width and direction, seg/nx long, with its current scaled by
|cos| (its x moment, about the bar's own p); the y-bars likewise. Summed over the chain this is the oblique strip's
own Neumann integral, at any angle, and each bar's moment is the raster bar's, so the correction falls off fast. An
ordinary bar stands for its cell-wide self.

The correction is one matrix over whole bars (a layer's stack of sublayer filaments shares its values): `Stack`.
"""
from __future__ import annotations

import math

import numpy as np

from .kernels import K, MU0, bar_mutual  # noqa: F401  (MU0: re-exported for callers of the pair integral)

try:
    from numba import njit, prange
except ImportError:                                   # pragma: no cover
    prange = range

    def njit(*a, **k):
        return a[0] if a and callable(a[0]) else (lambda f: f)

NEAR_CELLS = 3               # in-plane cell offsets (Chebyshev) whose pairs are corrected
DROP = 1e-4                  # corrections below this share of a full bar's self inductance are left out
SHEET_GMD = math.exp(-1.5)   # a thickness t seen edge on: the geometric mean distance of a segment to itself, t e^-1.5


@njit(cache=True)
def _rect_potential(x, y, z, lx, ly):
    """The integral of 1/r over a rectangle lx x ly centred at the origin, seen from (x, y, z)."""
    s = 0.0
    for a, sa in ((x + lx / 2, 1.0), (x - lx / 2, -1.0)):
        for b, sb in ((y + ly / 2, 1.0), (y - ly / 2, -1.0)):
            r = math.sqrt(a * a + b * b + z * z)
            # ln(b + r) with b < 0 loses its digits: b + r = (a^2 + z^2) / (r - b)
            la = math.log(b + r) if b > 0 else math.log((a * a + z * z) / (r - b))
            lb = math.log(a + r) if a > 0 else math.log((b * b + z * z) / (r - a))
            s += sa * sb * (a * la + b * lb - z * math.atan2(a * b, z * r))
    return s


@njit(cache=True)
def _strips(a, b, z, gs, ws, gw, ww):
    """Mutual (H) of two flat strips (xc, yc, ux, uy, length, width, amplitude) z apart: the potential of b's sheet
    (closed form) averaged over a's (Gauss points along gs, ws and across gw, ww)."""
    s = 0.0
    for i in range(gs.size):
        for k in range(gw.size):
            u, v = gs[i] * a[4] / 2, gw[k] * a[5] / 2
            x = a[0] + u * a[2] - v * a[3] - b[0]
            y = a[1] + u * a[3] + v * a[2] - b[1]
            s += ws[i] * ww[k] / 4 * _rect_potential(x * b[2] + y * b[3], -x * b[3] + y * b[2], z, b[4], b[5])
    return K * a[6] * b[6] * a[4] * s / b[5]


@njit(cache=True)
def _collinear(l1, l2, d, w):
    """Mutual (H) of two flat collinear strips of one width w, l1 and l2 long, their centres d apart along their
    axis, as filaments the cross-section's own geometric mean distance apart (0.2235 (width + thickness): w)."""
    g = w * SHEET_GMD

    def G(u):
        return u * math.asinh(u / g) - math.sqrt(u * u + g * g)
    return K * (G(d + (l1 + l2) / 2) - G(d + (l1 - l2) / 2) - G(d - (l1 - l2) / 2) + G(d - (l1 + l2) / 2))


@njit(parallel=True, cache=True)
def _rows(rows, idx, shape, seg, narrow, cells, z, T, k, drop, gs, ws, gw, ww, cnt, out_b, out_v):
    """For each narrow bar a = rows[q]: its corrections to the bars within k cells on every layer, those above `drop`,
    into out_b[q], out_v[q] (cnt[q] of them)."""
    L, ny, nx = idx.shape
    for q in prange(rows.size):
        a = rows[q]
        la, ja, ia = cells[a, 0], cells[a, 1], cells[a, 2]
        n = 0
        for lb in range(L):
            for dj in range(-k, k + 1):
                jb = ja + dj
                if jb < 0 or jb >= ny:
                    continue
                for di in range(-k, k + 1):
                    ib = ia + di
                    if ib < 0 or ib >= nx:
                        continue
                    b = idx[lb, jb, ib]
                    if b < 0 or b == a:
                        continue
                    if not narrow[b]:
                        v = _strips(shape[a], shape[b], z[la, lb], gs, ws, gw, ww)
                    else:
                        # the same number for (a, b) and (b, a): the matrix stays symmetric to the bit
                        p, r = (a, b) if a < b else (b, a)
                        if la == lb and seg[p] == seg[r] and seg[p] >= 0:
                            sp, sr = shape[p], shape[r]
                            d = (sr[0] - sp[0]) * sp[2] + (sr[1] - sp[1]) * sp[3]
                            v = sp[6] * sr[6] * _collinear(sp[4], sr[4], d, sp[5] + z[la, la] / SHEET_GMD)
                        else:
                            v = _strips(shape[p], shape[r], z[la, lb], gs, ws, gw, ww)
                    v -= T[la, lb, dj + k, di + k]
                    if abs(v) > drop:
                        out_b[q, n] = b
                        out_v[q, n] = v
                        n += 1
        cnt[q] = n


def _raster_table(p, layers, k):
    """T[la, lb, dj + k, di + k] (H): the raster's mutual of two x bars p x p, whole layers thick, as the FFT holds."""
    J, I = np.meshgrid(np.arange(-k, k + 1), np.arange(-k, k + 1), indexing="ij")
    T = np.empty((len(layers), len(layers), 2 * k + 1, 2 * k + 1))
    for a, (za, ta) in enumerate(layers):
        for b, (zb, tb) in enumerate(layers):
            T[a, b] = bar_mutual((0, p, 0, p, za, za + ta),
                                 (I * p, I * p + p, J * p, J * p + p, np.full(I.shape, zb), np.full(I.shape, zb + tb)))
    return T


def _pairs(shape3, cells, shape, seg, narrow, T, z, own, drop, k):
    """The symmetric CSR matrix of the corrections: true minus raster (T[la, lb, dj + k, di + k]) for every pair within
    k cells that has a narrow member; own: the diagonal's, one per narrow element. z[la, lb]: heights apart (a layer
    to itself: its sheet's geometric mean distance)."""
    import scipy.sparse as sp
    n = len(cells)
    rows = np.nonzero(narrow)[0]
    idx = np.full(shape3, -1, np.int64)
    idx[cells[:, 0], cells[:, 1], cells[:, 2]] = np.arange(n)
    (gs, ws), (gw, ww) = np.polynomial.legendre.leggauss(4), np.polynomial.legendre.leggauss(3)
    width = shape3[0] * (2 * k + 1) ** 2
    out = []
    step = max(1, 40_000_000 // width)             # rows per block: the dense scratch stays under ~0.6 GB
    for c0 in range(0, len(rows), step):
        r = rows[c0:c0 + step]
        cnt = np.zeros(len(r), np.int64)
        B, V = np.empty((len(r), width), np.int32), np.empty((len(r), width))
        _rows(r, idx, shape, seg, narrow, cells, z, np.ascontiguousarray(T), k, drop, gs, ws, gw, ww, cnt, B, V)
        take = np.arange(width)[None] < cnt[:, None]
        out.append((np.repeat(r, cnt).astype(np.int32), B[take], V[take]))
    a, b, v = (np.concatenate(x) for x in zip(*out))
    half = ~narrow[b]                              # an ordinary element has no row of its own: its transpose
    return sp.csr_matrix((np.concatenate([v, v[half], own]),
                          (np.concatenate([a, b[half], rows]), np.concatenate([b, a[half], rows]))), shape=(n, n))


def _heights(zc, same):
    z = np.abs(zc[:, None] - zc[None])
    np.fill_diagonal(z, same)
    return z


def inductance(p, layers, shape3, cells, shape, seg, narrow, horizontal, k=NEAR_CELLS):
    """The near correction between one orientation's bars (whole layers, H) as a symmetric CSR matrix.
    p: pitch (m); layers: [(z, t)] (m); shape3: (L, ny, nx); cells: (n, 3) each bar's (layer, j, i); shape: (n, 7) the
    strip each stands for (_strips, m); narrow: (n,) bool, the bars that are not their raster cell: portions of a thin
    track (seg >= 0, equal along one straight segment) and the partly filled bars at a polygon's edge (seg -1), whose
    copper is a part of the cell on one side of its middle; horizontal: x bars (else y)."""
    import scipy.sparse as sp
    if not narrow.any():
        return sp.csr_matrix((len(cells), len(cells)))
    T = _raster_table(p, layers, k)
    if not horizontal:
        T = T.transpose(0, 1, 3, 2)
    z = _heights(np.array([z + t / 2 for z, t in layers]), [t * SHEET_GMD for _, t in layers])
    s, l = shape[narrow], cells[narrow, 0]
    t = np.array([t for _, t in layers])[l]
    own = np.where(seg[narrow] >= 0, s[:, 6] ** 2 * _own_strip(s[:, 4], s[:, 5] + t),
                   bar_mutual((0, s[:, 4], 0, s[:, 5], 0, t), (0, s[:, 4], 0, s[:, 5], 0, t)))
    return _pairs(shape3, cells, shape, seg, narrow, T, z, own - T[l, l, k, k], DROP * float(T[0, 0, k, k]), k)


def potential(p, zl, shape3, cells, shape, narrow, seg, k=NEAR_CELLS):
    """The same correction between charged cells: 4 pi eps times the potential coefficients (1/m) of the strips the
    cells of a thin track stand for minus those of their p x p panels, for the source's own 1/r (the image terms of the
    layered dielectric keep the raster's). A strip's unit charge is a current 1/length along it, so _strips' mutual is
    the wanted mean potential times K. zl: each layer's sheet height (m)."""
    L = len(zl)
    shape = shape.copy()
    shape[:, 6] = 1.0 / shape[:, 4]
    J, I = np.meshgrid(np.arange(-k, k + 1), np.arange(-k, k + 1), indexing="ij")
    T = np.empty((L, L, 2 * k + 1, 2 * k + 1))
    gs, ws = np.polynomial.legendre.leggauss(4)
    z = _heights(np.asarray(zl, float), 1e-9)
    for a in range(L):
        for b in range(L):
            for q in np.ndindex(J.shape):
                T[a, b][q] = _strips(np.array([I[q] * p, J[q] * p, 1.0, 0.0, p, p, 1 / p]),
                                     np.array([0.0, 0.0, 1.0, 0.0, p, p, 1 / p]), z[a, b], gs, ws, gs, ws)
    s, l = shape[narrow], cells[narrow, 0]
    own = np.where(seg[narrow] >= 0, _own_strip(s[:, 4], s[:, 5]) / s[:, 4] ** 2,
                   K * _square_potential() / np.sqrt(s[:, 4] * s[:, 5]))
    full = K * _square_potential() / p
    return _pairs(shape3, cells, shape, seg, narrow, T, z, own - full, DROP * full, k) / K


def _own_strip(length, w):
    """_collinear of strips with themselves."""
    return np.array([_collinear(a, a, 0.0, b) for a, b in zip(length, w)])


def _square_potential():
    """A unit square's mean potential over itself times its side: 1/|a - b| averaged over both points."""
    return 4 * math.log(1 + math.sqrt(2)) - 4 * (math.sqrt(2) - 1) / 3


@njit(parallel=True, cache=True)
def _stack_mm(indptr, indices, data, br, of, diag, X):
    """Y = (E^T C E - diag) X: E sums each bar's filaments (br: their branches, of: their bars), C is a CSR matrix."""
    n, P = indptr.size - 1, X.shape[1]
    S = np.zeros((n, P), np.complex128)
    for q in range(br.size):
        for k in range(P):
            S[of[q], k] += X[br[q], k]
    F = np.zeros((n, P), np.complex128)
    for i in prange(n):
        for q in range(indptr[i], indptr[i + 1]):
            a, c = data[q], indices[q]
            for k in range(P):
                F[i, k] += a * S[c, k]
    Y = np.zeros(X.shape, np.complex128)
    for q in prange(br.size):
        for k in range(P):
            Y[br[q], k] = F[of[q], k] - diag[br[q]] * X[br[q], k]
    return Y


class Stack:
    """The correction C between whole bars acting on branch currents: every filament of a bar's stack sees C times the
    stacks' total currents (a uniform current then sees C I^2 at any number of sublayers). bar: (n_br,) each branch's
    bar in C, -1 for the others. `@` leaves out a filament's coupling to itself (diag, kept in Network.Lc)."""

    def __init__(self, C, bar, diag):
        self.C, self.diag = C, diag
        self.br = np.nonzero(bar >= 0)[0]
        self.of = bar[self.br]
        self.shape = (len(bar), len(bar))

    @property
    def nbytes(self):
        return self.C.data.nbytes + self.C.indices.nbytes + self.C.indptr.nbytes

    def __matmul__(self, I):
        I = np.asarray(I)
        X = np.ascontiguousarray(I[:, None] if I.ndim == 1 else I, dtype=np.complex128)
        Y = _stack_mm(self.C.indptr, self.C.indices, self.C.data, self.br, self.of, self.diag, X)
        Y = Y[:, 0] if I.ndim == 1 else Y
        return Y if np.iscomplexobj(I) else Y.real
