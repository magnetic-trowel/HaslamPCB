# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Capacitive router prices (stage E3 of docs/topics/architecture/physics-frequency-coverage.md): the
electric field of every fast-swinging net prices the high-impedance copper beside it, and by
reciprocity each victim's field prices the swinging net's copper.

Harm. A victim observer k (haslam.excite.observe: feedback, analog, crystal, reset ...) reads net n; an
aggressor net a (a commutation cell's switch node, a clock: haslam.excite.capacitive.aggressors) swings
V in an edge t_v. Capacitive coupling is voltage-forced: the swing drives i = C_m V / t_v into n for
the edge's duration. To the edge the victim node is a resistance R (the circuit's driving-point
impedance at low frequency: a feedback divider's R_top || R_bot) in parallel with C_node, the
circuit's capacitance at the edge band (pin, capacitors) plus the net's own copper capacitance (its
Maxwell diagonal from the static solve). A ramp into that node peaks at the end of the edge:

    v_k = C_m (V / t_v) R (1 - exp(-t_v / (R C_node)))

the divider C_m V / C_node when the edge is fast against R C_node (a feedback node: 29 kOhm and 6 pF,
170 ns, against 0.2-8 ns edges), C_m R dV/dt when it is slow. So u = v_k / bound = g C_m, with g at
every corner of the ledger (V, and t_v = C_sw V / I for a cell: haslam.excite.params; a clock's edge).
Each (k, a) pair adds phi(u) to the router's per-corner totals, and its weight is the robust
objective's derivative per farad, W = mean over the objective's corners of phi'(u) g.

Why not the evaluator's linear circuit: there a cell is a current source with its rectifier
conducting, so the switch node moves by the hot loop's I Z (its ring), not by the commutation swing
V; on the boost board 18 fF give u = 1.0 there against 2.6 here. Both are linear in C_m, so the price
fields below serve either; only the weight differs.

Price fields. With a at 1 V and every other conductor at 0 V (haslam.em.static), phi_a is the potential
on every cell of every layer. A short piece of net n's conductor placed at x, held at 0 V there,
takes the charge -C' phi_a(x) per length, C' its capacitance per length to everything else, so the
mutual capacitance grows by

    dC_m = C'(x; w, layer) phi_a(x) dl                      (first order in the piece)

and by Green's reciprocity a piece of a's copper at x adds C' phi_n(x) dl, phi_n with n at 1 V. A hop
of net X costs, per mm, C' Phi_X with Phi_X the sum over X's pairs of W phi_(the other net):
non-negative, additive along the path, added to the A* self term. C' is a closed form over the
cell's nearest copper above and below (microstrip, Hammerstad-Jensen, with its effective
permittivity; capacitances to both sides add (between two planes, as the two halves of a stripline)) and beside it on the layer (coplanar, one side), at the
width the static raster carries (a chain one pitch wide below three pitches, haslam.em.mesh): the solve
that refreshes the prices sees that width.

Pours. A hop the router lays over another net's pour (it is refilled afterwards) takes over the
cells it covers: in the other net's drive their potential stays 0 V, so their charge -Q_other simply
changes owner (exact on the raster), and the refill clears the zone's clearance around the hop, whose
charge the hop and the pour's new edge share (half each, an estimate). Over a pour a hop pays W
(-Q_other / p^2) (w + clearance) per mm: a switch node cut through the plane under a feedback divider
is priced, though the plane's cells hold no potential. KiCad's refill also drops slivers and isolated
islands, which this does not foresee.

Limits of first order: the hop's copper is not in the field it is priced on. A piece beside its own
net's earlier copper is over-priced (that copper already took part of the charge: 1.04-1.12 against
a fresh solve at 1 mm), a free track end under-priced (its fringe: 0.83 end-on). After each hop of an
aggressor or a victim net, its copper is painted into the static raster and that net's own field
re-solved (conjugate gradients from its previous charges), so the next hop sees the copper; the other
fields miss the new copper's screening (second order) until the router's refresh re-meshes and
re-solves every field. The victim's own copper also raises C_node, which lowers u: the harm counts
it, the prices do not (a negative price per length would reward wandering).
"""
from __future__ import annotations

import copy
import math
import time

import numpy as np

from haslam import materials as MAT
from haslam.excite.harm import phi

C0 = 299792458.0
EPS0 = MAT.EPS0_F_M
F_LO = 1e3              # Hz: the victim node's resistance is its impedance's real part here
H_NONE = 1.6            # mm: the plane height assumed where a cell has no copper above or below
# coplanar copper at edge gap g beside a strip over a plane at h adds CO_A exp(-CO_B g / h) of the strip's
# microstrip C' (one side; sides add): fitted to raster solves (haslam.em.static) of 0.25 and 0.5 mm strips at
# h = 0.2 and 1.51 mm beside a 5 mm coplanar ground, g / h 0.17-1.3, within 0.04 C_ms of each solve
CO_A, CO_B = 0.25, 3.0
CLEAR = 0.2             # mm: the clearance a refill opens around a track when no rule says (KiCad's default)
RIDES = ("C", "crystal", "short")   # circuit parts across which two nets move together at an edge (CapPrices.tied)


def _ports(o, ground):
    """(inject a, inject b, pad a, pad b, read hi, read lo) of observer o: where the edge's displacement current enters
    the victim's net (from a into b) and across which nodes the victim reads it. A victim pin is its own port (its
    driving point). An IC's supply observer reads its die node against its internal ground, but the current enters
    the rail's copper: it is injected from the circuit's ground into the rail net and read at the die (a transfer
    impedance: the rail's decoupling, the package and the die capacitance between). A module's supply observer sits
    on the rail itself (its driving point)."""
    if getattr(o, "kind", None) == "supply":
        rail = o.meta.get("rail")
        if rail and o.a != rail:
            return ground, rail, None, None, o.a, o.b
        return o.b, o.a, o.pb, o.pa, o.a, o.b
    return o.a, o.b, o.pa, o.pb, o.b, o.a


def victim_node(circuit, o, t_e):
    """(R ohm, C F, L H) of victim observer o's node as the edge's displacement current sees it, from the circuit:
    Z(f) = V_read / I_injected (_ports). R the real part of Z at F_LO. At the edge band f_e = 1 / (2 pi t_e) the node
    is either capacitive (Im(1 / Z) > 0: C = Im(1 / Z) / w, L = 0; a pin's input capacitance, a divider) or inductive
    (C = inf, L = Im(Z) / w: a decoupled rail, whose capacitors are past self-resonance there, and R is then Re Z(f_e),
    their ESR and the copper the circuit holds). C comes from the admittance, not the series reading -1 / (w X), which
    is C (1 + 1 / (w R C)^2), far too large wherever w R C is not >> 1."""
    ia, ib, pa, pb, hi, lo = _ports(o, circuit.ground)
    s = circuit.src(f"cap:{o.name}", ia, ib, pa, pb, kind="adjoint")
    circuit.sources.remove(s)

    def z(f):
        V = circuit.solve(f, [s])[s.name]["V"]
        return complex(V.get(hi, 0) - V.get(lo, 0))
    R = max(z(F_LO).real, 0.0)
    fe = 1 / (2 * math.pi * t_e)
    ze = z(fe)
    b = (1 / ze).imag if ze != 0 else 0.0
    if b > 0:
        return R, b / (2 * math.pi * fe), 0.0
    return max(ze.real, 0.0), math.inf, max(ze.imag, 0.0) / (2 * math.pi * fe)


def victim_rc(circuit, o, t_e):
    """(R ohm, C F) of victim_node (C inf where the node is inductive at the edge band)."""
    return victim_node(circuit, o, t_e)[:2]


def swing(v, V0):
    """(V, t_v) of an aggressor at one corner's values v: a cell's bus and voltage edge, else its meta
    voltage V0 and its edge t_i. V is the swing's magnitude: a negative bus's edge moves |V| volts (dV/dt couples
    through C_m whatever the rail's sign)."""
    return abs(float(v.get("V_V") or V0)), float(v.get("t_v_s") or v.get("t_i_s") or 1e-9)


def slew(v, C_layout=0.0):
    """d2v/dt2 of a switch node at one corner's values v (V/s^2): its dv/dt ramps as the switch's current does, at
    dI/dt over the node's whole capacitance, (I_pk / t_i) / (C_sw + C_layout) (C_sw the devices' C_oss and
    junctions, the corner's C_sw_F; C_layout the node's copper). None where the corner has no I, t_i or C_sw (a
    generic aggressor). Every displacement current C dv/dt off the node rises at C d2v/dt2, whatever t_v the corner
    pairs it with: a share C / (C_sw + C_layout) of the switch's own di/dt."""
    I, ti, C = v.get("I_pk_A", v.get("I_A")), v.get("t_i_s"), v.get("C_sw_F")
    if not I or not ti or not C or ti <= 0 or C + C_layout <= 0:
        return None
    return abs(float(I)) / float(ti) / (float(C) + float(C_layout))


def edge_gain(V, t_v, R, C, L=0.0, ddv=None):
    """Peak victim volts per farad of C_m for a swing V in t_v: the displacement current C_m V / t_v for the edge's
    duration into the victim node (victim_node). A node R || C: v = C_m (V / t_v) R (1 - exp(-t_v / (R C))) (the
    ramp's response at the end of the edge). An inductive node R + L (C inf): v = C_m ((V / t_v) R + L d2v/dt2), its
    resistive drop plus L di/dt, the current rising at C_m d2v/dt2 (slew: the switch's di/dt shared over the node's
    capacitance); without ddv (a generic aggressor) the current rises within the edge, d2v/dt2 = V / t_v^2."""
    if t_v <= 0:
        return 0.0
    if math.isfinite(C) and C > 0:
        return V / t_v * R * -math.expm1(-t_v / (R * C)) if R > 0 else 0.0
    if L > 0 or R > 0:
        return V / t_v * R + L * (ddv if ddv is not None else V / t_v / t_v)
    return 0.0


def rx_gain(f_rx, t_v, tau):
    """What of the victim's spike passes its receiver (haslam.excite.receivers): the spike lasts the edge plus the
    node's own decay R C_node, through the receiver's single pole at f_rx (None: all of it)."""
    if not f_rx:
        return 1.0
    return -math.expm1(-2 * math.pi * f_rx * (t_v + (tau if math.isfinite(tau) else 0.0)))


def strip_C_per_mm(w, h, er, surface):
    """C' (F/mm) of a zero-thickness strip of width w at height h (mm) over a plane: c^-2 eps_eff / L'
    with the air inductance of haslam.em.pnr (Hammerstad-Jensen) and eps_eff of the microstrip (surface)
    or of the filled dielectric (buried)."""
    from .pnr import strip_L_per_mm
    w, h = np.maximum(w, 1e-3), np.maximum(h, 1e-3)
    ee = (er + 1) / 2 + (er - 1) / 2 / np.sqrt(1 + 12 * h / w) if surface else er
    return ee / (C0 ** 2 * strip_L_per_mm(w, h, t=1e-6) * 1e6)


def stripline_half_C_per_mm(w, h, er):
    """C' (F/mm) of a zero-thickness strip to one of two planes it lies between, h (mm) away: half the symmetric
    stripline of plane spacing 2 h (Cohn: 4 eps K(k') / K(k), k = sech(pi w / 4 h)). The two sides' halves add to
    the offset stripline: exact when centred, 2 % low at 1:3. A whole microstrip per side, which this replaces,
    counted each fringe field twice: 1.3-1.7x."""
    from scipy.special import ellipk
    k = np.clip(1 / np.cosh(np.pi * np.maximum(w, 1e-3) / (4 * np.maximum(h, 1e-3))), 1e-150, 1 - 1e-12)
    return 2 * EPS0 * er * ellipk(1 - k * k) / ellipk(k * k) * 1e-3


def coplanar_C_per_mm(w, g, er, surface):
    """C' (F/mm) of a strip of width w to coplanar copper at gap g on one side: 2 eps0 eps K(k) / K(k'),
    k = w / (w + 2 g), eps the mean of the two half spaces at a surface."""
    from scipy.special import ellipk
    k = np.clip(w / (w + 2 * np.maximum(g, 1e-3)), 1e-6, 1 - 1e-9)
    ee = (er + 1) / 2 if surface else er
    return 2 * EPS0 * ee * ellipk(k * k) / ellipk(1 - k * k) * 1e-3


_KAPPA = {}


def raster_kappa(wq, h, er, pitch, surface):
    """The static raster's C' of a strip (width wq, at h over a plane, mm) over the closed form's: the
    raster's charge is uniform per cell where the true one crowds to the edges, so it is low by up to a
    quarter where w ~ h (two lengths' difference cancels the ends). Cached per geometry."""
    key = (round(wq, 4), round(h, 3), round(er, 3), round(pitch, 4), surface)
    if key not in _KAPPA:
        from .mesh import Layer, Mesh
        from .static import Electrostatic, Stack
        gw = math.ceil(max(8 * h, 4.0) / pitch) * pitch
        q = []
        for length in (8.0, 16.0):
            m = Mesh.over(0, -gw, length + 2, gw, pitch, [Layer("T", h, MAT.CU_1OZ_MM, 1), Layer("G", 0, MAT.CU_1OZ_MM, 1)])
            m.rect(1, "GND", 0, -gw, length + 2, gw)
            m.rect(0, "S", 1, 0, 1 + length, wq)
            st = Stack([0.0, h * 1e-3], [er]) if surface else Stack([0.0, h * 1e-3, 2 * h * 1e-3], [er, er])
            C, _ = Electrostatic(m, st, [h * 1e-3, 0.0]).capacitance(["S"])
            q.append(C["S"]["S"])
        _KAPPA[key] = float((q[1] - q[0]) / 8.0 / strip_C_per_mm(wq, h, er, surface))
    return _KAPPA[key]


class Fields:
    """One state of the capacitive fields: the static raster's labels, each driven net's cell charges and
    potentials, its Maxwell column, the pairs' C_m, harms per corner and weights, the hop prices."""

    def __init__(self, mesh, lab=None, nets=None):
        self.mesh = mesh
        self.lab = mesh.lab.copy() if lab is None else lab
        self.nets = list(mesh.nets) if nets is None else nets
        self.layers, self.pitch, self.x0, self.y0 = mesh.layers, mesh.pitch, mesh.x0, mesh.y0
        self.Q, self.pot, self.col = {}, {}, {}
        self.Cm, self.Cself, self.g, self.u, self.W = {}, {}, {}, {}, {}
        self.Phi, self._cp = {}, {}
        self.its, self.stale = [], set()

    def cell(self, x, y):
        return int(math.floor((y - self.y0) / self.pitch)), int(math.floor((x - self.x0) / self.pitch))


class CapPrices:
    """The capacitive pairs of a board and their prices for haslam.em.pnr.PhysRouter (`cap`); the field
    state lives in the router's `capf` (a new Fields per solve or hop, so its candidates can restore it)."""

    def __init__(self, bd, brief, srcs, obs, cval, log=print, tol=1e-6, kinds=("victim",), near=None):
        """kinds: the observer kinds that are victims (victim pins; with "supply" also every IC's and module's supply
        observer, whose rail the edge reaches through C_m). near: {aggressor net: set of nets} to pair only those (the
        nets a coupling solve found above haslam.excite.capacitive.MIN_C), None for every net."""
        from haslam.excite.capacitive import aggressors
        self.log, self.tol, self.cval = log, tol, cval
        agg = aggressors(bd, brief, srcs)
        src_of = {}
        for s in srcs:
            n = s.meta.get("sw") if s.kind == "cell" else s.meta.get("net") if s.kind == "clock" else None
            if n in agg:
                src_of.setdefault(n, s)
        # a victim net that rides the aggressor's edge through one part (a bootstrap capacitor, a crystal's two pins, a
        # short) is left out: the two nets move together, no voltage across C_m. A part that does not carry the edge
        # across (an inductor to the output, a switch to the input) leaves the coupling the layout's to price
        tied = {frozenset((e.a, e.b)) for e in bd.circuit.elems if e.kind in RIDES}
        self.pairs = []
        rc = {}
        for o in obs:
            if o.kind not in kinds or not o.bound:
                continue
            n = o.meta.get("net") if o.kind == "victim" else o.meta.get("rail")
            if not n:
                continue
            for a, s in src_of.items():
                if a == n or frozenset((a, n)) in tied or (near is not None and n not in near.get(a, ())):
                    continue
                V0 = float(s.meta["V"])          # every source's swing (haslam.excite.sources, from the brief)
                t_e = float(np.median([swing(v, V0)[1] for v in cval[s.name]]))
                key = (o.name, round(t_e, 15))
                if key not in rc:
                    rc[key] = victim_node(bd.circuit, o, t_e)
                R, C, L = rc[key]
                rx = o.meta.get("rx")
                B, f_rx = rx.at(s.name) if rx is not None else (o.bound, None)
                self.pairs.append(dict(obs=o.name, src=s.name, a=a, n=n, bound=float(B), f_rx=f_rx, R=R, Cc=C, L=L,
                                       V0=V0, kind=o.kind))
                log(f"cap: pair {o.name} <- {a} ({s.name}): victim node R {R / 1e3:.3g} kOhm, "
                    + (f"circuit C {C * 1e12:.3g} pF" if math.isfinite(C) else f"inductive, L {L * 1e9:.3g} nH")
                    + f" at the {t_e * 1e9:.2g} ns edge, bound {float(B) * 1e3:.3g} mV")
        self.nets = sorted({p["a"] for p in self.pairs} | {p["n"] for p in self.pairs})
        self._es, self.pours, self._layer_names, self.zone_clear = None, set(), [], {}
        self.clearance = lambda net, layer: CLEAR        # (net, layer name) -> mm; haslam.em.pnr sets the rules'


    @classmethod
    def bare(cls, pairs, cval, es, layer_names, tol=1e-6):
        """Prices of given pairs on a given static operator, without a board (tests and checks)."""
        self = cls.__new__(cls)
        self.log, self.tol, self.cval, self.pairs = (lambda s: None), tol, cval, pairs
        self.nets = sorted({p["a"] for p in pairs} | {p["n"] for p in pairs})
        self._es, self.pours, self._layer_names, self.zone_clear = (None, es), set(), list(layer_names), {}
        self.clearance = lambda net, layer: CLEAR
        return self

    # ------------------------------------------------------------------ solves
    def _operator(self, bm, b):
        from haslam.excite.capacitive import stack_of
        from .static import Electrostatic
        m = bm.m
        st, zs = stack_of(bm, b.stackup)
        key = (m.nx, m.ny, m.pitch, tuple(zs), tuple(st.z), tuple(st.eps))
        if self._es is None or self._es[0] != key:
            t0 = time.time()
            self._es = (key, Electrostatic(m, st, zs))
            self.log(f"cap: static kernels {m.nx}x{m.ny}x{len(m.layers)} in {time.time() - t0:.1f}s")
        es = self._es[1]
        es.m = m
        return es

    def solve(self, bm, b, prev=None):
        """Every field on the router's mesh as it stands (a refresh)."""
        if not self.pairs:
            return None
        self.pours = {z.net for z in b.zones if z.net}
        self._layer_names = [l.name for l in bm.m.layers]
        self.zone_clear = {}
        for z in b.zones:
            for l in z.layers if z.net else ():
                if l in self._layer_names:
                    L = self._layer_names.index(l)
                    self.zone_clear[L] = max(self.zone_clear.get(L, 0.0), float(z.clearance or 0.0))
        es = self._operator(bm, b)
        m = bm.m
        F = Fields(m)
        self._drive(es, F, [n for n in self.nets if n in F.nets], prev)
        self._pairs(F)
        if prev is not None and prev.Cm:
            self.log("cap: refresh: C_m " + ", ".join(f"{k[1][:20]}~{k[2][:20]} {prev.Cm.get(k, 0) * 1e15:.2f} -> "
                                                      f"{v * 1e15:.2f} fF" for k, v in F.Cm.items()))
        return F

    def _drive(self, es, F, nets, prev=None):
        """Charges, potentials and Maxwell columns of `nets` at 1 V in turn on F's raster (in place);
        conjugate gradients start from prev's charges where it has them."""
        t0 = time.time()
        lab = F.lab
        idx = np.nonzero(lab >= 0)
        t00 = np.array([es._t00(l) for l in range(es.L)])
        for n in nets:
            k = F.nets.index(n)
            v = (lab[idx] == k).astype(float)
            if not v.any():
                continue
            q0 = prev.Q[n][idx] if prev is not None and n in prev.Q and prev.Q[n].shape == lab.shape else None
            q, its = es._cg(v, idx, t00, self.tol, 2000, q0=q0)
            Q = np.zeros(lab.shape)
            Q[idx] = q
            F.Q[n], F.pot[n] = Q, np.clip(es.apply(Q), 0.0, 1.0)
            F.col[n] = np.bincount(lab[idx], weights=q, minlength=len(F.nets))
            F.its.append(its)
        F.seconds = time.time() - t0

    def _pairs(self, F):
        """C_m of every pair (the mean of both columns, Maxwell's matrix being symmetric; only the fresh
        one's where the other predates new copper), each victim's own capacitance, and u per corner."""
        for n in self.nets:
            if n in F.col:
                F.Cself[n] = float(F.col[n][F.nets.index(n)])
        for p in self.pairs:
            a, n = p["a"], p["n"]
            if a not in F.col or n not in F.col:
                continue
            key = (p["obs"], a, n)
            cols = [-F.col[x][F.nets.index(y)] for x, y in ((a, n), (n, a)) if x not in F.stale] or \
                [-F.col[a][F.nets.index(n)], -F.col[n][F.nets.index(a)]]
            F.Cm[key] = max(float(np.mean(cols)), 0.0)
            Cn = p["Cc"] + F.Cself[n]
            L = p.get("L", 0.0)
            tau = p["R"] * Cn if math.isfinite(Cn) else (L / p["R"] if p["R"] > 0 else 0.0)
            Ca = F.Cself.get(a, float(F.col[a][F.nets.index(a)]))
            F.g[key] = np.array([edge_gain(*swing(v, p["V0"]), p["R"], Cn, L, slew(v, Ca)) * rx_gain(p.get("f_rx"), swing(v, p["V0"])[1], tau)
                                 / p["bound"] for v in self.cval[p["src"]]])
            F.u[key] = F.g[key] * F.Cm[key]

    # ------------------------------------------------------------------ objective
    def corner_phi(self, F):
        """Per corner, the sum of phi(u) over the pairs (joins the router's totals)."""
        if F is None or not F.u:
            return 0.0
        return np.sum([[phi(x) for x in us] for us in F.u.values()], axis=0)

    def set_weights(self, F, idx, phi_prime):
        """W per pair: the robust objective's derivative per farad over its corners idx; then the hop price
        fields Phi_X (per farad of C' per mm: harm per mm once multiplied by C')."""
        if F is None:
            return
        for key, us in F.u.items():
            g = F.g[key]
            F.W[key] = float(np.mean([phi_prime(us[c]) * g[c] for c in idx]))
        self._phi_fields(F)

    def _phi_fields(self, F):
        """Phi_X: sum over X's pairs of W phi_other (on empty cells); Sig_X: of W times the charge density
        -Q_other / p^2 that other nets' copper carries with the other net at 1 V (on that copper: a hop
        painted over a pour takes over its cells' charge, exactly, with the potentials unchanged)."""
        F.Phi, F.Sig = {}, {}
        p2 = F.pitch ** 2
        for (o, a, n), W in F.W.items():
            for X, other in ((a, n), (n, a)):
                if other not in F.pot:
                    continue
                F.Phi[X] = F.Phi.get(X, 0.0) + W * F.pot[other]
                foreign = (F.lab >= 0) & (F.lab != F.nets.index(a)) & (F.lab != F.nets.index(n))
                F.Sig[X] = F.Sig.get(X, 0.0) + W * np.where(foreign, np.maximum(-F.Q[other], 0.0), 0.0) / p2

    def report(self, F):
        if F is None:
            return ""
        return "; ".join(f"{o} <- {a}: C_m {F.Cm[(o, a, n)] * 1e15:.2f} fF, C_node {(self._pair(o, a)['Cc'] + F.Cself[n]) * 1e12:.2f} pF, "
                         f"u typ {F.u[(o, a, n)][0]:.3g} max {F.u[(o, a, n)].max():.3g}, W {F.W.get((o, a, n), 0) * 1e-15:.3g}/fF"
                         for (o, a, n) in F.Cm)

    def _pair(self, o, a):
        return next(p for p in self.pairs if p["obs"] == o and p["a"] == a)

    # ------------------------------------------------------------------ prices
    @staticmethod
    def wq(w, pitch):
        """The width the static raster carries for a track of width w."""
        return pitch if w < 3 * pitch else w

    def cprime(self, F, L, w, net):
        """C' (F/mm) of a track of net `net`, width w, on every cell of layer L of F's raster."""
        key = (L, round(w, 4), net)
        if key in F._cp:
            return F._cp[key]
        from scipy import ndimage
        from . import t1 as T1
        m = F.mesh
        es = self._es[1]
        wq = self.wq(w, F.pitch)
        own = F.nets.index(net) if net in F.nets else -2
        mm = copy.copy(m)
        mm.lab = F.lab
        up, dn, _, _, _, _ = T1.references(mm, L, None)
        zL = es.z[L]
        nl = len(F.layers)
        surface = L in (0, nl - 1)
        C = np.zeros((m.ny, m.nx))
        hs, ers = [], []
        for ref in (up, dn):
            # heights between the solver's sheets (the dielectric gaps, copper thickness folded out)
            er, h = np.ones((m.ny, m.nx)), np.full((m.ny, m.nx), np.inf)
            for k in np.unique(ref[ref >= 0]):
                er[ref == k] = self._eps_between(es.stack, zL, es.z[int(k)])
                h[ref == k] = abs(es.z[int(k)] - zL) * 1e3
            hs.append(h)
            ers.append(er)
        both = np.isfinite(hs[0]) & np.isfinite(hs[1])       # between two planes: half a stripline to each
        for h, er in zip(hs, ers):
            hh = np.where(np.isfinite(h), h, 1.0)
            C += np.where(both, stripline_half_C_per_mm(wq, hh, er),
                          np.where(np.isfinite(h), strip_C_per_mm(wq, hh, er, surface), 0.0))
        hmin = np.minimum(*hs)
        if np.isfinite(hmin).any():
            h0 = float(np.median(hmin[np.isfinite(hmin)]))
            C *= raster_kappa(wq, h0, float(np.mean(es.stack.eps)), F.pitch, surface)
        other = (F.lab[L] >= 0) & (F.lab[L] != own)
        g = ndimage.distance_transform_edt(~other) * F.pitch - wq / 2 if other.any() else np.full((m.ny, m.nx), np.inf)
        g = np.maximum(g, 0.05)
        er0 = float(np.mean(es.stack.eps))
        plane = np.isfinite(hmin)
        # beside a plane, coplanar copper takes part of the field the plane would: the raster's strip
        # beside a wide coplanar conductor adds C_ms CO_A exp(-CO_B g / h) (the fit of CO_A, CO_B)
        C = np.where(plane, C * (1 + CO_A * np.exp(-CO_B * g / np.where(plane, hmin, 1.0))), C)
        # no plane: the nearest coplanar copper, else a plane at H_NONE
        lone = ~plane
        if lone.any():
            C[lone] = np.where(np.isfinite(g[lone]), coplanar_C_per_mm(wq, np.where(np.isfinite(g[lone]), g[lone], 1.0), er0, surface),
                               strip_C_per_mm(wq, H_NONE, er0, surface))
        F._cp[key] = C
        return C

    @staticmethod
    def _eps_between(stack, z1, z2):
        """Thickness-weighted permittivity of the dielectric between heights z1 and z2 (m)."""
        lo, hi = min(z1, z2), max(z1, z2)
        if hi - lo < 1e-12:
            return float(np.mean(stack.eps))
        zz, e = stack.z, stack.eps
        tot = sum(max(0.0, min(hi, zz[i + 1]) - max(lo, zz[i])) * e[i] for i in range(len(e)))
        return float(tot / (hi - lo)) if tot > 0 else 1.0

    def clear(self, net, L):
        """Clearance (mm) a refill opens around a track of `net` on layer index L: the rules' for the net,
        or the pours' own on that layer where larger."""
        try:
            c = float(self.clearance(net, self._layer_names[L]) or CLEAR)
        except Exception:                     # noqa: BLE001 - no rules: the default netclass
            c = CLEAR
        return max(c, self.zone_clear.get(L, 0.0))

    def cost(self, F, net, w, L, sel):
        """Harm per mm of a hop of `net` (width w) on layer L, at the routing grid's cells `sel`, or None:
        C' Phi on empty cells; over a pour, the charge density of its cells times the track's raster width
        plus the clearance (the refill's void, each side's band shared between the track and the pour)."""
        if F is None or net not in F.Phi:
            return None
        return (self.cprime(F, L, w, net) * F.Phi[net][L] + (self.wq(w, F.pitch) + self.clear(net, L)) * F.Sig[net][L])[sel]

    def predict(self, F, net, new, band, w):
        """{pair: predicted dC_m (F)} of new copper of `net` (mask (L, ny, nx) of the cells it paints; band:
        the pour cells its refill clears) from F's fields: C' phi_other p over its empty cells, the charge
        -Q_other of the pour cells it takes, half that of the band; the raster's own quadrature of the
        path integral the search pays (which differs by the cells a pad's edge cuts and by a diagonal's
        staircase)."""
        out = {}
        empty = F.lab < 0
        for (o, a, n) in F.Cm:
            other = n if net == a else a if net == n else None
            if other is None or other not in F.pot:
                continue
            d = 0.0
            for L in range(len(F.layers)):
                e = new[L] & empty[L]
                if e.any():
                    # C' is per length of the whole track: a track painted wq / pitch cells across holds it once,
                    # not once per raster row (a 1 mm hop at pitch 0.25 was predicted 3.9x its re-solved change)
                    d += float((self.cprime(F, L, w, net)[e] * F.pot[other][L][e]).sum()) * F.pitch * F.pitch / self.wq(w, F.pitch)
            q = np.maximum(-F.Q[other], 0.0)
            d += float(q[new & ~empty].sum()) + 0.5 * float(q[band].sum())
            out[(o, a, n)] = d
        return out

    def after_hop(self, F, net, segs, vias, w, via_d, layer_names):
        """A committed hop of `net`: (new Fields with its copper painted and its own field re-solved,
        {pair: (predicted, actual) dC_m}); F itself when the hop's net has no pair."""
        if F is None or net not in self.nets:
            return F, {}
        from shapely.geometry import LineString, Point
        m = F.mesh
        mm = copy.copy(m)
        mm.lab, mm.cov, mm.thin, mm.nets = F.lab.copy(), m.cov.copy(), {}, list(F.nets)
        for l, p0, p1 in segs:
            if l not in layer_names:
                continue
            L = layer_names.index(l)
            if w < 3 * F.pitch:
                # paint_line never takes a cell another net owns: over a pour the hop painted nothing, so the
                # fields the next hops are priced on did not hold it. The pour gives way to the track (the refill)
                pid = [mm.nets.index(x) for x in self.pours if x in mm.nets and x != net]
                was = mm.lab[L].copy()
                mm.lab[L][np.isin(was, pid)] = -1
                mm.paint_line(L, net, [p0, p1], w)
                back = (mm.lab[L] < 0) & np.isin(was, pid)
                mm.lab[L][back] = was[back]
            else:
                mm.paint(L, net, geom=LineString([p0, p1]).buffer(w / 2, quad_segs=8))
        for (x, y) in vias:
            j, i = mm.cell(x, y)
            for L in range(len(F.layers)):
                mm.paint(L, net, geom=Point(x, y).buffer(via_d / 2, quad_segs=8))
                if 0 <= j < mm.ny and 0 <= i < mm.nx:
                    mm.lab[L, j, i] = mm.net_id(net)
        k = mm.nets.index(net)
        new = (mm.lab == k) & (F.lab != (F.nets.index(net) if net in F.nets else -2))
        # the refill: pour copper of other nets within the clearance of the new copper is cleared (a cell
        # stays while a quarter of it is outside the void, as the raster keeps it)
        from scipy import ndimage
        band = np.zeros(new.shape, bool)
        pour = np.isin(mm.lab, [mm.nets.index(x) for x in self.pours if x in mm.nets and x != net])
        for L in range(len(F.layers)):
            if new[L].any():
                d = ndimage.distance_transform_edt(~new[L]) * F.pitch
                band[L] = pour[L] & (d < min(w, F.pitch) / 2 + self.clear(net, L) - 0.25 * F.pitch)
        mm.lab[band] = -1
        pred = self.predict(F, net, new, band, w)
        G = Fields(mm, mm.lab, mm.nets)
        G.Q, G.pot, G.col = dict(F.Q), dict(F.pot), dict(F.col)
        # only the hop net's field is re-solved: it is the one the hop changes at first order (its partners'
        # copper is priced by it). The others keep their fields, which miss the new copper's screening
        # (second order) until the refresh, and their columns are not read for the pairs it touches.
        G.stale = (F.stale | set(self.nets)) - {net}
        self._drive(self._es[1], G, [net] if net in G.nets else [], prev=F)
        self._pairs(G)
        G.W = dict(F.W)
        self._phi_fields(G)
        out = {k: (pred.get(k, 0.0), G.Cm[k] - F.Cm.get(k, 0.0)) for k in G.Cm if k in pred}
        return G, out

    def hop(self, R, net, rt):
        """haslam.em.pnr's hook after a committed physics hop: the fields with its copper, the predicted
        against the solved change of each of its pairs' C_m logged, the predicted harm added to the
        router's running prediction. Returns the new Fields."""
        F = R.capf
        if F is None or net not in self.nets:
            return F
        D = R.sp.via_size(net)[0] if rt.vias else 0.6
        G, ch = self.after_hop(F, net, rt.segs, rt.vias, rt.width, D, R.layer_names)
        for key, (p, x) in ch.items():
            R._pred = (R._pred or 0.0) + F.W.get(key, 0.0) * p
            R.log(f"cap:   hop {net}: C_m {key[0]} <- {key[1]} {F.Cm[key] * 1e15:.2f} -> {G.Cm[key] * 1e15:.2f} fF: "
                  f"change predicted {p * 1e15:+.3f}, solved {x * 1e15:+.3f} fF; u typ {F.u[key][0]:.3g} -> {G.u[key][0]:.3g} "
                  f"(CG {G.its}, {G.seconds:.1f}s)")
        return G
