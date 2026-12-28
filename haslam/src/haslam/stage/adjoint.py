# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Adjoint copper sensitivity of a switching cell's hot loop (PST16 of
docs/topics/architecture/power-stage-human-parity.md): per pixel of the cell window's raster, the first-order change
of each objective when copper is added there (pixel empty) or removed (pixel copper).

    sensitivity(board_path, cell, objectives=("loss", "L_loop", "C_sw")) -> {objective: {layer: (raster, x0, y0, pitch)}}

raster[j, i] is d objective / d(copper present) of the pixel whose lower-left corner is (x0 + i pitch, y0 + j pitch)
(mm): the predicted change of toggling it is +raster where it is empty (copper added) and -raster where it has copper
(copper removed). NaN marks a pixel that cannot be toggled alone: pad and via-landing cells (terminals), thin-track
cells, and empty pixels whose neighbours belong to two nets (copper there would short them). Units: loss W, L_loop
H, R_loop ohm, C_sw F.

The window, pitch (haslam.excite.hotloop.CELL_PITCH), pads, lumped circuit and both bands are the evaluator's cell
window (haslam.excite.hotloop._solve_window), solved alone as haslam.excite.cellquote does (no truncation correction):

- R_loop = sum R |I|^2 over the copper at f_sw (skin-corrected), L_loop = I^H L I at the edge band with the caps at
  their edge model, the evaluator's rcu and lcu;
- loss = kappa R_loop + 1/2 L_loop I_pk^2 f_sw at the cell's typical operating point: loss.loop plus loss.loop_ac with
  R(f) flat at its f_sw value (kappa = I^2 D (1 - D), Parseval); the harmonics' R is taken to move with R(f_sw);
- C_sw: the switch net's Maxwell self-capacitance on the window's copper (haslam.em.static), every other net at 0 V.

Method (one forward and one adjoint solve per band). The PEEC saddle system K x = b (K = [[R + jw L_p, -D], [-D^T, 0]],
complex symmetric, x = [I; phi]) and an objective J = I^H W I (W = diag R for R_loop, L_p for L_loop, real
symmetric) give dJ = -2 Re(mu^T dK x) + I^H dW I with K mu = [W conj(I); 0] (the adjoint, solved by the same COCG
with the right-hand side as branch EMFs). conj(I) is not I up to a phase on a complex network, so the adjoint is a
second solve, not the forward solution again.

- Copper present (removal): a pixel's copper is a density rho in [0, 1] that scales the own impedance z_b = R_b + jw
  L_self,b of each bar ending in it as z_b / 2 (1/rho_a + 1/rho_b) (each end cell carries half of the bar; a thinner
  bar has both more resistance and more self-inductance); d z_b / d rho = -z_b / 2 at rho = 1, summed over those bars,
  every sublayer filament. The mutual partial inductances are geometric and unchanged. Scaling R alone (maps(...,
  self_z=False)) misses that at the edge band, where jw L >> R, a removed bar's current has to go round: on the XL4015
  window it read L_loop changes of the wrong sign.
- Copper absent (addition): the pixel's would-be full-width bars to its same-net neighbours on its layer, impedance z =
  R + jw L_self per sublayer. To first order in their admittance g = rho / z the new node floats at the g-weighted
  mean of its neighbours' driving voltages w_b = phi_nbr -+ jw (L_p I)_b, where (L_p I)_b is the existing currents'
  flux at the new bar's position (the FFT operator read on the full grid, so the induced EMF is included, not only
  the potential difference); dJ = 2 Re sum g e_b(mu) e_b(x) + the new bars' own explicit terms (sum R |I_b|^2 for R;
  2 Re(conj(I_b) (L_p I)_b) + L_self |I_b|^2 for L), e_b = w_b - mean w, I_b = g e_b. This is a local
  neighbour-conductance model: the codebase has no rank-1 (Woodbury) edit machinery in haslam.em (the edit spectrum
  of docs/topics/physics/physics-core-v2.md section 4 is a design, not code), so a pixel added where no copper of its
  net touches it reads 0 (floating copper changes R and L only at second order, through eddy currents).
- C_sw: the panel charges q (P q = v, v = 1 on the switch net) and the potentials V = P q on every cell. Removing panel
  r changes C by -q_r^2 / (P^-1)_rr exactly; with (P^-1)_rr ~ 1 / P_rr it reads -q_r^2 P_rr (an overestimate of
  the magnitude). Adding a panel of net n (potential v_n) at r changes it by (v_n - V_r)^2 / S_r, S_r the panel's
  Schur complement; with S_r ~ P_rr it reads (v_n - V_r)^2 / P_rr (an underestimate). Rank-1 estimates, no extra solve.

