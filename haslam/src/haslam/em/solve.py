# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Quasi-static (magneto-quasi-static) solve of a mesh's conductor network: port impedances Z(f).

Unknowns are branch currents I and node potentials phi:

    Z I - D phi = 0          Z = R + jw L_p  (+ lumped parts)
       -D^T I   = -s         s: port current injections

L_p is the full partial-inductance matrix of all filaments: x-filaments couple to x, y to y,
vias to vias. On the raster it is block-Toeplitz per sublayer pair, so L_p I costs a few FFTs
(O(N log N), no dense matrix). The system is solved by GMRES, preconditioned by the same
saddle-point system with L_p replaced by its zero-offset blocks (each bar's coupling to the
bars stacked above and below it at the same position: the plane-pair coupling that carries most
of the energy), whose node Schur complement is sparse and factored once per frequency.

f = inf solves the inductive limit (R = 0): L = Im Z.
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar

import time
from types import SimpleNamespace

import numpy as np
import scipy.fft as sfft
import scipy.sparse as sp
import scipy.sparse.linalg as sla

from haslam import budget

from . import blas as BL
from . import kernels as KN
from .mesh import MM, Network

import os

# threads of the FFTs and the compiled kernels: a shared host's other users come first (numba otherwise
# starts one thread per core); HASLAM_EM_THREADS overrides
WORKERS = int(os.environ.get("HASLAM_EM_THREADS", "8"))
# BLAS on one thread: a threaded OpenBLAS sums in an order set by its thread count, and the iterative solves grow
# that to ~1e-9 of the result, so the same board gave other numbers on another machine (haslam.em.blas); the FFTs and
# kernels above carry the parallel work and sum alike at any count
BLAS_THREADS = int(os.environ.get("HASLAM_EM_BLAS_THREADS", "1"))
BLAS_SET = BL.set_threads(BLAS_THREADS)

