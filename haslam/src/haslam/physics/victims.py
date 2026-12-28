# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""What a victim pin responds to, for the placer's coupling term (docs/topics/physics/victim-pickup.md).

The evaluator judges the pickup at a pin by its receiver (haslam.excite.receivers: a loop's crossover, a comparator's
blanking, a threshold's margin); the placer compared the raw peak of a nanosecond spike with a DC accuracy budget. Here
the placer reads the same receivers from the brief and its own pads, before there is copper: `Receivers.of` gives, per
aggressor, the Response of the victim net's most sensitive pin. No number of its own: the pin's kind, budget and pole are
receivers.build's, the pole's gain harm.pair_u's (the inductive part) and cprice.rx_gain's (the capacitive spike).
"""
from __future__ import annotations

import math
from collections import namedtuple
from types import SimpleNamespace

from haslam.circuit import values as V
from haslam.excite import receivers as RX
from haslam.excite.beliefs import Ledger, Param
from haslam.excite.harm import pair_u
from haslam.excite.models import ESL, ESL_DEFAULT, ESL_THT

# ind_mV_per_nH: mV behind the pin's pole per nH of mutual inductance; cap_scale: the capacitive spike's price against
# the common budget; f_rx_Hz: the pole (None: none); c_net_pF: the capacitors on the net, as the edge sees them; pin,
# kind, basis: the receiver, for the report
Response = namedtuple("Response", "ind_mV_per_nH cap_scale f_rx_Hz c_net_pF pin kind basis")


class Receivers:
    """The receivers of a board's victim nets. bv: haslam.physics.boardview.BoardView; brief: haslam.brief/1."""

    def __init__(self, bv, brief):
        self.bv, self.brief = bv, brief
        nets, parts = brief.get("nets") or {}, brief.get("parts") or {}
        self.kind = {p["ref"]: (p.get("kind") or "unknown", p.get("subtype"), p.get("role") or "") for p in parts.values()
                     if p.get("ref")}
        self.grounds = {n for n, d in nets.items() if (d or {}).get("role") == "ground"}
        self.rails = {n: d.get("volts") for n, d in nets.items() if (d or {}).get("role") == "rail"}
        self.pins = {p["ref"]: {"pins": p["pins"]} for p in parts.values() if p.get("pins")}      # the facts' pin values
        self.pin_fn, self.on = {}, {}
        supplies = {}
        for p in bv.parts:
            for num, net, fn in zip(p.pad_num, p.pad_net, p.pad_func):
                if not net:
                    continue
                tok = f"{p.ref}.{num}"
                self.pin_fn[tok] = self.pin_fn.get(tok) or fn or ""
                self.on.setdefault(net, {})[tok] = p
                if net in self.rails:
                    supplies.setdefault(p.ref, {"g": None})[net] = net
        self.bd = SimpleNamespace(part_kind=self.kind, pin_fn=self.pin_fn, rails=self.rails, grounds=self.grounds,
                                  ic_nodes=supplies, pads_of=self.on,
                                  net_of={tok: net for net, toks in self.on.items() for tok in toks})
        self.cells = {}
        ref = lambda u: (parts.get(u) or {}).get("ref", u)
        for s in brief.get("structures") or []:
            if s.get("kind") == "commutation_cell" and s.get("controller") and s.get("id"):
                self.cells.setdefault(ref(s["controller"]), s)

    def f_sw(self, ref):
        """The switching frequency of the converter `ref` controls, as a ledger parameter with the brief's interval."""
        s = self.cells.get(ref)
        ex = (s or {}).get("excite") or {}
        if not ex.get("f_sw_Hz"):
            return None
        f = float(ex["f_sw_Hz"])
        a = (ex.get("assumed") or {}).get("f_sw_Hz") or {}
        lo, hi = a.get("interval") or (ex.get("interval") or {}).get("f_sw_Hz") or (f, f)
        return Param(s["id"], "f_sw_Hz", f, lo, hi, "Hz", a.get("source") or "part_table", a.get("basis") or "the brief")

    def on_net(self, net, cls, budget_mV, divider=None):
        """[Receiver] of the IC pins on `net`; None when no IC pin is on it (nothing here says what reads it)."""
        out, ics = [], 0
        for tok, p in (self.on.get(net) or {}).items():
            if (self.kind.get(p.ref) or ("",))[0] != "ic":
                continue
            ics += 1
            o = SimpleNamespace(name=f"victim:{cls}:{tok}", pb=tok, meta=dict(cls=cls, net=net, divider=divider),
                                bound=budget_mV * 1e-3, src_class="prior", basis=f"{cls} victim noise budget")
            rx = RX.build(Ledger(), o, self.bd, self.brief, dict(divider=divider, **{"class": cls}), {"parts": self.pins},
                          self.f_sw, lambda r: (self.cells.get(r) or {}).get("id"))
            if rx is not None:
                out.append(rx)
        return out if ics else None

    def net_cap_pF(self, net, t_ns):
        """The capacitors from `net` to a ground or a rail (a quiet net at the edge) as the shunt capacitance an edge of
        t_ns sees: each C in series with its body's ESL, C / (1 + ESL C / t^2)."""
        tot = 0.0
        for p in {id(p): p for p in (self.on.get(net) or {}).values()}.values():
            if (self.kind.get(p.ref) or ("",))[0] != "capacitor":
                continue
            others = {n for n in p.pad_net if n and n != net}
            c = V.capacitance(p.value)
            if not c or c < 0 or len(others) != 1 or not others & (self.grounds | set(self.rails)):
                continue
            pkg = V.package(p.lib_id)
            esl = ESL_THT if pkg.through_hole else ESL.get(pkg.size or "", ESL_DEFAULT)
            tot += c / (1.0 + esl * c / (t_ns * 1e-9) ** 2) * 1e12
        return tot

    def of(self, nets, cls, budget_mV, divider, z_ohm, aggressors):
        """(budget mV, [Response per aggressor], receivers) of a victim on `nets`, or None when no IC pin is on them (the
        class budget stands), or (None, [], []) when its pins are no receivers (outputs, supplies: nothing to disturb).
        aggressors: [(name, excite {I, V, t_sw}, f_sw Hz or None)]. A net with several receivers is priced at the one an
        aggressor reaches first (the largest effect over budget)."""
        found = [(n, rx) for n in nets for rx in [self.on_net(n, cls, budget_mV, divider)] if rx is not None]
        if not found:
            return None
        rxs = [(n, r) for n, rs in found for r in rs]
        if not rxs:
            return None, [], []
        B0 = min(r.at()[0] for _, r in rxs)
        out = []
        for name, ex, f_sw in aggressors:
            t = float(ex["t_sw"])
            val = {"I_A": ex.get("I") or 0.0, "t_i_s": t * 1e-9, "f_sw_Hz": f_sw or 0.0}
            best = None
            for n, r in rxs:
                B, f = r.at(name)
                # the evaluator's two terms per nH of mutual inductance: |Z_f| = 2 pi f_sw L, |L_e| = L
                _, d = pair_u("victim", B, 2 * math.pi * (f_sw or 0.0) * 1e-9, 1e-9, val, (B, f))
                c = self.net_cap_pF(n, t)
                spike = 1.0 if not f else -math.expm1(-2 * math.pi * f * (t * 1e-9 + z_ohm * c * 1e-12))
                key = (d["effect"] / B, spike / B)
                if best is None or key > best[0]:
                    best = key, Response(d["effect"] * 1e3 * B0 / B, B0 / B, f, c, f"{r.ref} {r.fn}".strip(), r.kind, r.basis)
            out.append(best[1])
        return B0 * 1e3, out, [r for _, r in rxs]


def divider_ohm(divider):
    """r_top || r_bot of a feedback or sense divider (one leg when the other is open), or None."""
    g = [1.0 / float(r) for r in ((divider or {}).get("r_top_ohm"), (divider or {}).get("r_bot_ohm")) if r]
    return 1.0 / sum(g) if g else None


__all__ = ["Receivers", "Response", "divider_ohm"]