Limits: first order. A removal that cuts a neck is far from linear (docs/topics/physics/physics-core-v2.md section 4:
exact / first-order = 1 / (1 - lambda), infinite where the cut disconnects); the map ranks, it does not quote. Use
`toggle` (an actual re-solve with pixels toggled) to check a chosen edit.

Research code, opt-in: nothing in the default haslam flow calls it.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

import numpy as np

OBJECTIVES = ("loss", "L_loop", "R_loop", "C_sw")
ADJ_TOL = 1e-8                 # COCG relative residual of the forward and adjoint solves here (the evaluator: 1e-5);
                               # finite differences of one pixel move J by 1e-6..1e-3 of itself


# ---------------------------------------------------------------------------------------------- mesh-level core


@dataclass
class Band:
    """One frequency's forward solve on a mesh: the network, operator, system and solution."""
    f: float
    net: object
    op: object
    sys: object
    x: np.ndarray
    I: np.ndarray
    phi: np.ndarray            # (n_nodes,) node potentials (V), ground nodes 0
    R: np.ndarray              # (n_br,) branch resistances the system was built with (skin included)
    rscale: np.ndarray         # (n layers,) the skin factor applied to each layer's filaments
    seconds: float = 0.0
    iters: int = 0
    unbalanced: int = 0
    state: dict = field(default=None, repr=False)


def _balanced(net, sysm, inj, leak):
    """The injection vector on the system's free nodes, each island balanced as haslam.em.solve.potentials_many does;
    (s, n_open)."""
    bal = {}
    for t, cur in inj.items():
        c = net.comp[net.term_node[t]]
        bal[c] = bal.get(c, 0) + cur
    big = max((abs(c) for c in inj.values()), default=1.0) or 1.0
    open_ = [c for c, b in bal.items() if abs(b) > leak * big]
    inj = dict(inj)
    for c, b in bal.items():
        if c not in open_ and b != 0:
            tmax = max((t for t in inj if net.comp[net.term_node[t]] == c), key=lambda t: abs(inj[t]))
            inj[tmax] -= b
    s = np.zeros(sysm.nfree, complex)
    for t, cur in inj.items():
        k = sysm.free_idx[net.term_node[t]]
        if k >= 0:
            s[k] += cur
    return s, len(open_)


def forward(m, inj, f, rscale=None, tol=ADJ_TOL, leak=1e-3, warm=None, rfun=None):
    """Solve mesh m for terminal injections inj ({terminal: A}) at f (Hz). rscale: per mesh layer, a factor on its
    filaments' resistance (the skin correction). warm: a Band.state of an earlier solve of a near-identical mesh.
    rfun(net, R, op) -> R: a last change of the branch resistances (and of net.Lc, the bars' own inductance
    corrections): tests scale one pixel's bars with it."""
    from haslam.em import solve as ES
    t0 = time.time()
    net = ES.Network(m)
    op = ES.Operator(net)
    R0 = net.R
    k = np.ones(len(m.layers)) if rscale is None else np.asarray(rscale, float)
    R = R0.copy()
    for o in ("x", "y"):
        fl = net.fil[o]
        if len(fl["a"]):
            R[net.off[o]:net.off[o] + len(fl["a"])] *= k[net.layer_of_sub[fl["s"]]]
    if rfun is not None:
        R = rfun(net, R, op)
    net.R = R
    try:
        sysm = ES.System(op, f)
    finally:
        net.R = R0
    s, n_open = _balanced(net, sysm, inj, leak)
    X0 = sysm.warm([warm]) if warm is not None else None
    X, its = sysm.solve_many(s[:, None], tol=tol, X0=X0)
    x = X[:, 0]
    nb = net.n_br
    phi = np.zeros(net.n_nodes, complex)
    free = sysm.free_idx >= 0
    phi[free] = x[nb + sysm.free_idx[free]] / sysm.kap
    return Band(f=f, net=net, op=op, sys=sysm, x=x, I=x[:nb].copy(), phi=phi, R=R, rscale=k,
                seconds=time.time() - t0, iters=int(its[0]), unbalanced=n_open, state=sysm.state_of(x))


def value(b, kind):
    """The objective on band b: "R" sum R |I|^2 over the copper (ohm per A^2), "L" the stored inductance (H)."""
    from haslam.em.solve import stored_inductance
    nl = b.net.off["l"]
    if kind == "R":
        return float(np.sum(b.R[:nl] * np.abs(b.I[:nl]) ** 2))
    return stored_inductance(b.net, b.op, b.I)