try:
    import numba
    numba.set_num_threads(max(1, min(WORKERS, numba.config.NUMBA_NUM_THREADS)))

    @numba.njit(parallel=True, cache=True)
    def _multiply_kernels(Kh, pair, X):
        """Y[c, r, m] = sum_s Kh[pair[r, s], m] X[c, s, m] over the flattened spectrum m, in blocks of the spectrum
        (each block's rows stay in cache across the sublayer pairs: 1.6x the strided loop at 4 sublayers)."""
        C, S, M = X.shape
        Y = np.zeros((C, S, M), np.complex128)
        B = 512
        for b in numba.prange((M + B - 1) // B):
            m0 = b * B
            m1 = min(M, m0 + B)
            for c in range(C):
                for r in range(S):
                    for q in range(S):
                        p = pair[r, q]
                        for m in range(m0, m1):
                            Y[c, r, m] += Kh[p, m] * X[c, q, m]
        return Y

    @numba.njit(parallel=True, cache=True)
    def _csr_mm(indptr, indices, data, X):
        """A CSR matrix times the columns of X, complex: scipy's csr_matvecs (each row's terms in
        stored order, every column alike), so the result is the same to the bit, on WORKERS threads
        (scipy's runs on one)."""
        n, P = indptr.size - 1, X.shape[1]
        Y = np.zeros((n, P), np.complex128)
        for i in numba.prange(n):
            for jj in range(indptr[i], indptr[i + 1]):
                a = data[jj]
                c = indices[jj]
                for k in range(P):
                    Y[i, k] += a * X[c, k]
        return Y

    @numba.njit(cache=True)
    def _block_nodes(ea, eb):
        """Per block (rows of ea, eb: its branches' end nodes, -1 grounded): its distinct nodes, ascending, padded
        with -1, and each branch end's position among them (-1 grounded)."""
        nb, k = ea.shape
        nodes = -np.ones((nb, 2 * k), np.int64)
        la = -np.ones((nb, k), np.int64)
        lb = -np.ones((nb, k), np.int64)
        for b in range(nb):
            buf = np.empty(2 * k, np.int64)
            m = 0
            for e in range(k):
                for v in (ea[b, e], eb[b, e]):
                    if v >= 0:
                        buf[m] = v
                        m += 1
            u = np.unique(buf[:m])
            nodes[b, :u.size] = u
            for e in range(k):
                if ea[b, e] >= 0:
                    la[b, e] = np.searchsorted(u, ea[b, e])
                if eb[b, e] >= 0:
                    lb[b, e] = np.searchsorted(u, eb[b, e])
        return nodes, la, lb

    @numba.njit(cache=True)
    def _pattern_keys(nodes, n):
        """row * n + col of every node pair that shares a block (the Schur complement's structure)."""
        nb, w = nodes.shape
        cnt = 0
        for b in range(nb):
            m = 0
            while m < w and nodes[b, m] >= 0:
                m += 1
            cnt += m * m
        out = np.empty(cnt, np.int64)
        c = 0
        for b in range(nb):
            m = 0
            while m < w and nodes[b, m] >= 0:
                m += 1
            for p in range(m):
                for q in range(m):
                    out[c] = nodes[b, p] * n + nodes[b, q]
                    c += 1
        return out

    @numba.njit(cache=True)
    def _scatter_schur(Bi, nodes, la, lb, indptr, indices, data):
        """data += D_b^T Bi_b D_b over the blocks b, on the Schur complement's CSR structure (indptr, indices)."""
        nb, k, _ = Bi.shape
        w = nodes.shape[1]
        S = np.zeros((w, w), np.complex128)
        for b in range(nb):
            S[:] = 0
            for e in range(k):
                for g in range(k):
                    v = Bi[b, e, g]
                    if la[b, e] >= 0:
                        if la[b, g] >= 0:
                            S[la[b, e], la[b, g]] += v
                        if lb[b, g] >= 0:
                            S[la[b, e], lb[b, g]] -= v
                    if lb[b, e] >= 0:
                        if la[b, g] >= 0:
                            S[lb[b, e], la[b, g]] -= v
                        if lb[b, g] >= 0:
                            S[lb[b, e], lb[b, g]] += v
            m = 0
            while m < w and nodes[b, m] >= 0:
                m += 1
            for p in range(m):
                r = nodes[b, p]
                lo, hi = indptr[r], indptr[r + 1]
                for q in range(m):
                    c = nodes[b, q]
                    # binary search of column c in row r
                    a, z = lo, hi
                    while a < z:
                        h = (a + z) // 2
                        if indices[h] < c:
                            a = h + 1
                        else:
                            z = h
                    data[a] += S[p, q]

    @numba.njit(parallel=True, cache=True)
    def _inc_mm(ea, eb, X):
        """D X for the incidence D of branches ea -> eb (free node indices, -1 grounded): X[ea] - X[eb], the terms
        added as the CSR product adds them (to the bit)."""
        n, P = ea.size, X.shape[1]
        Y = np.zeros((n, P), np.complex128)
        for k in numba.prange(n):
            a, b = ea[k], eb[k]
            for c in range(P):
                y = 0j
                if a >= 0 and (b < 0 or a < b):
                    y += X[a, c]
                    if b >= 0:
                        y -= X[b, c]
                elif b >= 0:
                    y -= X[b, c]
                    if a >= 0:
                        y += X[a, c]
                Y[k, c] = y
        return Y

    @numba.njit(cache=True)
    def _inc_tmm(ea, eb, X, m):
        """D^T X (m free nodes): each node's branch terms summed in branch order, as the CSR product of D^T sums them."""
        n, P = ea.size, X.shape[1]
        Y = np.zeros((m, P), np.complex128)
        for k in range(n):
            a, b = ea[k], eb[k]
            for c in range(P):
                if a >= 0:
                    Y[a, c] += X[k, c]
                if b >= 0:
                    Y[b, c] -= X[k, c]
        return Y

    @numba.njit(parallel=True, cache=True)
    def _block_apply(Bi, gi, X):
        """Y[gi[b]] = Bi[b] X[gi[b]] for every block b (X: (n, P)); the blocks' rows are disjoint."""
        nb, k, _ = Bi.shape
        P = X.shape[1]
        Y = np.zeros((nb, k, P), np.complex128)
        for b in numba.prange(nb):
            for e in range(k):
                for g in range(k):
                    v = Bi[b, e, g]
                    j = gi[b, g]
                    for c in range(P):
                        Y[b, e, c] += v * X[j, c]
        return Y
except ImportError:                                   # pragma: no cover
    _csr_mm = _block_apply = _inc_mm = None

    def _multiply_kernels(Kh, pair, X):
        Y = np.empty_like(X)
        for r, row in enumerate(pair):
            Y[:, r, :] = np.einsum("sm,csm->cm", Kh[row], X)
        return Y


def _kmul(bank, X):
    spectra, pair = bank
    return _multiply_kernels(spectra, pair, X)


def irfft2_rows(Y, Ny, Nx, rows):
    """sfft.irfft2(Y, s=(Ny, Nx))[..., :rows, :], to the bit, at about half the cost: the inverse runs
    along the rows' axis first, so only the first `rows` rows need the second, real pass (the
    circulant embedding's other rows are wrap-around that L_apply never reads). The scaling is
    applied last, as irfft2 applies it. Y is overwritten."""
    Z = sfft.ifft(Y, axis=-2, norm="forward", workers=WORKERS, overwrite_x=True)[..., :rows, :]
    Z = sfft.irfft(Z, n=Nx, axis=-1, norm="forward", workers=WORKERS)
    Z *= 1.0 / (Ny * Nx)
    return Z


def spmm(M, X):
    """M @ X for a CSR matrix M with complex entries: _csr_mm for complex column blocks X (n, P),
    scipy otherwise. Same result to the bit."""
    if (_csr_mm is not None and X.ndim == 2 and X.dtype == np.complex128 and M.dtype == np.complex128
            and M.format == "csr"):
        return _csr_mm(M.indptr, M.indices, M.data, np.ascontiguousarray(X))
    return M @ X

# relative residual of the iterative solves: port quantities are variational (their error is second
# order), so 1e-5 gives them to ~3e-7 in about two thirds of the iterations 1e-8 takes
TOL = float(os.environ.get("HASLAM_EM_TOL", "1e-5"))   # COCG relative residual (HASLAM_EM_TOL overrides)
BREAKDOWN = 1e-13     # COCG: |p^T A p| at or below this share of |p| |A p| is rounding noise, not a step length
TRUE_SLACK = 2.0      # a solve is converged when its true residual b - A x is within this factor of tol (the
                      # recurrence's residual, which stops the iteration, differs from it by rounding)
ROUND_FLOOR = 1e-11   # ... or within this share of the size of its own terms |A [I; 0]| + |A [0; phi]|: a source driven
                      # into an open circuit (a port behind a capacitor at DC) has potentials of 1e15, and b - A x
                      # cannot be smaller than their rounding
BATCH = 8               # right-hand sides solved together (memory: FFT arrays per batch)
PATCH = 2               # preconditioner blocks: all filaments of one orientation in PATCH x PATCH cells


class Operator:
    """Z = R + jw L_p as a matrix-free operator on a Network's branch currents."""

    _cache = {}
    _full = {}          # packed symmetric spectrum bank and pair index for each geometry
    _kernel_scope = ContextVar("haslam_em_kernel_scope", default=None)

    @classmethod
    @contextmanager
    def temporary_kernels(cls):
        """Reuse shared kernels while isolating both cache levels for a local solve."""
        pairs, banks = cls._kernel_scope.get() or (cls._cache, cls._full)
        token = cls._kernel_scope.set((pairs.copy(), banks.copy()))
        try:
            yield
        finally:
            cls._kernel_scope.reset(token)

    def __init__(self, net: Network):
        self.net = net
        m = net.m
        self.p = m.pitch * MM
        self.ny, self.nx = m.ny, m.nx
        self.S = len(net.subs)
        self.Ny = sfft.next_fast_len(2 * m.ny - 1, real=True)
        self.Nx = sfft.next_fast_len(2 * m.nx - 1, real=True)
        # every sublayer, copper or not: price fields are read on empty layers too
        self.used = {o: np.arange(len(net.subs)) for o in ("x", "y")}
        self.Kh = {o: self._kernels(o) for o in ("x", "y")}
        self.Lv = self._via_matrix()

    def _kernels(self, o):
        """{(r, s): rfft2 of the circulant-embedded table} for the sublayers in use."""
        net, m = self.net, self.net.m
        used = list(self.used[o])
        pairs, banks = self._kernel_scope.get() or (self._cache, self._full)
        out, centre, pkey = {}, {}, {}
        for a, r in enumerate(used):
            for s in used[a:]:
                (z1, t1), (z2, t2) = net.subs[r], net.subs[s]
                key = (o, PATCH, self.p, m.ny, m.nx, round(z1, 12), round(t1, 12), round(z2, 12), round(t2, 12))
                if key not in pairs:
                    if o == "x":
                        T = KN.xbar_kernel(self.p, z1, t1, z2, t2, m.ny, m.nx)
                    else:
                        T = KN.xbar_kernel(self.p, z1, t1, z2, t2, m.nx, m.ny).T
                    C = np.zeros((self.Ny, self.Nx))
                    # circulant embedding: offset d -> index d mod N
                    jy = np.arange(-(m.ny - 1), m.ny) % self.Ny
                    ix = np.arange(-(m.nx - 1), m.nx) % self.Nx
                    C[np.ix_(jy, ix)] = T
                    w_ = PATCH - 1
                    near = (T[m.ny - 1 - w_:m.ny + w_, m.nx - 1 - w_:m.nx + w_].copy()
                            if m.ny > w_ and m.nx > w_ else None)
                    pairs[key] = (sfft.rfft2(C, workers=WORKERS), near)
                    budget.charge("em_kernel", (2 * m.ny - 1) * (2 * m.nx - 1))   # units: kernel-table entries
                kh, c0 = pairs[key]
                out[(r, s)] = kh
                pkey[(r, s)] = key
                centre[(r, s)] = centre[(s, r)] = c0      # (2 PATCH - 1)^2 table around offset 0
        self.centre = getattr(self, "centre", {})
        self.centre[o] = centre
        if used:
            fkey = tuple(pkey.values())
            bank = banks.get(fkey)
            if bank is None:
                # Mutual inductance is reciprocal. The multiply still visits q
                # in its original order, with both directions using one spectrum.
                Kh = np.stack([kh.ravel() for kh in out.values()])
                pos = {r: a for a, r in enumerate(used)}    # _kmul's rows and columns are positions in `used`
                pair = np.empty((len(used), len(used)), np.intp)
                for k, (r, s) in enumerate(out):
                    pair[pos[r], pos[s]] = pair[pos[s], pos[r]] = k
                bank = banks[fkey] = (Kh, pair)
            Kh, _ = bank
            for pos, (rs, key) in enumerate(pkey.items()):
                kh, c0 = pairs[key]
                out[rs] = Kh[pos].reshape(kh.shape)
                pairs[key] = out[rs], c0
            self._full_kh = getattr(self, "_full_kh", {})
            self._full_kh[o] = bank
        return out

    def _via_matrix(self):
        v = self.net.vseg
        n = len(v)
        if not n:
            return np.zeros((0, 0))
        x, y, z0, z1, r = v[:, 2], v[:, 3], v[:, 4], v[:, 5], v[:, 6]
        d = np.hypot(x[:, None] - x[None], y[:, None] - y[None])
        same = d < 1e-12
        d = np.where(same, np.maximum(r[:, None], r[None]), d)
        return KN.fil_mutual(z0[:, None], z1[:, None], z0[None], z1[None], d)

    def _index(self):
        """Per orientation: the used sublayers, and each filament's slot in the stacked grid."""
        if hasattr(self, "_ix"):
            return self._ix
        self._ix = {}
        for o in ("x", "y"):
            f = self.net.fil[o]
            used = list(self.used[o])
            pos = {s: k for k, s in enumerate(used)}
            slot = np.array([pos[s] for s in f["s"]], np.int64) if len(f["s"]) else np.zeros(0, np.int64)
            S = len(used)
            Kh = self._full_kh[o] if S else None
            self._ix[o] = (S, slot, Kh)
        return self._ix

    def L_apply(self, I):
        """L_p I (the flux, V s; multiply by jw). I: (n_br,) or (n_br, P) for P right-hand sides at once."""
        net = self.net
        one = I.ndim == 1
        I2 = I[:, None] if one else I
        P = I2.shape[1]
        out = np.zeros_like(I2)
        for o, (S, slot, Kh) in self._index().items():
            f = net.fil[o]
            a0 = net.off[o]
            n = len(f["a"])
            if not n:
                continue
            seg = I2[a0:a0 + n]                                       # (n, P)
            # the currents fill only the ny x nx corner of the (Ny, Nx) circulant grid, and only that corner of the
            # product is read: rfft2 as its two passes, the first over the ny filled rows only, irfft2 likewise with
            # its last pass over the ny rows read (irfft2_rows; the same transforms, a quarter less FFT work)
            ny, nx = self.ny, self.nx
            G = np.zeros((P, 2, S, ny, nx))
            G[:, 0, slot, f["j"], f["i"]] = seg.real.T
            G[:, 1, slot, f["j"], f["i"]] = seg.imag.T
            G = G.reshape(2 * P, S, ny, nx)
            X = sfft.fft(sfft.rfft(G, n=self.Nx, axis=-1, workers=WORKERS), n=self.Ny, axis=-2, workers=WORKERS)
            sh = X.shape                                              # (2P, S, Ny, Nx/2+1)
            Y = _kmul(Kh, np.ascontiguousarray(X.reshape(2 * P, S, -1))).reshape(sh)
            Y = irfft2_rows(Y, self.Ny, self.Nx, ny)[..., :nx].reshape(P, 2, S, ny, nx)
            out[a0:a0 + n] = (Y[:, 0, slot, f["j"], f["i"]] + 1j * Y[:, 1, slot, f["j"], f["i"]]).T
        nv = len(net.vseg)
        if nv:
            o = net.off["v"]
            out[o:o + nv] = self.Lv @ I2[o:o + nv]
        return out[:, 0] if one else out



def splu_node_system(Sn):
    """SuperLU of a preconditioner's node system Sn (structurally symmetric: a symmetric ordering with diagonal pivots,
    threshold 0.1, fills 2.9x less than COLAMD, factors 4-6x and solves ~2x faster at equal residuals).

    Out of memory, an allocation inside SuperLU's gstrf fails and scipy reports "gstrf was called with invalid
    arguments" (a SystemError), not a MemoryError: obd-solar's U301 cell window (978k nodes) factored at 14.6 GB and
    failed so under a 14 GB limit. It is raised as the MemoryError it is, so callers that fall back on memory can."""
    try:
        return sla.splu(Sn, permc_spec="MMD_AT_PLUS_A", options=dict(SymmetricMode=True, DiagPivotThresh=0.1))
    except SystemError as e:
        if "gstrf" not in str(e):
            raise
        raise MemoryError(f"SuperLU factorization of {Sn.shape[0]} nodes failed ({e}): out of memory") from e

# the node system's solver: "lu" (SuperLU, splu_node_system) or "amg" (NodeAMG: memory linear in the nodes). A caller
# sets it for a block of solves (haslam.excite.hotloop's window solves)
NODE_SOLVER = ContextVar("haslam_em_node_solver", default="lu")


@contextmanager
def node_solver(kind):
    token = NODE_SOLVER.set(kind)
    try:
        yield
    finally:
        NODE_SOLVER.reset(token)


class NodeAMG:
    """Sn^-1 by smoothed-aggregation AMG (pyamg; evolution strength: Sn's off-diagonals, the 2x2 patch blocks'
    inverses, spread over all phases, and the classical strength measure then aggregates badly: 114 inner
    iterations against 8 on a 53k-node window) preconditioning COCG on Sn (complex symmetric), each solve to the outer
    solve's own tolerance `tol`: the outer COCG is a projected CG that needs the constraint (KCL) held to its
    tolerance (a fixed number of V-cycles does not converge), and no finer, since the outer iteration resolves
    nothing below it. Memory: Sn and its hierarchy (operator complexity ~1.4), linear in the nodes, against the LU's
    n log n fill (SuperVoxHenry, arXiv 2105.08627: 12x on the same Schur complement)."""

    def __init__(self, Sn, tol):
        import pyamg
        self.A = Sn.tocsr()
        n = self.A.shape[0]
        self.ml = pyamg.smoothed_aggregation_solver(self.A, B=np.ones((n, 1), self.A.dtype), symmetry="symmetric",
                                                    strength="evolution")
        self.M = self.ml.aspreconditioner(cycle="V")
        self.tol = tol
        self.its = 0
        self.L = self.U = sp.csr_matrix((1, 1))
        self.nnz = int(sum(lv.A.nnz for lv in self.ml.levels))

    def _solve1(self, b, maxiter=1000):
        x = np.zeros_like(b)
        bn = np.linalg.norm(b)
        if bn == 0:
            return x
        r = b.copy()
        z = self.M(r)
        p = z.copy()
        rz = r @ z
        for it in range(1, maxiter + 1):
            q = self.A @ p
            pq = p @ q
            if not abs(pq) > BREAKDOWN * np.linalg.norm(p) * np.linalg.norm(q):
                break
            a = rz / pq
            x += a * p
            r -= a * q
            if np.linalg.norm(r) <= self.tol * bn:
                break
            z = self.M(r)
            rzn = r @ z
            p = z + (rzn / rz) * p
            rz = rzn
        self.its += it
        budget.charge("em_iter", it * len(b))         # units: unknown-iterations of the node system
        return x

    def solve(self, b):
        b = np.asarray(b, np.complex128)
        if b.ndim == 1:
            return self._solve1(b)
        return np.stack([self._solve1(np.ascontiguousarray(b[:, c])) for c in range(b.shape[1])], axis=1)


class BlockInverse:
    """A block-diagonal matrix (the preconditioner's Zn^-1) kept as its dense blocks: groups of (rows (nb, k), blocks
    (nb, k, k)), every row in at most one block. 16 bytes per entry, against 20 in CSR (and 32 per entry, several
    times over, while a CSR is assembled from coordinates)."""

    def __init__(self, groups, n):
        self.groups = groups
        self.n = n
        self.shape = (n, n)
        self.dtype = np.dtype(np.complex128)

    @property
    def nbytes(self):
        return sum(g.nbytes + B.nbytes for g, B in self.groups)

    @property
    def nnz(self):
        return sum(B.size for _, B in self.groups)

    def __matmul__(self, X):
        X = np.asarray(X)
        one = X.ndim == 1
        X2 = np.ascontiguousarray(X[:, None] if one else X, dtype=np.complex128)
        Y = np.zeros(X2.shape, np.complex128)
        for gi, Bi in self.groups:
            if gi.shape[1] == 1:
                Y[gi[:, 0]] = Bi[:, 0, 0, None] * X2[gi[:, 0]]
            elif _block_apply is not None:
                Y[gi] = _block_apply(Bi, gi, X2)
            else:
                Y[gi] = np.matmul(Bi, X2[gi])
        return Y[:, 0] if one else Y

    def tocsr(self):
        rows = [np.repeat(g, g.shape[1], axis=1).ravel() for g, _ in self.groups]
        cols = [np.tile(g, (1, g.shape[1])).ravel() for g, _ in self.groups]
        vals = [B.ravel() for _, B in self.groups]
        return sp.csr_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=self.shape)

    def toarray(self):
        return self.tocsr().toarray()

    def schur(self, br_a, br_b, free_idx, nfree, cache=None, key=None):
        """D^T Zn^-1 D (CSR, nfree x nfree) for the incidence D of branches (br_a -> br_b) on the free nodes
        (free_idx; -1: grounded): each block's local D_b^T B_b D_b added on the node pairs that share a block. The
        structure (which pairs) depends only on the network: kept on `cache` (the Network) under `key` for the next
        frequency."""
        if _block_apply is None:
            D = sp.csr_matrix(self._incidence(br_a, br_b, free_idx, nfree))
            return (D.T @ self.tocsr() @ D).tocsr()
        st = getattr(cache, "_solve_cache", {}).get(key) if cache is not None else None
        if st is None:
            loc = []
            for gi, _ in self.groups:
                loc.append(_block_nodes(free_idx[br_a[gi]], free_idx[br_b[gi]]))
            keys = np.zeros(0, np.int64)
            for nodes, _, _ in loc:                  # group by group: the temporaries of one group's pairs at a time
                keys = np.concatenate([keys, _pattern_keys(nodes, nfree)])
                keys.sort()
                keys = keys[np.r_[True, keys[1:] != keys[:-1]]]
            rows = keys // nfree
            indices = (keys - rows * nfree).astype(np.int32 if nfree < 2 ** 31 else np.int64)
            del keys
            indptr = np.zeros(nfree + 1, np.int64)
            np.cumsum(np.bincount(rows, minlength=nfree), out=indptr[1:])
            del rows
            st = (loc, indptr, indices)
            if cache is not None:
                if not hasattr(cache, "_solve_cache"):
                    cache._solve_cache = {}
                cache._solve_cache[key] = st
        loc, indptr, indices = st
        data = np.zeros(len(indices), np.complex128)
        for (gi, Bi), (nodes, la, lb) in zip(self.groups, loc):
            _scatter_schur(Bi, nodes, la, lb, indptr, indices, data)
        return sp.csr_matrix((data, indices, indptr), shape=(nfree, nfree))

    @staticmethod
    def _incidence(br_a, br_b, free_idx, nfree):
        n = len(br_a)
        rows = np.concatenate([np.arange(n), np.arange(n)])
        cols = np.concatenate([free_idx[br_a], free_idx[br_b]])
        vals = np.concatenate([np.ones(n), -np.ones(n)])
        k = cols >= 0
        return sp.coo_matrix((vals[k], (rows[k], cols[k])), shape=(n, nfree))


