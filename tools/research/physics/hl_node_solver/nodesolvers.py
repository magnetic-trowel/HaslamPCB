# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Node-system (Schur complement Sn = D^T Zn^-1 D) solvers to swap in for haslam.em.solve.splu_node_system."""
import os
import time
from types import SimpleNamespace

import numpy as np

_ST = dict(inner_its=0, inner_calls=0, t_setup=0.0, t_inner=0.0, op_complexity=None, levels=None)


def stats():
    return {k: (round(v, 3) if isinstance(v, float) else v) for k, v in _ST.items()}


def cocg(A, b, M, tol, maxiter=500):
    """Preconditioned COCG on complex-symmetric A (sparse), one column; returns (x, its)."""
    x = np.zeros_like(b)
    r = b.copy()
    bn = np.linalg.norm(b)
    if bn == 0:
        return x, 0
    z = M(r)
    p = z.copy()
    rz = r @ z
    for it in range(1, maxiter + 1):
        q = A @ p
        a = rz / (p @ q)
        x += a * p
        r -= a * q
        if np.linalg.norm(r) <= tol * bn:
            return x, it
        z = M(r)
        rzn = r @ z
        p = z + (rzn / rz) * p
        rz = rzn
    return x, maxiter


class AMGSolve:
    def __init__(self, Sn, tol, cycles=None):
        self.cycles = cycles
        import pyamg
        t = time.time()
        A = Sn.tocsr()
        self.A = A
        self.ml = pyamg.smoothed_aggregation_solver(A, B=np.ones((A.shape[0], 1), A.dtype), symmetry="symmetric",
                                                    max_coarse=2000, strength="evolution")
        self.M = self.ml.aspreconditioner(cycle="V")
        self.tol = tol
        _ST["t_setup"] += time.time() - t
        _ST["op_complexity"] = round(self.ml.operator_complexity(), 3)
        _ST["levels"] = len(self.ml.levels)
        nnz = int(sum(l.A.nnz for l in self.ml.levels))
        self.L = SimpleNamespace(nnz=nnz, data=np.zeros(0), indices=np.zeros(0), indptr=np.zeros(0))
        self.U = SimpleNamespace(nnz=0, data=np.zeros(0), indices=np.zeros(0), indptr=np.zeros(0))

    def solve(self, b):
        t = time.time()
        b = np.asarray(b)
        one = b.ndim == 1
        B = b[:, None] if one else b
        X = np.empty(B.shape, np.complex128)
        if self.cycles:
            for c in range(B.shape[1]):
                bc = B[:, c].astype(np.complex128)
                x = self.M(bc)
                for _ in range(self.cycles - 1):
                    x = x + self.M(bc - self.A @ x)
                X[:, c] = x
                _ST["inner_its"] += self.cycles
                _ST["inner_calls"] += 1
            _ST["t_inner"] += time.time() - t
            return X[:, 0] if one else X
        for c in range(B.shape[1]):
            X[:, c], its = cocg(self.A, B[:, c].astype(np.complex128), self.M, self.tol)
            _ST["inner_its"] += its
            _ST["inner_calls"] += 1
        _ST["t_inner"] += time.time() - t
        return X[:, 0] if one else X


def install(ES, variant):
    if variant == "lu":
        return
    if variant.startswith("amg"):
        tol = float(variant.split(":")[1]) if ":" in variant else 1e-8
        ES.splu_node_system = lambda Sn: AMGSolve(Sn, tol)
        return
    if variant == "lu32":
        import scipy.sparse.linalg as sla

        class LU32:
            def __init__(self, Sn):
                self.lu = sla.splu(Sn.astype(np.complex64), permc_spec="MMD_AT_PLUS_A",
                                   options=dict(SymmetricMode=True, DiagPivotThresh=0.1))
                self.nnz = int(self.lu.nnz)
                _ST["lu_nnz"] = self.nnz

            def solve(self, b):
                return self.lu.solve(np.asarray(b).astype(np.complex64)).astype(np.complex128)
        ES.splu_node_system = LU32
        return
    if variant.startswith("amgk"):
        n = int(variant.split(":")[1])
        ES.splu_node_system = lambda Sn: AMGSolve(Sn, None, cycles=n)
        return
    raise ValueError(variant)


# ---- numba V-cycle on a pyamg hierarchy (parallel Jacobi smoothing) ----
import numba as _nb


@_nb.njit(parallel=True, cache=True)
def _spmv(indptr, indices, data, x):
    n = indptr.size - 1
    y = np.zeros(n, np.complex128)
    for i in _nb.prange(n):
        s = 0j
        for jj in range(indptr[i], indptr[i + 1]):
            s += data[jj] * x[indices[jj]]
        y[i] = s
    return y


@_nb.njit(parallel=True, cache=True)
def _jacobi(indptr, indices, data, wdinv, x, b, zero):
    """One damped Jacobi sweep x <- x + w D^-1 (b - A x) (x = 0 in: x <- w D^-1 b)."""
    n = indptr.size - 1
    y = np.empty(n, np.complex128)
    if zero:
        for i in _nb.prange(n):
            y[i] = wdinv[i] * b[i]
        return y
    for i in _nb.prange(n):
        s = b[i]
        for jj in range(indptr[i], indptr[i + 1]):
            s -= data[jj] * x[indices[jj]]
        y[i] = x[i] + wdinv[i] * s
    return y


@_nb.njit(parallel=True, cache=True)
def _resid(indptr, indices, data, x, b):
    n = indptr.size - 1
    y = np.empty(n, np.complex128)
    for i in _nb.prange(n):
        s = b[i]
        for jj in range(indptr[i], indptr[i + 1]):
            s -= data[jj] * x[indices[jj]]
        y[i] = s
    return y