def _W_conj(b, kind):
    """W conj(I) on the branches: the adjoint's right-hand side as branch EMFs."""
    net, I = b.net, b.I
    nl = net.off["l"]
    out = np.zeros(net.n_br, complex)
    Ic = np.conj(I)
    if kind == "R":
        out[:nl] = b.R[:nl] * Ic[:nl]
        return out
    LI = b.op.L_apply(Ic) + net.Lc_apply(Ic)
    out[:nl] = LI[:nl]
    for k, (_, _, q) in enumerate(net.lump):
        if q.zf is None:
            out[nl + k] = q.L * Ic[nl + k]
    return out


def adjoint(b, kind, tol=ADJ_TOL):
    """mu = K^-1 [W conj(I); 0] on band b: (mu_I (n_br,), mu_phi (n_nodes,))."""
    sysm, net = b.sys, b.net
    E = _W_conj(b, kind)
    X, _ = sysm.solve_many(np.zeros((sysm.nfree, 1), complex), tol=tol, E=E[:, None])
    x = X[:, 0]
    nb = net.n_br
    phi = np.zeros(net.n_nodes, complex)
    free = sysm.free_idx >= 0
    phi[free] = x[nb + sysm.free_idx[free]] / sysm.kap
    return x[:nb], phi


def _grid_flux(op, I):
    """L_p I on the full grid of every sublayer, per orientation: {o: (n subs, ny, nx) complex} (V s per A of the
    bar at that position), read also where no filament is (the flux a new bar there would link)."""
    import scipy.fft as sfft
    from haslam.em import solve as ES
    net = op.net
    out = {}
    for o, (S, slot, Kh) in op._index().items():
        f = net.fil[o]
        a0, n = net.off[o], len(f["a"])
        ny, nx = op.ny, op.nx
        Y = np.zeros((S, ny, nx), complex)
        if n and S:
            seg = I[a0:a0 + n]
            G = np.zeros((2, S, ny, nx))
            np.add.at(G[0], (slot, f["j"], f["i"]), seg.real)
            np.add.at(G[1], (slot, f["j"], f["i"]), seg.imag)
            X = sfft.fft(sfft.rfft(G, n=op.Nx, axis=-1, workers=ES.WORKERS), n=op.Ny, axis=-2, workers=ES.WORKERS)
            sh = X.shape
            Yk = ES._kmul(Kh, np.ascontiguousarray(X.reshape(2, S, -1))).reshape(sh)
            Yr = ES.irfft2_rows(Yk, op.Ny, op.Nx, ny)[..., :nx]
            Y = Yr[0] + 1j * Yr[1]
        out[o] = Y
    return out


def editable(m):
    """(L, ny, nx) bool: pixels a toggle may change alone (not a terminal's cell, a via landing, or a thin track's)."""
    ok = np.ones(m.lab.shape, bool)
    for cells in m.terminals.values():
        for c in cells:
            ok[c] = False
    for v in m.vias:
        for _, cs in m.via_landing(v):
            for c in cs:
                ok[c] = False
    for (l, o, j, i) in m.thin:
        ok[l, j, i] = False
        if o == "x" and i + 1 < m.nx:
            ok[l, j, i + 1] = False
        if o == "y" and j + 1 < m.ny:
            ok[l, j + 1, i] = False
    for l, _, ca, cb, *_ in getattr(m, "bridges", None) or []:
        for c in (ca, cb):
            ok[(l,) + tuple(c)[-2:]] = False
    return ok


_DIRS = (("x", 0, -1, +1), ("x", 0, +1, -1), ("y", -1, 0, +1), ("y", +1, 0, -1))   # (bar orientation, dj, di, sigma)


def add_net(m):
    """(L, ny, nx) int: for each empty pixel the net id its same-layer 4-neighbours share (-1: none, -2: two nets)."""
    L, ny, nx = m.lab.shape
    out = np.full(m.lab.shape, -1, np.int64)
    for _, dj, di, _ in _DIRS:
        nb = np.full(m.lab.shape, -1, np.int64)
        js, jd = (slice(0, ny - dj), slice(dj, ny)) if dj >= 0 else (slice(-dj, ny), slice(0, ny + dj))
        is_, id_ = (slice(0, nx - di), slice(di, nx)) if di >= 0 else (slice(-di, nx), slice(0, nx + di))
        nb[:, js, is_] = m.lab[:, jd, id_]
        new = (nb >= 0) & (out == -1)
        clash = (nb >= 0) & (out >= 0) & (nb != out)
        out[new] = nb[new]
        out[clash] = -2
    out[m.lab >= 0] = -1
    return out