class System:
    """The saddle-point system of one frequency, its preconditioner and its solves."""

    def __init__(self, op: Operator, f):
        net = self.net = op.net
        self.op = op
        self.inf = not np.isfinite(f)
        self.w = 1.0 if self.inf else 2 * np.pi * f
        R = np.zeros(net.n_br) if self.inf else net.R.copy()
        zl = np.array([q.z(self.w) - q.R if self.inf else q.z(self.w) for _, _, q in net.lump], complex)
        self.zdiag = R.astype(complex) + 1j * self.w * net.Lc
        self.zdiag[net.off["l"]:] = zl
        # scale the branch equations to O(1) (potentials come out times kap): residuals then
        # weigh currents and voltages alike
        lself = np.concatenate([np.full(len(net.fil[o]["a"]), op.centre[o][(int(net.fil[o]["s"][0]),) * 2][PATCH - 1, PATCH - 1])
                                for o in ("x", "y") if len(net.fil[o]["a"])] or [np.ones(1)])
        self.kap = 1.0 / float(np.median(np.abs(self.zdiag[:len(lself)] + 1j * self.w * lself)))
        # grounding: one node per connected component
        ground = {}
        for nm, plus, minus in net.m.ports:
            c = net.comp[net.term_node[minus]]
            ground.setdefault(c, net.term_node[minus])
        first = np.full(net.ncomp, -1)
        uc, fi = np.unique(net.comp, return_index=True)
        first[uc] = fi
        g = np.array([ground.get(c, first[c]) for c in range(net.ncomp)], dtype=np.int64)   # empty: no components
        free = np.ones(net.n_nodes, bool)
        free[g] = False
        self.free_idx = -np.ones(net.n_nodes, np.int64)
        self.free_idx[free] = np.arange(int(free.sum()))
        self.nfree = int(free.sum())
        # the incidence D (branch -> its two free nodes, +1 / -1) as the end nodes alone: D and D^T as sparse matrices
        # (and their complex copies for the products) took ~0.5 kB per node; D and DT are made on demand
        it = np.int32 if self.nfree < 2 ** 31 else np.int64
        self._ea, self._eb = self.free_idx[net.br_a].astype(it), self.free_idx[net.br_b].astype(it)
        # the preconditioner's blocks couple the filaments of PATCH x PATCH cells; where they cannot be built or factored
        # (a 121 x 91 mm cell window at 0.0625 mm, 4.5M nodes: MemoryError at 36 GB), 1 x 1 blocks keep the window at
        # its resolution: the same converged solution, its factor a third smaller, more COCG iterations (precond_patch)
        self.precond_patch = PATCH
        try:
            self._precond()
        except MemoryError:
            if PATCH <= 1:
                raise
            self.lu = self.Zn_inv = None
            self.precond_patch = 1
            self._precond(1)

    def _precond(self, patch=None):
        """Zn: R + jw (zero-offset blocks of L_p) per bar stack of patch x patch cells (PATCH; a smaller patch takes the
        centre of the Operator's (2 PATCH - 1)^2 near tables); vias and parts diagonal. Zn^-1 is kept as its dense
        blocks (BlockInverse) and the node system Sn = D^T Zn^-1 D is assembled from them block by block: a sparse
        matrix of Zn^-1 and the products D^T Zn^-1 D held 5-6 kB per node at once (more than the factor below 1M
        nodes), the blocks hold 16 bytes per entry."""
        net, op, w = self.net, self.op, self.w
        groups = []
        C0 = {}
        b = patch or PATCH
        cut = PATCH - b                             # the near tables' rows and columns outside a smaller patch
        dense = 0
        for o in ("x", "y"):
            C0[o] = np.zeros((len(net.subs), len(net.subs), 2 * b - 1, 2 * b - 1))
            for (r, q), c in op.centre[o].items():
                C0[o][r, q] = c[cut:c.shape[0] - cut, cut:c.shape[1] - cut] if cut else c
        for o in ("x", "y"):
            f = net.fil[o]
            a0 = net.off[o]
            n = len(f["a"])
            if not n:
                continue
            key = (f["j"] // b) * (net.m.nx // b + 1) + f["i"] // b
            order = np.argsort(key, kind="stable")
            ks = key[order]
            starts = np.r_[0, np.nonzero(np.diff(ks))[0] + 1]
            sizes = np.diff(np.r_[starts, n])
            for size in np.unique(sizes):
                grp = starts[sizes == size]
                idx = order[grp[:, None] + np.arange(size)[None]]          # (nb, size) filament indices
                Bi = np.empty((len(grp), size, size), np.complex128)
                # in pieces of at most n_br entries: the index and value temporaries of one piece then weigh a few
                # branch vectors, not several times the blocks themselves
                step = max(1, net.n_br // (size * size))
                for c0 in range(0, len(grp), step):
                    ix = idx[c0:c0 + step]
                    ss, jj, ii = f["s"][ix], f["j"][ix], f["i"][ix]
                    dj = jj[:, None, :] - jj[:, :, None] + b - 1
                    di = ii[:, None, :] - ii[:, :, None] + b - 1
                    B = 1j * w * C0[o][ss[:, :, None], ss[:, None, :], dj, di]
                    B[:, np.arange(size), np.arange(size)] += self.zdiag[a0 + ix]
                    if net.Lc_off is not None:          # a narrow bar's correction between its stack's filaments
                        ll = net.layer_of_sub[ss]
                        stack = ((ll[:, :, None] == ll[:, None, :]) & (jj[:, :, None] == jj[:, None, :])
                                 & (ii[:, :, None] == ii[:, None, :]))
                        stack[:, np.arange(size), np.arange(size)] = False
                        B += 1j * w * stack * f["Lc"][ix][:, :, None]
                    Bi[c0:c0 + step] = np.linalg.inv(B * self.kap)
                dense += int(grp.shape[0]) * int(size) ** 3
                groups.append((a0 + idx, Bi))
        for o in ("v", "l"):
            lo = net.off[o]
            hi = net.off["l"] if o == "v" else net.n_br
            if hi > lo:
                d = self.zdiag[lo:hi].copy()
                if o == "v":
                    d = d + 1j * w * np.diag(op.Lv)
                groups.append((np.arange(lo, hi)[:, None], (1 / (self.kap * d))[:, None, None]))
        self.Zn_inv = BlockInverse(groups, net.n_br)
        budget.charge("em_precond", dense)          # units: (block size)^3 per PATCH block inverted
        Sn = self.Zn_inv.schur(net.br_a, net.br_b, self.free_idx, self.nfree, cache=net, key=("schur", b))
        t = time.time()
        # Sn is structurally symmetric: a symmetric ordering with diagonal pivots (threshold 0.1) fills
        # 2.9x less than COLAMD, factors 4-6x and solves ~2x faster at equal residuals
        if NODE_SOLVER.get() == "amg":
            self.lu = NodeAMG(Sn, TOL)
        else:
            Sn = Sn.tocsc()                         # the CSR copy is gone before SuperLU allocates its factor
            self.lu = splu_node_system(Sn)
        del Sn
        self.t_factor = time.time() - t
        # units: L.nnz + U.nnz of the Schur complement's LU, as calibrated (ordering.fill reads lu.nnz, a different count)
        budget.charge("em_factor", getattr(self.lu, "nnz", None) or self.lu.L.nnz + self.lu.U.nnz)

    @property
    def nbytes(self):
        """Memory of the frequency's own arrays: the factor, Zn^-1 and the branch diagonal."""
        sp_ = lambda M: M.data.nbytes + M.indices.nbytes + M.indptr.nbytes
        return sp_(self.lu.L) + sp_(self.lu.U) + self.Zn_inv.nbytes + self.zdiag.nbytes

    def matvec(self, u):
        nb = self.net.n_br
        I, phi = u[:nb], u[nb:]
        zd = self.zdiag if u.ndim == 1 else self.zdiag[:, None]
        if self.w == 0:
            # DC: the inductive term is j 0 L I = 0 exactly (adding it changes no bit), and its FFTs are the solve's
            # largest arrays (20 GB at 8 right-hand sides on a 394 x 271 mm board at 0.25 mm)
            top = self.kap * (zd * I) - self._dmul(phi)
        else:
            LI = self.op.L_apply(I)
            if self.net.Lc_off is not None:
                LI = LI + self.net.Lc_off @ I
            top = self.kap * (zd * I + 1j * self.w * LI) - self._dmul(phi)
        bot = -self._dtmul(I)
        return np.concatenate([top, bot])

    def psolve(self, r):
        nb = self.net.n_br
        r1, r2 = r[:nb], r[nb:]
        b = self.lu.solve(np.ascontiguousarray(-r2 - self._dtmul(self.Zn_inv @ r1)))
        a = self.Zn_inv @ (r1 + self._dmul(b))
        return np.concatenate([a, b])

    @property
    def D(self):
        """The incidence (n_br x nfree, CSR): +1 at a branch's first node, -1 at its second (grounded nodes left out)."""
        if getattr(self, "_D", None) is None:
            self._D = sp.csr_matrix(BlockInverse._incidence(self.net.br_a, self.net.br_b, self.free_idx, self.nfree))
        return self._D

    @property
    def DT(self):
        if getattr(self, "_DT", None) is None:
            self._DT = self.D.T.tocsr()
        return self._DT

    def _dmul(self, X):
        """D X, complex (as scipy's product of D, cast to complex, with X)."""
        if _inc_mm is None:
            return spmm(self.D.astype(np.complex128), X)
        one = X.ndim == 1
        Y = _inc_mm(self._ea, self._eb, np.ascontiguousarray(X[:, None] if one else X, np.complex128))
        return Y[:, 0] if one else Y

    def _dtmul(self, X):
        """D^T X, complex."""
        if _inc_mm is None:
            return spmm(self.DT.astype(np.complex128), X)
        one = X.ndim == 1
        Y = _inc_tmm(self._ea, self._eb, np.ascontiguousarray(X[:, None] if one else X, np.complex128), self.nfree)
        return Y[:, 0] if one else Y

    def warm(self, prev):
        """An initial guess (n, P) from earlier solutions `prev` = list of (state) from `state_of`, mapped
        onto this network by position: filament currents by (orientation, sublayer, j, i), node potentials
        by (layer, j, i); anything new starts at zero."""
        net = self.net
        n = net.n_br + self.nfree
        X0 = np.zeros((n, len(prev)), complex)
        for q, st in enumerate(prev):
            if st is None:
                continue
            for o in ("x", "y"):
                f = net.fil[o]
                if not len(f["a"]):
                    continue
                d = st["fil"].get(o)
                if d is None:
                    continue
                arr = d
                ok = (f["j"] < arr.shape[1]) & (f["i"] < arr.shape[2])
                vals = np.zeros(len(f["a"]), complex)
                vals[ok] = arr[f["s"][ok], f["j"][ok], f["i"][ok]]
                X0[net.off[o]:net.off[o] + len(f["a"]), q] = vals
            pot = st["pot"]
            occ = net.node >= 0
            cells = np.nonzero(occ)
            nd = net.node[occ]
            k = self.free_idx[nd]
            m = (k >= 0) & (cells[1] < pot.shape[1]) & (cells[2] < pot.shape[2])
            X0[net.n_br + k[m], q] = pot[cells[0][m], cells[1][m], cells[2][m]] * self.kap
        return X0

    def state_of(self, x):
        """A solution as position-keyed arrays (for `warm` on a later, slightly different network)."""
        net, m = self.net, self.net.m
        fil = {}
        for o in ("x", "y"):
            f = net.fil[o]
            arr = np.zeros((len(net.subs), m.ny, m.nx), complex)
            if len(f["a"]):
                arr[f["s"], f["j"], f["i"]] = x[net.off[o]:net.off[o] + len(f["a"])]
            fil[o] = arr
        pot = np.zeros(m.lab.shape, complex)
        occ = net.node >= 0
        k = self.free_idx[net.node[occ]]
        vals = np.where(k >= 0, x[net.n_br + np.maximum(k, 0)], 0.0) / self.kap
        pot[occ] = vals
        return dict(fil=fil, pot=pot)

    def _at_floor(self, x, rt):
        """Per column (or the scalar for a vector): whether the true residual rt is at the rounding level of the
        terms of A x (ROUND_FLOOR), i.e. no iteration could reduce it."""
        xi = x.copy()
        xi[self.net.n_br:] = 0
        ti = self.matvec(xi)
        tp = (self.matvec(x)) - ti
        return np.linalg.norm(rt, axis=0) <= ROUND_FLOOR * (np.linalg.norm(ti, axis=0) + np.linalg.norm(tp, axis=0))

    def solve_many(self, S_, tol=1e-8, maxiter=1000, X0=None, E=None, with_converged=False):
        """COCG on P right-hand sides in lockstep (columns of S_, (nfree, P)): every iteration shares one
        batched FFT pass and one factor solve. E (n_br, P): series EMFs (V) in the branches as well, the
        branch equation reading Z I - D phi = E. Returns (X (n, P), iterations per column), and with
        with_converged also a bool mask per column: False where the residual was still above tol after
        maxiter iterations (such a column's iteration count reads maxiter, like one that just made it)."""
        nb = self.net.n_br
        P = S_.shape[1]
        top = np.zeros((nb, P), complex) if E is None else self.kap * np.asarray(E, complex)
        rhs = np.concatenate([top, -np.asarray(S_, complex)])
        x = self.psolve(rhs)
        if X0 is not None:
            # a warm start: keep the earlier solution's divergence-free part; the preconditioner applied to
            # the residual of rhs fixes the constraint (projected CG stays feasible)
            x = X0 + self.psolve(rhs - self.matvec(X0))
        r = rhs - self.matvec(x)
        bn = np.linalg.norm(rhs, axis=0)
        bn[bn == 0] = 1.0
        act = np.linalg.norm(r, axis=0) > tol * bn
        its = np.zeros(P, int)
        n_unk = nb + self.nfree
        warm = 1 if X0 is not None else 0
        if not act.any():
            budget.charge("em_iter", (1 + warm) * P * n_unk)     # units: unknown-iterations (P columns x unknowns)
            return (x, its, ~act) if with_converged else (x, its)
        z = self.psolve(r)
        p = z.copy()
        rz = np.einsum("ij,ij->j", r, z)
        done = np.zeros(P, bool)        # columns closed by the breakdown step below, with their true residual in r
        extra = 0                       # operator passes beyond the iterations (breakdown steps, the final check)
        for it in range(1, maxiter + 1):
            # every column steps together (no gathers); a converged column is frozen by a zero step
            q = self.matvec(p)
            pq = np.einsum("ij,ij->j", p, q)
            # breakdown: p^T A p at rounding level. Where KCL alone fixes the currents (an island without a
            # loop), the preconditioned residual has no current part, so r^T z and p^T A p are both rounding
            # noise and the step rz/pq is 0/0; the preconditioner's step on the true residual is the exact
            # potential correction there
            bd = act & ~(np.abs(pq) > BREAKDOWN * np.linalg.norm(p, axis=0) * np.linalg.norm(q, axis=0))
            if bd.any():
                x[:, bd] += self.psolve(rhs - self.matvec(x))[:, bd]
                r[:, bd] = (rhs - self.matvec(x))[:, bd]
                extra += 2
                its[bd] = it
                done |= bd
                act &= ~bd
                if not act.any():
                    break
            a = np.where(act, rz / np.where(act, pq, 1.0), 0.0)
            x += a * p
            r -= a * q
            its[act] = it
            act &= np.linalg.norm(r, axis=0) > tol * bn
            if not act.any():
                break
            z = self.psolve(r)
            rzn = np.einsum("ij,ij->j", r, z)
            beta = np.where(act, rzn / np.where(act, rz, 1.0), 0.0)
            p = z + beta * p
            rz = np.where(act, rzn, rz)
        # convergence is judged on the true residual: the recurrence's r drifts from b - A x once a step was
        # taken at rounding level, and a column that read converged could carry a wrong solution
        ok = ~act
        rt = rhs - self.matvec(x)
        extra += 1
        bad = ok & ~(np.linalg.norm(rt, axis=0) <= TRUE_SLACK * tol * bn)
        if bad.any():
            x[:, bad] += self.psolve(rt)[:, bad]
            rt = rhs - self.matvec(x)
            extra += 2
            good = np.linalg.norm(rt, axis=0) <= TRUE_SLACK * tol * bn
            if not good[bad].all():
                good |= self._at_floor(x, rt)
                extra += 2
            ok &= good
        # units: unknown-iterations (the iterations run, the start, a warm start's correction, the passes above)
        budget.charge("em_iter", (int(its.max()) + 1 + warm + extra) * P * n_unk)
        return (x, its, ok) if with_converged else (x, its)

    def solve(self, s, tol=1e-8, maxiter=1000):
        """Preconditioned COCG (conjugate orthogonal CG) for the complex-symmetric saddle system
        (van der Vorst and Melissen 1990): CG's short recurrence with the unconjugated product
        x^T y. The preconditioner keeps the constraint block exact, so the iterates stay in the
        space of currents that satisfy KCL (projected CG). Returns (x, info, iterations)."""
        rhs = np.concatenate([np.zeros(self.net.n_br, complex), -np.asarray(s, complex)])
        x = self.psolve(rhs)
        r = rhs - self.matvec(x)
        bn = np.linalg.norm(rhs)
        n_unk = len(rhs)
        if np.linalg.norm(r) <= tol * bn:
            budget.charge("em_iter", n_unk)  # units: unknown-iterations (the start only)
            return x, 0, 0                   # the preconditioner is exact here (e.g. DC)
        z = self.psolve(r)
        p = z.copy()
        rz = r @ z
        it = 0
        extra = 0                       # operator passes beyond the iterations (see solve_many)
        ok = False
        for it in range(1, maxiter + 1):
            q = self.matvec(p)
            pq = p @ q
            if not abs(pq) > BREAKDOWN * np.linalg.norm(p) * np.linalg.norm(q):
                # breakdown (see solve_many): the preconditioner's step on the true residual
                x += self.psolve(rhs - self.matvec(x))
                extra += 1
                break
            a = rz / pq
            x += a * p
            r -= a * q
            if np.linalg.norm(r) <= tol * bn:
                break
            z = self.psolve(r)
            rz_new = r @ z
            p = z + (rz_new / rz) * p
            rz = rz_new
        # judged on the true residual, not the recurrence's (see solve_many)
        rt = rhs - self.matvec(x)
        extra += 1
        ok = np.linalg.norm(rt) <= TRUE_SLACK * tol * bn
        if not ok and it < maxiter:
            x += self.psolve(rt)
            extra += 2
            rt = rhs - self.matvec(x)
            ok = np.linalg.norm(rt) <= TRUE_SLACK * tol * bn
            if not ok:
                ok = bool(self._at_floor(x, rt))
                extra += 2
        budget.charge("em_iter", (it + 1 + extra) * n_unk)      # units: unknown-iterations (iterations, the start, the passes above)
        return x, (0 if ok else 1), it

    def injection(self, plus, minus):
        s = np.zeros(self.nfree)
        for nd, v in ((self.net.term_node[plus], 1.0), (self.net.term_node[minus], -1.0)):
            k = self.free_idx[nd]
            if k >= 0:
                s[k] += v
        return s

    def potential(self, x, term):
        k = self.free_idx[self.net.term_node[term]]
        return 0.0 if k < 0 else x[self.net.n_br + k] / self.kap


def solve(mesh, freqs, tol=1e-8, maxiter=400):
    """Port impedance matrices of mesh.ports at each frequency (Hz; inf = inductive limit).
    Returns dict(freqs, Z [nf, P, P], R, L, iters, seconds, stats, currents)."""
    t0 = time.time()
    net = Network(mesh)
    for nm, plus, minus in mesh.ports:
        if net.comp[net.term_node[plus]] != net.comp[net.term_node[minus]]:
            raise ValueError(f"port {nm}: {plus} and {minus} are not connected (open loop)")
    op = Operator(net)
    t_setup = time.time() - t0
    P = len(mesh.ports)
    Z = np.zeros((len(freqs), P, P), complex)
    iters, info_all, t_fac, cur = [], [], [], {}
    for k, f in enumerate(freqs):
        sysm = System(op, f)
        t_fac.append(sysm.t_factor)
        for j, (nm, plus, minus) in enumerate(mesh.ports):
            x, info, it = sysm.solve(sysm.injection(plus, minus), tol=tol, maxiter=maxiter)
            iters.append(it)
            info_all.append(info)
            for i, (_, p2, m2) in enumerate(mesh.ports):
                Z[k, i, j] = sysm.potential(x, p2) - sysm.potential(x, m2)
            cur[(k, j)] = x[:net.n_br]
    w = np.array([1.0 if not np.isfinite(f) else (2 * np.pi * f or np.nan) for f in freqs])
    return dict(freqs=list(freqs), Z=Z, R=Z.real, L=Z.imag / w[:, None, None], iters=iters, info=info_all,
                seconds=round(time.time() - t0, 2), setup_s=round(t_setup, 2), factor_s=[round(x, 2) for x in t_fac],
                stats=net.stats(), network=net, currents=cur)


def stored_inductance(net, op, I):
    """I^H L I (H per A^2 of the source that drove I): twice the magnetic energy the branch currents I store in the
    copper, over its filaments and vias (L_p and the narrow bars' corrections) and the lumped parts given by R, L, C
    (a thin track's bridge, at its L). Parts lumped as a circuit model (zf: the board's capacitors, inductors and
    packages) are not copper and are left out. L is a symmetric positive semi-definite inductance matrix, so this is
    never negative at any frequency, whatever the parts around the copper do (unlike the port's reactance, which a
    capacitor network's resonance can turn negative)."""
    I = np.asarray(I)
    nl = net.off["l"]
    LI = op.L_apply(I) + net.Lc_apply(I)
    E = float(np.vdot(I[:nl], LI[:nl]).real)
    for k, (_, _, q) in enumerate(net.lump):
        if q.zf is None:
            E += abs(I[nl + k]) ** 2 * q.L
    return E


def potentials(mesh, injections, f, read=None, tol=TOL, net=None, op=None):
    """Terminal potentials (V) for currents injected at terminals ({terminal: A}, summing to zero on
    each connected island), at frequency f. A terminal on an island without injection reads nan:
    its potential is undefined (only differences within an island, or sums weighted by
    island-balanced patterns, are physical). Returns ({terminal: complex}, info)."""
    net = net or Network(mesh)
    op = op or Operator(net)
    sysm = System(op, f)
    bal = {}
    for t, cur in injections.items():
        c = net.comp[net.term_node[t]]
        bal[c] = bal.get(c, 0) + cur
    big = max((abs(c) for c in injections.values()), default=1.0) or 1.0
    open_ = [c for c, b in bal.items() if abs(b) > 1e-3 * big]       # an island the current cannot leave
    # a small leak (currents below 0.1% of the largest that reach an island of their own net, e.g. a
    # pad the window cut off): take it from the island's largest injection, so the island balances
    injections = dict(injections)
    for c, b in bal.items():
        if c not in open_ and b != 0:
            tmax = max((t for t in injections if net.comp[net.term_node[t]] == c), key=lambda t: abs(injections[t]))
            injections[tmax] -= b
    s = np.zeros(sysm.nfree)
    for t, cur in injections.items():
        k = sysm.free_idx[net.term_node[t]]
        if k >= 0:
            s = s.astype(complex)
            s[k] += cur
    x, info, it = sysm.solve(s, tol=tol)
    out = {}
    for t in (read or mesh.terminals):
        out[t] = sysm.potential(x, t)
    return out, dict(iters=it, info=info, converged=info == 0, net=net, op=op, unbalanced=len(open_), I=x[:net.n_br], x=x, sys=sysm,
                     open_terms=[t for t in injections if net.comp[net.term_node[t]] in open_],
                     open_islands=open_islands(net, injections, open_))


def open_islands(net, injections, open_):
    """The copper pieces a pattern's current cannot leave: [dict(terms, current)], the largest net current
    first (current: what enters the piece through its terminals and has no way out)."""
    out = []
    for c in open_:
        ts = sorted(t for t in injections if net.comp[net.term_node[t]] == c)
        out.append(dict(terms=ts, current=complex(sum(injections[t] for t in ts))))
    return sorted(out, key=lambda d: -abs(d["current"]))


def potentials_many(mesh, inj_list, f, read=None, tol=TOL, net=None, op=None, warm=None, light=False, system=None,
                    x0=None, leak=1e-3, keep_state=False, skip_open=False):
    """potentials() for several injection sets at once (one batched COCG). Returns a list of
    ({terminal: V}, info) in the order given; an unbalanced set returns (None, info). light: the infos keep
    only the system's diagonal (info["sys"].zdiag), not the system with its factorization, and no warm-start
    state: a caller that keeps many results (haslam.excite.evaluate) would otherwise hold every frequency's
    factorization (about 1 GB each on a mid-size board) to the end. system: a System(op, f) built already
    (two callers solving the same frequency on the same network share one factorization). x0: per injection set,
    a starting solution on this same network (or None), e.g. the same source solved at another frequency.
    Each info's `converged` is False where the solve stopped at its iteration limit above tol. leak: an island whose
    injections do not balance by more than this share of the largest injection is open; a smaller imbalance is taken
    from the island's largest injection (a window that cut off a pad carrying less). One value, or one per injection set.
    keep_state: light infos keep the solution's position-keyed state too (info["state"], for `warm`). skip_open:
    when every set is open, return their verdicts without building the system or solving (the infos then carry
    only unbalanced, open_terms, open_islands)."""
    net = net or Network(mesh)
    leaks = list(leak) if isinstance(leak, (list, tuple)) else [leak] * len(inj_list)
    if skip_open:
        # every set open (a window whose copper leaves the loop open): no system, no solve, the same verdicts
        res = []
        for injections, leak_ in zip(inj_list, leaks):
            bal = {}
            for t, cur in injections.items():
                c = net.comp[net.term_node[t]]
                bal[c] = bal.get(c, 0) + cur
            big = max((abs(c) for c in injections.values()), default=1.0) or 1.0
            open_ = [c for c, b in bal.items() if abs(b) > leak_ * big]
            res.append(dict(unbalanced=len(open_), open_terms=[t for t in injections if net.comp[net.term_node[t]] in open_],
                            open_islands=open_islands(net, injections, open_)))
        if all(r["unbalanced"] for r in res):
            return [(None, r) for r in res]
    op = op or Operator(net)
    sysm = system if system is not None else System(op, f)
    cols, infos = [], []
    for injections, leak_ in zip(inj_list, leaks):
        bal = {}
        for t, cur in injections.items():
            c = net.comp[net.term_node[t]]
            bal[c] = bal.get(c, 0) + cur
        big = max((abs(c) for c in injections.values()), default=1.0) or 1.0
        open_ = [c for c, b in bal.items() if abs(b) > leak_ * big]
        inj = dict(injections)
        for c, b in bal.items():
            if c not in open_ and b != 0:
                tmax = max((t for t in inj if net.comp[net.term_node[t]] == c), key=lambda t: abs(inj[t]))
                inj[tmax] -= b
        s = np.zeros(sysm.nfree, complex)
        for t, cur in inj.items():
            k = sysm.free_idx[net.term_node[t]]
            if k >= 0:
                s[k] += cur
        cols.append(s)
        infos.append(dict(unbalanced=len(open_), open_terms=[t for t in injections if net.comp[net.term_node[t]] in open_],
                          open_islands=open_islands(net, injections, open_)))
    # batches of BATCH right-hand sides share the factorization; memory grows with the batch (FFT arrays
    # of 2 x batch x sublayers grids)
    Xs, itss, convs = [], [], []
    for k in range(0, len(cols), BATCH):
        X0 = None
        if warm is not None and any(w is not None for w in warm[k:k + BATCH]):
            X0 = sysm.warm(list(warm[k:k + BATCH]))
        elif x0 is not None and any(v is not None for v in x0[k:k + BATCH]):
            # a zero column starts where a cold one does (X0 + psolve(rhs - A X0) = psolve(rhs))
            n = net.n_br + sysm.nfree
            X0 = np.stack([np.zeros(n, complex) if v is None else np.asarray(v, complex) for v in x0[k:k + BATCH]], axis=1)
        Xk, ik, ck = sysm.solve_many(np.stack(cols[k:k + BATCH], axis=1), tol=tol, X0=X0, with_converged=True)
        Xs.append(Xk)
        itss.append(ik)
        convs.append(ck)
    X, its, conv = np.concatenate(Xs, axis=1), np.concatenate(itss), np.concatenate(convs)
    out = []
    for q, info in enumerate(infos):
        x = X[:, q]
        info["t_factor"] = sysm.t_factor
        info["converged"] = bool(conv[q])
        if light:
            info.update(iters=int(its[q]), net=net, op=op, sys=SimpleNamespace(zdiag=sysm.zdiag), x=x, I=x[:net.n_br])
            if keep_state:                   # position-keyed (System.warm): a later solve of a changed copy starts here
                info["state"] = sysm.state_of(x)
        else:
            info.update(iters=int(its[q]), net=net, op=op, sys=sysm, x=x, I=x[:net.n_br], state=sysm.state_of(x))
        if info["unbalanced"]:
            out.append((None, info))
            continue
        # only terminals this network has: a mesh can gain terminals after the network was built (wideband lumps the
        # whole circuit into the mesh for its AC model after building its DC network), and those have no node here
        out.append(({t: sysm.potential(x, t) for t in (read or mesh.terminals) if t in net.term_node}, info))
    return out
