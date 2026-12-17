# SPDX-License-Identifier: GPL-3.0-or-later
"""Same-net vertical partial inductances in nH. All barrel sections point down the stack."""
import math
from functools import lru_cache

import numpy as np
from scipy import sparse
from scipy.sparse.linalg import splu, spsolve

from .fastloop import m_par, m_self
from haslam import materials as mat


@lru_cache(maxsize=32)
def partial_matrix(geometry):
    """Grover integral for parallel sections. Use geometric mean wall radius for thin barrels."""
    L = np.empty((len(geometry), len(geometry)))
    for i, (x, y, z, length, radius) in enumerate(geometry):
        L[i, i] = m_self(length, radius)
        for j in range(i):
            a, b, c, h, r = geometry[j]
            # Contiguous sections of one barrel share the same effective radius.
            d = math.hypot(x - a, y - b) or radius
            L[i, j] = L[j, i] = m_par(length, h, c - z, d)
    L.setflags(write=False)
    return L


def solve(G, keep, I, barrels, depths, rho, hz):
    """Solve coupled RMS currents. G already includes the real barrel conductances."""
    a, b, area, length = (np.array(t) for t in list(zip(*barrels))[:4])
    R = rho * length / area
    n, k = len(I), len(R)
    if k > 512:
        raise ValueError("coupled AC model exceeds 512 barrel sections")
    geometry = tuple((x, y, depths[layer], h, A / (2 * math.pi * mat.VIA_PLATING_MM))
                     for _, _, A, h, x, y, layer in barrels)
    L = partial_matrix(geometry)
    X = L * (2e-9 * math.pi * hz)
    cols = np.arange(k)
    B = sparse.csc_matrix((np.r_[np.ones(k), -np.ones(k)], (np.r_[a, b], np.r_[cols, cols])), shape=(n, k))
    P = B[keep]
    H = G[keep][:, keep].tocsc()
    V = np.zeros(n, complex)
    rhs = I[keep]
    # At line frequencies reuse one real factorization. Each successive coefficient
    # contributes another power of j omega. Use the full block system for strong coupling.
    if np.max(np.abs(X).sum(axis=1) / R) < .05:
        lu = splu(H)
        term = lu.solve(rhs)
        V[keep] = term
        amps = (P.T @ term / R).astype(complex)
        delta = amps.real
        for order in range(1, 12):
            e = X @ delta
            term = lu.solve(P @ (e / R))
            delta = (P.T @ term - e) / R
            V[keep] += (1j ** order) * term
            amps += (1j ** order) * delta
            if np.max(abs(delta)) < 1e-12:
                break
    else:
        sheet = H - P @ sparse.diags(1 / R) @ P.T
        Z = sparse.csc_matrix(np.diag(R) + 1j * X)
        system = sparse.bmat([[sheet, P], [P.T, -Z]], format="csc")
        sol = spsolve(system, np.r_[rhs, np.zeros(k)])
        V[keep], amps = sol[:-k], sol[-k:]
    err = G @ V + B @ (amps - (B.T @ V) / R) - I
    if (not np.isfinite(amps).all() or np.max(abs(err)) > 1e-6 or
            np.max(abs(B.T @ V - R * amps - 1j * (X @ amps))) > 1e-9):
        raise ValueError("coupled barrel residual")
    total = float(np.vdot(amps, L @ amps).real)
    mutual = total - float(np.dot(abs(amps)**2, np.diag(L)))
    return V, amps, total, mutual


# bytes per (section count)^2 of the projection and its harmonic replays: three float64 n x n matrices and two
# complex128 ones (8 + 8 + 8 + 16 + 16)
DENSE_SECTION_BYTES = 56


def projection(G, keep, barrels, depths):
    """Return DC port response and aligned partial L for equal-foil sweeps.

    Eliminate the reference and sheet nodes once. Only the vertical
    impedances change after dividing the network by the foil skin factor.
    """
    from .memory import refuse_over
    if not barrels:
        raise ValueError("need active sections")
    # dense n x n float section matrices: H, its work copy and the partial inductances, and the harmonic solves'
    # complex system of the same size (haslam.stage.cycle_barrels.response); no fixed section count caps it
    over = refuse_over(DENSE_SECTION_BYTES * len(barrels) ** 2, f"{len(barrels)} coupled via sections")
    if over:
        raise ValueError(over)
    a, b, area, length = (np.array(t) for t in list(zip(*barrels))[:4])
    resistance = mat.RHO_CU_OHM_MM * length / area
    n = len(a)
    k = np.arange(n)
    P = sparse.csc_matrix((np.r_[np.ones(n), -np.ones(n)], (np.r_[a, b], np.r_[k, k])),
                          shape=(len(keep), n))[keep]
    lu = splu(G[keep][:, keep].tocsc())
    # R^-1 - R^-1 P' G^-1 P R^-1 is positive semidefinite. Limit dense
    # solve workspace even for large ground sheets.
    H = np.eye(n)
    for i in range(0, n, 8):
        H[:, i:i+8] -= (P.T @ lu.solve(P[:, i:i+8].toarray())) / resistance[:, None]
    H /= resistance[None, :]
    geometry = tuple((x, y, depths[layer], h, A / (2 * math.pi * mat.VIA_PLATING_MM))
                     for _, _, A, h, x, y, layer in barrels)
    if not np.allclose(H, H.T, atol=1e-6, rtol=1e-7):
        raise ArithmeticError("nonreciprocal section response")
    return resistance, H, partial_matrix(geometry)