def _self_L(op, o, s):
    """A full-width bar's own partial self-inductance on sublayer s, orientation o (H): the kernel at offset 0."""
    from haslam.em.solve import PATCH
    return float(op.centre[o][(int(s), int(s))][PATCH - 1, PATCH - 1])


def maps(b, kind, mu, ok=None, self_z=True):
    """d J / d(copper present) on every pixel of band b's mesh ((L, ny, nx), NaN where not editable): J = "R" or "L"
    (see value), mu = adjoint(b, kind). self_z: a pixel's density scales its bars' own impedance R + jw L_self (a
    thinner bar has both more resistance and more self-inductance); False scales R alone (the plain conductance
    derivative, which misses that a removed bar's current must go round at the edge band where jw L >> R)."""
    net, m = b.net, b.net.m
    L, ny, nx = m.lab.shape
    mu_I, mu_phi = mu
    I = b.I
    w = b.sys.w
    eR = 1.0 if kind == "R" else 0.0
    eL = 0.0 if kind == "R" else 1.0
    out = np.zeros(m.lab.shape)
    # copper present: each bar's impedance z_b = R_b (+ jw L_self) is z_b / 2 (1 / rho_a + 1 / rho_b): d/d rho_c of
    # -2 Re(mu^T dK x) + I^H dW I, to both of its end cells
    for o, (dj, di) in (("x", (0, 1)), ("y", (1, 0))):
        f = net.fil[o]
        n = len(f["a"])
        if not n:
            continue
        sl = slice(net.off[o], net.off[o] + n)
        Ib, mb, Rb = I[sl], mu_I[sl], b.R[sl]
        Ls = np.zeros(n)
        if self_z:
            Ls = np.array([_self_L(b.op, o, q) for q in range(len(net.subs))])[f["s"]] + net.Lc[sl]
        zb = Rb + 1j * w * Ls
        c = np.real(mb * zb * Ib) - (eR * Rb + eL * Ls) / 2 * np.abs(Ib) ** 2
        l = net.layer_of_sub[f["s"]]
        np.add.at(out, (l, f["j"], f["i"]), c)
        np.add.at(out, (l, f["j"] + dj, f["i"] + di), c)
    # copper absent: the would-be bars to same-net neighbours (module doc)
    Fx = _grid_flux(b.op, I)
    Fm = _grid_flux(b.op, mu_I)
    an = add_net(m)
    for l in range(L):
        empty = an[l] >= 0
        if not empty.any():
            continue
        jj, ii = np.nonzero(empty)
        net_id = an[l][jj, ii]
        subs = net.sub_of[l]
        terms = []          # per (direction, sublayer): (valid, g, R, L_self, w_x, w_mu, sigma, F_x)
        for o, dj, di, sg in _DIRS:
            jn, in_ = jj + dj, ii + di
            inside = (jn >= 0) & (jn < ny) & (in_ >= 0) & (in_ < nx)
            jn_c, in_c = np.clip(jn, 0, ny - 1), np.clip(in_, 0, nx - 1)
            valid = inside & (m.lab[l, jn_c, in_c] == net_id) & (net.node[l, jn_c, in_c] >= 0)
            nd = np.where(valid, net.node[l, jn_c, in_c], 0)
            # the bar's index is its lower cell: the neighbour for sigma = +1, the new pixel for sigma = -1
            ja, ia = (jn_c, in_c) if sg > 0 else (jj, ii)
            for s_ in subs:
                Rs = b.rscale[l] / (m.sigma * net.subs[s_][1])         # a full-width bar's resistance
                Ls = _self_L(b.op, o, s_) if self_z else 0.0
                F_x = Fx[o][s_, ja, ia]
                F_m = Fm[o][s_, ja, ia]
                wx = b.phi[nd] - sg * 1j * w * F_x
                wm = mu_phi[nd] - sg * 1j * w * F_m
                terms.append((valid, 1.0 / (Rs + 1j * w * Ls), Rs, Ls, wx, wm, sg, F_x))
        G = sum(np.where(t[0], t[1], 0.0) for t in terms)
        has = np.abs(G) > 0
        Gs = np.where(has, G, 1.0)
        wbar_x = sum(np.where(t[0], t[1] * t[4], 0) for t in terms) / Gs
        wbar_m = sum(np.where(t[0], t[1] * t[5], 0) for t in terms) / Gs
        d = np.zeros(len(jj))
        for v, g, Rs, Ls, wx, wm, sg, F_x in terms:
            ex, em = wx - wbar_x, wm - wbar_m
            Ib = g * ex                                                # the new bar's current, neighbour to pixel
            t = 2 * np.real(g * em * ex)
            if kind == "R":
                t = t + Rs * np.abs(Ib) ** 2
            else:
                t = t + 2 * np.real(np.conj(sg * Ib) * F_x) + Ls * np.abs(Ib) ** 2
            d += np.where(v, t, 0.0)
        out[l, jj, ii] = np.where(has, d, 0.0)
    if ok is None:
        ok = editable(m)
    out[~ok] = np.nan
    out[(m.lab < 0) & (an == -2)] = np.nan
    return out


