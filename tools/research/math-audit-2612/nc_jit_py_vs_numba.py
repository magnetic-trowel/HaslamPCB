# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verification (no bug): every kernel of haslam/physics/_kernels.py run as plain Python (jit.PY) and compiled by
numba (jit.nb()) on the same inputs: random, grid-aligned (parts on a 0.5 mm grid at 0/90/180/270 degrees, so
branch thresholds are hit exactly), coincident points, zero lengths, widths and areas, holes in the plane rasters,
points off the raster, and extreme magnitudes (0, 1e-300 .. 1e300, inf, nan).

Prints per kernel: calls, largest relative difference where both return, calls above 1e-12, calls where one raises
and the other returns (with examples), calls where both raise. Expected: differences <= 4e-15 on valid input
(patches_cm_* up to 2e-12 where 1/r - 1/sqrt(r^2 + 4 h^2) cancels); one-sided exceptions only on invalid input:
math-domain errors (log of 0, a negative base to a real power, exp overflow) raise in Python and give nan/inf in
numba; a division by a numpy 0.0 gives nan/inf with a warning in Python and raises ZeroDivisionError in numba
(patches of zero total area; coincident terminals with width 0 and clearance 0); lookup of a non-finite
coordinate raises in Python and reads as off-raster in numba. Needs numba. Takes about two minutes."""
import itertools
import math
import sys
import numpy as np
from haslam.physics import jit
PY, NB = jit.PY, jit.nb()
INF = math.inf
rng = np.random.default_rng(int(sys.argv[1]) if len(sys.argv) > 1 else 1)

def call(f, args):
    try:
        with np.errstate(all='ignore'):
            return ('ok', f(*args))
    except Exception as e:
        return ('exc', type(e).__name__)

def flat(v):
    if isinstance(v, tuple):
        return [float(x) for x in v]
    return [float(v)] if not isinstance(v, complex) else [math.nan]

stats = {}
def cmp(name, args, tol=1e-12):
    a = call(getattr(PY, name), args); b = call(getattr(NB, name), args)
    st = stats.setdefault(name, dict(n=0, maxrel=0.0, mism=[], exc=[]))
    st['n'] += 1
    if a[0] != b[0] or (a[0] == 'exc' and a[1] != b[1]):
        if len(st['exc']) < 4: st['exc'].append((args if len(str(args)) < 300 else '...', a, b))
        st['nexc'] = st.get('nexc', 0) + 1
        return
    if a[0] == 'exc': 
        st['bothexc'] = st.get('bothexc', 0) + 1
        return
    fa, fb = flat(a[1]), flat(b[1])
    for x, y in zip(fa, fb):
        if (math.isnan(x) and math.isnan(y)) or x == y: continue
        rel = abs(x - y) / max(abs(x), abs(y), 1e-300)
        if not math.isfinite(rel): rel = INF
        st['maxrel'] = max(st['maxrel'], rel)
        if rel > tol:
            st['nm'] = st.get('nm', 0) + 1
            if len(st['mism']) < 4: st['mism'].append((args if len(str(args)) < 300 else '...', x, y))

E = [0.0, -0.0, 1e-300, 1e-12, 1e-9, 1e-6, 1e-3, 0.1, 0.15, 0.2, 0.3, 0.5, 1.0, 1.6, 2.0, 3.75, 10.0, 1e3, 1e6, 1e12, 1e300, INF, -1.0, -1e-9, math.nan]
def pick(k): return [float(rng.choice(E)) if rng.random() < 0.5 else float(10 ** rng.uniform(-6, 4)) * (1 if rng.random() < .85 else -1) for _ in range(k)]
scal = dict(z0_air=2, deff=2, m_self=2, G=2, m_par=4, xlogx=1, collinear=3, strip_self=3, ties=4, via_return=3, lnspan=2, gmd_lin=3,
            med5=5, cext=2, k0=1, k1=1, dip_field=12, eps_eff=3, cself=3, window=3, box_gap=8)
for name, k in scal.items():
    for vals in itertools.product(E, repeat=k) if k <= 2 else ():
        cmp(name, tuple(vals))
    for _ in range(4000):
        cmp(name, tuple(pick(k)))
    # benign ranges
    for _ in range(4000):
        cmp(name, tuple(float(10 ** rng.uniform(-3, 2)) for _ in range(k)))
# pair_mut
for _ in range(20000):
    grid = rng.random() < 0.5
    pts = (rng.integers(-8, 9, 8) * 0.5 if grid else rng.uniform(-5, 5, 8)).astype(float)
    dz = float(rng.choice([0.0, 0.2, 1.6])); zi = float(rng.choice([INF, 0.0, 0.2, 0.4, 3.2]))
    args = (*pts, dz, zi, bool(rng.integers(0, 2)), 0.3, float(rng.choice([0.05, 0.1])), float(rng.choice([0.05, 0.4])),
            float(rng.choice([0.0, 0.5])), float(rng.choice([-1.0, 1.6])))
    cmp('pair_mut', args)
# seg_mut
g3t, g3w, g6t, g6w = jit.GAUSS
for _ in range(20000):
    grid = rng.random() < 0.5
    pts = (rng.integers(-4, 5, 12) * 0.5 if grid else rng.uniform(-5, 5, 12)).astype(float)
    cmp('seg_mut', (*pts, 0.09, 6, g6t, g6w))
    cmp('seg_mut', (*pts, 0.0, 3, g3t, g3w))

def call2(f, args):
    args = tuple(a.copy() if isinstance(a, np.ndarray) else a for a in args)
    try:
        with np.errstate(all='ignore'):
            r = f(*args)
        return ('ok', r, args)
    except Exception as e:
        return ('exc', type(e).__name__, args)
def flat2(v):
    if v is None: return []
    if isinstance(v, tuple): return [float(x) for x in v]
    return [float(v)]
def cmp2(name, args, outs=(), tol=1e-12):
    a = call2(getattr(PY, name), args); b = call2(getattr(NB, name), args)
    st = stats.setdefault(name, dict(n=0, maxrel=0.0, mism=[], exc=[]))
    st['n'] += 1
    if a[0] != b[0] or (a[0] == 'exc' and a[1] != b[1]):
        st['nexc'] = st.get('nexc', 0) + 1
        if len(st['exc']) < 3: st['exc'].append((a[:2], b[:2], args))
        return None
    if a[0] == 'exc':
        st['bothexc'] = st.get('bothexc', 0) + 1; st['lastexc'] = a[1]; return None
    fa, fb = flat2(a[1]), flat2(b[1])
    for o in outs:
        fa += list(np.ravel(a[2][o]).astype(float)); fb += list(np.ravel(b[2][o]).astype(float))
    for x, y in zip(fa, fb):
        if (math.isnan(x) and math.isnan(y)) or x == y: continue
        rel = abs(x - y) / max(abs(x), abs(y), 1e-300)
        if not math.isfinite(rel): rel = INF
        st['maxrel'] = max(st['maxrel'], rel)
        if rel > tol:
            st['nm'] = st.get('nm', 0) + 1
            if len(st['mism']) < 3: st['mism'].append((x, y, args))
    return a[1]

def raster(kind):
    H = np.full((41, 41), float(rng.choice([0.0, 0.1, 0.2, 0.8, 1.4, INF])))
    if kind > 0:
        m = rng.random((41, 41)) < 0.3
        H[m] = INF
    if kind > 1:
        H[rng.random((41, 41)) < 0.3] = float(rng.choice([0.1, 0.4]))
    return H
def loop_args(n):
    mode = rng.integers(0, 3)
    npart = int(rng.integers(1, 4))
    if mode == 0:
        X = rng.uniform(-10, 10, npart); Y = rng.uniform(-10, 10, npart); a = rng.uniform(0, 2 * math.pi, npart)
        C, S = np.cos(a), np.sin(a)
        tlx = rng.uniform(-3, 3, n); tly = rng.uniform(-3, 3, n)
    else:
        X = rng.integers(-20, 21, npart) * 0.5; Y = rng.integers(-20, 21, npart) * 0.5
        q = rng.integers(0, 4, npart)
        C = np.array([1.0, 0.0, -1.0, 0.0])[q]; S = np.array([0.0, 1.0, 0.0, -1.0])[q]
        tlx = rng.integers(-4, 5, n) * (0.5 if mode == 1 else 0.0); tly = rng.integers(-4, 5, n) * (0.5 if mode == 1 else 0.0)
    G = rng.choice([-1.0, 1.0], npart)
    ti = rng.integers(0, npart, n).astype(np.int64)
    isbody = np.array([ti[k] == ti[(k + 1) % n] for k in range(n)]) if rng.random() < .8 else rng.random(n) < 0.3
    w = rng.choice([0.0, 0.15, 0.3, 2.0], n) if rng.random() < 0.5 else rng.uniform(0.15, 2.0, n)
    zb = np.where(isbody, rng.choice([0.0, 0.1, 1.0], n), 0.0)
    bodyd = np.where(isbody, rng.choice([0.0, 0.5, 3.0], n), 0.0)
    Hf, Hb = raster(rng.integers(0, 3)), raster(rng.integers(0, 3))
    Nf = rng.integers(-1, 3, (41, 41)).astype(np.int32); Nb = rng.integers(-1, 3, (41, 41)).astype(np.int32)
    gmask = rng.random(3) < 0.5
    gnd = int(rng.integers(-1, n))
    detour = float(rng.choice([0.0, 0.125]))
    res = float(rng.choice([1.0, 0.5]))
    return (X, Y, C, S, G, ti, tlx, tly, isbody, w, zb, bodyd, n, gnd, 0.3, float(rng.choice([0.0, 0.15])), detour, 1.6, 0.15, Hf, Hb, Nf, Nb,
            gmask, -20.0 * res, -20.0 * res, res, np.zeros(n), np.zeros(n), np.zeros(n), np.zeros(n))
neg = 0; nonfin = 0
for _ in range(2000):
    n = int(rng.integers(1, 8))
    args = loop_args(n)
    r = cmp2('loop_core', args)
    if r is not None:
        if not math.isfinite(r): nonfin += 1
        elif r < 0: neg += 1
    X, Y, C, S, G, ti, tlx, tly, isbody = args[:9]
    px, py = args[27].copy(), args[28].copy()
    for k in range(n):
        i = ti[k]; ly = tly[k] * G[i]
        px[k] = X[i] + tlx[k] * C[i] + ly * S[i]; py[k] = Y[i] - tlx[k] * S[i] + ly * C[i]
    cmp2('side_vias', (G, ti, isbody, px, py, n, 1.6, 0.15))
    cmp2('hop_h', (args[19], args[24], args[25], args[26], px[0], py[0], px[-1], py[-1]))
    cmp2('hop_on_ground', (args[21], args[23], args[24], args[25], args[26], px[0], py[0], px[-1], py[-1]))
    cmp2('h_at', (args[19], args[24], args[25], args[26], float(rng.uniform(-25, 25)), float(rng.uniform(-25, 25))))
    cmp2('lookup', (args[19], args[24], args[25], args[26], float(rng.choice([-20.5, -21.5, -20.49999, 20.5, 20.49, -1e300, 1e300, INF, 0.5, 1.5])), 0.0))
    cmp2('mst_len', (X, Y, C, S, G, ti, tlx, tly, np.zeros(n), np.zeros(n), np.zeros(n), np.zeros(n, np.bool_)))
print('loop_core nonfinite', nonfin, 'negative', neg)
# loop mutual
for _ in range(2000):
    mode = rng.integers(0, 3)
    ka, kv = int(rng.integers(1, 7)), int(rng.integers(1, 7))
    if mode == 0:
        PA = rng.uniform(-5, 5, (ka, 2)); PV = rng.uniform(-5, 5, (kv, 2)) + rng.uniform(-20, 20, 2)
    elif mode == 1:
        PA = rng.integers(-6, 7, (ka, 2)) * 0.5; PV = rng.integers(-6, 7, (kv, 2)) * 0.5 + rng.integers(-3, 4, 2) * 2.0
    else:
        PA = rng.integers(-1, 2, (ka, 2)) * 1.0; PV = PA[:kv].copy() if kv <= ka else rng.integers(-1, 2, (kv, 2)) * 1.0
    ca, cv = bool(rng.integers(0, 2)), bool(rng.integers(0, 2))
    h = float(rng.choice([0.0, 0.1, 0.4, 1.6, INF]))
    za, zv = float(rng.choice([0.0, 0.2, 1.6, 2.6])), float(rng.choice([0.0, 0.2, 1.6]))
    sc = [np.zeros((512, 3)) for _ in range(4)]
    cmp2('loop_mutual_core', (PA, ca, za, PV, cv, zv, h, *jit.GAUSS, *sc))
    cmp2('shape_geo', (PA, ca))
    cmp2('ind_one', (PA, ca, za, PV, cv, zv, h, int(rng.integers(0, 2)), float(rng.choice([0.0, 1.0])), 15.0, 30.0, *jit.GAUSS, *sc))
    o0, o1 = np.zeros((64, 3)), np.zeros((64, 3))
    cmp2('path_segments', (PA, ca, za, bool(rng.integers(0, 2)), o0, o1, int(rng.integers(0, 3))), outs=(4, 5))
    na, nv = int(rng.integers(0, 5)), int(rng.integers(0, 5))
    A0, A1, V0, V1 = (rng.integers(-3, 4, (5, 3)) * 0.5 for _ in range(4))
    cmp2('segs_mutual', (A0, A1, na, V0, V1, nv, float(rng.choice([0.0, 0.09])), *jit.GAUSS))
    # patches
    na, nv = int(rng.integers(1, 6)), int(rng.integers(1, 6))
    if mode == 0:
        XA, YA, AA = rng.uniform(-3, 3, na), rng.uniform(-3, 3, na), rng.uniform(0.01, 2, na)
        XV, YV, AV = rng.uniform(-3, 30, nv), rng.uniform(-3, 3, nv), rng.uniform(0.01, 2, nv)
    else:
        XA, YA, AA = rng.integers(-3, 4, na) * 1.0, rng.integers(-3, 4, na) * 1.0, rng.choice([0.0, 1e-6, 0.25, 1.0, 100.0], na)
        XV, YV, AV = rng.integers(-3, 4, nv) * 1.0, rng.integers(-3, 4, nv) * 1.0, rng.choice([0.0, 1e-6, 0.25, 1.0, 100.0], nv)
    hh = float(rng.choice([0.05, 0.2, 1.6, 1e-9, 100.0]))
    cmp2('patches_cm_core', (XA, YA, AA, XV, YV, AV, hh, 4.3, 8.854e-3))
    CA, CV = rng.uniform(0, 1, na), rng.uniform(0, 1, nv)
    cmp2('patches_cm_pre', (XA, YA, AA, CA, XV, YV, AV, CV, hh, 8.854e-3))
    cmp2('patches_near_pre', (XA, YA, AA, CA, XV, YV, AV, CV, hh, 8.854e-3))
    cmp2('cap_one', (XA, YA, AA, CA, XV, YV, AV, CV, hh, 4.3, int(rng.integers(0, 2)), float(rng.choice([0.0, 3.3])), float(rng.choice([0.0, 50.0])), 15.0, 30.0))
    cmp2('xy_box', (XA, YA))
    # thermal
    nt = int(rng.integers(0, 6))
    T = rng.uniform(0, 100, nt); A = rng.choice([1e-9, 1.0, 10.0, 40.0], nt); Cf = rng.uniform(0, 2, nt)
    cmp2('phi_sum', (T, float(rng.choice([0.0, 25.0, 1e3])), A, Cf, float(rng.choice([0.0, 4.0])), float(rng.choice([1.0, 10.0]))))
    ms = np.arange(-1.0, 2.0) if rng.random() < .7 else np.arange(-3.0, 4.0)
    box = np.array([0.0, 0.0, 50.0, 30.0])
    Xp, Yp = rng.uniform(0, 50, 6), rng.uniform(0, 30, 6)
    if mode: Xp, Yp = np.round(Xp), np.round(Yp)
    idx = rng.integers(0, 6, 4).astype(np.int64)
    a_, lam = float(rng.choice([0.0, 1e-9, 0.5, 5.0])), float(rng.choice([0.1, 5.0, 40.0, 1e4]))
    cmp2('fin_col_xy', (Xp, Yp, idx, float(Xp[0]), float(Yp[0]), box, ms, a_, lam, np.zeros(4)), outs=(9,))
    cmp2('fin_row_xy', (Xp, Yp, idx, float(Xp[1]), float(Yp[1]), box, ms, np.full(4, a_), lam, np.zeros(4)), outs=(9,))
    IX, IY = np.zeros(6), np.zeros(6)
    PY.img_axis(float(Xp[0]), 0.0, 50.0, ms, IX) if len(ms) == 3 else None
    cmp2('fin_sum', (float(Xp[2]), float(Yp[2]), Xp, Yp, a_, lam))
for name, st in stats.items():
    print(name, st['n'], 'maxrel', st['maxrel'], 'nm', st.get('nm', 0), 'excdiff', st.get('nexc', 0), 'bothexc', st.get('bothexc', 0), st.get('lastexc', ''))
    for m in st['mism']: print('   MISM', str(m[:2]))
    for m in st['exc']: print('   EXC', str(m[:2]))
