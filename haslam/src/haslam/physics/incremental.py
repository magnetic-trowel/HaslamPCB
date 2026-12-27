# SPDX-License-Identifier: GPL-3.0-or-later
"""One previous factor per active net. Updated systems always use the new matrix."""

from contextlib import contextmanager
from contextvars import ContextVar

import numpy as np
from scipy.sparse.linalg import LinearOperator, cg, splu, spsolve

_current = ContextVar("electrical_revision", default=None)


@contextmanager
def revisions():
    """Share only within a candidate search. Never retain a board at worker idle."""
    state = {"updates": 0, "direct": 0, "fallback": 0}
    token = _current.set(state)
    try:
        yield state
    finally:
        _current.reset(token)
        state.pop("previous", None)


_batch=ContextVar("sheet_quadrature_factor",default=None)


@contextmanager
def quadratures():
    """One exact factor per concurrent port batch, including AC barrel blocks."""
    state={}
    token=_batch.set(state)
    try:
        yield state
    finally:
        _batch.reset(token)
        state.pop("previous",None)


def direct(matrix,load):
    state=_batch.get()
    if state is None:
        return spsolve(matrix,load)
    previous=state.get("previous")
    if previous is not None:
        old,factor=previous
        if old.shape==matrix.shape and old.dtype==matrix.dtype and (old-matrix).nnz==0:
            state["hits"]=state.get("hits",0)+1
            return factor.solve(load)
    factor=splu(matrix.tocsc())
    state["previous"]=(matrix.copy(),factor)
    return factor.solve(load)


def solve(matrix, load):
    """Correct the previous solution with preconditioned CG for small local edits.

    Reduced DC conductance matrices are symmetric positive definite. Row order
    can change on remesh. Compare the assembled operators instead of trusting
    track identities, and reject any inaccurate correction.
    """
    if _batch.get() is not None:
        return direct(matrix,load)
    state = _current.get()
    n = len(load)
    if state is None or not 128 <= n <= 20000:
        return spsolve(matrix, load)
    previous = state.get("previous")
    if previous is not None and previous[0].shape == matrix.shape:
        old, factor, x = previous
        delta = matrix - old
        if delta.nnz == 0:
            state["updates"] += 1
            return factor.solve(load)
        if delta.nnz <= max(32, matrix.nnz // 20):
            pre = LinearOperator(matrix.shape, matvec=factor.solve, dtype=float)
            y, status = cg(matrix, load, x0=x, M=pre, maxiter=8, atol=1e-11, rtol=1e-10)
            if status == 0 and np.max(abs(matrix @ y - load)) < 1e-9:
                state["updates"] += 1
                return y
            state["fallback"] += 1
    state["direct"] += 1
    try:
        factor = splu(matrix.tocsc())
    except RuntimeError:
        return spsolve(matrix, load)
    x = factor.solve(load)
    if factor.nnz <= 600000:
        state["previous"] = matrix, factor, x
    return x