# ---------------------------------------------------------------------------------------------- electrostatic C_sw


@dataclass
class Static:
    es: object
    idx: tuple
    t0: np.ndarray
    sw: int
    q: np.ndarray
    C: float
    Pd: np.ndarray            # (L,) a panel's own potential coefficient per layer (V / C)
    seconds: float = 0.0


def static_solve(m, stack, zs, sw_net, es=None, tol=1e-9, q0=None):
    """C_sw on mesh m: the switch net at 1 V, every other copper at 0 V."""
    from haslam.em.static import Electrostatic
    t = time.time()
    es = es or Electrostatic(m, stack, zs)
    idx = np.nonzero(m.lab >= 0)
    t0 = np.array([es._t00(l) for l in range(es.L)])
    sw = m.nets.index(sw_net)
    v = (m.lab[idx] == sw).astype(float)
    q, _ = es._cg(v, idx, t0, tol, 4000, q0=q0)
    Pd = np.zeros(es.L)
    jc, ic = m.ny // 2, m.nx // 2
    for l in range(es.L):
        Q = np.zeros(m.lab.shape)
        Q[l, jc, ic] = 1.0
        Pd[l] = es.apply(Q)[l, jc, ic] - es.t_own[l, jc, ic]            # a full cell's, whatever sits there
    return Static(es=es, idx=idx, t0=t0, sw=sw, q=q, C=float(q[m.lab[idx] == sw].sum()), Pd=Pd,
                  seconds=time.time() - t)


def static_map(m, st, ok=None):
    """d C_sw / d(copper present) per pixel (rank-1 estimates, module doc), NaN where not editable."""
    Q = np.zeros(m.lab.shape)
    Q[st.idx] = st.q
    V = st.es.apply(Q)
    Pd = st.Pd[:, None, None]
    out = np.where(m.lab >= 0, Q ** 2 * Pd, 0.0)
    an = add_net(m)
    vn = np.where(an == st.sw, 1.0, 0.0)
    out = np.where(an >= 0, (vn - V) ** 2 / Pd, out)
    if ok is None:
        ok = editable(m)
    out[~ok] = np.nan
    out[(m.lab < 0) & (an == -2)] = np.nan
    return out


# ---------------------------------------------------------------------------------------------- the board's cell window


@dataclass
class Window:
    """A cell's window as the evaluator solves it, with the bands, injections and operating point."""
    path: str
    source: str
    bm: object
    m: object
    win: tuple
    pitch: float
    f_fund: float
    f_edge: float
    inj: dict                  # {f: {terminal: A}}
    lumped: dict               # {f: [Lumped]}
    rscale: dict               # {f: per-layer skin factor}
    op_point: dict             # I_A, I_pk_A, D, f_sw_Hz, t_i_s
    kappa: float               # loss_R = kappa R_loop (W / ohm)
    kL: float                  # loss_L = kL L_loop (W / H)
    sw_net: str = None
    stack: tuple = None
    setup_s: float = 0.0


