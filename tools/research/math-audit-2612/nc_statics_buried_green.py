# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verification (no bug): the layered static Green's function of haslam.em.static with source and observer on
buried interfaces.

1. Stack.spectral against an independent solution (admittance recursion outward from the source, transfer through
   the slabs to the observer), every pair of interfaces and points off them, and its reciprocity.
2. smooth_green + the singular term against (a) the exact image series of a point charge in a uniform slab in air
   (sheets at 0, 0.2, 1.4, 1.6 mm of a 1.6 mm board) and (b) a brute-force Hankel quadrature of the independent
   spectral solution for stacks of unequal permittivities, at radii 0.05-30 mm.
Prints the largest relative differences (1e-15 for 1; a few 1e-4 for 2, the same on buried and surface sheets)."""
import numpy as np
from scipy.special import j0

from haslam.em.static import EPS0, Stack, smooth_green


def spectral_ref(zif, eps, k, z, zs):
    zif, reg = list(zif), [1.0] + list(eps) + [1.0]
    for zz in (zs, z):
        if not any(abs(b - zz) < 1e-15 for b in zif):
            r = int(np.searchsorted(zif, zz))
            zif.insert(r, zz)
            reg.insert(r + 1, reg[r])
    n = len(zif)
    s = min(range(n), key=lambda i: abs(zif[i] - zs))
    o = min(range(n), key=lambda i: abs(zif[i] - z))
    k = np.asarray(k, float)
    up, dn = [None] * n, [None] * n                 # admittance looking up / down from each interface
    up[n - 1] = np.full(k.shape, reg[n])
    for i in range(n - 2, -1, -1):
        e, t = reg[i + 1], np.tanh(k * (zif[i + 1] - zif[i]))
        up[i] = e * (up[i + 1] + e * t) / (e + up[i + 1] * t)
    dn[0] = np.full(k.shape, reg[0])
    for i in range(1, n):
        e, t = reg[i], np.tanh(k * (zif[i] - zif[i - 1]))
        dn[i] = e * (dn[i - 1] + e * t) / (e + dn[i - 1] * t)
    phi = 1.0 / (EPS0 * k * (up[s] + dn[s]))

    def across(d, e, y):                             # 1 / (cosh kd + (y / e) sinh kd)
        q = np.exp(-2 * k * d)
        return 2 * np.exp(-k * d) / ((1 + q) + y / e * (1 - q))
    for i in range(s, o):
        phi = phi * across(zif[i + 1] - zif[i], reg[i + 1], up[i + 1])
    for i in range(s, o, -1):
        phi = phi * across(zif[i] - zif[i - 1], reg[i], dn[i - 1])
    return phi


def g_images(t, er, z, zs, rho, M=3000):
    b, tot = (er - 1) / (er + 1), 0.0
    for m in range(-M, M + 1):
        tot = tot + b ** abs(2 * m) / np.sqrt(rho ** 2 + (z - zs - 2 * m * t) ** 2) \
            + b ** abs(2 * m - 1) / np.sqrt(rho ** 2 + (z + zs - 2 * m * t) ** 2)
    return tot / (4 * np.pi * EPS0 * er)


def g_quad(zif, eps, z, zs, rho, es):
    dz = abs(z - zs)
    dmin = min(abs(b - zs) for b in zif if abs(b - zs) > 1e-12)
    kmax = 45.0 / dmin
    dk = min(2 * np.pi / rho.max() / 400, kmax / 20000)
    ks = (np.arange(int(kmax / dk)) + 0.5) * dk
    rest = spectral_ref(zif, eps, ks, z, zs) - np.exp(-ks * dz) / (2 * EPS0 * es * ks) - (1 - 1 / es) * np.exp(-ks * 3e-3) / (2 * EPS0 * ks)
    out = np.array([np.sum(j0(r * ks) * ks * rest) * dk for r in rho]) / (2 * np.pi)
    return out + (1 - 1 / es) / (4 * np.pi * EPS0 * np.sqrt(rho ** 2 + 9e-6)) + 1 / (4 * np.pi * EPS0 * es * np.sqrt(rho ** 2 + dz ** 2))


def g_code(S, z, zs, rho):
    return smooth_green(S, z, zs, rho, rho_max=40e-3) + 1 / (4 * np.pi * EPS0 * S.eps_at(zs) * np.sqrt(rho ** 2 + (z - zs) ** 2))


if __name__ == "__main__":
    rng = np.random.default_rng(0)
    stacks = [([0, 0.2e-3, 1.4e-3, 1.6e-3], [4.5, 4.5, 4.5]), ([0, 0.2e-3, 1.4e-3, 1.6e-3], [4.4, 4.6, 3.9]),
              ([0, 0.1e-3, 0.3e-3, 1.3e-3, 1.5e-3, 1.6e-3], [3.5, 4.5, 4.2, 4.5, 3.5]), ([0, 0.05e-3, 1.0e-3], [10.0, 2.2])]
    w, wr = 0.0, 0.0
    for zif, eps in stacks:
        S = Stack(zif, eps)
        for zs in list(zif) + [0.3 * zif[0] + 0.7 * zif[1]]:
            for z in list(zif) + [zif[0] - 1e-4, zif[-1] + 2e-4, 0.5 * (zif[0] + zif[1])]:
                ks = 10 ** rng.uniform(0, 5.3, 40)
                a, b = S.spectral(ks, z, zs), spectral_ref(zif, eps, ks, z, zs)
                m = b > 1e-200
                w = max(w, float(np.max(np.abs(a[m] / b[m] - 1))))
                if z in zif and zs in zif:
                    wr = max(wr, float(np.max(np.abs(S.spectral(ks, zs, z)[m] / a[m] - 1))))
    print(f"1. spectral vs admittance recursion: {w:.1e}; reciprocity {wr:.1e}")
    rho = np.array([0.05e-3, 0.125e-3, 0.3e-3, 1e-3, 3e-3, 10e-3, 30e-3])
    zif = stacks[0][0]
    S = Stack(zif, stacks[0][1])
    for name, pairs in (("surface-surface", [(0, 0), (0, 3), (3, 3)]), ("buried-buried", [(1, 1), (1, 2), (2, 2)]), ("buried-surface", [(1, 0), (0, 1), (1, 3), (2, 0)])):
        e = max(float(np.max(np.abs(g_code(S, zif[a], zif[b], rho) / g_images(1.6e-3, 4.5, zif[a], zif[b], rho) - 1))) for a, b in pairs)
        print(f"2a. uniform slab, {name}: G vs image series {e:.1e}")
    for zif, eps in stacks[1:]:
        S = Stack(zif, eps)
        e = {}
        for a in range(len(zif)):
            for b in range(len(zif)):
                kind = "buried" if 0 < b < len(zif) - 1 else "surface"       # by the source sheet
                d = float(np.max(np.abs(g_code(S, zif[a], zif[b], rho) / g_quad(zif, eps, zif[a], zif[b], rho, S.eps_at(zif[b])) - 1)))
                e[kind] = max(e.get(kind, 0.0), d)
        print(f"2b. eps {eps}: G vs brute-force Hankel quadrature, source on a buried sheet {e['buried']:.1e}, on a surface sheet {e['surface']:.1e}")
