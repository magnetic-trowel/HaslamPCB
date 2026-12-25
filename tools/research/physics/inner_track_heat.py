# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Width of an inner-layer track for a 10 K rise: a 2-D solve against the IPC charts.

Finite volumes over the board's cross-section (half of it, by symmetry): 100 mm wide, 1.6 mm FR-4 (0.8 W/mK in
plane, 0.3 across), 10 W/m2K on each face, track 0.21 mm deep, no copper temperature coefficient, long track.
"plane" adds a 1 oz plane on the other inner layer. Model only: no measurement of an inner track stands behind it.
Check: the outer-track cases of thermal-physics.md (0.25 mm 1 A: 8.4 K; 5 mm 8 A: 17.0 K).

Run: python3 tools/research/physics/inner_track_heat.py   (under a minute)
"""
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as sl

OZ, MIL = 0.035, 0.0254  # mm


def rise(w, I, t, plane=False, depth=0.21, H=1.6, B=100.0, h=10.0, k_xy=0.8, k_z=0.3, k_cu=390.0):
    """Highest rise in the track (K); lengths in mm."""
    xs = np.unique(np.round(np.r_[np.linspace(0, w / 2, 13), w / 2 + np.geomspace(0.02, B / 2 - w / 2, 60)], 6))
    zs = [0, 0.05, 0.1, 0.15, depth, depth + t, H, *np.linspace(depth + t + 0.05, H - 0.05, 24)]
    lo, hi = H - 0.21 - OZ, H - 0.21
    if plane:
        zs += [lo, hi]
    zs = np.unique(np.round(zs, 6))
    dx, dz = np.diff(xs), np.diff(zs)
    nx, nz = len(dx), len(dz)
    xc, zc = (xs[1:] + xs[:-1]) / 2, (zs[1:] + zs[:-1]) / 2
    kx, kz = np.full((nx, nz), k_xy), np.full((nx, nz), k_z)
    track = (xc[:, None] < w / 2) & ((zc > depth) & (zc < depth + t))[None]
    kx[track] = kz[track] = k_cu
    if plane:
        p = (zc > lo) & (zc < hi)
        kx[:, p] = kz[:, p] = k_cu
    heat = I * I * 1.72e-8 / (w * t * 1e-6)  # W per metre of track
    A, b = sp.lil_matrix((nx * nz, nx * nz)), np.zeros(nx * nz)

    def join(n, m, g):
        A[n, n] += g
        A[m, m] += g
        A[n, m] -= g
        A[m, n] -= g

    for i in range(nx):
        for j in range(nz):
            n = i * nz + j
            if track[i, j]:
                b[n] = heat * dx[i] * dz[j] / (w * t)
            if i < nx - 1:
                join(n, n + nz, dz[j] / (dx[i] / 2 / kx[i, j] + dx[i + 1] / 2 / kx[i + 1, j]))
            if j < nz - 1:
                join(n, n + 1, dx[i] / (dz[j] / 2 / kz[i, j] + dz[j + 1] / 2 / kz[i, j + 1]))
            if j in (0, nz - 1):
                A[n, n] += dx[i] * 1e-3 / (dz[j] / 2 / kz[i, j] * 1e-3 + 1 / h)
    return sl.spsolve(A.tocsr(), b).reshape(nx, nz)[track].max()


def width(I, t, dT=10.0, **kw):
    lo, hi = 0.05, 60.0
    for _ in range(18):
        m = (lo * hi) ** 0.5
        lo, hi = (m, hi) if rise(m, I, t, **kw) > dT else (lo, m)
    return m


def ipc2221(I, t, k, dT=10.0):
    return (I / (k * dT**0.44)) ** (1 / 0.725) / (t / MIL) * MIL


def ipc2221_rise(w, I, t, k):
    return (I / (k * (w / MIL * t / MIL) ** 0.725)) ** (1 / 0.44)


def ipc2152(I, t, dT=10.0):
    """Brooks and Adam's fit for outer tracks."""
    return (215.3 * I * I / dT / (t / MIL)) ** (1 / 1.15) * MIL


if __name__ == "__main__":
    print(f"outer checks: {rise(0.25, 1, OZ, depth=1e-6):.1f} K (8.4), {rise(5, 8, OZ, depth=1e-6):.1f} K (17.0)")
    print("t_um  I_A | solve: alone, with plane | IPC-2221 internal (solved rise), external | IPC-2152 external fit")
    for t in (OZ, 0.0152):
        for I in (1, 3, 5, 10):
            c = ipc2221(I, t, 0.024)
            print(f"{t * 1e3:4.1f} {I:4d}  | {width(I, t):5.2f} {width(I, t, plane=True):5.2f} | {c:5.2f} "
                  f"({rise(c, I, t):.1f} K) {ipc2221(I, t, 0.048):5.2f} | {ipc2152(I, t):5.2f}")
    print("internal chart's rise over the solved rise, 1 oz, at the current that solves to 10 K: alone, with plane")
    for w in (0.15, 0.25, 0.5, 1, 2.5, 5, 10):
        r = [ipc2221_rise(w, (10 / rise(w, 1, OZ, plane=p)) ** 0.5, OZ, 0.024) / 10 for p in (False, True)]
        print(f"{w:5.2f} mm: {r[0]:.1f} {r[1]:.1f}")