def window(board_path, cell=None, intent=None, pitch=None, nsub=2, skin=True, log=print):
    """The cell's window (haslam.excite.cellquote's setup, at the evaluator's CELL_PITCH by default). cell: a brief
    structure id or a source name (cell:<id>); None: the board's first cell."""
    from haslam.board import pinfacts as PF
    from haslam.board.kicad_file import load
    from haslam.circuit import brief as B
    from haslam.em.kicad import BoardMesh, canonical_order
    from haslam.em.skin import correction
    from haslam.excite import hotloop as HL
    from haslam.excite import models as M
    from haslam.excite import observe as O
    from haslam.excite import sources as S
    from haslam.excite.beliefs import corners
    from haslam.excite.capacitive import stack_of
    from haslam.excite.circuit import lump_into
    from haslam.excite.evaluate import _turnoff_currents, assume_stackup, board_window, coarsen_pitch, ledger_for
    from haslam.intent.facts import name_parts
    from haslam.route.critical_recheck import fills_of
    t0 = time.time()
    pitch = pitch or HL.CELL_PITCH
    b = load(board_path)
    canonical_order(b)
    PF.apply(b, (intent or {}).get("pins"))
    name_parts(b, intent or {})
    b.stackup, _, _ = assume_stackup(b)
    brief = B.build(b)
    bd = M.build(b, brief, intent)
    srcs = S.add_all(bd, brief, intent=intent)
    cells = [s for s in srcs if s.kind == "cell"]
    if cell is not None:
        cells = [s for s in cells if s.name == cell or s.meta.get("cell") == cell]
    if not cells:
        raise ValueError(f"no switching cell {cell!r} on {board_path}")
    s = cells[0]
    obs = O.observers(bd, brief, srcs)
    P, _ = ledger_for(bd, brief, srcs, intent)
    O.rate_overshoot(obs, P)
    o = next((x for x in obs if x.kind == "overshoot" and x.meta.get("source") == s.name), None)
    if o is None:
        raise ValueError(f"{s.name}: no overshoot observer")
    fills = fills_of(board_path)
    bw = board_window(b)
    n_cu = len(b.stackup.gaps) + 1
    bm0 = BoardMesh(board_path, bw, 1.0, nsub=1, b=b, fills=fills)
    f_fund = P[s.name]["f_sw"].typ
    f_edge = O.gentle_f(s)
    f_edge = max(f_edge, 2 * f_fund) if f_fund >= f_edge else f_edge
    box = HL._pad_box(bm0, HL.window_pads(bd, s, o, [f_fund, f_edge], edge=f_edge))
    gaps = list(b.stackup.gaps or [1.5])
    margin = max(HL.MARGIN_MM, HL.MARGIN_H * max(gaps[0], gaps[-1]))
    win = (max(bw[0], box[0] - margin), max(bw[1], box[1] - margin),
           min(bw[2], box[2] + margin), min(bw[3], box[3] + margin))
    pc, _ = coarsen_pitch(win, pitch, n_cu, HL.MAX_CELLS)
    bm = BoardMesh(board_path, win, pc, nsub=nsub, b=b, fills=fills)
    freqs = [f_fund, f_edge]
    bde = HL._edge_bd(bd)
    bdf = {f_fund: bd, f_edge: bde}
    sols = {f: bdf[f].circuit.solve(f, [s])[s.name] for f in freqs}
    pats = {f: O.pattern(bdf[f], o, f, active=True) for f in freqs}
    pads = set()
    for f in freqs:
        pads |= {p for p, j in sols[f]["Ja"].items() if abs(j) > 1e-9} | {p for p, j in pats[f].items() if abs(j) > 1e-9}
    pads |= {p for e in bd.circuit.elems if e.pa and e.pb for p in (e.pa, e.pb)}
    for p in sorted(pads):
        try:
            bm.pad(p)
        except (KeyError, ValueError):
            pass

    def tpad(t):
        if t not in bm.m.terminals:
            raise KeyError(t)
        return t
    base = list(bm.m.lumped)
    lumped = {}
    for f in freqs:
        bm.m.lumped = list(base)
        lump_into(bdf[f].circuit, tpad, lambda a, c_, zf, nm: bm.m.part(a, c_, name=nm, zf=zf))
        lumped[f] = list(bm.m.lumped)
    inj = {f: {p: j for p, j in sols[f]["Ja"].items() if p in bm.m.terminals and abs(j) > 1e-12} for f in freqs}
    rscale = {f: (np.array([correction(f, l.t * 1e-3, nsub) for l in bm.m.layers]) if skin
                  else np.ones(len(bm.m.layers))) for f in freqs}
    typ = {k[1]: v for k, v in corners(P[s.name].values(), n=1)[0].items()}
    cps = {s.name: [dict(((P[s.name]["I"].subject if "I" in P[s.name] else s.name, k), v) for k, v in typ.items())]}
    try:
        _turnoff_currents(bd, brief, [s], P, cps, {s.name: {"fund": f_fund}})
        typ = {k[1]: v for k, v in cps[s.name][0].items()}
    except Exception as e:                 # no inductor in the circuit: the peak is the mean current
        log(f"adjoint: turn-off current not computed ({e}); I_pk = I")
    I_A = float(typ.get("I_A", 0.0))
    D = min(max(float(typ.get("D", 0.5)), 0.0), 1.0)
    f_sw = float(typ.get("f_sw_Hz", f_fund))
    I_pk = float(typ.get("I_pk_A", I_A))
    st = next((x for x in brief.get("structures") or [] if x.get("id") == s.meta.get("cell")), {})
    sw = st.get("sw")
    stack = stack_of(bm, b.stackup)
    w = Window(path=str(board_path), source=s.name, bm=bm, m=bm.m, win=win, pitch=pc, f_fund=f_fund, f_edge=f_edge,
               inj=inj, lumped=lumped, rscale=rscale,
               op_point=dict(I_A=I_A, I_pk_A=I_pk, D=D, f_sw_Hz=f_sw, t_i_s=float(typ.get("t_i_s", 0.0))),
               kappa=I_A ** 2 * D * (1 - D), kL=0.5 * I_pk ** 2 * f_sw,
               sw_net=sw if sw in bm.m.nets else None, stack=stack, setup_s=time.time() - t0)
    log(f"adjoint: {s.name} window {win[2] - win[0]:.1f} x {win[3] - win[1]:.1f} mm at {pc:g} mm "
        f"({bm.m.nx} x {bm.m.ny} x {len(bm.m.layers)}), f_sw {f_fund / 1e6:.3g} MHz, edge {f_edge / 1e6:.3g} MHz, "
        f"I {I_A:.3g} A (pk {I_pk:.3g}), D {D:.2f}, SW {sw}; setup {w.setup_s:.0f}s")
    return w


