# SPDX-License-Identifier: GPL-3.0-or-later
"""Preconditioned conjugate gradients on the original thermal FEM operator.

Vertical links connect matching planar vertices. Factor one sheet at a
time and a space of common layer temperatures. These are preconditioners
only. Keep every board vertex, plated connection and thermal load in A.
"""
import math

import numpy as np
from scipy.sparse import eye, issparse, vstack
from .heat_mesh import ConditioningError, GridBudget
from scipy.sparse.linalg import splu, spsolve_triangular


# Resource limits of the optional compact path. The original contour,
# electrical and regular grid guards apply independently. The footprint of
# individual sparse factorizations can vary with geometry and SciPy.
NODE_LIMIT = (1792-640)*1024//4  # 640 MiB reserve and 4 KiB per unknown
FACTOR_BYTES = 512*1024**2
MAX_STEPS = 300
RELATIVE_TARGET = 1.e-9


class _Planar:
    """SPD inverse action from a compact, symmetrically permuted LDLᵀ."""
    def __init__(self, a):
        try:
            lu = splu(a, permc_spec="MMD_AT_PLUS_A", diag_pivot_thresh=0.,
                      options={"SymmetricMode":True, "Equil":False})
        except RuntimeError as exc:
            raise ValueError("singular thermal sheet") from exc
        if not np.array_equal(lu.perm_r,lu.perm_c):
            raise ValueError("thermal sheet needed unsymmetric pivoting")
        self.perm = lu.perm_r.copy()
        self.order = np.argsort(self.perm)
        self.lower = lu.L.copy()
        self.lower.eliminate_zeros()
        self.lower.sort_indices()
        self.diag = lu.U.diagonal().copy()
        if (not self.lower.has_canonical_format or not (self.lower.diagonal()==1).all()
                or not np.isfinite(self.lower.data).all() or not np.isfinite(self.diag).all()
                or not (self.diag>0).all()):
            raise ValueError("unsupported thermal sheet factor")
        self.size = sum(v.nbytes for v in (self.perm,self.order,self.diag,
                        self.lower.data,self.lower.indices,self.lower.indptr))

    def solve(self, b):
        y = spsolve_triangular(self.lower,b[self.order],lower=True,
                               unit_diagonal=True,overwrite_A=True,overwrite_b=True)
        y /= self.diag
        x = spsolve_triangular(self.lower.T,y,lower=False,
                               unit_diagonal=True,overwrite_A=True,overwrite_b=True)
        return x[self.perm]


def _positive(energy):
    if not math.isfinite(energy) or energy<=0:
        raise ConditioningError("nonpositive or invalid thermal Krylov energy")
    return energy


class Layered:
    """Symmetric block sweeps with a Galerkin correction on both sides."""
    def __init__(self, mesh):
        a = self.matrix = mesh.matrix
        n = self.n = mesh.n
        levels = self.count = len(mesh.layers)
        self.sink = _positive(float(mesh.sink.sum()))
        if a.shape[0]>NODE_LIMIT:
            raise GridBudget("layered thermal node budget exceeded")
        if (n<1 or levels<2 or a.shape!=(n*levels,n*levels) or
                not np.isfinite(a.data).all() or (a-a.T).nnz):
            raise ValueError("unsupported layered thermal matrix")
        self.link = a.diagonal(n).reshape(-1,n)
        if not (self.link<0).all():
            raise ValueError("missing vertical conductance")
        self.factor_bytes = 0
        def factor(matrix):
            f = _Planar(matrix)
            self.factor_bytes += f.size
            if self.factor_bytes>FACTOR_BYTES:
                raise GridBudget("layered factor storage budget exceeded")
            return f

        self.layers = []
        entries = 2*self.link.size
        for j in range(levels):
            ids = slice(j*n,(j+1)*n)
            d = a[ids,ids]
            entries += d.nnz
            self.layers.append(factor(d))
        if entries!=a.nnz:
            raise ValueError("unexpected interlayer link")
        u = vstack([eye(n,format="csc")]*levels,format="csc")
        self.planar = factor((u.T @ (a @ u)).tocsc())

    def _common(self, r):
        return self.planar.solve(r.reshape(self.count,self.n).sum(axis=0))

    def apply(self, r):
        # P = U (Uᵀ A U)⁻¹ Uᵀ. Apply P + (I − P A) S (I − A P),
        # with S the symmetric forward/backward layer sweep.
        if np.shape(r)!=(self.matrix.shape[0],):
            raise ValueError("expected one vector per thermal solve")
        base = self._common(r)
        rhs = (r-self.matrix @ np.tile(base,self.count)).reshape(self.count,self.n)
        z = np.empty_like(rhs)
        z[0] = self.layers[0].solve(rhs[0])
        for k in range(1,self.count):
            z[k] = self.layers[k].solve(rhs[k]-self.link[k-1]*z[k-1])
        for k in range(self.count-2,-1,-1):
            z[k] -= self.layers[k].solve(self.link[k]*z[k+1])
        z += base-self._common(self.matrix @ z.ravel())
        return z.ravel()

    def solve(self, rhs, *, matrix=None):
        # A solid through pin adds conductance. It may reuse the plated
        # preconditioner, but every multiply and residual uses the target.
        a = self.matrix if matrix is None else matrix
        if np.shape(rhs)!=(self.matrix.shape[0],):
            raise ValueError("expected one vector per thermal solve")
        if matrix is not None and (not issparse(a) or a.shape!=self.matrix.shape or
                                   not np.isfinite(a.data).all() or (a-a.T).nnz):
            raise ValueError("invalid thermal probe matrix")
        size = float(np.linalg.norm(rhs))
        self.info = None
        if not np.isfinite(size):
            raise ValueError("nonfinite thermal source")
        if size==0:
            if np.any(rhs):
                raise ValueError("unresolved thermal source")
            return np.zeros_like(rhs)
        x = np.full_like(rhs,float(rhs.sum())/self.sink,dtype=float)
        r = rhs-a @ x
        reset = 0
        first_defect = None
        for k in range(MAX_STEPS+1):
            relative = float(np.linalg.norm(r))/size
            if relative<=RELATIVE_TARGET:
                # Check the original operator, independently of recurrence.
                # Mesh and contact solvers still check heat and passivity.
                actual = rhs-a @ x
                defect = float(np.linalg.norm(actual))/size
                if math.isfinite(defect) and defect>1.e-6 and not reset and k<MAX_STEPS:
                    # Restart on the actual residual once when the recurrence
                    # drifts. Retain the original operator and iteration cap.
                    reset = k
                    first_defect = defect
                    r = actual
                elif not math.isfinite(defect) or defect>1.e-6:
                    raise ConditioningError("layered thermal residual not supported")
                else:
                    self.info = dict(method="layered_pcg",iterations=k,
                                     relative_residual=defect,recurrence=relative,
                                     factor_bytes=self.factor_bytes)
                    if reset:
                        self.info.update(residual_restart=reset,restart_defect=first_defect)
                    return x
            if k==MAX_STEPS:
                break
            z = self.apply(r)
            energy = _positive(float(r @ z))
            p = z if k==reset else z+(energy/previous)*p
            ap = a @ p
            alpha = energy/_positive(float(p @ ap))
            x += alpha*p
            r -= alpha*ap
            previous = energy
        raise ConditioningError("layered thermal iteration limit")
