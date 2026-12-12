# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""One price for every stage: what a band's own mm, its vias and its crossings are worth, in physics only.

    pr = price.of(design)          # the design's price (built once; the plane scheme's when plane=phys is on)
    pr.update(prev)                # at the start of every plan (plan.plan does it)
    pr.worth(band)                 # w >= 1: one mm of this band's copper, in mm of a plain band
    pr.via_mm(net)                 # one via of the net, in mm of that net's own trace

Currency (grounds/plane.py 'Physics price', which this module serves for every board, with a plane or not): one mm
of a plain band. A spend of loop inductance dL on net n is worth W_n dL mm, W_n = 1 / L'_n + phi'(u_n) l_n / a_n
(mm per nH): the length of n's own trace with the same inductance, plus n's share of the place terms' budget it
spends at the barrier's marginal phi'(u). A band's own mm therefore costs w = W_n L'_n (>= 1; `worth`), and every
other price a stage pays is divided by it, so a band whose loop is dear detours less and yields less.

Uses (each replaced a hand-set number):
  plan.py       a band's congestion price k / w (was k / tension with tension 3 for 'hot' nets, 0.3 for supplies);
                band order by w after rank and width (was tension); a via via_mm(net) (was VIA_COST = 3 mm).
  realise.py    a hop's via via_mm(net) (was HOP_VIA_COST = 3 mm); band order by w.
  negotiate.py  a band's copper is rippable at w times the price (was HOT_WEIGHT = 3 for tension >= 3); a via
                via_mm(net); an edge entering another band's zone pays a hop over it, 2 via_mm (was CROSS = 10 mm).

Vias. A via adds its barrel's own inductance to its net's loop: L_via (the place terms' via model, fastloop.m_self
plus its image, at the board thickness and the net's drill) over L'_n (Hammerstad-Jensen at the net's width over the
reference height h): via_mm = L_via / L'_n, in the net's own mm (the band's worth w applies to it as to its length).
The repo has no manufacturing via cost; none is added.

Priors are those of grounds/plane.py `_Phys` (its docstring lists them): edges, currents, budgets, rail voltage.
"""
from __future__ import annotations

import math

import numpy as np
from shapely.geometry import LineString



class Worth:
    """Per-connection and per-net worth from the place terms' budgets and the brief's edges (module docstring).
    G, plane: a ground net and its plane layer that pay no worth (the plane scheme's); None prices every net."""

    STRUCT_KINDS = ("commutation", "power_path", "decap", "bulk", "esd", "power_hop")

    def __init__(self, design, G=None, plane=None, p=None):
        from . import ground
        from haslam.physics.priors import WORLD
        self.d, self.G, self.plane, self.p = design, G, plane, dict(p or {})
        self.h = ground._layer_gap(design)
        self.t = float(getattr(design, "board_thickness", None) or ground.BOARD_MM)
        self.omega = 2.0 * math.pi * WORLD["f_ref_ghz"]                 # rad/ns
        self.e_unit = self.omega / (WORLD["z_cm"] * WORLD["i_cm_budget_uA"] * 1e-6)   # u per (nH kappa A)
        x0, y0, x1, y1 = design.outline.bounds
        self.w_e = min(x1 - x0, y1 - y0)       # MREMC's w_e = d1 + d2 across a trace: the board's narrow side
        self.W0, self.W, self.Wc, self.worth_c, self.worth_of, self.stake, self.WE = {}, {}, {}, {}, {}, {}, {}
        self.edge_src, self.u_cm = {}, 0.0
        self._via = {}

    def _base_W0(self):
        from .grounds.plane import lprime
        d = self.d
        return {n: 1.0 / lprime(ns.width, self.h) for n, ns in d.nets.items()
                if n != self.G and not (self.plane is not None and ns.plane)}

    def update_worth(self, prev):
        """Worth at the present poses and the last plan (its bands, else straight tree edges). Returns (conns, W
        per connection, W_E per connection)."""
        self.W0 = self._base_W0()
        conns = self._conns(prev)
        Wc, WEc = self._worth(conns)
        self.W = {}
        for c, W in zip(conns, Wc):
            self.W[c[0]] = max(self.W.get(c[0], 0.0), W)
        return conns, Wc, WEc

    def update(self, prev):
        self.update_worth(prev)

    def via_mm(self, net):
        """Price a via by the larger of its inductive and resistive equivalent trace lengths."""
        from .grounds.plane import lprime, via_l
        v = self._via.get(net)
        if v is None:
            ns = self.d.nets.get(net)
            if ns is None:
                drill, w = 0.3, self.d.min_width
            else:
                drill, w = float(ns.via_drill or 0.3), float(ns.width or self.d.min_width)
            v = via_l(self.t, drill / 2.0) / lprime(w, self.h)
            if ns and ns.current > 0:
                from .power import via_equivalent
                drill = max(drill, (getattr(self.d, "hole_rules", None) or {}).get("via_drill_min") or 0.)
                v = max(v, via_equivalent(ns, self.t, drill))
            self._via[net] = v
        return v

    def worth_net(self, net):
        return self.worth_of.get(net, 1.0)

    def _conns(self, prev):
        """[(net, body a, body b, length mm, [(layer or None, LineString) off the plane], band key)] of every other net's
        connection:
        the last plan's routed bands, else straight pad-to-pad tree edges."""
        out = []
        if prev is not None and prev.bands:
            for b in prev.bands:
                if b.net not in self.W0 or not b.routed:
                    continue
                legs = [LineString(pts) for L, pts in b.path if len(pts) >= 2]
                off = [(L, LineString(pts)) for L, pts in b.path if L != self.plane and len(pts) >= 2]
                out.append((b.net, b.a[0], b.b[0], sum(g.length for g in legs), off, (b.net, tuple(b.a), tuple(b.b))))
            return out
        from .plan import _bonded_groups, _tree
        d = self.d
        for name in self.W0:
            ns = d.nets[name]
            if len(ns.pins) < 2:
                continue
            conns = []
            _tree(d, name, _bonded_groups(d, list(ns.pins)), conns)
            for _n, a, b in conns:
                pa, pb = d.pad_point(*a), d.pad_point(*b)
                g = [(None, LineString([pa, pb]))] if math.dist(pa, pb) > 1e-6 else []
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
        from .grounds.plane import MU0, dphi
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


    def worth(self, band):
        return self.worth_c.get((band.net, tuple(band.a), tuple(band.b)), self.worth_of.get(band.net, 1.0))


def of(design):
    """The design's price: the plane scheme's physics (it prices the plane too) when plane=phys is on, else one of
    its own over every net. Built once per design."""
    pr = getattr(design, "price", None)
    if pr is None:
        pr = None
        for s in getattr(design, "ground_schemes", None) or []:
            if getattr(s, "shadow", None) is not None:
                pr = s.shadow
        if pr is None:
            pr = Worth(design)
            pr.own = True
        design.price = pr
    return pr