def solve_window(w, which=("R", "L"), tol=ADJ_TOL, warm=None):
    """Forward solves of the window: {"R": Band at f_sw, "L": Band at the edge band}. warm: {kind: state}."""
    out = {}
    for kind in which:
        f = w.f_fund if kind == "R" else w.f_edge
        w.m.lumped = list(w.lumped[f])
        out[kind] = forward(w.m, w.inj[f], f, rscale=w.rscale[f], tol=tol, warm=(warm or {}).get(kind))
        if out[kind].unbalanced:
            raise ValueError(f"{w.source}: the loop is open in its window at {f / 1e6:.3g} MHz")
    return out


def values(w, bands, static=None):
    """The objectives' values on solved bands: {R_loop, L_loop, loss, C_sw}."""
    R = value(bands["R"], "R") if "R" in bands else None
    L = value(bands["L"], "L") if "L" in bands else None
    out = dict(R_loop=R, L_loop=L)
    if R is not None and L is not None:
        out["loss"] = w.kappa * R + w.kL * L
    if static is not None:
        out["C_sw"] = static.C
    return out


def analyse(w, objectives=("loss", "L_loop", "C_sw"), tol=ADJ_TOL, log=print):
    """Forward and adjoint solves and the maps: dict(maps {objective: (L, ny, nx)}, values, bands, static, timing)."""
    need_R = any(o in ("loss", "R_loop") for o in objectives)
    need_L = any(o in ("loss", "L_loop") for o in objectives)
    kinds = [k for k, n in (("R", need_R), ("L", need_L)) if n]
    t = time.time()
    bands = solve_window(w, kinds, tol=tol)
    t_fwd = time.time() - t
    ok = editable(w.m)
    raw, t_adj = {}, {}
    for k in kinds:
        t1 = time.time()
        w.m.lumped = list(w.lumped[bands[k].f])
        mu = adjoint(bands[k], k, tol=tol)
        raw[k] = maps(bands[k], k, mu, ok)
        t_adj[k] = time.time() - t1
    static = None
    out = {}
    if "C_sw" in objectives:
        if w.sw_net is None:
            log(f"adjoint: {w.source}: no switch net copper in the window: C_sw not computed")
        else:
            static = static_solve(w.m, w.stack[0], w.stack[1], w.sw_net)
            out["C_sw"] = static_map(w.m, static, ok)
    if "R_loop" in objectives:
        out["R_loop"] = raw["R"]
    if "L_loop" in objectives:
        out["L_loop"] = raw["L"]
    if "loss" in objectives:
        out["loss"] = w.kappa * raw["R"] + w.kL * raw["L"]
    vals = values(w, bands, static)
    timing = dict(forward_s=round(t_fwd, 2), adjoint_s={k: round(v, 2) for k, v in t_adj.items()},
                  static_s=round(static.seconds, 2) if static else None,
                  forward_per_band_s={k: round(b.seconds, 2) for k, b in bands.items()})
    log(f"adjoint: {w.source}: " + ", ".join(f"{k} {v:.4g}" for k, v in vals.items() if v is not None)
        + f"; {timing}")
    return dict(maps=out, values=vals, bands=bands, static=static, timing=timing)


def as_layers(w, maps_):
    """{objective: {layer name: (raster (ny, nx), x0, y0, pitch)}} from analyse's maps."""
    m = w.m
    return {k: {lay.name: (v[l], m.x0, m.y0, m.pitch) for l, lay in enumerate(m.layers)} for k, v in maps_.items()}


