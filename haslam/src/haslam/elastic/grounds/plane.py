# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Plane layer with priced cuts (SPEC `plane[=K][:hop=H][:iso=1][:merge=M][:relief=1][:ret=R][:top=keep|drop]`).

How a careful engineer lays out a 2-layer board: parts and nearly all routing on the parts' side (the routing
layer); the other side is the ground plane. A signal dips onto the plane only to hop over something, briefly, and
not under the return path of something fast or heavy.

Plane layer   grounds.plane_layer (the outer layer opposite most surface-mount pads); ground net grounds.ground_net.
              The plane is the net's pour on that layer as the board draws it (a partial pour stays partial). With
              no pour there, the whole outline is poured (a zone written by io.write).
Cut price     another net's band pays (K - 1) extra per mm inside the plane (`ground_field`), HOP per via
              (`ground_via_cost`; a hop is two vias), and the drawer's hop search K per mm (`ground_draw_cost`).
              Measured (2 seeds x 3 boards, older planner): K 3 -> 30 cuts the plane cut length 1.0-1.7x and the
              longest slot ~2.5x; signal opens moved within seed noise.
Stubs         a ground pad off the plane that no part-attached via serves gets a stub to a via in the plane
              (`ground_served`: never 'served' by a routing-layer pour alone).
Spokes        through ground pads keep their four thermal spokes on the plane clear of other nets (`ground_keep`,
              rebuilt every plan as the parts move).
Top pour      'keep' (default): the routing-layer ground pour is connected solid (pour_rules and the written zone,
              `ground_post_write`), so its pads need no spokes and cannot starve; 'drop': removed.
Price phys     `plane=phys` (the 'auto' default): the price of a cut is what it does, in physics only (`_Phys`, below).
Options (opt-in; none of them helped clearly in the measured arms):
  iso=1       cuts that leave a fill piece holding ground off the main plane are searched again (`ground_dirty`) and
              their place priced ISO_PEN per mm (decays 0.8 per plan); with plane=phys always on and hard (below);