class NumbaAMG(AMGSolve):
    """pyamg SA hierarchy (evolution strength), V-cycle with `sweeps` damped-Jacobi sweeps run by numba."""

    def __init__(self, Sn, tol, sweeps=2):
        import pyamg
        import scipy.linalg as sl
        from pyamg.util.linalg import approximate_spectral_radius
        t = time.time()
        A = Sn.tocsr()
        self.A = A
        self.cycles = None
        self.tol = tol
        ml = pyamg.smoothed_aggregation_solver(A, B=np.ones((A.shape[0], 1), A.dtype), symmetry="symmetric",
                                               strength="evolution", max_coarse=2000,
                                               presmoother=None, postsmoother=None)
        self.lv = []
        for k, l in enumerate(ml.levels):
            Al = l.A.tocsr().astype(np.complex128)
            Al.sort_indices()
            d = Al.diagonal()
            if k < len(ml.levels) - 1:
                DA = (Al.multiply(1 / d[:, None])).tocsr()
                rho = approximate_spectral_radius(DA)
                P = l.P.tocsr().astype(np.complex128)
                R = P.T.tocsr()
                self.lv.append(dict(A=(Al.indptr, Al.indices, Al.data), wd=(2 / 3) / rho / d,
                                    P=(P.indptr, P.indices, P.data), R=(R.indptr, R.indices, R.data)))
            else:
                self.coarse = sl.lu_factor(Al.toarray())
        self.sweeps = sweeps
        _ST["t_setup"] += time.time() - t
        _ST["op_complexity"] = round(ml.operator_complexity(), 3)
        _ST["levels"] = len(ml.levels)
        nnz = int(sum(l.A.nnz for l in ml.levels))
        self.L = SimpleNamespace(nnz=nnz, data=np.zeros(0), indices=np.zeros(0), indptr=np.zeros(0))
        self.U = SimpleNamespace(nnz=0, data=np.zeros(0), indices=np.zeros(0), indptr=np.zeros(0))
        self.M = lambda r: self._v(0, np.ascontiguousarray(r, np.complex128))

    def _v(self, k, b):
        import scipy.linalg as sl
        if k == len(self.lv):
            return sl.lu_solve(self.coarse, b)
        L = self.lv[k]
        A = L["A"]
        x = _jacobi(*A, L["wd"], b, b, True)
        for _ in range(self.sweeps - 1):
            x = _jacobi(*A, L["wd"], x, b, False)
        r = _resid(*A, x, b)
        x = x + _spmv(*L["P"], self._v(k + 1, _spmv(*L["R"], r)))
        for _ in range(self.sweeps):
            x = _jacobi(*A, L["wd"], x, b, False)
        return x


_install0 = install


def install(ES, variant):
    if variant.startswith("namg"):
        p = variant.split(":")
        tol = float(p[1]) if len(p) > 1 else 1e-5
        sw = int(p[2]) if len(p) > 2 else 2
        ES.splu_node_system = lambda Sn: NumbaAMG(Sn, tol, sw)
        return
    return _install0(ES, variant)


# ---- nested dissection (haslam.em.ordering) of the node system, on the nodes' raster positions ----
_SYS = {}


def _node_xy(sy):
    net = sy.net
    L, ny, nx = net.node.shape
    occ = net.node >= 0
    l, j, i = np.nonzero(occ)
    nd = net.node[occ]
    k = sy.free_idx[nd]
    m = k >= 0
    xy = np.full((sy.nfree, 2), np.nan)
    cnt = np.zeros(sy.nfree)
    sx = np.zeros(sy.nfree)
    syy = np.zeros(sy.nfree)
    np.add.at(cnt, k[m], 1)
    np.add.at(sx, k[m], i[m])
    np.add.at(syy, k[m], j[m])
    ok = cnt > 0
    xy[ok, 0] = sx[ok] / cnt[ok]
    xy[ok, 1] = syy[ok] / cnt[ok]
    return xy


_install1 = install


def install(ES, variant):
    if variant in ("nd", "nd32"):
        from haslam.em import ordering as OR
        s_init = ES.System.__init__

        def init(self, op, f):
            _SYS["sys"] = self
            s_init(self, op, f)
        ES.System.__init__ = init

        def fac(Sn):
            t = time.time()
            sy = _SYS["sys"]
            perm = OR.nested_dissection(Sn, _node_xy(sy))
            _ST["t_order"] = round(time.time() - t, 2)
            A = Sn.astype(np.complex64) if variant == "nd32" else Sn
            lu = OR.OrderedLU(A, perm, options=dict(SymmetricMode=True, DiagPivotThresh=0.1))
            _ST["lu_nnz"] = lu.nnz
            if variant == "nd32":
                s0 = lu.solve
                lu.solve = lambda b: s0(np.asarray(b).astype(np.complex64)).astype(np.complex128)
            return lu
        ES.splu_node_system = fac
        return
    if variant == "lu":
        def fac(Sn):
            lu = ES.sla.splu(Sn, permc_spec="MMD_AT_PLUS_A", options=dict(SymmetricMode=True, DiagPivotThresh=0.1))
            _ST["lu_nnz"] = int(lu.nnz)
            return lu
        ES.splu_node_system = fac
        return
    return _install1(ES, variant)


_install2 = install


def install(ES, variant):
    """p1:<variant>: the preconditioner's blocks over 1 x 1 cells (System.precond_patch = 1) with <variant>'s solver."""
    if variant.startswith("p1:"):
        orig = ES.System._precond

        def pre(self, patch=None):
            self.precond_patch = 1
            return orig(self, 1)
        ES.System._precond = pre
        return _install2(ES, variant[3:])
    return _install2(ES, variant)