def sensitivity(board_path, cell, objectives=("loss", "L_loop", "C_sw"), intent=None, pitch=None, log=print):
    """d objective / d(copper present) per pixel of the cell window: {objective: {layer: (raster, x0, y0, pitch)}}
    (module doc; objectives from OBJECTIVES)."""
    bad = [o for o in objectives if o not in OBJECTIVES]
    if bad:
        raise ValueError(f"objectives {bad}: one of {OBJECTIVES}")
    w = window(board_path, cell, intent=intent, pitch=pitch, log=log)
    return as_layers(w, analyse(w, objectives, log=log)["maps"])


# ---------------------------------------------------------------------------------------------- checking an edit


def toggle(w, pixels, base=None, objectives=("loss", "L_loop", "R_loop", "C_sw"), tol=ADJ_TOL):
    """The objectives re-solved with `pixels` [(layer, j, i)] toggled (copper removed where there is some, added as
    its neighbours' net where empty). base: analyse()'s result (its states warm-start the solves). The mesh is
    restored afterwards. Returns values() of the toggled window."""
    m = w.m
    lab0, cov0 = m.lab.copy(), m.cov.copy()
    an = add_net(m)
    try:
        for c in pixels:
            if m.lab[c] >= 0:
                m.lab[c], m.cov[c] = -1, 0.0
            elif an[c] >= 0:
                m.lab[c], m.cov[c] = an[c], 1.0
        kinds = [k for k, n in (("R", any(o in ("loss", "R_loop") for o in objectives)),
                                ("L", any(o in ("loss", "L_loop") for o in objectives))) if n]
        warm = {k: base["bands"][k].state for k in kinds} if base else None
        bands = solve_window(w, kinds, tol=tol, warm=warm)
        static = None
        if "C_sw" in objectives and w.sw_net is not None:
            es = base["static"].es if base and base.get("static") else None
            static = static_solve(m, w.stack[0], w.stack[1], w.sw_net, es=es)
        return values(w, bands, static)
    finally:
        m.lab[...] = lab0
        m.cov[...] = cov0


# ---------------------------------------------------------------------------------------------- a picture


def write_png(path, rgb):
    """rgb (h, w, 3) uint8 as a PNG (no imaging library needed)."""
    import struct
    import zlib
    h, wd, _ = rgb.shape
    raw = b"".join(b"\x00" + rgb[r].tobytes() for r in range(h))

    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", wd, h, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")
    with open(path, "wb") as fh:
        fh.write(png)


def render(maps_by_obj, lab, path, scale=2, q=0.99):
    """One row per layer, one column per objective: blue where toggling the pixel lowers the objective, red where
    it raises it (square-root scale, clipped at the q quantile of |change| per objective), copper slightly darker, NaN
    (pads, vias: not editable) black. Columns in OBJECTIVES order (loss, L_loop, R_loop, C_sw), rows the layers top
    first, KiCad's orientation (y down). maps_by_obj: {objective: (L, ny, nx) d/d presence}; lab: the mesh's labels."""
    objs = sorted(maps_by_obj, key=lambda k: OBJECTIVES.index(k) if k in OBJECTIVES else len(OBJECTIVES))
    L, ny, nx = lab.shape
    gap = 4
    H, W_ = L * ny * scale + (L - 1) * gap, len(objs) * nx * scale + (len(objs) - 1) * gap
    img = np.full((H, W_, 3), 255, np.uint8)
    for c, k in enumerate(objs):
        d = np.where(lab >= 0, -maps_by_obj[k], maps_by_obj[k])        # predicted change of toggling
        a = np.abs(d[np.isfinite(d)])
        top = np.quantile(a, q) if a.size and np.any(a > 0) else 1.0
        top = top or 1.0
        for l in range(L):
            x = np.clip(np.nan_to_num(d[l], nan=0.0) / top, -1, 1)
            t = np.sqrt(np.abs(x))
            r = np.where(x > 0, 255, 255 * (1 - t))
            g = 255 * (1 - t)
            bl = np.where(x < 0, 255, 255 * (1 - t))
            tile = np.stack([r, g, bl], -1)
            cu = lab[l] >= 0
            tile[cu] = tile[cu] * 0.8                                       # copper slightly darker
            tile[~np.isfinite(d[l])] = 0
            tile = np.repeat(np.repeat(tile, scale, 0), scale, 1).astype(np.uint8)
            y0, x0 = l * (ny * scale + gap), c * (nx * scale + gap)
            img[y0:y0 + ny * scale, x0:x0 + nx * scale] = tile
    write_png(path, img)
    return path