Physics price (plane=phys). Every number is a physical constant, a property of the board (stackup height h, copper,
rules), of the circuit (nets, widths, currents, edges, the place terms' structures and budgets) or a cited closed
form; the priors it falls back on are named in `_Phys`.

  Currency.  The planner's unit stays one mm of the band being searched. ONE conversion turns a physical spend into
             mm: a spend of loop inductance dL on net n is worth W_n dL mm, with
                 W_n = 1 / L'_n  +  phi'(u_n) l_n / a_n                                         (mm per nH)
             1 / L'_n: the length of n's own trace with the same inductance (L'_n Hammerstad-Jensen at n's width and h,
             physics.kernels.lprime_hj; fields-si-emi.md section 2 uses the same "2.3 nH ~ 8 mm of trace");
             l_n / a_n: n's budget is worth its route (u = dL / a of n's allocation a_n, one u = n's planned length
             l_n), at the marginal phi'(u) of the place terms' barrier (place-terms.md section 1, Knobs defaults).
             A net with no allocation has only the first term: the copper itself. A DC resistance spend dR on the
             ground is worth W_G dR mm the same way (1 / R'_G of a ground track + phi' l_G / b_G, b_G its drop budget).
  HF return  A cut across another net V's routing-layer path makes V's return detour round a slot; the slot closed
             form dL_slot(l, g) = mu0 l / (2 ln(4 l / g)) (fields-si-emi.md section 2, PEEC within 18 % for l >= 25h,
             up to 2x high for short slots). A priori (where no slot is yet) a new cut is the shortest hop that clears
             V: l_min = w_V + 2 clr_V + 2 via + 2 pour clearance, g = the thinnest band + 2 pour clearance; its
             dL_slot(l_min) is spread over V's return, I(x) ~ 1 / (1 + (x/h)^2) (fields-si-emi.md section 1),
             normalised so a cut straight across V pays dL_slot(l_min) in all:
                 f_HF(p) = sum_V W_V dL_slot(l_min,V, g) / (pi h) / (1 + (d_V(p)/h)^2)          (mm per mm of cut)
             No reach cut-off: the kernel's own tail. A posteriori (the last plan's cuts): other nets' copper on the
             plane (bands, vias, fixed pads) grown by the pour clearance + half its minimum width and merged, so two
             cuts whose fill between is narrower than the minimum width are one slot (KiCad drops that fill). Inside
             a slot's reach the price is the MARGINAL one of making it longer: every victim already crossing it pays
             d dL_slot / dl at the slot's own length (`slot_ddl`), and a victim not yet crossing it the a priori
             field scaled from dL_slot(l_min) to dL_slot(l). Per victim the closed form is concave, so a long slot
             grows dearer per mm only through the victims it gathers (and the EMI term below, ~ l dL_slot(l)). No
             better closed form for short or narrow slots was found (the 2x high bias is for g << h; here g >= a
             band plus twice the pour clearance).
  EMI        A slot's return EMF dV = omega I_V(f) dL_slot reaches a pair of cable connectors a, b by kappa_ab, the
             share of it between their attachment points (fields-emi-budget.md 3b). By reciprocity kappa_ab of a
             cut element = the current 1 A from a to b sends through it (`ground.pair_flow`: the sheet model's
             resistive flow between the connectors' ground pads), so kappa of a slot ~ |J_ab| l. The cable current
             dV kappa / Z_cm spends the common-mode budget (priors.WORLD: CISPR 32 class B at 100 MHz through
             criteria.cable_i_lim), u = omega I_V(f) dL kappa / (Z_cm I_lim), worth the victim's length like the
             other budgets: W_E,V = phi'(u_cm) l_V omega I_V(f) / (Z_cm I_lim) mm per (nH kappa), I_V(f) the
             trapezoid envelope (physics.kernels) of its current and edge. A priori f_EMI(p) = sum_V W_E,V
             dL_slot(l_min) l_min / (pi h) / (1 + (d/h)^2) x sum_ab |J_ab(p)|; a slot pays d(l dL_slot)/dl x mean
             |J_ab| per crossing victim. The place terms' own common-mode term (cm:<connector>) is ~0 on these boards
             because its aggressor-to-connector window ends at 30 mm (priors.WORLD cm_r1_mm), not for lack of
             inputs; it has no slot path. Nets with no edge in the brief and no commutation cell have no spectrum.
             A band's own length over the plane couples the cable points too (MREMC L_ret = (mu0/pi) h l / w_e,
             fields-emi-budget.md 3a): its own worth adds W_E,X mu0 h / (pi w_e).
  DC return  Removing a cut of width g from a sheet carrying |J| raises its loss by at least R_sq |J|^2 g per mm
             (Thomson's principle, first order: docs/research/joint/pour-models.md), so the ground's effective
             resistance by dR = R_sq |J|^2 g / I^2 (ground.solve: |J| per triangle, I the ground's total DC current):
                 f_DC(p) = W_G R_sq |J(p)|^2 g / I^2
  Isolation  hard, not a price: a cut that leaves a plane piece holding ground off the main one is closed to other
             nets on the plane layer (`ground_keep`, kept for the run) and its band searched again; ground.solve's
             necks that would strand ground pads are closed too.
  Detour     the band's own mm, worth w_X = L'_X W_X,own (its copper plus the loop budget its own length spends: a
             structure's; an edge budget is for return discontinuities, which its own length over a whole plane does
             not add): the planner divides the field by w_X (`design.ground_worth`, plan.py), so a band whose own
             loop length is dear hops more readily.
  Vias       each via adds its own inductance to its net's loop: L_via / L' mm (L_via the place terms' via model,
             fastloop.m_self + its image over the plane, at the board thickness and the median signal drill;
             L' at the median signal width). The repo has no manufacturing via cost; none is added.
  Drawer     the hop search's plane factor: 1 + (the field under a typical trace) / w_net.
  merge=M     M per mm near another net's hop on the plane (two hops merging into one long slot);
  relief=1    the price falls toward RELIEF_FLOOR near routing-layer gaps that were overfull in the last plan, and the
              RELIEF_N worst bands through them are searched again;
  ret=R       R per mm under the routing-layer paths of fast (tension >= 3) and heavy (per ampere) nets, Gaussian
              RET_SIGMA wide (the return current's spread under its trace).
"""
from __future__ import annotations

import math
import re

import numpy as np
import shapely
from numba import njit
from shapely.geometry import LineString, Point

from ..model import ALL

DEFAULTS = dict(k=30.0, hop=10.0, top="keep", spokes=1.0, iso=0.0, iso_pen=100.0, merge=0.0, relief=0.0,
                relief_r=2.0, relief_floor=1.5, relief_n=8.0, ret=0.0, ret_i=1.0, ret_sigma=1.2,
                price="flat", solve=1.0)
PHYS = dict(iso=1.0)      # 'plane=phys' turns these on too (an isolated ground piece is never worth a cut)
PHYS_OPTS = ("hf", "dc", "post", "emi", "edge_prior")   # plane=phys:hf=0 / dc=0 / post=0 / emi=0 switch a term off (diagnostics)

# ---- physics price: closed forms (units mm, nH, ohm) ---------------------------------------------------------
MU0 = 4e-7 * math.pi * 1e6         # nH/mm


def slot_dl(l, g):
    """nH a slot of length l and width g (mm) adds to the return of a trace crossing it: mu0 l / (2 ln(4l/g))
    (fields-si-emi.md section 2). The log is held at >= 1: shorter than e g / 4 the cut is a hole, and the form
    then falls to zero with l instead of diverging."""
    l = np.asarray(l, float)
    return MU0 * l / (2.0 * np.maximum(np.log(np.maximum(4.0 * l / max(g, 1e-6), 1e-9)), 1.0))


def lprime(w, h):
    """nH/mm of a trace of width w at height h over its plane (Hammerstad-Jensen, physics.kernels)."""
    from haslam.physics.kernels import lprime_hj
    return float(lprime_hj(max(w, 1e-3), max(h, 1e-3)))


def via_l(t, r):
    """nH of a via barrel of length t (mm) and radius r over its plane: the place terms' via (ESD surge path):
    partial self-inductance of the filament plus its image (fastloop.m_self + _collinear)."""
    from haslam.physics import fastloop as FL
    return float(FL.m_self(t, r) + FL._collinear(t, t, 0.0))


def dphi(u, beta=None, usat=None):
    """phi'(u) of the place terms' barrier (place-terms.md section 1; priors.Knobs defaults)."""
    if beta is None or usat is None:
        from haslam.physics.priors import Knobs
        k = Knobs()
        beta = k.barrier if beta is None else beta
        usat = k.u_sat if usat is None else usat
    u = float(u)
    if u <= 1.0:
        return 1.0
    if u <= usat:
        return 1.0 + 2.0 * beta * (u - 1.0)
    return (1.0 + 2.0 * beta * (usat - 1.0)) * usat / u


def _seg_field(segs, w, sigma, xs, ys, kernel="gauss"):
    """Sum over segments of w * exp(-d^2 / 2 sigma^2) at points (xs, ys); kernel 'lorentz': w / (1 + (d / sigma)^2)
    for d < 3 sigma, else 0."""
    out = np.zeros(len(xs))
    if not len(segs) or not len(xs):
        return out
    s2 = 2.0 * sigma * sigma
    P = np.stack([xs, ys], 1)
    for k0 in range(0, len(segs), 64):
        S = segs[k0:k0 + 64]
        A, B = S[:, :2], S[:, 2:]
        AB = B - A
        L2 = np.maximum((AB ** 2).sum(1), 1e-12)
        t = np.clip(((P[:, None, :] - A[None]) * AB[None]).sum(2) / L2[None], 0, 1)
        Q = A[None] + t[..., None] * AB[None]
        d2 = ((P[:, None, :] - Q) ** 2).sum(2)
        if kernel == "lorentz":
            k = np.where(d2 < 9.0 * sigma * sigma, 1.0 / (1.0 + d2 / (sigma * sigma)), 0.0)
        else:
            k = np.exp(-d2 / s2)
        out += (k * w[k0:k0 + 64][None]).sum(1)
    return out


def _plane_segs(prev, plane, G):
    """[(band index, net, width, (x0, y0, x1, y1))] of other nets' planned legs on the plane layer."""
    out = []
    for i, b in enumerate(prev.bands if prev is not None else []):
        if b.net == G or not b.routed:
            continue
        for L, pts in b.path:
            if L != plane or len(pts) < 2:
                continue
            a = np.asarray(pts, float)
            for k in range(len(a) - 1):
                out.append((i, b.net, b.width, (*a[k], *a[k + 1])))
    return out


def _blocks(text, head="\t(zone"):
    """(start, end) of every top-level s-expression starting with `head` at a line start."""
    out = []
    i = 0
    while True:
        i = text.find("\n" + head, i)
        if i < 0:
            return out
        s = i + 1
        depth, j, instr = 0, s, False
        while j < len(text):
            ch = text[j]
            if ch == '"' and text[j - 1] != "\\":
                instr = not instr
            elif not instr:
                if ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                    if depth == 0:
                        break
            j += 1
        out.append((s, j + 1))
        i = j


def zones_edit(dst, net, layers, mode):
    """Edit the written board: board zones of `net` on `layers` dropped (mode 'drop') or connected solid ('solid');
    the engine's own zones (named elastic:...) stay. Returns the number edited."""
    with open(dst) as f:
        text = f.read()
    edits = []
    for s, e in _blocks(text):
        z = text[s:e]
        if f'(net "{net}")' not in z and not re.search(rf'\(net \d+ "{re.escape(net)}"\)', z):
            continue
        lay = re.search(r'\(layers? ((?:"[^"]+"\s*)+)\)', z)
        zl = re.findall(r'"([^"]+)"', lay.group(1)) if lay else []
        if not zl or not all(L in layers for L in zl) or "elastic:" in z:
            continue
        if mode == "drop":
            edits.append((s, e, ""))
        else:
            z2 = re.sub(r"\(connect_pads(\s+(?:yes|no|thru_hole_only))?", "(connect_pads yes", z, count=1)
            edits.append((s, e, z2))
    for s, e, new in sorted(edits, reverse=True):
        text = text[:s] + new + text[e:]
    with open(dst, "w") as f:
        f.write(text)
    return len(edits)


class _ReturnField:
    """Extra per-mm price on the plane under the return paths of fast and heavy nets (the previous plan's paths
    on the routing layers, else straight pad-to-pad tree edges), Gaussian across."""

    def __init__(self, design, G, plane, p):
        self.d, self.G, self.plane, self.p = design, G, plane, p
        self.segs, self.w = np.zeros((0, 4)), np.zeros(0)

    def weight(self, net):
        ns = self.d.nets[net]
        if net == self.G or ns.plane:
            return 0.0
        return (1.0 if ns.tension >= 3 else 0.0) + self.p["ret_i"] * float(ns.current or 0.0)

    def update(self, prev):
        segs, ws = [], []
        if prev is not None and prev.bands:
            for b in prev.bands:
                w = self.weight(b.net)
                if w <= 0 or not b.routed:
                    continue
                for L, pts in b.path:
                    if L == self.plane or len(pts) < 2:
                        continue
                    a = np.asarray(pts, float)
                    for k in range(len(a) - 1):
                        segs.append((*a[k], *a[k + 1]))
                        ws.append(w)
        else:
            from ..plan import _bonded_groups, _tree
            for name, ns in self.d.nets.items():
                w = self.weight(name)
                if w <= 0 or len(ns.pins) < 2:
                    continue
                conns = []
                _tree(self.d, name, _bonded_groups(self.d, list(ns.pins)), conns)
                for _n, a, b in conns:
                    segs.append((*self.d.pad_point(*a), *self.d.pad_point(*b)))
                    ws.append(w)
        self.segs = np.asarray(segs, float).reshape(-1, 4)
        self.w = np.asarray(ws, float)

    def __call__(self, xs, ys):
        return _seg_field(self.segs, self.w, self.p["ret_sigma"], xs, ys)



@njit(cache=True)
def _hf_kernel(xs, ys, segs, starts, coef, coefe, h2, out, oute):
    """Per point: sum over legs (segments segs[starts[k]:starts[k+1]]) of coef[k] / (1 + d^2 / h2) into out and of
    coefe[k] / (1 + d^2 / h2) into oute, d the distance from the point to the leg. coef[k] = 0 and coefe[k] = 0
    skip a leg."""
    P, S, K = xs.shape[0], segs.shape[0], starts.shape[0]
    for i in range(P):
        px, py = xs[i], ys[i]
        acc, acce = 0.0, 0.0
        for k in range(K):
            if coef[k] == 0.0 and coefe[k] == 0.0:
                continue
            s1 = starts[k + 1] if k + 1 < K else S
            best = 1e300
            for s in range(starts[k], s1):
                ax, ay, bx, by = segs[s, 0], segs[s, 1], segs[s, 2], segs[s, 3]
                dx, dy = bx - ax, by - ay
                l2 = dx * dx + dy * dy
                t = 0.0
                if l2 > 1e-12:
                    t = ((px - ax) * dx + (py - ay) * dy) / l2
                    t = min(1.0, max(0.0, t))
                qx, qy = ax + t * dx - px, ay + t * dy - py
                d2 = qx * qx + qy * qy
                if d2 < best:
                    best = d2
            kk = 1.0 / (1.0 + best / h2)
            acc += coef[k] * kk
            acce += coefe[k] * kk
        out[i] = acc
        oute[i] = acce


def slot_ddl(l, g):
    """d slot_dl / dl (nH/mm): the inductance one more mm of slot adds to a crossing return."""
    L = math.log(max(4.0 * l / max(g, 1e-6), 1e-9))
    return MU0 / 2.0 if L <= 1.0 else MU0 / 2.0 * (L - 1.0) / (L * L)


def slot_dlk(l, g):
    """d (slot_dl x l) / dl (nH): the slot's EMI weight grows as dL(l) times its own length (kappa ~ |J| l)."""
    L = math.log(max(4.0 * l / max(g, 1e-6), 1e-9))
    return MU0 * l if L <= 1.0 else MU0 * l * (2.0 * L - 1.0) / (2.0 * L * L)


class _Phys:
    """plane=phys: the physical price of another net's copper on the plane (module docstring, 'Physics price').

    Priors it falls back on, all in one place (each the repo's own, none chosen here):
      a signal net's allocation for return inductance with a known edge t_r (brief, circuit.edges): the return-path
          critic's finding line dV/V = DV_INFO, i.e. a = DV_INFO Z0 t_r (physics.return_path);
      a structure net's allocation: its place-terms structure's (Terms breakdown 'alloc', nH), u its utilisation;
      the ground's DC drop budget: priors.POWER_PATH droop (5 %) of the lowest known rail voltage;
      DC currents: the DC plan (io: design.pad_currents; ground.DEFAULT_PIN_A per IC ground pin without one);
      copper: ground.SHEET_OHM (1 oz) and BOARD_MM when the board says nothing;
      EMI (common mode on the cables): priors.WORLD f_ref_ghz (100 MHz), period_ns (1 MHz), z_cm (150 ohm) and
          i_cm_budget_uA (CISPR 32 class B through criteria.cable_i_lim, peak); a commutation cell's current and
          edge from its Terms 'excite' (I, t_sw); a switching signal's edge from the brief or `_edge_priors`, its
          current from `_signal_current` (C_load V / t_r, or V / Z0 on an electrically long line), V the lowest
          known rail voltage; a net with no switching driver has no spectrum and no EMI spend."""

    STRUCT_KINDS = ("commutation", "power_path", "decap", "bulk", "esd", "power_hop")

    def __init__(self, design, G, plane, p):
        from .. import ground
        from haslam.physics.priors import WORLD
        self.d, self.G, self.plane, self.p = design, G, plane, p
        self.h = ground._layer_gap(design)
        self.t = float(getattr(design, "board_thickness", None) or ground.BOARD_MM)
        pr = (getattr(design, "pour_rules", None) or {}).get((G, plane)) or {}
        self.pc = max(float(pr.get("clearance") or 0.0), design.nets[G].clearance)
        self.mt = float(pr.get("min_thickness") or 0.0) or design.min_width
        self.g = design.min_width + 2.0 * self.pc          # the thinnest cut: a min-width band and its clearance
        sig = [s for n, s in design.nets.items() if n != G and not s.plane]
        self.w_typ = float(np.median([s.width for s in sig])) if sig else design.min_width
        drill = float(np.median([s.via_drill for s in sig])) if sig else 0.3
        self.via_typ = float(np.median([s.via_size for s in sig])) if sig else 0.6
        self.L_via = via_l(self.t, drill / 2.0)
        self.via_mm = self.L_via / lprime(self.w_typ, self.h)
        self.omega = 2.0 * math.pi * WORLD["f_ref_ghz"]                 # rad/ns
        self.e_unit = self.omega / (WORLD["z_cm"] * WORLD["i_cm_budget_uA"] * 1e-6)   # u per (nH kappa A)
        x0, y0, x1, y1 = design.outline.bounds
        self.w_e = min(x1 - x0, y1 - y0)       # MREMC's w_e = d1 + d2 across a trace: the board's narrow side
        self.legs = []           # [(net, LineString, W, W_E, connection key)] other nets' routing-layer paths
        self.coef = np.zeros(0)  # per leg: W_V dL_slot(l_min) / (pi h), mm per mm at the peak
        self.coefe = np.zeros(0)  # per leg: W_E,V dL_slot(l_min) l_min / (pi h), mm per mm per (A/mm of |J_ab|)
        self.slots = []          # [dict(poly, leg ids, price inside, scale for others)]
        self.W0, self.W, self.Wc, self.worth_c, self.worth_of, self.stake = {}, {}, {}, {}, {}, {}
        self.WE = {}
        self.l_G = None          # the ground's pad tree length, mm (its 'route' for the DC budget)
        self.sheet, self.WG, self.I_G = None, 0.0, 0.0
        self.JE = {}             # fill index -> sum over cable pairs of |J_ab| per triangle (A/mm per A)
        self.pairs, self.emi_note = 0, None
        self.typical = 0.0

    # -- per-net worth ----------------------------------------------------------------------------------------
    def _conns(self, prev):
        """[(net, body a, body b, length mm, [LineString off the plane], band key)] of every other net's connection:
        the last plan's routed bands, else straight pad-to-pad tree edges."""
        out = []
        if prev is not None and prev.bands:
            for b in prev.bands:
                if b.net not in self.W0 or not b.routed:
                    continue
                legs = [LineString(pts) for L, pts in b.path if len(pts) >= 2]
                off = [LineString(pts) for L, pts in b.path if L != self.plane and len(pts) >= 2]
                out.append((b.net, b.a[0], b.b[0], sum(g.length for g in legs), off, (b.net, tuple(b.a), tuple(b.b))))
            return out
        from ..plan import _bonded_groups, _tree
        d = self.d
        for name in self.W0:
            ns = d.nets[name]
            if len(ns.pins) < 2:
                continue
            conns = []
            _tree(d, name, _bonded_groups(d, list(ns.pins)), conns)
            for _n, a, b in conns:
                pa, pb = d.pad_point(*a), d.pad_point(*b)
                g = [LineString([pa, pb])] if math.dist(pa, pb) > 1e-6 else []
                out.append((name, a[0], b[0], math.dist(pa, pb), g, (name, tuple(a), tuple(b))))
        return out

    def _rail_v(self):
        vs = [float(v.get("volts")) for v in ((getattr(self.d, "brief", None) or {}).get("nets") or {}).values()
              if (v or {}).get("role") == "rail" and (v or {}).get("volts")]
        return min(vs) if vs else None

    def _pintypes(self):
        """{net: {(ref, pin type)}} from the input board's pads (KiCad's electrical pin types); {} without one."""
        if getattr(self, "_pt", None) is None:
            self._pt = {}
            try:
                from haslam.board.kicad_file import load
                bd = load(self.d.source, rules=False)
                for f in bd.footprints:
                    for q in f.pads:
                        if q.net:
                            self._pt.setdefault(q.net, set()).add((f.ref, getattr(q, "pintype", None) or ""))
            except Exception:       # noqa: BLE001 - no board: only the brief's own edges
                self._pt = {}
        return self._pt

    def _edge_priors(self, brief, known):
        """{net: {'t_r_ns', 'source'}} for the nets a SWITCHING output drives whose edge the brief does not know: an
        IC, module or oscillator pin of a driving type (circuit.edges.DRIVER_TYPES: output, bidirectional,
        tri-state, open collector/emitter) on the net, the net not analog (feedback, sense, compensation, dividers:
        quasi-static, microamps; they are coupling victims, which the place terms price). The edge, all priors of
        the repo, in one place:
          1. the edge the brief gives another net of the same driving part (its own drive class: an MCU's
             reset-default slew, a logic family's t_t; circuit.edges);
          2. else the part class's stand-in edge of the excitation model (excite.sources.DYNAMIC[subtype]; the
             unknown class's 2 ns for another class, e.g. a charger's gate drive).
        A net with no switching driver gets no spectrum: its return current is the DC plan's only."""
        from haslam.circuit.edges import DRIVER_TYPES
        from haslam.excite.sources import DYNAMIC
        from haslam.physics.return_path import NO_SIGNAL_ROLES
        d = self.d
        pt = self._pintypes()
        parts = brief.get("parts") or {}
        uref = {u: r for r, u in (getattr(d, "uuids", None) or {}).items()}
        part_of_ref = {uref[u]: p for u, p in parts.items() if u in uref}
        by_ref = {}
        for e in known.values():
            r = e.get("refdes") or e.get("driver_ref") or e.get("ref")
            if r and e.get("t_r_ns"):
                by_ref[r] = min(by_ref.get(r, 1e9), float(e["t_r_ns"]))
        out = {}
        for n, v in (brief.get("nets") or {}).items():
            v = v or {}
            if n in known or v.get("role") in NO_SIGNAL_ROLES or v.get("role") == "analog" or n not in d.nets:
                continue
            drv = sorted({r for r, t in pt.get(n, ()) if t in DRIVER_TYPES
                          and (part_of_ref.get(r) or {}).get("kind") in ("ic", "module", "oscillator")})
            if not drv:
                continue
            own = [by_ref[r] for r in drv if r in by_ref]
            if own:
                out[n] = dict(t_r_ns=min(own), source="prior: the driving part's own edge (brief)")
            else:
                tr = min(DYNAMIC.get((part_of_ref[r].get("subtype") or ""), DYNAMIC[""])[1] for r in drv) * 1e9
                out[n] = dict(t_r_ns=tr, source="prior: excite.sources.DYNAMIC edge of the driver's class")
        return out

    def _signal_current(self, n, t_r, length, vr):
        """A, the transient current of a switching signal net: C_load V / t_r while the line is electrically short,
        V / Z0 once its delay reaches t_r / 2 (circuit.edges' terminate length: then the driver sees the line's Z0).
        C_load = excite.models.C_PIN per receiving pin + the band's length x C' (Hammerstad-Jensen at its width over
        h, circuit.edges.ER_DEFAULT when the board states no er); t_pd from circuit.edges.t_pd_ps_mm."""
        from haslam.circuit.edges import ER_DEFAULT, t_pd_ps_mm
        from haslam.excite.models import C_PIN
        from haslam.physics.kernels import cprime_hj
        from haslam.physics.return_path import Z0
        er = float(getattr(self.d, "er", None) or ER_DEFAULT)
        tpd = t_pd_ps_mm(er, len(self.d.layers) <= 2)
        long_mm = 1000.0 * t_r / 2.0 / tpd
        if length >= long_mm:
            return vr / Z0
        ns = self.d.nets[n]
        c_pf = C_PIN * 1e12 * max(len(ns.pins) - 1, 1) + length * cprime_hj(ns.width, self.h, er)
        return c_pf * vr / t_r * 1e-3              # pF V / ns = mA

    def _stakes(self, net_len=None):
        """{net: [(allocation nH, utilisation, source, body set or None, (I A, edge ns) or None, switch node)]}: every
        return-inductance budget a net's connections spend, with the current spectrum's inputs where known. A
        structure's covers only the connections between its own parts (body set); an edge budget the whole net."""
        d, out = self.d, {}
        brief = getattr(d, "brief", None) or {}
        self.u_cm = 0.0
        try:
            from haslam.physics.return_path import DV_INFO, Z0, net_edges
            edges, _unk = net_edges(brief)
        except Exception:       # noqa: BLE001 - no brief: no signal budgets
            edges, DV_INFO, Z0 = {}, 0.0, 50.0
        vr = self._rail_v()
        edges = dict(edges)
        if self.p.get("edge_prior", 1.0):
            for n, e in self._edge_priors(brief, edges).items():
                edges.setdefault(n, e)
        self.edge_src = {n: e.get("source") for n, e in edges.items()}
        for n, e in edges.items():
            if n in self.W0 and e.get("t_r_ns"):
                tr = float(e["t_r_ns"])
                spec = (self._signal_current(n, tr, (net_len or {}).get(n, 0.0), vr), tr) if vr else None
                out.setdefault(n, []).append((DV_INFO * Z0 * float(e["t_r_ns"]), 0.0, f"edge {e['t_r_ns']} ns", None,
                                              spec, False))
        ph = getattr(d, "physics", None)
        if ph is None:
            return out
        try:
            rows = ph.T.breakdown(ph.poses(d))
        except Exception:       # noqa: BLE001 - a price, never a failure
            return out
        body_nets = {}
        for name, spec in d.nets.items():
            for bi, _pi in spec.pins:
                body_nets.setdefault(bi, set()).add(name)
        for r in rows:
            if r.get("kind") == "world_cm":
                self.u_cm = max(self.u_cm, float(r.get("util") or 0.0))
            al = r.get("alloc") or {}
            if r.get("kind") not in self.STRUCT_KINDS or r.get("unit") != "nH" or not al.get("value"):
                continue
            a, u = float(al["value"]), float(r.get("util") or 0.0)
            ex = ((r.get("info") or {}).get("excite") or {})
            spec = (float(ex["I"]), float(ex["t_sw"])) if ex.get("I") and ex.get("t_sw") else None
            bs = sorted({ph.body_of[x] for x in r.get("uuids") or [] if x in ph.body_of})
            nets = set()
            for i, x in enumerate(bs):
                for y in bs[i + 1:]:
                    nets |= body_nets.get(x, set()) & body_nets.get(y, set())
            sw = set((r.get("info") or {}).get("sw_nets") or [])
            for n in nets | (sw & set(self.W0)):
                if n in self.W0:
                    out.setdefault(n, []).append((a, u, r.get("id"), frozenset(bs), spec, n in sw))
        return out

    def _worth(self, conns):
        """Per connection W (mm per nH of its loop), W_E (mm per nH kappa of common-mode coupling) and worth (its own
        mm); per net the largest."""
        from haslam.physics.kernels import trapezoid_envelope
        from haslam.physics.priors import WORLD
        net_len = {}
        for c in conns:
            net_len[c[0]] = net_len.get(c[0], 0.0) + c[3]
        self.stake = self._stakes(net_len)
        # a structure covers its net's connections between two of its parts; its switch node also where the
        # planner's tree joins the switch and the rectifier only through a part outside it (the inductor): the
        # commutating current runs along that copper whatever the tree
        both = set()
        for c in conns:
            for k, s in enumerate(self.stake.get(c[0], ())):
                if s[3] is not None and c[1] in s[3] and c[2] in s[3]:
                    both.add((c[0], k))
        span = {}           # (net, stake index) -> mm of the net's connections the stake covers
        cover = []
        for c in conns:
            n, ba, bb, ln = c[0], c[1], c[2], c[3]
            ks = [k for k, s in enumerate(self.stake.get(n, ()))
                  if s[3] is None or (ba in s[3] and bb in s[3])
                  or (s[5] and (n, k) not in both and (ba in s[3] or bb in s[3]))]
            cover.append(ks)
            for k in ks:
                span[(n, k)] = span.get((n, k), 0.0) + ln
        self.Wc, self.worth_c, self.worth_of, self.WE = {}, {}, {}, {}
        dpc = dphi(self.u_cm)
        Wc, WEc = [], []
        for c, ks in zip(conns, cover):
            n = c[0]
            st_ = self.stake.get(n, [])
            terms = [(dphi(st_[k][1]) * span[(n, k)] / st_[k][0], st_[k][3] is not None) for k in ks]
            W = self.W0[n] + max((x for x, _s in terms), default=0.0)
            # common mode: u = omega I(f) dL kappa / (Z_cm I_lim) per crossing, one u worth the spender's length
            WE = 0.0
            for k in ks:
                sp = st_[k][4]
                if sp is not None:
                    Iamp = trapezoid_envelope(sp[0], WORLD["f_ref_ghz"], WORLD["period_ns"], sp[1])
                    WE = max(WE, dpc * span[(n, k)] * self.e_unit * Iamp)
            Wc.append(W)
            WEc.append(WE)
            self.Wc[c[5]] = W
            self.WE[n] = max(self.WE.get(n, 0.0), WE)
            # the band's own mm spend only a loop budget (a structure's: its own copper is its loop); an edge budget
            # is for return discontinuities, which the band's own length over a whole plane does not add. Its own
            # length over the plane also couples the cable points: MREMC's L_ret = (mu0/pi) h l / w_e per mm
            own = max((x for x, s_ in terms if s_), default=0.0)
            wo = (self.W0[n] + own) / self.W0[n] + WE * MU0 / math.pi * self.h / max(self.w_e, 1e-6)
            self.worth_c[c[5]] = wo
            self.worth_of[n] = max(self.worth_of.get(n, 1.0), wo)
        return Wc, WEc

    def _dc_worth(self):
        """W_G (mm per ohm) of the ground's DC return: a ground track's own length per ohm plus its drop budget."""
        from .. import ground
        from haslam.physics.priors import POWER_PATH
        d = self.d
        WG = d.nets[self.G].width / ground.SHEET_OHM
        dcG = (self.sheet.dc.get(self.G) or {}) if self.sheet is not None else {}
        I = float(dcG.get("total_A") or 0.0)
        vr = self._rail_v()
        if I > 0 and vr:
            vb = POWER_PATH["droop"] * vr                # V the ground may drop at full current
            u = float(dcG.get("worst_drop_mV") or 0.0) * 1e-3 / vb
            WG += dphi(u) * self.l_G * I / vb            # l_G / b_G, b_G = vb / I ohm
        self.WG, self.I_G = WG, I

    def _cables(self):
        """{fill index: sum over pairs of cable connectors of |J_ab| per triangle}: the share of a return voltage
        across a slot that reaches each cable pair (reciprocity: an EMF across a cut element drives the pair a-b by
        the current that 1 A from a to b sends through that element; kappa of a slot = integral of |J_ab| along it)."""
        self.JE, self.pairs = {}, 0
        st, d = self.sheet, self.d
        if st is None:
            return
        brief = getattr(d, "brief", None) or {}
        cab = {u for u, p in (brief.get("parts") or {}).items() if (p or {}).get("external") == "cable"}
        cab |= {s.get("connector") for s in brief.get("structures") or []
                if s.get("kind") == "connector_chain" and s.get("external", "cable") == "cable"}
        uref = {u: r for r, u in (getattr(d, "uuids", None) or {}).items()}
        refs = {uref[u] for u in cab if u in uref}
        conn = []
        for bi, b in enumerate(d.bodies):
            for r in sorted(set(b.refs) & refs):
                pads = [(bi, pi) for pi, q in enumerate(b.pads) if q.net == self.G and q.ref == r]
                if pads:
                    conn.append(pads)
        if len(conn) < 2:
            self.emi_note = f"{len(conn)} cable connector(s) with a ground pad: no cable pair"
            return
        from .. import ground
        for i in range(len(conn)):
            for j in range(i + 1, len(conn)):
                try:
                    Jp = ground.pair_flow(st, self.G, conn[i], conn[j])
                except Exception as e:      # noqa: BLE001 - a price, never a failure
                    self.emi_note = f"{type(e).__name__}: {e}"[:120]
                    continue
                if Jp:
                    self.pairs += 1
                for fi, J in Jp.items():
                    if st.fills[fi].layer == self.plane:
                        self.JE[fi] = self.JE.get(fi, 0.0) + J

    def _je(self, xs, ys):
        """sum over cable pairs of |J_ab| (1/mm) at points (the nearest plane triangle within ground.LOOK_MM)."""
        from .. import ground
        out = np.zeros(len(xs))
        if not self.JE:
            return out
        pts = shapely.points(np.stack([xs, ys], axis=1))
        for fi, J in self.JE.items():
            F = self.sheet.fills[fi]
            if F.tree is None:
                continue
            qi, ti = F.tree.query_nearest(pts, max_distance=ground.LOOK_MM, all_matches=False)
            np.maximum.at(out, qi, J[ti])
        return out

    def worth(self, band):
        return self.worth_c.get((band.net, tuple(band.a), tuple(band.b)), self.worth_of.get(band.net, 1.0))

    # -- state from the last plan -----------------------------------------------------------------------------
    def update(self, prev):
        d, h = self.d, self.h
        self.W0 = {n: 1.0 / lprime(ns.width, h) for n, ns in d.nets.items() if n != self.G and not ns.plane}
        conns = self._conns(prev)
        Wc, WEc = self._worth(conns)
        self.W = {}
        for c, W in zip(conns, Wc):
            self.W[c[0]] = max(self.W.get(c[0], 0.0), W)
        if self.l_G is None:
            from ..plan import _bonded_groups, _tree
            tr = []
            _tree(d, self.G, _bonded_groups(d, list(d.nets[self.G].pins)), tr)
            self.l_G = sum(math.dist(d.pad_point(*a), d.pad_point(*b)) for _n, a, b in tr)
        self._dc_worth()
        if self.p.get("emi", 1.0):
            self._cables()
        else:
            self.JE, self.pairs = {}, 0
        legs, co, ce = [], [], []
        for c, W, WE in zip(conns, Wc, WEc):
            ns = d.nets[c[0]]
            lmin = ns.width + 2.0 * ns.clearance + 2.0 * ns.via_size + 2.0 * self.pc
            dl = float(slot_dl(lmin, self.g))
            for g in c[4]:
                legs.append((c[0], g, W, WE, c[5]))
                co.append(W * dl / (math.pi * h))
                ce.append(WE * dl * lmin / (math.pi * h))
        self.legs = legs
        self.coef = np.asarray(co, float)
        self.coefe = np.asarray(ce, float) if self.JE else np.zeros(len(ce))
        self._segs = self._seg_arrays()
        self.slots = self._slots(prev) if (prev is not None and self.p.get("post", 1.0)) else []
        if len(self.legs):
            mids = np.asarray([g.interpolate(0.5, normalized=True).coords[0] for _n, g, _w, _e, _k in self.legs])
            self.typical = float(np.median(self._apriori(mids[:, 0], mids[:, 1])))
        else:
            self.typical = 0.0

    def _seg_arrays(self):
        """(segments (S, 4), leg index per segment) with each leg's segments contiguous."""
        segs, leg = [], []
        for i, (_n, g, _w, _e, _k) in enumerate(self.legs):
            a = np.asarray(g.coords, float)
            for k in range(len(a) - 1):
                segs.append((*a[k], *a[k + 1]))
                leg.append(i)
        return np.asarray(segs, float).reshape(-1, 4), np.asarray(leg, np.int64)

    def _slots(self, prev):
        """The last plan's voids in the plane as slots: other nets' cuts (bands on the plane, their vias, other
        nets' fixed copper there) grown by the pour clearance plus half its minimum width, so two cuts whose fill
        between is narrower than the pour's minimum width are one slot (KiCad drops that fill). Per slot: its void
        length l and width g, the victim legs crossing it, and the MARGINAL price of one more mm of it: every victim
        already crossing pays slot_ddl(l) (HF) and slot_dlk(l) |J_ab| mean (EMI); a victim not yet crossing it pays
        the a priori field scaled from the shortest hop's closed form to this slot's."""
        grow = self.pc + self.mt / 2.0
        pieces = []
        for b in prev.bands:
            if b.net == self.G or not b.routed or b.net not in self.W0:
                continue
            for L, pts in b.path:
                if L == self.plane and len(pts) >= 2:
                    pieces.append(LineString(pts).buffer(b.width / 2 + grow, quad_segs=2))
            for v in b.vias:
                pieces.append(Point(v.x, v.y).buffer(v.size / 2 + grow, quad_segs=2))
        if not pieces:
            return []
        for g, n, _bi, _pi in self.d.copper_on(self.plane):
            if n != self.G:
                pieces.append(g.buffer(grow, quad_segs=2))
        u = shapely.union_all(pieces)
        polys = [q for q in getattr(u, "geoms", [u]) if q.area > 0]
        tree = shapely.STRtree([g for _n, g, _w, _e, _k in self.legs]) if self.legs else None
        out = []
        for q in polys:
            c = np.asarray(q.minimum_rotated_rectangle.exterior.coords)
            lq = float(np.hypot(*np.diff(c, axis=0).T).max())
            l = max(lq - self.mt, 1e-3)                               # the void: no min-width rim at the ends
            gq = max(q.area / max(lq, 1e-9) - self.mt, self.g)
            hit = tree.query(q, predicate="intersects") if tree is not None else []
            if not len(hit):
                continue                     # a slot no return crosses: the a priori field prices joining it
            byn = {}
            for i in hit:
                _n, _g, w_, e_, key = self.legs[int(i)]
                o = byn.get(key, (0.0, 0.0, []))     # one detour per connection, however often its legs cross
                byn[key] = (max(o[0], w_), max(o[1], e_), o[2] + [int(i)])
            jbar = 0.0
            if self.JE:
                inside = q.representative_point()
                js = self._je(*np.asarray(shapely.get_coordinates(q.exterior.segmentize(1.0))).T)
                jbar = float(np.mean(np.r_[js, self._je(np.array([inside.x]), np.array([inside.y]))]))
            marg = sum(w for w, _e, _i in byn.values()) * slot_ddl(l, gq) \
                + sum(e for _w, e, _i in byn.values()) * slot_dlk(l, gq) * jbar
            lmin = self.g + 2.0 * self.via_typ
            scale = max(1.0, float(slot_dl(l, gq)) / float(slot_dl(lmin, self.g)))
            scale_e = max(1.0, float(slot_dl(l, gq)) * l / (float(slot_dl(lmin, self.g)) * lmin))
            shapely.prepare(q)
            out.append(dict(poly=q, legs=np.asarray(sorted(i for _w, _e, ii in byn.values() for i in ii)), l=l, g=gq,
                            marg=marg, scale=scale, scale_e=scale_e, victims=len(byn), jbar=jbar))
        return out

    # -- the field --------------------------------------------------------------------------------------------
    def _kern(self, xs, ys, mask=None):
        """(HF sum, EMI sum per unit |J_ab|) of the a priori kernel at points, over all legs or those in mask."""
        xs, ys = np.asarray(xs, float).reshape(-1), np.asarray(ys, float).reshape(-1)
        out, oute = np.zeros(len(xs)), np.zeros(len(xs))
        segs, leg = self._segs
        if not len(segs) or not len(xs):
            return out, oute
        starts = np.r_[0, np.nonzero(np.diff(leg))[0] + 1].astype(np.int64)
        li = leg[starts]
        co, ce = self.coef[li].copy(), self.coefe[li].copy()
        if mask is not None:
            keep = np.zeros(len(self.legs), bool)
            keep[mask] = True
            co, ce = np.where(keep[li], co, 0.0), np.where(keep[li], ce, 0.0)
        _hf_kernel(xs, ys, segs, starts, co, ce, self.h * self.h, out, oute)
        return out, oute

    def hf(self, xs, ys):
        """A priori HF term at points: sum over victim legs of W dL_slot(l_min) / (pi h) / (1 + (d/h)^2)."""
        return self._kern(xs, ys)[0]

    def _apriori(self, xs, ys):
        """A priori HF + EMI terms at points (a new cut that joins no slot)."""
        xs, ys = np.asarray(xs, float).reshape(-1), np.asarray(ys, float).reshape(-1)
        hfv, ev = self._kern(xs, ys)
        f = hfv if self.p.get("hf", 1.0) else np.zeros(len(xs))
        if self.JE:
            f = f + ev * self._je(xs, ys)
        return f

    def dc(self, xs, ys):
        """DC term at points: W_G R_sq |J|^2 g / I^2 from the last sheet solve (0 without one)."""
        from .. import ground
        out = np.zeros(len(xs))
        st = self.sheet
        if st is None or self.I_G <= 0:
            return out
        pts = None
        for fi, F in enumerate(st.fills):
            J = st.J.get(fi)
            if F.layer != self.plane or F.net != self.G or J is None or F.tree is None or not len(J):
                continue
            if pts is None:
                pts = shapely.points(np.stack([xs, ys], axis=1))
            qi, ti = F.tree.query_nearest(pts, max_distance=ground.LOOK_MM, all_matches=False)
            add = np.zeros(len(xs))
            np.maximum.at(add, qi, J[ti] ** 2)
            out = np.maximum(out, add)
        return self.WG * ground.SHEET_OHM * out * self.g / (self.I_G ** 2)

    def __call__(self, xs, ys):
        xs, ys = np.asarray(xs, float).reshape(-1), np.asarray(ys, float).reshape(-1)
        hfv, ev = self._kern(xs, ys)
        je = self._je(xs, ys) if self.JE else np.zeros(len(xs))
        on_h = 1.0 if self.p.get("hf", 1.0) else 0.0
        f = on_h * hfv + ev * je
        zone = np.full(len(xs), -np.inf)       # inside a slot (or its merge reach) its own price replaces this
        for s in self.slots:
            inq = shapely.contains_xy(s["poly"], xs, ys)
            if not inq.any():
                continue
            idx = np.nonzero(inq)[0]
            h_s, e_s = self._kern(xs[idx], ys[idx], s["legs"])
            # victims already crossing: the marginal mm of this slot; the others: a new crossing of this slot
            fz = s["marg"] + s["scale"] * on_h * (hfv[idx] - h_s) + s["scale_e"] * (ev[idx] - e_s) * je[idx]
            zone[idx] = np.maximum(zone[idx], fz)
        f = np.where(np.isfinite(zone), np.maximum(zone, 0.0), f)
        if self.p.get("dc", 1.0):
            f = f + self.dc(xs, ys)
        return f


class Plane:
    name = "plane"

    def __init__(self, design, value, opts):
        p = dict(DEFAULTS)
        if value is not None and str(value).lower() == "phys":
            p["price"] = "phys"
            p.update(PHYS)
        elif value is not None:
            p["k"] = float(value)
        if p["price"] == "phys":
            p.update({k: 1.0 for k in PHYS_OPTS})
        for k, v in opts.items():
            if k not in p:
                raise ValueError(f"plane: unknown option {k!r} (known: {', '.join(p)})")
            p[k] = v if isinstance(DEFAULTS.get(k), str) else float(v)
        self.p = p
        self.via_cost = p["hop"]
        self.state = dict(relief=(np.zeros((0, 2)), np.zeros(0)), merge=np.zeros((0, 4)), iso=np.zeros((0, 4)),
                          iso_w=np.zeros(0), keep=[], dirty=set(), iso_rounds=[], iso_keep=[])

    # -- set-up --------------------------------------------------------------------------------------------
    def setup(self, design):
        from . import ground_net, plane_layer
        p = self.p
        self.layer, self.G = plane_layer(design), ground_net(design)
        G, plane = self.G, self.layer
        rep = dict(layer=plane, net=G, k=p["k"], hop=p["hop"])
        if G is None:
            self.layer = None
            rep["note"] = "no ground net: nothing set"
            return rep
        self.nets = {G}
        design.nets[G].plane = True
        routing = [L for L in design.layers if L != plane]
        pours = list(getattr(design, "pours", None) or [])
        design.pour_rules = dict(getattr(design, "pour_rules", None) or {})
        self._zones = []
        if not any(n == G and L == plane for n, L, _g in pours):
            pours.append((G, plane, design.outline))
            self._zones = [(G, plane, [list(design.outline.exterior.coords)[:-1]], "elastic:ground-plane", 0,
                            design.min_width, {})]
            design.pour_rules[(G, plane)] = dict(name="elastic:ground-plane", clearance=0.0, min_thickness=0.25,
                                                 connect="thermal", priority=0)
            rep["plane_added"] = True
        design.plane_layers = {L: n for L, n in design.plane_layers.items() if L == plane or n != G}
        design.plane_layers[plane] = G
        top = sorted({L for n, L, _g in pours if n == G and L in routing})
        if p["top"] == "drop":
            pours = [(n, L, g) for n, L, g in pours if not (n == G and L in routing)]
            for L in routing:
                design.pour_rules.pop((G, L), None)
        else:
            for L in top:
                r = design.pour_rules.get((G, L))
                if r is not None:
                    design.pour_rules[(G, L)] = dict(r, connect="solid")
        design.pours = pours
        self._top = (tuple(top), "drop" if p["top"] == "drop" else "solid")
        self.area = shapely.union_all([g for n, L, g in pours if n == G and L == plane])
        shapely.prepare(self.area)
        self.ret = _ReturnField(design, G, plane, p)
        self.shadow = _Phys(design, G, plane, p) if p["price"] == "phys" else None
        self.sheet, self.n_up = None, 0
        if self.shadow is not None:
            # a via's own inductance as length of the median signal trace; the band's own worth divides the field
            self.via_cost = self.shadow.via_mm
            design.ground_worth = self.shadow.worth
            rep.update(price="phys", h_mm=round(self.shadow.h, 3), via_nH=round(self.shadow.L_via, 3),
                       via_mm=round(self.shadow.via_mm, 3), cut_g_mm=round(self.shadow.g, 3))
        rep.update(plane_share=round(self.area.area / max(design.outline.area, 1e-9), 3), top_pour=list(top),
                   top_mode=self._top[1])
        return rep

    # -- hooks ---------------------------------------------------------------------------------------------
    def served(self, design, bi, pi):
        if self.layer is None:
            return None
        b = design.bodies[bi]
        pad = b.pads[pi]
        if pad.net != self.G or pad.through or self.layer in design.pad_layers(b, pad):
            return None            # on the plane layer: the engine's own test (over the pour or not)
        return [self.layer]        # a stub to a via in the plane

    def field(self, layer, xs, ys):
        xs, ys = np.asarray(xs, float).reshape(-1), np.asarray(ys, float).reshape(-1)
        if self.layer is None or layer != self.layer:
            return None
        p, st = self.p, self.state
        inside = shapely.contains_xy(self.area, xs, ys)
        if self.shadow is not None:
            f = self.shadow(xs, ys)
        else:
            f = np.full(len(xs), p["k"] - 1.0)
        rp, rw = st["relief"]
        if p["relief"] > 0 and len(rp):
            rel = np.minimum(1.0, p["relief"] * _seg_field(np.hstack([rp, rp]), rw, p["relief_r"], xs, ys))
            f = (1 - rel) * f + rel * (p["relief_floor"] - 1.0)
        if p["ret"] > 0:
            f = f + p["ret"] * self.ret(xs, ys)
        if p["merge"] > 0 and len(st["merge"]):
            f = f + p["merge"] * _seg_field(st["merge"], np.ones(len(st["merge"])), 0.8, xs, ys)
        if p["iso"] and len(st["iso"]) and self.shadow is None:
            f = f + p["iso_pen"] * _seg_field(st["iso"], st["iso_w"], 0.6, xs, ys)
        return np.where(inside, f, 0.0)

    def draw_cost(self, net, layer):
        if self.layer is None:
            return None
        if layer != self.layer or net == self.G:
            return 1.0
        if self.shadow is not None:
            # the drawer prices a hop per layer, not per point: the plan's price under a typical trace
            return 1.0 + self.shadow.typical / self.shadow.worth_of.get(net, 1.0)
        return self.p["k"]

    def keep(self, design):
        return self.state["keep"] + self.state["iso_keep"]

    def dirty(self, design):
        return self.state["dirty"]

    def update(self, design, prev):
        if self.layer is None:
            return
        p, st = self.p, self.state
        G, plane = self.G, self.layer
        if p["ret"] > 0:
            self.ret.update(prev)
        st["keep"] = self._spoke_keep(design) if p["spokes"] else []
        if self.shadow is not None:
            self.n_up += 1
            if prev is not None and p["solve"] > 0 and (self.n_up - 1) % max(1, int(p["solve"])) == 0:
                from .. import ground
                try:
                    self.sheet = ground.solve(design, prev)
                except Exception as e:      # noqa: BLE001 - a price, never a failure
                    self.sheet_error = f"{type(e).__name__}: {e}"
            self.shadow.sheet = self.sheet
            self.shadow.update(prev)
            if self.sheet is not None:
                # necks of the sheet whose cut would strand ground pads: closed to other nets (hard rule)
                st["keep"] = st["keep"] + [(L, g) for L, g in self.sheet.keep if L == plane]
        st["dirty"] = set()
        if prev is None:
            return
        if p["relief"] > 0:
            pts, w = [], []
            for q in prev.portals:
                if q.layer != plane and q.over > 1e-6:
                    pts.append(((q.a[0] + q.b[0]) / 2, (q.a[1] + q.b[1]) / 2))
                    w.append(q.over)
            st["relief"] = (np.asarray(pts, float).reshape(-1, 2), np.asarray(w, float))
            hurt = []
            for b in prev.bands:
                if b.net != G and b.routed:
                    o = sum(prev.portals[q].over for L, ps in b.legs if L != plane for q in ps)
                    if o > 1e-6:
                        hurt.append((-o, b.net, tuple(b.a), tuple(b.b)))
            st["dirty"] |= {h[1:] for h in sorted(hurt)[:int(p["relief_n"])]}
        segs = _plane_segs(prev, plane, G) if (p["merge"] > 0 or p["iso"]) else []
        if p["merge"] > 0:
            st["merge"] = np.asarray([s_[3] for s_ in segs], float).reshape(-1, 4)
        if p["iso"]:
            bands, cut, n = self._isolated_cuts(design, prev, segs)
            st["iso_rounds"].append(n)
            st["dirty"] |= {(prev.bands[i].net, tuple(prev.bands[i].a), tuple(prev.bands[i].b)) for i in bands}
            if self.shadow is not None:
                # plane=phys: an isolating cut is forbidden, not priced: its place on the plane stays closed
                g2 = self.shadow.g / 2
                st["iso_keep"] += [(plane, LineString([(x0, y0), (x1, y1)]).buffer(g2, quad_segs=2))
                                   for x0, y0, x1, y1 in cut]
            old_w = st["iso_w"] * 0.8
            keep = old_w > 0.05
            new_ = np.asarray(cut, float).reshape(-1, 4)
            st["iso"] = np.concatenate([st["iso"][keep], new_])
            st["iso_w"] = np.concatenate([old_w[keep], np.full(len(new_), 1.0)])

    def zones(self, design):
        return list(getattr(self, "_zones", []))

    def post_write(self, dst):
        if self.layer is None or not self._top[0]:
            return 0
        return zones_edit(dst, self.G, self._top[0], self._top[1])

    def report(self, design):
        if self.layer is None:
            return dict(note="no ground net")
        out = dict(layer=self.layer, net=self.G, k=self.p["k"], hop=self.p["hop"], price=self.p["price"],
                   iso_rounds=self.state["iso_rounds"][-5:] if self.p["iso"] else None)
        if self.shadow is not None:
            ph = self.shadow
            out.update(typical=round(ph.typical, 3), via_mm=round(ph.via_mm, 3), slots=len(ph.slots),
                       slot_price_max=round(max((x['marg'] for x in ph.slots), default=0.0), 3),
                       cable_pairs=ph.pairs, emi_note=ph.emi_note, u_cm=round(getattr(ph, 'u_cm', 0.0), 6),
                       WE_max=round(max(ph.WE.values(), default=0.0), 3),
                       edges_prior=sum(1 for v in getattr(ph, 'edge_src', {}).values() if str(v).startswith('prior')),
                       stakes={n: [[round(a, 3), round(u, 3), str(src)] for a, u, src, _b, _sp, _sw in v] for n, v in sorted(ph.stake.items())},
                       worth_max=round(max(ph.worth_of.values(), default=1.0), 2), W_G=round(ph.WG, 1),
                       I_G=round(ph.I_G, 3), sheet_error=getattr(self, "sheet_error", None),
                       necks_kept=len(self.sheet.keep) if self.sheet is not None else None,
                       iso_keep=len(self.state["iso_keep"]))
        return out

    # -- helpers -------------------------------------------------------------------------------------------
    def _spoke_keep(self, design):
        """Thermal spokes of through ground pads on the plane, as keep-clear rectangles [(layer, polygon)]."""
        from .. import realise
        return [(self.layer, r.buffer(0.05)) for e in realise._spokes(design).get(self.layer, [])
                if e["net"] == self.G for r in e["rects"]]

    def _isolated_cuts(self, design, prev, segs):
        """Plane fill after the previous plan's cuts: the bands whose cuts border a fill piece that holds ground
        (part-attached vias, ground pads on the plane, ground stub vias) but is not the main piece. Returns (band
        indices, [segment] of their cuts next to such pieces, number of such pieces)."""
        G, plane = self.G, self.layer
        pr = (getattr(design, "pour_rules", None) or {}).get((G, plane)) or {}
        pc = max(float(pr.get("clearance") or 0.0), design.nets[G].clearance)
        mt = float(pr.get("min_thickness") or 0.25)
        cuts = [g.buffer(pc, quad_segs=2) for g, n, _bi, _pi in design.copper_on(plane) if n != G]
        for _i, _n, w, (x0, y0, x1, y1) in segs:
            cuts.append(LineString([(x0, y0), (x1, y1)]).buffer(w / 2 + pc, quad_segs=2))
        for b in prev.bands:
            if b.net != G:
                cuts += [Point(v.x, v.y).buffer(v.size / 2 + pc, quad_segs=2) for v in b.vias]
        area = self.area.intersection(design.outline.buffer(-design.edge_clearance, join_style="mitre"))
        fill = area.difference(shapely.union_all(cuts)) if cuts else area
        fill = fill.buffer(-mt / 2, join_style="mitre").buffer(mt / 2, join_style="mitre")
        pieces = [q for q in getattr(fill, "geoms", [fill]) if q.area > 0.01]
        if len(pieces) < 2:
            return set(), [], 0
        nodes = []
        for b in design.bodies:
            nodes += [b.place(c.shape) for c in b.copper if c.net == G and ALL in c.layers]
            nodes += [b.place(q.shape) for q in b.pads if q.net == G and plane in design.pad_layers(b, q)]
        for b in prev.bands:
            if b.net == G:
                nodes += [Point(v.x, v.y).buffer(v.size / 2) for v in b.vias]
        main = max(pieces, key=lambda q: q.area)
        bad = [q for q in pieces if q is not main and any(q.intersects(nd) for nd in nodes)]
        if not bad:
            return set(), [], 0
        badu = shapely.union_all(bad)
        bands, out = set(), []
        for i, _n, w, (x0, y0, x1, y1) in segs:
            if LineString([(x0, y0), (x1, y1)]).distance(badu) < w / 2 + pc + mt + 0.05:
                bands.add(i)
                out.append((x0, y0, x1, y1))
        return bands, out, len(bad)


def make(design, name, value, opts):
    return Plane(design, value, opts)
