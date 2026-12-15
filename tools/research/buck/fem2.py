# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Separate low-frequency reference. Continuous nodal potential, two independent
tangential current components on each triangle. No RT basis, incidence, panel
potential, skin function or circuit code shared with the mixed solver.
"""
import numpy as np
from scipy import sparse as sp, linalg
from scipy.spatial.distance import cdist
from scipy.sparse.csgraph import connected_components
from scipy.sparse.linalg import spsolve
from shapely.geometry import Point


def _green(X, area, center):
    # Independent area-pair rule: nine samples per disjoint pair, direct
    # Neumann summation. Self by 32-point radial-sector quadrature.
    n = len(X)
    points = .5*(center[:, None]+X)
    G = np.zeros((n, n))
    for i in range(3):
        for j in range(3):
            dist = cdist(points[:, i], points[:, j])
            np.fill_diagonal(dist, np.inf)
            G += 1/dist/9
    u, w = np.polynomial.legendre.leggauss(32)
    own = np.zeros(n)
    for i in range(3):
        mid = (X[:, i-1]+X[:, i-2])/2-X[:, i]
        step = (X[:, i-1]-X[:, i-2])/2
        r = np.linalg.norm(mid[:, None]+u[None, :, None]*step[:, None], axis=2)
        own += (1/r) @ w*2/3
    np.fill_diagonal(G, own)
    return G*np.sqrt(area[:, None]*area)*1e-7


def reference(mesh, f, drive, loads, *, grant):
    """Uniform-through-thickness magnetoquasistatic reference, one amp RMS.
    Compare voltage differences within one DC-connected component only.
    """
    n = len(mesh.xyz)
    if grant < (16 << 20) + (384 if f else 32)*n*n + 8192*n:
        raise MemoryError("FEM reference budget")
    if any(k >= 0 for k in mesh.pads):
        raise ValueError("reference needs edge terminals")
    xyz = mesh.xyz
    pts, inverse = np.unique(xyz.reshape(-1, 3), axis=0, return_inverse=True)
    ids = np.arange(len(pts))
    terminals = {}
    for p in mesh.electrodes:
        on = [k for k, (x, y, z) in enumerate(pts) if z == p.z and p.shape.distance(Point(x,y)) < 1e-13]
        if len(on) < 2:
            raise ValueError("missing contact")
        ids[on] = on[0]
        terminals[p.name] = on[0]
    _, mapping = np.unique(ids, return_inverse=True)
    terminals = {k: mapping[v] for k, v in terminals.items()}
    nodes = mapping[inverse].reshape(-1, 3)
    ind = np.arange(n)
    count = nodes.max()+1
    edges = np.roll(xyz, -1, axis=1)-np.roll(xyz, 1, axis=1)
    cross = np.cross(edges[:,0], edges[:,1])
    scale = np.linalg.norm(cross, axis=1)
    area = scale/2
    normal = cross/scale[:,None]
    grad = -np.cross(normal[:,None], edges)/scale[:,None,None]
    axis = edges[:,0]/np.linalg.norm(edges[:,0], axis=1)[:,None]
    basis = np.stack((axis, np.cross(normal, axis)), axis=1)
    entries = -np.einsum('nki,nji->nkj', basis, grad)*np.sqrt(area[:,None,None])
    G = sp.coo_matrix((entries.ravel(), (np.repeat(np.arange(2*n), 3),
                      np.tile(nodes, (1, 2)).ravel())), shape=(2*n, count)).tocsr()
    Y = sp.lil_matrix((count, count))
    for a, b, R in loads:
        i, j = terminals[a], terminals[b]
        Y[i, i] += 1/R
        Y[j, j] += 1/R
        Y[i, j] -= 1/R
        Y[j, i] -= 1/R
    Y = Y.tocsr()
    incidence = sp.coo_matrix((np.ones(3*n), (np.repeat(ind, 3), nodes.ravel())), shape=(n, count)).tocsr()
    _, component = connected_components(incidence.T @ incidence + abs(Y))
    keep = np.ones(count, bool)
    keep[np.unique(component, return_index=True)[1]] = False
    a, b = [terminals[name] for name in drive]
    if component[a] != component[b]:
        raise ValueError("open drive")
    rhs = np.zeros(count)
    rhs[a], rhs[b] = 1., -1.
    H = G[:, keep]
    Z = np.repeat(mesh.sheet, 2)
    if f:
        M = _green(xyz, area, xyz.mean(axis=1))
        vec = basis.reshape(-1, 3)
        L = (vec @ vec.T)*np.repeat(np.repeat(M, 2, axis=0), 2, axis=1)
        np.fill_diagonal(L, L.diagonal()-np.repeat(mesh.thickness, 2)*4e-7*np.pi/6)
        kernel = 2j*np.pi*f*L
        kernel[np.diag_indices_from(kernel)] += Z
        current = linalg.solve(kernel, H.toarray(), assume_a='sym')
        node = H.T @ current + Y[keep][:, keep].toarray()
        sol = linalg.solve(node, rhs[keep], assume_a='sym')
    else:
        node = H.T @ sp.diags(1/Z) @ H + Y[keep][:, keep]
        sol = spsolve(node, rhs[keep])
    v = np.zeros(count, dtype=sol.dtype)
    v[keep] = sol
    return {k: v[i] for k, i in terminals.items()}
